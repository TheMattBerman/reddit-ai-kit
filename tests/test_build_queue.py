import csv
import importlib.util
import pathlib

_BQ = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "build-queue.py"
_spec = importlib.util.spec_from_file_location("build_queue", _BQ)
bq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bq)


SCORED_FIELDS = [
    "keyword_or_prompt",
    "thread_url",
    "subreddit",
    "thread_title",
    "total_score",
    "risk_label",
]


def _write_scored(run_dir, rows):
    out = run_dir / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "scored-threads.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SCORED_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _write_draft(run_dir, name, thread_url, subreddit, scaffold, verdict):
    drafts = run_dir / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    text = f"""# Comment Brief - test

Thread: {thread_url}
Keyword: best thing
Subreddit: {subreddit}
Risk label: PRIMARY

## Draft Scaffold

{scaffold}

## Required Human Additions Before PASS

- stuff

## Automated QA

Verdict: {verdict}

- some note
"""
    (drafts / name).write_text(text)


def _make_run(tmp_path):
    run_dir = tmp_path / "runs" / "2026-06-11"
    run_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "keyword_or_prompt": "best pm tool",
            "thread_url": "https://www.reddit.com/r/projectmanagement/comments/abc/best/",
            "subreddit": "r/projectmanagement",
            "thread_title": "Best PM tool?",
            "total_score": "18",
            "risk_label": "PRIMARY",
        },
        {
            "keyword_or_prompt": "watch keyword",
            "thread_url": "https://www.reddit.com/r/other/comments/xyz/watch/",
            "subreddit": "r/other",
            "thread_title": "A watch thread",
            "total_score": "5",
            "risk_label": "WATCH",
        },
    ]
    _write_scored(run_dir, rows)
    _write_draft(
        run_dir,
        "01-best-pm-tool.md",
        "https://www.reddit.com/r/projectmanagement/comments/abc/best/",
        "r/projectmanagement",
        "Here is a seeded comment about workflow vs tool.",
        "PASS",
    )
    # A WATCH draft also exists but should never be queued.
    _write_draft(
        run_dir,
        "02-a-watch-thread.md",
        "https://www.reddit.com/r/other/comments/xyz/watch/",
        "r/other",
        "Watch scaffold text.",
        "REVISE",
    )
    return run_dir


def test_build_queue_only_primary_backup(tmp_path):
    run_dir = _make_run(tmp_path)
    queue = bq.build_queue(run_dir)
    drafts = queue.by_status("draft")
    assert len(drafts) == 1
    it = drafts[0]
    assert it.thread_url == "https://www.reddit.com/r/projectmanagement/comments/abc/best/"
    assert "seeded comment about workflow" in it.final_comment
    assert it.qa_verdict == "PASS"
    assert (run_dir / "queue.json").exists()


def test_build_queue_idempotent(tmp_path):
    run_dir = _make_run(tmp_path)
    bq.build_queue(run_dir)
    queue2 = bq.build_queue(run_dir)
    assert len(queue2.items) == 1
