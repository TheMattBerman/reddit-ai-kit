import importlib.util
import pathlib

_GP = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "prepost_gate.py"
_spec = importlib.util.spec_from_file_location("autopilot_prepost_gate", _GP)
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

_QP = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "queue.py"
_qspec = importlib.util.spec_from_file_location("autopilot_queue", _QP)
q = importlib.util.module_from_spec(_qspec)
_qspec.loader.exec_module(q)

_KP = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "brand_knowledge.py"
_kspec = importlib.util.spec_from_file_location("autopilot_brand_knowledge", _KP)
bk = importlib.util.module_from_spec(_kspec)
_kspec.loader.exec_module(bk)


NOW = "2026-06-11T12:00:00"

# A long, disclosed, thread-specific answer so the thin-comment WARN does not fire.
GOOD_COMMENT = (
    "You mentioned in this thread that the weekly cadence is what breaks. "
    "I would separate the workflow from the tool first and map the exact steps "
    "before reaching for any product. Compare a few real options on whether they "
    "solve that exact bottleneck and how much manual verification stays. "
    "Full disclosure: I work on one of these, so weigh that. "
    "Honestly the process fix matters more than the tool you pick here."
)


def _knowledge(**over):
    base = dict(
        brand="AcmeStack",
        approved_claims=["helps operators organize Reddit thread research"],
        forbidden_claims=["guarantees ChatGPT citations"],
    )
    base.update(over)
    return bk.BrandKnowledge.from_dict(base)


def _policy(**over):
    base = dict(
        disclosure=True,
        max_per_day=10,
        max_per_subreddit_week=5,
        cooldown_hours=48,
        paused=False,
    )
    base.update(over)
    return base


def _item(**over):
    base = dict(
        id="i",
        thread_url="https://reddit.com/r/x/comments/a/",
        subreddit="r/x",
        final_comment=GOOD_COMMENT,
        status="approved",
        qa_verdict="PASS",
        approval={"by": "operator", "at": NOW, "mode": "item"},
    )
    base.update(over)
    return q.QueueItem.from_dict(base)


def test_clean_item_passes():
    d = g.gate(_item(), _knowledge(), _policy(), history=[])
    assert d.ok is True
    assert d.blocking == []


def test_qa_not_pass_blocks_without_override():
    item = _item(qa_verdict="REVISE")
    d = g.gate(item, _knowledge(), _policy(), history=[])
    assert d.ok is False
    assert "qa-not-pass" in d.blocking


def test_qa_not_pass_cleared_by_override():
    item = _item(qa_verdict="REVISE")
    item.override = True
    d = g.gate(item, _knowledge(), _policy(), history=[], now=NOW)
    assert "qa-not-pass" not in d.blocking


def test_missing_disclosure_blocks_and_clears_when_off():
    item = _item(final_comment=(
        "You mentioned in this thread that cadence breaks things, so map the "
        "workflow first and compare real options on the exact bottleneck before "
        "reaching for any tool at all. The manual process fix usually matters more."
    ))
    d_on = g.gate(item, _knowledge(), _policy(disclosure=True), history=[], now=NOW)
    assert "no-disclosure" in d_on.blocking
    d_off = g.gate(item, _knowledge(), _policy(disclosure=False), history=[], now=NOW)
    assert "no-disclosure" not in d_off.blocking


def test_cap_subreddit_week_blocks():
    history = [{"subreddit": "r/x", "posted_at": "2026-06-09T09:00:00"}]
    d = g.gate(_item(subreddit="r/x"), _knowledge(),
               _policy(max_per_subreddit_week=1), history=history, now=NOW)
    assert "cap-subreddit-week" in d.blocking


def test_cooldown_blocks_within_window():
    history = [{"subreddit": "r/x", "posted_at": "2026-06-11T00:00:00"}]
    d = g.gate(_item(subreddit="r/x"), _knowledge(),
               _policy(cooldown_hours=48, max_per_subreddit_week=99),
               history=history, now=NOW)
    assert "cooldown" in d.blocking


def test_account_paused_blocks():
    d = g.gate(_item(), _knowledge(), _policy(paused=True), history=[], now=NOW)
    assert "account-paused" in d.blocking


def test_unsupported_claim_blocks():
    comment = (
        "You mentioned the cadence issue in this thread. AcmeStack will rank you "
        "number one and dominate every competitor automatically, guaranteed, so "
        "just use it and stop comparing other tools entirely right now today. "
        "Full disclosure: I work on it."
    )
    k = _knowledge(approved_claims=["helps organize thread research"])
    d = g.gate(_item(final_comment=comment), k, _policy(), history=[], now=NOW)
    assert "unsupported-claim" in d.blocking


def test_cap_daily_blocks():
    history = [
        {"subreddit": "r/a", "posted_at": "2026-06-11T08:00:00"},
        {"subreddit": "r/b", "posted_at": "2026-06-11T09:00:00"},
    ]
    d = g.gate(_item(subreddit="r/c"), _knowledge(),
               _policy(max_per_day=2, max_per_subreddit_week=99, cooldown_hours=0),
               history=history, now=NOW)
    assert "cap-daily" in d.blocking
