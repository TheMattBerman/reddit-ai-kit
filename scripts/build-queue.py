#!/usr/bin/env python3
"""Build the autopilot posting queue from a finished run.

A run produces `outputs/scored-threads.csv` (the ranked targets) and a
`drafts/*.md` brief per selected thread. This script joins the two: for every
PRIMARY or BACKUP scored row it creates a `draft`-status QueueItem seeded with
the draft's scaffold text and QA verdict, then writes `<run-dir>/queue.json`.
WATCH/REJECT rows are never queued. Re-running updates in place (stable ids), so
this is idempotent.

This script does NOT post to Reddit and does NOT modify scripts/run-kit.py.
Stdlib only. Importable and runnable as a CLI.
"""
import argparse
import importlib.util
import pathlib
import re
import sys
import csv


def _load_queue_module():
    """Load autopilot/queue.py by path so id/class shapes stay in one place."""
    path = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "queue.py"
    spec = importlib.util.spec_from_file_location("autopilot_queue", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_q = _load_queue_module()
QueueItem = _q.QueueItem
Queue = _q.Queue


_THREAD_RE = re.compile(r"^Thread:\s*(.+?)\s*$", re.MULTILINE)
_SUBREDDIT_RE = re.compile(r"^Subreddit:\s*(.+?)\s*$", re.MULTILINE)
_VERDICT_RE = re.compile(r"^Verdict:\s*(.+?)\s*$", re.MULTILINE)
# The scaffold section runs from its header to the next "## " header.
_SCAFFOLD_RE = re.compile(
    r"##\s*Draft Scaffold\s*\n(.*?)(?:\n##\s|\Z)", re.DOTALL
)


def _slug(s):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (s or "").strip().lower()).strip("-")
    return s[:80] or "item"


def _norm_thread(url):
    s = (url or "").strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = re.sub(r"^www\.", "", s)
    return s.rstrip("/")


def item_id(run_date, subreddit, keyword):
    """Stable id from date + subreddit + keyword so re-runs dedupe cleanly."""
    sub = (subreddit or "").strip().lstrip("/")
    if sub.lower().startswith("r/"):
        sub = sub[2:]
    return _slug(f"{run_date}-{sub}-{keyword}")


def _run_date(run_dir):
    """Best-effort run date: the run dir is named runs/<YYYY-MM-DD>/."""
    name = pathlib.Path(run_dir).name
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", name):
        return name
    return name


def _parse_draft(text):
    """Return (thread_url, subreddit, scaffold, verdict) parsed from a draft."""
    t = _THREAD_RE.search(text)
    s = _SUBREDDIT_RE.search(text)
    v = _VERDICT_RE.search(text)
    sc = _SCAFFOLD_RE.search(text)
    thread_url = t.group(1).strip() if t else ""
    subreddit = s.group(1).strip() if s else ""
    verdict = v.group(1).strip() if v else ""
    scaffold = sc.group(1).strip() if sc else ""
    return thread_url, subreddit, scaffold, verdict


def _index_drafts(drafts_dir):
    """Map normalized thread_url -> {scaffold, verdict} from drafts/*.md."""
    by_thread = {}
    if not drafts_dir.is_dir():
        return by_thread
    for draft in sorted(drafts_dir.glob("*.md")):
        if draft.name == "INDEX.md":
            continue
        text = draft.read_text(encoding="utf-8")
        thread_url, _subreddit, scaffold, verdict = _parse_draft(text)
        if not thread_url:
            continue
        by_thread[_norm_thread(thread_url)] = {
            "scaffold": scaffold,
            "verdict": verdict,
        }
    return by_thread


def _read_scored(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_queue(run_dir):
    """Build (or update) <run-dir>/queue.json from scored rows + drafts."""
    run_path = pathlib.Path(run_dir)
    run_date = _run_date(run_path)
    scored = _read_scored(run_path / "outputs" / "scored-threads.csv")
    drafts = _index_drafts(run_path / "drafts")

    queue = Queue.load(run_path / "queue.json")

    for row in scored:
        label = (row.get("risk_label") or "").strip().upper()
        if label not in ("PRIMARY", "BACKUP"):
            continue
        thread_url = (row.get("thread_url") or "").strip()
        if not thread_url:
            continue
        subreddit = (row.get("subreddit") or "").strip()
        keyword = (row.get("keyword_or_prompt") or "").strip()
        match = drafts.get(_norm_thread(thread_url), {})
        iid = item_id(run_date, subreddit, keyword)

        existing = queue.get(iid)
        # Preserve any lifecycle progress already made on an existing item;
        # only (re)seed the immutable target fields and draft-time content.
        item = QueueItem(
            id=iid,
            thread_url=thread_url,
            subreddit=subreddit,
            final_comment=(
                existing.final_comment
                if existing and existing.final_comment
                else match.get("scaffold", "")
            ),
            status=existing.status if existing else "draft",
            qa_verdict=match.get("verdict", "") or (existing.qa_verdict if existing else ""),
            approval=existing.approval if existing else None,
            scheduled_for=existing.scheduled_for if existing else None,
            post_result=existing.post_result if existing else None,
            survival=existing.survival if existing else None,
        )
        queue.add(item)

    queue.save(run_path / "queue.json")
    return queue


def build_parser():
    p = argparse.ArgumentParser(
        prog="build-queue.py",
        description=(
            "Build the autopilot posting queue (queue.json) from a run's "
            "scored-threads.csv + drafts. PRIMARY/BACKUP only. Idempotent."
        ),
    )
    p.add_argument("run_dir", help="The run dir (runs/<date>/) to build a queue for.")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_dir = pathlib.Path(args.run_dir)
    if not run_dir.is_dir():
        print(f"error: run dir not found: {run_dir}", file=sys.stderr)
        return 2
    queue = build_queue(run_dir)
    print(
        f"built queue: {len(queue.items)} item(s) -> {run_dir / 'queue.json'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
