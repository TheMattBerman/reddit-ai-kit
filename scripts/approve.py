#!/usr/bin/env python3
"""Approve queued comments (the human/L2 gate before the pre-post gate).

Operates on a run's `<run-dir>/queue.json`. Three approval modes:

- `--item <id>`              per-comment approval (mode="item").
- `--all-passing`            approve every draft whose qa_verdict == PASS.
- `--rules`                  L2 auto-approve: PASS AND subreddit in the policy
                             allow-list AND within caps (max/day,
                             max/subreddit/week) given items already
                             approved/posted in this queue.

`--comment "<text>"` with `--item` overrides final_comment before approving.

Disclosure rule (policy.disclosure, default true): an item whose final_comment
has no disclosure cue ("disclos" / "full disclosure") is refused and left as a
draft, with a printed reason. Set policy.disclosure=false to bypass.

This script does NOT post to Reddit and does NOT modify scripts/run-kit.py.
Stdlib only. Importable and runnable as a CLI.
"""
import argparse
import importlib.util
import json
import pathlib
import sys
from datetime import datetime, timezone


def _load_queue_module():
    path = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "queue.py"
    spec = importlib.util.spec_from_file_location("autopilot_queue", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_q = _load_queue_module()
Queue = _q.Queue


DEFAULT_POLICY = {
    "allow_list": [],          # empty => allow all subreddits
    "max_per_day": 2,
    "max_per_subreddit_week": 1,
    "disclosure": True,
}

_DISCLOSURE_CUES = ("disclos", "full disclosure")


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def load_policy(path):
    policy = dict(DEFAULT_POLICY)
    if path:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        policy.update(data or {})
    return policy


def _norm_sub(name):
    s = (name or "").strip().lstrip("/").lower()
    if s.startswith("r/"):
        s = s[2:]
    return s.strip("/")


def has_disclosure(text):
    low = (text or "").lower()
    return any(cue in low for cue in _DISCLOSURE_CUES)


def _approve(queue, item, mode, at):
    queue.update_status(
        item.id,
        "approved",
        approval={"by": "operator", "at": at, "mode": mode},
    )


def _committed_counts(queue):
    """Count already approved/posted items, total and per normalized subreddit."""
    total = 0
    per_sub = {}
    for it in queue.items:
        if it.status in ("approved", "posted"):
            total += 1
            sub = _norm_sub(it.subreddit)
            per_sub[sub] = per_sub.get(sub, 0) + 1
    return total, per_sub


def run(argv, queue_path, now=None):
    """Apply approvals to the queue at queue_path. Returns the Queue.

    `now` is the approval timestamp (passed in for testability).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    at = now or _now_iso()
    policy = load_policy(args.policy)
    queue = Queue.load(queue_path)
    results = {"approved": [], "blocked": []}

    def block(item, reason):
        results["blocked"].append((item.id, reason))
        print(f"SKIP {item.id}: {reason}")

    if args.item:
        item = queue.get(args.item)
        if item is None:
            print(f"error: item not found: {args.item}", file=sys.stderr)
            queue.save(queue_path)
            return queue
        if args.comment is not None:
            item.final_comment = args.comment
        if policy.get("disclosure", True) and not has_disclosure(item.final_comment):
            block(item, "no disclosure cue in final_comment (policy.disclosure on)")
        else:
            _approve(queue, item, "item", at)
            results["approved"].append(item.id)
            print(f"APPROVED {item.id} (item)")

    elif args.all_passing:
        for item in queue.by_status("draft"):
            if (item.qa_verdict or "").strip().upper() != "PASS":
                continue
            if policy.get("disclosure", True) and not has_disclosure(item.final_comment):
                block(item, "no disclosure cue (policy.disclosure on)")
                continue
            _approve(queue, item, "all-passing", at)
            results["approved"].append(item.id)
            print(f"APPROVED {item.id} (all-passing)")

    elif args.rules:
        allow = {_norm_sub(s) for s in policy.get("allow_list") or []}
        max_day = policy.get("max_per_day", DEFAULT_POLICY["max_per_day"])
        max_sub_week = policy.get(
            "max_per_subreddit_week", DEFAULT_POLICY["max_per_subreddit_week"]
        )
        total, per_sub = _committed_counts(queue)
        for item in queue.by_status("draft"):
            if (item.qa_verdict or "").strip().upper() != "PASS":
                block(item, "qa_verdict is not PASS")
                continue
            sub = _norm_sub(item.subreddit)
            if allow and sub not in allow:
                block(item, f"subreddit r/{sub} not in allow-list")
                continue
            if policy.get("disclosure", True) and not has_disclosure(item.final_comment):
                block(item, "no disclosure cue (policy.disclosure on)")
                continue
            if total >= max_day:
                block(item, f"daily cap reached ({max_day})")
                continue
            if per_sub.get(sub, 0) >= max_sub_week:
                block(item, f"subreddit/week cap reached for r/{sub} ({max_sub_week})")
                continue
            _approve(queue, item, "rule", at)
            results["approved"].append(item.id)
            total += 1
            per_sub[sub] = per_sub.get(sub, 0) + 1
            print(f"APPROVED {item.id} (rule)")

    else:
        print("error: choose one of --item, --all-passing, --rules", file=sys.stderr)

    queue.save(queue_path)
    print(
        f"approve: {len(results['approved'])} approved, "
        f"{len(results['blocked'])} skipped"
    )
    return queue


def _build_parser():
    p = argparse.ArgumentParser(
        prog="approve.py",
        description="Approve queued comments before the pre-post gate.",
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--item", default=None, help="Approve a single item by id.")
    mode.add_argument(
        "--all-passing",
        action="store_true",
        help="Approve every draft item whose qa_verdict == PASS.",
    )
    mode.add_argument(
        "--rules",
        action="store_true",
        help="L2 auto-approve: PASS + allow-list + within caps.",
    )
    p.add_argument(
        "--comment",
        default=None,
        help="With --item: set/override final_comment before approving.",
    )
    p.add_argument("--policy", default=None, help="Path to a policy JSON file.")
    p.add_argument(
        "--now",
        default=None,
        help="Approval timestamp (ISO). Defaults to real now.",
    )
    return p


def build_parser():
    """Top-level CLI parser (adds run_dir on top of the approval flags)."""
    p = argparse.ArgumentParser(
        prog="approve.py",
        description="Approve queued comments before the pre-post gate.",
        parents=[_build_parser()],
        conflict_handler="resolve",
    )
    p.add_argument("run_dir", help="The run dir (runs/<date>/) holding queue.json.")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_dir = pathlib.Path(args.run_dir)
    queue_path = run_dir / "queue.json"
    if not queue_path.exists():
        print(f"error: queue.json not found in {run_dir}", file=sys.stderr)
        return 2
    # Re-dispatch the approval flags (everything except run_dir) into run().
    passthrough = []
    if args.item:
        passthrough += ["--item", args.item]
    if args.all_passing:
        passthrough.append("--all-passing")
    if args.rules:
        passthrough.append("--rules")
    if args.comment is not None:
        passthrough += ["--comment", args.comment]
    if args.policy:
        passthrough += ["--policy", args.policy]
    run(passthrough, queue_path=queue_path, now=args.now)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
