#!/usr/bin/env python3
"""Autopilot scheduler loop: the top-level orchestration for the kit.

`run_autopilot(run_dir, *, autonomy, adapter, knowledge, policy, now, dry_run)`
walks an already-harvested run dir (one that has outputs/scored-threads.csv +
drafts/*.md) through the posting lifecycle at one of three autonomy levels. It
does NOT re-implement discovery, scoring, or drafting; those come from
`scripts/run-kit.py ... run --harvest`. It only ORCHESTRATES the additive
pieces already built in earlier phases by importing their functions by path:

  build-queue.py  -> build the queue from scored rows + drafts
  approve.py      -> apply approval rules (L2 only)
  post-queue.py   -> run the pre-post gate + adapter (L2 only)
  render-report.py-> refresh report.html at the end (best-effort)

Autonomy levels:

  L0  draft-only.   Build the queue. No approval, no posting. The adapter is
                    never called. This is the safe default.
  L1  assisted.     Build the queue and leave items as drafts for per-comment
                    human approval. No auto-approval, no posting.
  L2  unattended.   Build the queue, auto-approve per rules (allow-list + caps +
                    disclosure, same semantics as `approve.py --rules`), then
                    run the configured adapter through the pre-post gate.

SAFETY:
- dry_run is the DEFAULT. The CLI only sets dry_run=False when --live is given.
- Idempotent: a second run does not re-post already-posted items. post-queue
  only acts on `due` (approved/scheduled) items, and posting flips status to
  "posted", so a re-run finds nothing to do.
- This script does NOT modify scripts/run-kit.py.

Stdlib only. Importable and runnable as a CLI.
"""
import argparse
import importlib.util
import json
import os
import pathlib
import sys


def _load(name, rel):
    """Load a sibling script/module by path, cached under a stable sys.modules
    name so shared dataclasses (PostResult/Queue/BrandKnowledge) keep identity
    across loaders. Mirrors the Phase 3 adapter pattern."""
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    path = pathlib.Path(__file__).resolve().parent.parent / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_bq = _load("build_queue", "scripts/build-queue.py")
_approve = _load("approve", "scripts/approve.py")
_pq = _load("post_queue", "scripts/post-queue.py")
_q = _load("autopilot_queue", "autopilot/queue.py")
_bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")
_ah = _load("autopilot_account_health", "autopilot/account_health.py")
_mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")
_ab = _load("autopilot_adapters_agent_browser", "autopilot/adapters/agent_browser.py")
_abcli = _load("autopilot_adapters_agent_browser_cli", "autopilot/adapters/agent_browser_cli.py")
_cdp = _load("autopilot_adapters_cdp", "autopilot/adapters/cdp_adapter.py")

Queue = _q.Queue
BrandKnowledge = _bk.BrandKnowledge


VALID_AUTONOMY = ("L0", "L1", "L2")


def _coerce_knowledge(knowledge):
    if knowledge is None:
        return BrandKnowledge()
    if isinstance(knowledge, BrandKnowledge):
        return knowledge
    if isinstance(knowledge, dict):
        return BrandKnowledge.from_dict(knowledge)
    return knowledge


def _coerce_policy(policy):
    return dict(policy or {})


def _approve_argv(policy_path):
    argv = ["--rules"]
    if policy_path:
        argv += ["--policy", str(policy_path)]
    return argv


def _render_report(run_path, brand):
    """Best-effort report refresh. Never raises; report rendering failing must
    not fail the run."""
    try:
        rr = _load("render_report", "scripts/render-report.py")
        argv = [str(run_path)]
        if brand:
            argv += ["--brand", str(brand)]
        rr.main(argv)
        return True
    except Exception as exc:  # noqa: BLE001 - report is non-critical
        return f"report skipped: {exc}"


def _write_json(path, data):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_events(path):
    data = _read_json(path, [])
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("events", [])
    return []


