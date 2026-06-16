#!/usr/bin/env python3
"""CLI wrapper for the pre-post gate.

Given a run dir (its queue.json), a brand-knowledge JSON file, and a policy JSON
file, run `autopilot.prepost_gate.gate` on every approved/scheduled item and
print a PASS/FAIL report. Exit 2 if ANY item has blocking findings, so this can
guard a pipeline. `--now` is accepted for testability (default real now). An
optional `--history` JSON file supplies prior post records for caps/cooldown.

This script does NOT post to Reddit and does NOT modify scripts/run-kit.py.
Stdlib only. Importable and runnable as a CLI.
"""
import argparse
import importlib.util
import json
import pathlib
import sys


def _load(name, rel):
    path = pathlib.Path(__file__).resolve().parent.parent / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_q = _load("autopilot_queue", "autopilot/queue.py")
_gate = _load("autopilot_prepost_gate", "autopilot/prepost_gate.py")
_bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")
Queue = _q.Queue
BrandKnowledge = _bk.BrandKnowledge


def _read_json(path, default):
    if not path:
        return default
    p = pathlib.Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def gate_run(run_dir, knowledge_path=None, policy_path=None, history_path=None, now=None):
    """Run the gate on every approved/scheduled item. Returns (results, any_block)."""
    run_path = pathlib.Path(run_dir)
    queue = Queue.load(run_path / "queue.json")
    knowledge = BrandKnowledge.from_dict(_read_json(knowledge_path, {}))
    policy = _read_json(policy_path, {})
    history = _read_json(history_path, [])

    results = []
    any_block = False
    for item in queue.items:
        if item.status not in ("approved", "scheduled"):
            continue
        decision = _gate.gate(item, knowledge, policy, history, now=now)
        results.append((item, decision))
        if decision.blocking:
            any_block = True
    return results, any_block


def build_parser():
    p = argparse.ArgumentParser(
        prog="prepost-gate.py",
        description="Run the pre-post gate on a run's approved/scheduled queue items.",
    )
    p.add_argument("run_dir", help="The run dir (runs/<date>/) holding queue.json.")
    p.add_argument("--knowledge", default=None, help="Brand-knowledge JSON file.")
    p.add_argument("--policy", default=None, help="Policy JSON file.")
    p.add_argument("--history", default=None, help="Prior post records JSON file (list).")
    p.add_argument("--now", default=None, help="ISO timestamp for now (default real now).")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_path = pathlib.Path(args.run_dir)
    if not (run_path / "queue.json").exists():
        print(f"error: queue.json not found in {run_path}", file=sys.stderr)
        return 2

    results, any_block = gate_run(
        run_path,
        knowledge_path=args.knowledge,
        policy_path=args.policy,
        history_path=args.history,
        now=args.now,
    )

    if not results:
        print("pre-post gate: no approved/scheduled items to check.")
        return 0

    for item, decision in results:
        status = "PASS" if decision.ok else "FAIL"
        print(f"[{status}] {item.id} ({item.subreddit})")
        for code in decision.blocking:
            print(f"    BLOCK {code}")
        for code in decision.warn:
            print(f"    warn  {code}")

    passed = sum(1 for _i, d in results if d.ok)
    print(f"pre-post gate: {passed}/{len(results)} passing")
    return 2 if any_block else 0


if __name__ == "__main__":
    raise SystemExit(main())
