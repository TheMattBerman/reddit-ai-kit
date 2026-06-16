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
mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")


def _item(**over):
    d = dict(
        id="t1",
        thread_url="https://www.reddit.com/r/projectmanagement/comments/abc123/x/",
        subreddit="r/projectmanagement",
        final_comment="A disclosed, thread-specific answer. Full disclosure: I work on one.",
        status="approved",
        qa_verdict="PASS",
    )
    d.update(over)
    return q.QueueItem.from_dict(d)


def test_name_is_mock():
    assert mock.MockAdapter().name == "mock"


def test_dry_run_post_stages_and_records_but_does_not_post():
    adapter = mock.MockAdapter()
    item = _item()
    result = adapter.post(item, dry_run=True)
    assert isinstance(result, base.PostResult)
    assert result.ok is True
    assert result.outcome == "staged"
    assert result.url is None
    assert result.posted_at is None
    assert result.error is None
    # the call is recorded
    assert len(adapter.calls) == 1
    assert adapter.calls[0]["dry_run"] is True
    assert adapter.calls[0]["item_id"] == "t1"


def test_live_post_returns_synthetic_url_and_posted():
    adapter = mock.MockAdapter(now="2026-06-11T12:00:00")
    item = _item()
    result = adapter.post(item, dry_run=False)
    assert result.ok is True
    assert result.outcome == "posted"
    assert result.url == "https://reddit.com/r/projectmanagement/comments/mock/t1"
    assert result.posted_at == "2026-06-11T12:00:00"
    assert result.error is None
    assert len(adapter.calls) == 1
    assert adapter.calls[0]["dry_run"] is False


def test_verify_returns_survival():
    adapter = mock.MockAdapter()
    surv = adapter.verify(_item())
    assert isinstance(surv, base.Survival)
    assert surv.removed is False
    assert surv.replies == 0


def test_can_run_unattended_true():
    assert mock.MockAdapter().can_run_unattended() is True


def test_post_result_and_survival_are_dataclasses():
    pr = base.PostResult(ok=True, url=None, posted_at=None, outcome="staged", error=None)
    assert pr.outcome == "staged"
    sv = base.Survival(checked_at=None, removed=False, replies=0, score=None)
    assert sv.replies == 0


def test_posting_adapter_is_abstract():
    import pytest

    with pytest.raises(TypeError):
        base.PostingAdapter()
