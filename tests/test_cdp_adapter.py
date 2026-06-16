"""Tests for the CDP-attach posting adapter.

CRITICAL: none of these tests spawn node, launch a browser, install anything, or
touch real Reddit. The adapter takes an injectable `runner` callable; every test
injects a stub runner and asserts on the argv it would pass and how it parses the
helper's JSON. The default subprocess runner is never invoked here.
"""
import importlib.util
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
cdp = _load("autopilot_adapters_cdp", "autopilot/adapters/cdp_adapter.py")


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


class _Runner:
    """Records argv + input, returns a canned result dict."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, argv, *, input_text):
        self.calls.append({"argv": list(argv), "input_text": input_text})
        return self.result


def test_dry_run_default_does_not_call_runner_and_omits_submit():
    runner = _Runner({"returncode": 0, "stdout": "", "stderr": ""})
    adapter = cdp.CdpAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=True)
    assert isinstance(result, base.PostResult)
    assert result.outcome == "staged"
    assert result.url is None
    # The runner must NOT be invoked in the default dry-run path.
    assert runner.calls == []
    # last_argv is set for inspection and carries no --submit.
    assert "--submit" not in adapter.last_argv
    assert "--thread" in adapter.last_argv


def test_live_posted_parses_url_and_includes_submit():
    stdout = (
        '{"ok":true,"outcome":"posted",'
        '"url":"https://reddit.com/r/x/comments/abc/_/def",'
        '"box_selector":"textarea","screenshot":"/tmp/x.png","error":null}'
    )
    runner = _Runner({"returncode": 0, "stdout": stdout, "stderr": ""})
    adapter = cdp.CdpAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=False)
    assert result.ok is True
    assert result.outcome == "posted"
    assert result.url == "https://reddit.com/r/x/comments/abc/_/def"
    # The live invocation includes --submit and the thread url.
    argv = runner.calls[0]["argv"]
    assert "--submit" in argv
    assert "https://www.reddit.com/r/projectmanagement/comments/abc/x/" in argv


def test_live_error_surfaces_message():
    stdout = (
        '{"ok":false,"outcome":"error","url":null,'
        '"box_selector":null,"screenshot":"/tmp/x.png",'
        '"error":"reply box not found"}'
    )
    runner = _Runner({"returncode": 0, "stdout": stdout, "stderr": ""})
    adapter = cdp.CdpAdapter(runner=runner)
    result = adapter.post(_item(), dry_run=False)
    assert result.ok is False
    assert result.outcome == "error"
    assert result.error == "reply box not found"


def test_can_run_unattended_true():
    assert cdp.CdpAdapter().can_run_unattended() is True


def test_construct_does_not_spawn():
    # Construction must not call the runner or touch node. A runner that raises if
    # called proves construction is inert.
    def _boom(argv, *, input_text):
        raise AssertionError("runner called at construction")

    adapter = cdp.CdpAdapter(runner=_boom)
    assert adapter.name == "cdp"
    assert adapter.cdp_url == "http://localhost:9222"


def test_cdp_url_env_override(monkeypatch):
    monkeypatch.setenv("KIT_CDP_URL", "http://localhost:9333")
    adapter = cdp.CdpAdapter()
    assert adapter.cdp_url == "http://localhost:9333"
