#!/usr/bin/env python3
"""Post-queue runner: walk a run's due queue items through the pre-post gate
and an adapter, recording outcomes. The L1-assisted execution layer.

For each due (approved/scheduled) item, up to `--limit`:
  1. Run autopilot.prepost_gate.gate. If blocking -> record "blocked" with the
     codes, leave the queue status unchanged, skip (adapter never called).
  2. Otherwise call adapter.post(item, dry_run=...). On outcome "posted" mark
     the item posted; on "staged" mark it scheduled (handed off). Posted records
     are appended to the running history so later items in the SAME call respect
     posting caps.
Writes <run-dir>/post-results.json and saves the queue.

SAFETY: dry-run is the DEFAULT. The CLI only passes dry_run=False when --live is
given. No adapter in this kit posts to real Reddit unattended; the mock is the
only adapter used in tests. This script does NOT modify scripts/run-kit.py.

Stdlib only. Importable and runnable as a CLI.
"""
import argparse
import importlib.util
import json
import pathlib
import sys


def _load(name, rel):
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    path = pathlib.Path(__file__).resolve().parent.parent / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_q = _load("autopilot_queue", "autopilot/queue.py")
_gate = _load("autopilot_prepost_gate", "autopilot/prepost_gate.py")
_bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")
_mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")
_ab = _load("autopilot_adapters_agent_browser", "autopilot/adapters/agent_browser.py")
_abcli = _load("autopilot_adapters_agent_browser_cli", "autopilot/adapters/agent_browser_cli.py")
_cdp = _load("autopilot_adapters_cdp", "autopilot/adapters/cdp_adapter.py")
Queue = _q.Queue
BrandKnowledge = _bk.BrandKnowledge


def _read_json(path, default):
    if not path:
        return default
    p = pathlib.Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def _result_to_dict(result):
    return {
        "ok": result.ok,
        "url": result.url,
        "posted_at": result.posted_at,
        "outcome": result.outcome,
        "error": result.error,
    }


def post_queue(run_dir, *, adapter, knowledge, policy, history, now,
               dry_run, limit=None):
    """Run the gate + adapter across due items. Returns a summary dict.

    history is copied locally; posted records made during this call are appended
    so later items respect caps within the same run.
    """
    run_path = pathlib.Path(run_dir)
    queue = Queue.load(run_path / "queue.json")
    history = list(history or [])

    due = queue.due(now)
    if limit is not None:
        due = due[:limit]

    results = []
    posted = staged = blocked = 0

    for item in due:
        decision = _gate.gate(item, knowledge, policy, history, now=now)
        if decision.blocking:
            blocked += 1
            results.append({
                "id": item.id,
                "outcome": "blocked",
                "url": None,
                "blocking": list(decision.blocking),
            })
            # status unchanged; adapter never called.
            continue

        result = adapter.post(item, dry_run=dry_run)
        rd = _result_to_dict(result)

        if result.outcome == "posted":
            posted += 1
            queue.update_status(item.id, "posted", post_result=rd)
            history.append({
                "subreddit": item.subreddit,
                "posted_at": result.posted_at or now,
            })
        elif result.outcome == "staged":
            staged += 1
            queue.update_status(item.id, "scheduled", post_result=rd)
        else:
            queue.update_status(item.id, item.status, post_result=rd)

        results.append({
            "id": item.id,
            "outcome": result.outcome,
            "url": result.url,
            "blocking": [],
        })

    (run_path / "post-results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    queue.save(run_path / "queue.json")

    return {
        "processed": len(results),
        "posted": posted,
        "staged": staged,
        "blocked": blocked,
        "results": results,
        "dry_run": dry_run,
        "adapter": adapter.name,
    }


_ADAPTERS = {
    "mock": lambda now: _mock.MockAdapter(now=now),
    "agent-browser": lambda now: _ab.AgentBrowserAdapter(),
    "agent-browser-cli": lambda now: _abcli.AgentBrowserCliAdapter(),
    "cdp": lambda now: _cdp.CdpAdapter(),
}


def build_parser():
    p = argparse.ArgumentParser(
        prog="post-queue.py",
        description="Run the pre-post gate + adapter across a run's due queue items.",
    )
    p.add_argument("--run-dir", required=True, help="Run dir holding queue.json.")
    p.add_argument("--adapter", choices=sorted(_ADAPTERS), default="mock",
                   help="Posting adapter (default mock).")
    p.add_argument("--knowledge", default=None, help="Brand-knowledge JSON file.")
    p.add_argument("--policy", default=None, help="Policy JSON file.")
    p.add_argument("--history", default=None, help="Prior post records JSON (list).")
    p.add_argument("--now", default=None, help="ISO timestamp for now.")
    p.add_argument("--limit", type=int, default=None, help="Max items to process.")
    p.add_argument("--live", action="store_true",
                   help="Actually post (dry-run is the default without this flag).")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_path = pathlib.Path(args.run_dir)
    if not (run_path / "queue.json").exists():
        print(f"error: queue.json not found in {run_path}", file=sys.stderr)
        return 2

    dry_run = not args.live
    adapter = _ADAPTERS[args.adapter](args.now)
    knowledge = BrandKnowledge.from_dict(_read_json(args.knowledge, {}))
    policy = _read_json(args.policy, {})
    history = _read_json(args.history, [])

    summary = post_queue(
        run_path,
        adapter=adapter,
        knowledge=knowledge,
        policy=policy,
        history=history,
        now=args.now,
        dry_run=dry_run,
        limit=args.limit,
    )

    mode = "LIVE" if args.live else "DRY-RUN"
    print(f"post-queue [{mode}] adapter={summary['adapter']}")
    print(f"  processed: {summary['processed']}")
    print(f"  posted:    {summary['posted']}")
    print(f"  staged:    {summary['staged']}")
    print(f"  blocked:   {summary['blocked']}")
    for r in summary["results"]:
        line = f"  - {r['id']}: {r['outcome']}"
        if r.get("url"):
            line += f" {r['url']}"
        if r.get("blocking"):
            line += f" [{', '.join(r['blocking'])}]"
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
