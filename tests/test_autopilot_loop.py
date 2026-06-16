"""Tests for the autopilot scheduler loop (scripts/autopilot.py).

Mock adapter only. No network, no browser, no real Reddit. The loop orchestrates
the already-built queue/approve/post pieces over a tiny fixture run dir.
"""
import importlib.util
import json
import pathlib
import sys


def _load(name, rel):
    path = pathlib.Path(__file__).resolve().parent.parent / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


q = _load("autopilot_queue", "autopilot/queue.py")
bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")
mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")
auto = _load("autopilot", "scripts/autopilot.py")


NOW = "2026-06-11T12:00:00"

GOOD_COMMENT = (
    "You mentioned in this thread that the weekly cadence is what breaks. "
    "I would separate the workflow from the tool first and map the exact steps "
    "before reaching for any product. Compare a few real options on whether they "
    "solve that exact bottleneck and how much manual verification stays. "
    "Full disclosure: I work on one of these, so weigh that. "
    "Honestly the process fix matters more than the tool you pick here."
)

THREAD_URL = "https://www.reddit.com/r/projectmanagement/comments/abc/best/"


def _knowledge():
    return bk.BrandKnowledge.from_dict(
        dict(
            brand="AcmeStack",
            approved_claims=["helps operators organize Reddit thread research"],
            forbidden_claims=["guarantees ChatGPT citations"],
        )
    )


def _policy():
    # disclosure on, generous caps, no allow-list restriction.
    return {
        "disclosure": True,
        "allow_list": [],
        "max_per_day": 10,
        "max_per_subreddit_week": 10,
        "cooldown_hours": 0,
        "paused": False,
    }


class _RemovingAdapter(mock.MockAdapter):
    def verify(self, item):
        return mock.Survival(checked_at=NOW, removed=True, replies=0, score=None)


def _make_run(tmp_path):
    """A tiny fixture run dir: one PRIMARY scored row + a matching PASS draft
    whose scaffold carries a disclosure line."""
    run_dir = tmp_path / "runs" / "2026-06-11"
    out = run_dir / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    drafts = run_dir / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)

    import csv

    with (out / "scored-threads.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "keyword_or_prompt",
                "thread_url",
                "subreddit",
                "thread_title",
                "total_score",
                "risk_label",
            ],
            extrasaction="ignore",
        )
        w.writeheader()
        w.writerow(
            {
                "keyword_or_prompt": "best pm tool",
                "thread_url": THREAD_URL,
                "subreddit": "r/projectmanagement",
                "thread_title": "Best PM tool?",
                "total_score": "18",
                "risk_label": "PRIMARY",
            }
        )

    draft = f"""# Comment Brief - test

Thread: {THREAD_URL}
Keyword: best pm tool
Subreddit: r/projectmanagement
Risk label: PRIMARY

## Draft Scaffold

{GOOD_COMMENT}

## Required Human Additions Before PASS

- stuff

## Automated QA

Verdict: PASS

- note
"""
    (drafts / "01-best-pm-tool.md").write_text(draft)
    return run_dir


def test_l2_posts_then_idempotent(tmp_path):
    run_dir = _make_run(tmp_path)
    adapter = mock.MockAdapter(now=NOW)

    summary = auto.run_autopilot(
        run_dir,
        autonomy="L2",
        adapter=adapter,
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )
    assert summary["autonomy"] == "L2"
    assert summary["posted"] == 1
    assert summary["blocked"] == 0

    queue = q.Queue.load(run_dir / "queue.json")
    posted = queue.by_status("posted")
    assert len(posted) == 1
    assert posted[0].post_result["outcome"] == "posted"
    assert posted[0].post_result["url"].startswith("https://reddit.com/")

    results = json.loads((run_dir / "post-results.json").read_text())
    assert any(r["outcome"] == "posted" for r in results)

    # -- second run is idempotent: nothing new posted ----------------------
    adapter2 = mock.MockAdapter(now=NOW)
    summary2 = auto.run_autopilot(
        run_dir,
        autonomy="L2",
        adapter=adapter2,
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )
    assert summary2["posted"] == 0
    # the already-posted item was not re-posted by the adapter
    assert adapter2.calls == []

    queue2 = q.Queue.load(run_dir / "queue.json")
    assert len(queue2.by_status("posted")) == 1


def test_l2_auto_pauses_when_survival_sweep_sees_removal(tmp_path):
    run_dir = _make_run(tmp_path)
    adapter = _RemovingAdapter(now=NOW)

    summary = auto.run_autopilot(
        run_dir,
        autonomy="L2",
        adapter=adapter,
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )

    assert summary["posted"] == 1
    assert summary["account_health"]["removed"] == 1
    assert summary["account_health"]["paused"] is True

    policy = json.loads((run_dir / "policy.json").read_text())
    assert policy["paused"] is True
    assert "removed" in policy["pause_reason"]

    events = json.loads((run_dir / "account-health.json").read_text())
    assert any(e.get("type") == "removed" for e in events)

    queue = q.Queue.load(run_dir / "queue.json")
    assert len(queue.by_status("removed")) == 1


def test_l0_drafts_only_never_calls_adapter(tmp_path):
    run_dir = _make_run(tmp_path)
    adapter = mock.MockAdapter(now=NOW)

    summary = auto.run_autopilot(
        run_dir,
        autonomy="L0",
        adapter=adapter,
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )
    assert summary["autonomy"] == "L0"
    assert summary["queued"] == 1
    assert summary["posted"] == 0
    assert summary["approved"] == 0

    # adapter NEVER touched at L0
    assert adapter.calls == []

    queue = q.Queue.load(run_dir / "queue.json")
    drafts = queue.by_status("draft")
    assert len(drafts) == 1
    assert queue.by_status("posted") == []
    assert queue.by_status("approved") == []


def test_l1_assisted_builds_queue_leaves_drafts(tmp_path):
    run_dir = _make_run(tmp_path)
    adapter = mock.MockAdapter(now=NOW)

    summary = auto.run_autopilot(
        run_dir,
        autonomy="L1",
        adapter=adapter,
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )
    assert summary["autonomy"] == "L1"
    assert summary["queued"] == 1
    assert summary["posted"] == 0
    assert adapter.calls == []

    queue = q.Queue.load(run_dir / "queue.json")
    assert len(queue.by_status("draft")) == 1
    assert queue.by_status("approved") == []


def test_summary_file_written(tmp_path):
    run_dir = _make_run(tmp_path)
    auto.run_autopilot(
        run_dir,
        autonomy="L2",
        adapter=mock.MockAdapter(now=NOW),
        knowledge=_knowledge(),
        policy=_policy(),
        now=NOW,
        dry_run=False,
    )
    s = json.loads((run_dir / "autopilot-summary.json").read_text())
    assert s["autonomy"] == "L2"
    assert s["posted"] == 1


def test_invalid_autonomy_raises(tmp_path):
    import pytest

    run_dir = _make_run(tmp_path)
    with pytest.raises(ValueError):
        auto.run_autopilot(
            run_dir,
            autonomy="L9",
            adapter=mock.MockAdapter(now=NOW),
            knowledge=_knowledge(),
            policy=_policy(),
            now=NOW,
            dry_run=False,
        )