def _account_health_after_post(run_path, adapter, policy_path, now):
    """Verify posted items, record removal/mod events, and persist policy.paused."""
    queue_path = run_path / "queue.json"
    history_path = run_path / "account-health.json"
    queue = Queue.load(queue_path)
    events = _read_events(history_path)

    before_removed = {item.id for item in queue.by_status("removed")}
    sweep = _ah.survival_sweep(queue, adapter, now=now)
    after_removed = [
        item for item in queue.by_status("removed") if item.id not in before_removed
    ]

    for item in after_removed:
        survival = item.survival or {}
        events.append(
            {
                "type": "removed",
                "id": item.id,
                "subreddit": item.subreddit,
                "at": survival.get("checked_at") or now,
                "url": (item.post_result or {}).get("url", ""),
            }
        )

    queue.save(queue_path)
    _write_json(history_path, events)

    paused, reason = _ah.should_pause(events, now=now)
    if paused:
        _ah.set_pause(policy_path, True, reason=reason)

    return {
        "checked": sweep.get("checked", 0),
        "removed": sweep.get("removed", 0),
        "paused": paused,
        "pause_reason": reason,
    }


def run_autopilot(
    run_dir,
    *,
    autonomy="L0",
    adapter=None,
    knowledge=None,
    policy=None,
    now=None,
    dry_run=True,
    limit=None,
    brand="",
    policy_path=None,
    history=None,
):
    """Run the autopilot loop over a prepared run dir. Returns a summary dict.

    The run dir must already contain outputs/scored-threads.csv and drafts/*.md
    (produced by `run-kit.py ... run --harvest`). This function orchestrates the
    queue/approve/post pieces; it never discovers or drafts.
    """
    autonomy = (autonomy or "L0").upper()
    if autonomy not in VALID_AUTONOMY:
        raise ValueError(f"invalid autonomy: {autonomy} (expected one of {VALID_AUTONOMY})")

    run_path = pathlib.Path(run_dir)
    knowledge = _coerce_knowledge(knowledge)
    policy = _coerce_policy(policy)
    policy_path = pathlib.Path(policy_path) if policy_path else run_path / "policy.json"
    if policy_path.exists():
        persisted_policy = _read_json(policy_path, {})
        if isinstance(persisted_policy, dict):
            persisted_policy.update(policy)
            policy = persisted_policy
    _write_json(policy_path, policy)

    summary = {
        "autonomy": autonomy,
        "dry_run": dry_run,
        "run_dir": str(run_path),
        "adapter": getattr(adapter, "name", None),
        "queued": 0,
        "approved": 0,
        "posted": 0,
        "staged": 0,
        "blocked": 0,
        "posting": None,
        "account_health": None,
        "report": None,
    }

    # -- Step 1: build the queue (all levels) --------------------------------
    queue = _bq.build_queue(run_path)
    summary["queued"] = len(queue.items)

    if autonomy in ("L0", "L1"):
        # L0/L1 never auto-approve and never post. L1 leaves drafts for a human
        # per-comment approval; L0 is pure draft-only. The adapter is untouched.
        summary["report"] = _render_report(run_path, brand)
        (run_path / "autopilot-summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return summary

    # -- Step 2 (L2 only): auto-approve per rules ----------------------------
    queue_path = run_path / "queue.json"
    approved_queue = _approve.run(
        _approve_argv(policy_path), queue_path=queue_path, now=now
    )
    summary["approved"] = len(approved_queue.by_status("approved"))

    # -- Step 3 (L2 only): gate + adapter ------------------------------------
    if adapter is None:
        adapter = _mock.MockAdapter(now=now)

    posting = _pq.post_queue(
        run_path,
        adapter=adapter,
        knowledge=knowledge,
        policy=policy,
        history=list(history or []),
        now=now,
        dry_run=dry_run,
        limit=limit,
    )
    summary["posting"] = posting
    summary["posted"] = posting.get("posted", 0)
    summary["staged"] = posting.get("staged", 0)
    summary["blocked"] = posting.get("blocked", 0)
    summary["account_health"] = _account_health_after_post(
        run_path, adapter, policy_path, now
    )

    # -- Step 4: refresh report (best-effort) --------------------------------
    summary["report"] = _render_report(run_path, brand)

    (run_path / "autopilot-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def _read_json(path, default):
    if not path:
        return default
    p = pathlib.Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def _resolve_profile_dir():
    return os.environ.get("KIT_REDDIT_PROFILE_DIR")


def _build_adapter(name, now):
    if name == "mock":
        return _mock.MockAdapter(now=now)
    if name == "agent-browser":
        return _ab.AgentBrowserAdapter()
    if name == "agent-browser-cli":
        return _abcli.AgentBrowserCliAdapter()
    if name == "cdp":
        return _cdp.CdpAdapter()
    if name == "playwright":
        # Lazy: only loaded when explicitly chosen, so the optional Playwright
        # dependency is never required for mock/agent-browser runs.
        pw = _load("autopilot_adapters_playwright", "autopilot/adapters/playwright_adapter.py")
        return pw.PlaywrightAdapter(profile_dir=_resolve_profile_dir(), now=now)
    raise ValueError(f"unknown adapter: {name}")


def build_parser():
    p = argparse.ArgumentParser(
        prog="autopilot.py",
        description=(
            "Autopilot scheduler loop: build queue -> (L2) approve + post. "
            "Dry-run by default; pass --live to actually post."
        ),
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--run-dir", default=None, help="Run dir holding scored-threads.csv + drafts.")
    src.add_argument("--brand", default=None, help="Brand whose latest run to use (resolves to its run dir).")
    p.add_argument("--autonomy", choices=list(VALID_AUTONOMY), default="L0",
                   help="L0 draft-only (default) | L1 assisted | L2 unattended.")
    p.add_argument("--adapter",
                   choices=("mock", "agent-browser", "agent-browser-cli", "cdp", "playwright"),
                   default="mock", help="Posting adapter for L2 (default mock).")
    p.add_argument("--knowledge", default=None, help="Brand-knowledge JSON file.")
    p.add_argument("--policy", default=None, help="Policy JSON file (approve + gate).")
    p.add_argument("--now", default=None, help="ISO timestamp for now.")
    p.add_argument("--limit", type=int, default=None, help="Max items to post (L2).")
    p.add_argument("--live", action="store_true",
                   help="Actually post (dry-run is the default without this flag).")
    return p


def _resolve_run_dir(args):
    if args.run_dir:
        return pathlib.Path(args.run_dir)
    # --brand: use the most recent dated run under brands/<brand>/runs/.
    brand_runs = pathlib.Path("brands") / args.brand / "runs"
    if not brand_runs.is_dir():
        return None
    dated = sorted(d for d in brand_runs.iterdir() if d.is_dir())
    return dated[-1] if dated else None


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_path = _resolve_run_dir(args)
    if run_path is None or not run_path.is_dir():
        print(f"error: could not resolve a run dir from args", file=sys.stderr)
        return 2
    if not (run_path / "outputs" / "scored-threads.csv").exists():
        print(
            f"error: {run_path} has no outputs/scored-threads.csv "
            f"(run `run-kit.py ... run --harvest` first)",
            file=sys.stderr,
        )
        return 2

    dry_run = not args.live
    adapter = _build_adapter(args.adapter, args.now)
    knowledge = BrandKnowledge.from_dict(_read_json(args.knowledge, {}))
    policy = _read_json(args.policy, {})

    summary = run_autopilot(
        run_path,
        autonomy=args.autonomy,
        adapter=adapter,
        knowledge=knowledge,
        policy=policy,
        now=args.now,
        dry_run=dry_run,
        limit=args.limit,
        brand=args.brand or "",
        policy_path=args.policy,
    )

    mode = "LIVE" if args.live else "DRY-RUN"
    print(f"autopilot [{mode}] autonomy={summary['autonomy']} adapter={summary['adapter']}")
    print(f"  queued:   {summary['queued']}")
    print(f"  approved: {summary['approved']}")
    print(f"  posted:   {summary['posted']}")
    print(f"  staged:   {summary['staged']}")
    print(f"  blocked:  {summary['blocked']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
