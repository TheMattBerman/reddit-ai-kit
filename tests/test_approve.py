import importlib.util
import json
import pathlib

_AP = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "approve.py"
_spec = importlib.util.spec_from_file_location("approve", _AP)
ap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ap)

_QP = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "queue.py"
_qspec = importlib.util.spec_from_file_location("autopilot_queue", _QP)
q = importlib.util.module_from_spec(_qspec)
_qspec.loader.exec_module(q)


DISCLOSED = "Here is a useful answer. Full disclosure: I work on this product."


def _item(**over):
    base = dict(
        id="i",
        thread_url="https://reddit.com/r/x/comments/a/",
        subreddit="r/x",
        final_comment=DISCLOSED,
        status="draft",
        qa_verdict="PASS",
    )
    base.update(over)
    return q.QueueItem.from_dict(base)


def _save(tmp_path, items):
    qu = q.Queue(items)
    path = tmp_path / "queue.json"
    qu.save(path)
    return path


NOW = "2026-06-11T12:00:00"


def test_item_approves_one(tmp_path):
    path = _save(tmp_path, [_item(id="a"), _item(id="b")])
    ap.run(["--item", "a"], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("a").status == "approved"
    assert qu.get("a").approval["mode"] == "item"
    assert qu.get("b").status == "draft"


def test_all_passing_only_approves_pass(tmp_path):
    path = _save(tmp_path, [
        _item(id="a", qa_verdict="PASS"),
        _item(id="b", qa_verdict="REVISE"),
    ])
    ap.run(["--all-passing"], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("a").status == "approved"
    assert qu.get("a").approval["mode"] == "all-passing"
    assert qu.get("b").status == "draft"


def test_rules_respects_allow_list(tmp_path):
    path = _save(tmp_path, [
        _item(id="ok", subreddit="r/allowed"),
        _item(id="no", subreddit="r/blocked"),
    ])
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"allow_list": ["r/allowed"]}))
    ap.run(["--rules", "--policy", str(policy)], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("ok").status == "approved"
    assert qu.get("no").status == "draft"


def test_rules_respects_subreddit_week_cap(tmp_path):
    path = _save(tmp_path, [
        _item(id="first", subreddit="r/same"),
        _item(id="second", subreddit="r/same"),
    ])
    policy = tmp_path / "policy.json"
    # allow all, cap 1 per subreddit per week (default), generous daily cap.
    policy.write_text(json.dumps({"max_per_day": 10}))
    ap.run(["--rules", "--policy", str(policy)], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    approved = [i for i in qu.items if i.status == "approved"]
    assert len(approved) == 1


def test_disclosure_required_blocks_missing(tmp_path):
    path = _save(tmp_path, [_item(id="a", final_comment="A plain helpful answer with no affiliation cue.")])
    ap.run(["--item", "a"], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("a").status == "draft"


def test_disclosure_false_lets_it_through(tmp_path):
    path = _save(tmp_path, [_item(id="a", final_comment="A plain helpful answer with no affiliation cue.")])
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"disclosure": False}))
    ap.run(["--item", "a", "--policy", str(policy)], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("a").status == "approved"


def test_comment_override_before_approve(tmp_path):
    path = _save(tmp_path, [_item(id="a")])
    new = "Edited answer. Full disclosure: I build this."
    ap.run(["--item", "a", "--comment", new], queue_path=path, now=NOW)
    qu = q.Queue.load(path)
    assert qu.get("a").final_comment == new
    assert qu.get("a").status == "approved"
