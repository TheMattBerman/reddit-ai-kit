"""Tests for the agent-browser CLI adapter (Vercel agent-browser).

CRITICAL: none of these tests install agent-browser, launch a browser, or post
to real Reddit. Every CLI call goes through an injectable `runner` callable that
the tests mock. The dry-run path must not call the runner AT ALL, proving it
works even without agent-browser installed.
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
base = _load("autopilot_adapters_base", "autopilot/adapters/base.py")
abc = _load("autopilot_adapters_agent_browser_cli",
            "autopilot/adapters/agent_browser_cli.py")


def _item(**over):
    d = dict(
        id="t1",
        thread_url="https://www.reddit.com/r/projectmanagement/comments/abc/x/",
        subreddit="r/projectmanagement",
        final_comment="A disclosed, thread-specific answer. Full disclosure: I work on one.",
        status="approved",
        qa_verdict="PASS",
    )
    d.update(over)
    return q.QueueItem.from_dict(d)


def _snapshot_with_box():
    return json.dumps({
        "success": True,
        "data": {
            "refs": {
                "e1": {"name": "Home", "role": "link"},
                "e5": {"name": "What are your thoughts?", "role": "textbox"},
                "e9": {"name": "Comment", "role": "button"},
            },
            "snapshot": "...",
        },
    })


def _snapshot_no_box():
    return json.dumps({
        "success": True,
        "data": {
            "refs": {
                "e1": {"name": "Home", "role": "link"},
                "e9": {"name": "Search", "role": "button"},
            },
            "snapshot": "...",
        },
    })


class _Runner:
    """Records calls and returns scripted responses in order."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def __call__(self, args):
        self.calls.append(list(args))
        if self._responses:
            return self._responses.pop(0)
        return {"returncode": 0, "stdout": "", "stderr": ""}


def test_find_refs_locate_box_and_submit():
    adapter = abc.AgentBrowserCliAdapter(runner=_Runner([]))
    snap = json.loads(_snapshot_with_box())
    assert adapter._find_reply_ref(snap) == "e5"
    assert adapter._find_submit_ref(snap) == "e9"


def test_dry_run_stages_without_calling_runner():
    runner = _Runner([])
    adapter = abc.AgentBrowserCliAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=True)
    assert isinstance(result, base.PostResult)
    assert result.outcome == "staged"
    assert result.ok is True
    assert result.url is None
    assert result.error is None
    # The runner must never be invoked in dry-run.
    assert runner.calls == []
    # The plan is exposed and includes the intended steps.
    flat = [" ".join(map(str, a)) for a in adapter.last_plan]
    joined = "\n".join(flat)
    assert any("open" in a for a in flat)
    assert any("snapshot" in a for a in flat)
    assert _item().final_comment in joined
    assert any("click" in a for a in flat)


def test_live_post_posts_and_returns_url():
    posted_url = "https://www.reddit.com/r/projectmanagement/comments/abc/x/comment/zzz/"
    runner = _Runner([
        {"returncode": 0, "stdout": "ok", "stderr": ""},           # open
        {"returncode": 0, "stdout": _snapshot_with_box(), "stderr": ""},  # snapshot
        {"returncode": 0, "stdout": "ok", "stderr": ""},           # fill
        {"returncode": 0, "stdout": "ok", "stderr": ""},           # click
        {"returncode": 0, "stdout": posted_url, "stderr": ""},     # get url
    ])
    adapter = abc.AgentBrowserCliAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=False)
    assert result.outcome == "posted"
    assert result.ok is True
    assert result.url == posted_url
    # Order of CLI verbs: open, snapshot, fill, click.
    verbs = []
    for call in runner.calls:
        for tok in call:
            if tok in ("open", "snapshot", "fill", "type", "click", "get", "find"):
                verbs.append(tok)
                break
    assert verbs[0] == "open"
    assert verbs[1] == "snapshot"
    assert "fill" in verbs[:4] or "type" in verbs[:4]
    assert "click" in verbs


def test_live_post_errors_when_no_reply_box():
    runner = _Runner([
        {"returncode": 0, "stdout": "ok", "stderr": ""},          # open
        {"returncode": 0, "stdout": _snapshot_no_box(), "stderr": ""},  # snapshot
    ])
    adapter = abc.AgentBrowserCliAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=False)
    assert result.outcome == "error"
    assert result.ok is False
    assert "reply box" in (result.error or "").lower()


def test_can_run_unattended_true():
    assert abc.AgentBrowserCliAdapter(runner=_Runner([])).can_run_unattended() is True


def test_construction_never_runs_binary():
    # A runner that explodes if called proves construction touches nothing.
    def _boom(args):
        raise AssertionError("runner must not be called at construction")

    adapter = abc.AgentBrowserCliAdapter(runner=_boom)
    assert adapter.name == "agent-browser-cli"
