import importlib.util
import pathlib

_AP = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "queue.py"
_spec = importlib.util.spec_from_file_location("autopilot_queue", _AP)
q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q)

QueueItem = q.QueueItem
Queue = q.Queue


def _item(**over):
    base = dict(
        id="i1",
        thread_url="https://reddit.com/r/x/comments/a/",
        subreddit="r/x",
        final_comment="hello",
        status="draft",
        qa_verdict="PASS",
    )
    base.update(over)
    return QueueItem.from_dict(base)


def test_add_save_load_round_trip_preserves_nested(tmp_path):
    qu = Queue()
    qu.add(_item(
        id="a",
        approval={"by": "operator", "at": "2026-06-11T00:00:00", "mode": "item"},
        scheduled_for="2026-06-12T09:00:00",
        post_result={"url": "u", "posted_at": "t", "outcome": "ok"},
        survival={"checked_at": "c", "removed": False, "replies": 3, "score": 5},
    ))
    path = tmp_path / "queue.json"
    qu.save(path)

    loaded = Queue.load(path)
    it = loaded.get("a")
    assert it is not None
    assert it.approval == {"by": "operator", "at": "2026-06-11T00:00:00", "mode": "item"}
    assert it.scheduled_for == "2026-06-12T09:00:00"
    assert it.post_result["outcome"] == "ok"
    assert it.survival["replies"] == 3
    assert it.survival["removed"] is False


def test_dedupe_by_id():
    qu = Queue()
    qu.add(_item(id="dup", final_comment="first"))
    qu.add(_item(id="dup", final_comment="second"))
    assert len(qu.items) == 1
    assert qu.get("dup").final_comment == "second"


def test_update_status_transitions_and_extra_fields():
    qu = Queue()
    qu.add(_item(id="a"))
    qu.update_status("a", "approved", approval={"by": "operator", "at": "now", "mode": "item"})
    it = qu.get("a")
    assert it.status == "approved"
    assert it.approval["mode"] == "item"


def test_by_status_filters():
    qu = Queue()
    qu.add(_item(id="a", status="draft"))
    qu.add(_item(id="b", status="approved"))
    qu.add(_item(id="c", status="approved"))
    assert {i.id for i in qu.by_status("approved")} == {"b", "c"}
    assert [i.id for i in qu.by_status("draft")] == ["a"]


def test_due_includes_approved_scheduled_at_or_before_now():
    now = "2026-06-11T12:00:00"
    qu = Queue()
    qu.add(_item(id="approved_no_time", status="approved", scheduled_for=None))
    qu.add(_item(id="sched_past", status="scheduled", scheduled_for="2026-06-11T10:00:00"))
    qu.add(_item(id="sched_now", status="scheduled", scheduled_for=now))
    qu.add(_item(id="sched_future", status="scheduled", scheduled_for="2026-06-11T18:00:00"))
    qu.add(_item(id="draft", status="draft", scheduled_for=None))
    qu.add(_item(id="posted", status="posted", scheduled_for=None))

    due_ids = {i.id for i in qu.due(now)}
    assert due_ids == {"approved_no_time", "sched_past", "sched_now"}
