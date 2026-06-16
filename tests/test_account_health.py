import importlib.util
import json
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(name, rel):
    path = _ROOT / rel
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ah = _load("autopilot_account_health", "autopilot/account_health.py")
q = _load("autopilot_queue", "autopilot/queue.py")
g = _load("autopilot_prepost_gate", "autopilot/prepost_gate.py")
mock = _load("autopilot_adapters_mock", "autopilot/adapters/mock.py")
bk = _load("autopilot_brand_knowledge", "autopilot/brand_knowledge.py")

NOW = "2026-06-11T12:00:00"


class _RemovingAdapter(mock.MockAdapter):
    """A mock adapter whose verify() reports the comment was removed."""

    def verify(self, item):
        Survival = mock.Survival
        return Survival(checked_at=self._now, removed=True, replies=0, score=None)


def test_record_appends_event(tmp_path):
    hp = tmp_path / "account-health.json"
    ah.record(hp, {"id": "a", "subreddit": "r/x", "posted_at": NOW, "url": "https://reddit.com/a"})
    ah.record(hp, {"id": "b", "subreddit": "r/y", "posted_at": NOW, "url": "https://reddit.com/b"})
    data = json.loads(hp.read_text())
    assert isinstance(data, list)
    assert [e["id"] for e in data] == ["a", "b"]
    assert data[0]["url"] == "https://reddit.com/a"


def test_survival_sweep_flips_posted_to_removed():
    queue = q.Queue([
        q.QueueItem(id="a", subreddit="r/x", status="posted",
                    post_result={"url": "https://reddit.com/a", "posted_at": NOW}),
        q.QueueItem(id="b", subreddit="r/y", status="draft"),
    ])
    adapter = _RemovingAdapter(now=NOW)
    summary = ah.survival_sweep(queue, adapter, now=NOW)
    assert summary == {"checked": 1, "removed": 1}
    assert queue.get("a").status == "removed"
    assert queue.get("a").survival["removed"] is True
    # draft item untouched
    assert queue.get("b").status == "draft"


def test_survival_sweep_keeps_surviving_item():
    queue = q.Queue([
        q.QueueItem(id="a", subreddit="r/x", status="posted",
                    post_result={"url": "https://reddit.com/a", "posted_at": NOW}),
    ])
    adapter = mock.MockAdapter(now=NOW)  # verify returns removed=False
    summary = ah.survival_sweep(queue, adapter, now=NOW)
    assert summary == {"checked": 1, "removed": 0}
    assert queue.get("a").status == "posted"
    assert queue.get("a").survival["removed"] is False


def test_should_pause_true_inside_window():
    events = [{"type": "removed", "at": "2026-06-10T12:00:00", "id": "a"}]
    paused, reason = ah.should_pause(events, now=NOW, window_hours=168)
    assert paused is True
    assert reason


def test_should_pause_true_on_mod_reply():
    events = [{"type": "mod-reply", "at": "2026-06-11T06:00:00", "id": "a"}]
    paused, reason = ah.should_pause(events, now=NOW)
    assert paused is True
    assert "mod" in reason.lower()


def test_should_pause_false_outside_window():
    events = [{"type": "removed", "at": "2026-05-01T12:00:00", "id": "a"}]
    paused, reason = ah.should_pause(events, now=NOW, window_hours=168)
    assert paused is False
    assert reason == ""


def test_should_pause_false_with_no_events():
    paused, reason = ah.should_pause([], now=NOW)
    assert paused is False
    assert reason == ""


def test_set_pause_read_pause_roundtrip(tmp_path):
    policy_path = tmp_path / "policy.json"
    assert ah.read_pause(policy_path) is False  # absent file -> not paused
    ah.set_pause(policy_path, True, reason="removal detected")
    assert ah.read_pause(policy_path) is True
    policy = json.loads(policy_path.read_text())
    assert policy["paused"] is True
    assert policy.get("pause_reason") == "removal detected"
    ah.set_pause(policy_path, False)
    assert ah.read_pause(policy_path) is False


def test_pause_preserves_other_policy_keys(tmp_path):
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps({"max_per_day": 3, "disclosure": True}))
    ah.set_pause(policy_path, True, reason="boom")
    policy = json.loads(policy_path.read_text())
    assert policy["max_per_day"] == 3
    assert policy["disclosure"] is True
    assert policy["paused"] is True


def test_prepost_gate_sees_pause(tmp_path):
    """set_pause writes policy.paused; the pre-post gate must block on it."""
    policy_path = tmp_path / "policy.json"
    ah.set_pause(policy_path, True, reason="removal")
    policy = json.loads(policy_path.read_text())

    knowledge = bk.BrandKnowledge.from_dict({
        "brand": "AcmeStack",
        "approved_claims": ["helps operators organize Reddit thread research"],
        "forbidden_claims": [],
    })
    item = {
        "id": "i",
        "subreddit": "r/x",
        "final_comment": (
            "Full disclosure: I work on this. Here is a genuinely useful long answer "
            "that maps the workflow before the tool and compares real options honestly "
            "so it clears the thin-comment warn and every other content check cleanly."
        ),
        "qa_verdict": "PASS",
    }
    decision = g.gate(item, knowledge, policy, history=[], now=NOW)
    assert "account-paused" in decision.blocking
    assert decision.ok is False
