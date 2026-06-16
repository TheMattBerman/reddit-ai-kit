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
base = _load("autopilot_adapters_base", "autopilot/adapters/base.py")
mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")
ab = _load("autopilot_adapters_agent_browser", "autopilot/adapters/agent_browser.py")
bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")
pq = _load("post_queue", "scripts/post-queue.py")


NOW = "2026-06-11T12:00:00"

GOOD_COMMENT = (
    "You mentioned in this thread that the weekly cadence is what breaks. "
    "I would separate the workflow from the tool first and map the exact steps "
    "before reaching for any product. Compare a few real options on whether they "
    "solve that exact bottleneck and how much manual verification stays. "
    "Full disclosure: I work on one of these, so weigh that. "
    "Honestly the process fix matters more than the tool you pick here."
)


def _knowledge():
    return bk.BrandKnowledge.from_dict(
        dict(
            brand="AcmeStack",
            approved_claims=["helps operators organize Reddit thread research"],
            forbidden_claims=["guarantees ChatGPT citations"],
        )
    )


def _item(**over):
    d = dict(
        id="t1",
        thread_url="https://www.reddit.com/r/projectmanagement/comments/abc/x/",
        subreddit="r/projectmanagement",
        final_comment=GOOD_COMMENT,
        status="approved",
        qa_verdict="PASS",
    )
    d.update(over)
    return q.QueueItem.from_dict(d)


def _write_queue(tmp_path, items):
    queue = q.Queue([it if isinstance(it, q.QueueItem) else q.QueueItem.from_dict(it) for it in items])
    queue.save(tmp_path / "queue.json")
    return tmp_path


# -- Task 3.2: runner with mock adapter ---------------------------------------


def test_clean_item_gets_posted_live(tmp_path):
    run_dir = _write_queue(tmp_path, [_item()])
    adapter = mock.MockAdapter(now=NOW)
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={},
        history=[],
        now=NOW,
        dry_run=False,
    )
    assert summary["posted"] == 1
    assert summary["blocked"] == 0
    queue = q.Queue.load(run_dir / "queue.json")
    item = queue.get("t1")
    assert item.status == "posted"
    assert item.post_result["url"] == "https://reddit.com/r/projectmanagement/comments/mock/t1"
    results = json.loads((run_dir / "post-results.json").read_text())
    assert results[0]["outcome"] == "posted"
    assert results[0]["url"]


def test_gate_blocked_item_recorded_and_stays_approved(tmp_path):
    # REVISE verdict -> qa-not-pass blocking
    blocked = _item(id="t2", qa_verdict="REVISE")
    run_dir = _write_queue(tmp_path, [blocked])
    adapter = mock.MockAdapter(now=NOW)
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={},
        history=[],
        now=NOW,
        dry_run=False,
    )
    assert summary["posted"] == 0
    assert summary["blocked"] == 1
    # adapter never called for a blocked item
    assert adapter.calls == []
    queue = q.Queue.load(run_dir / "queue.json")
    assert queue.get("t2").status == "approved"
    results = json.loads((run_dir / "post-results.json").read_text())
    assert results[0]["outcome"] == "blocked"
    assert "qa-not-pass" in results[0]["blocking"]


def test_dry_run_stages_no_real_post(tmp_path):
    run_dir = _write_queue(tmp_path, [_item()])
    adapter = mock.MockAdapter(now=NOW)
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={},
        history=[],
        now=NOW,
        dry_run=True,
    )
    assert summary["staged"] == 1
    assert summary["posted"] == 0
    # mock recorded a dry-run call, not a live one
    assert adapter.calls[0]["dry_run"] is True
    queue = q.Queue.load(run_dir / "queue.json")
    item = queue.get("t1")
    assert item.status == "scheduled"  # staged = handed off
    assert item.post_result["outcome"] == "staged"


def test_caps_respected_across_items_in_one_call(tmp_path):
    # two due items in the SAME subreddit, same week -> 2nd is cap-blocked
    a = _item(id="a", subreddit="r/projectmanagement")
    b = _item(id="b", subreddit="r/projectmanagement")
    run_dir = _write_queue(tmp_path, [a, b])
    adapter = mock.MockAdapter(now=NOW)
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={"max_per_subreddit_week": 1},
        history=[],
        now=NOW,
        dry_run=False,
    )
    assert summary["posted"] == 1
    assert summary["blocked"] == 1
    queue = q.Queue.load(run_dir / "queue.json")
    statuses = sorted([queue.get("a").status, queue.get("b").status])
    assert statuses == ["approved", "posted"]


def test_limit_caps_processed_count(tmp_path):
    a = _item(id="a", subreddit="r/projectmanagement")
    b = _item(id="b", subreddit="r/devops")
    run_dir = _write_queue(tmp_path, [a, b])
    adapter = mock.MockAdapter(now=NOW)
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={},
        history=[],
        now=NOW,
        dry_run=False,
        limit=1,
    )
    assert summary["posted"] == 1
    assert summary["processed"] == 1


# -- Task 3.2: agent-browser adapter ------------------------------------------


def test_agent_browser_post_always_stages(tmp_path):
    adapter = ab.AgentBrowserAdapter()
    item = _item()
    result = adapter.post(item, dry_run=False)
    assert isinstance(result, base.PostResult)
    assert result.outcome == "staged"
    assert result.error is None
    # even dry_run is staged
    assert adapter.post(item, dry_run=True).outcome == "staged"


def test_agent_browser_manifest_steps():
    adapter = ab.AgentBrowserAdapter()
    item = _item()
    steps = adapter.manifest(item)
    actions = [s["action"] for s in steps]
    assert actions == ["open", "paste", "await_human_submit"]
    assert steps[0]["url"] == item.thread_url
    assert steps[1]["text"] == item.final_comment


def test_agent_browser_cannot_run_unattended():
    assert ab.AgentBrowserAdapter().can_run_unattended() is False
    assert ab.AgentBrowserAdapter().name == "agent-browser"


def test_runner_with_agent_browser_schedules(tmp_path):
    run_dir = _write_queue(tmp_path, [_item()])
    adapter = ab.AgentBrowserAdapter()
    summary = pq.post_queue(
        run_dir,
        adapter=adapter,
        knowledge=_knowledge(),
        policy={},
        history=[],
        now=NOW,
        dry_run=False,
    )
    assert summary["staged"] == 1
    assert summary["posted"] == 0
    queue = q.Queue.load(run_dir / "queue.json")
    assert queue.get("t1").status == "scheduled"


# -- CLI dry-run default ------------------------------------------------------


def test_cli_defaults_to_dry_run(tmp_path, capsys, monkeypatch):
    run_dir = _write_queue(tmp_path, [_item()])
    rc = pq.main([
        "--run-dir", str(run_dir),
        "--adapter", "mock",
        "--now", NOW,
    ])
    assert rc == 0
    queue = q.Queue.load(run_dir / "queue.json")
    # dry-run default -> staged, never posted
    assert queue.get("t1").status == "scheduled"
    assert queue.get("t1").post_result["outcome"] == "staged"
