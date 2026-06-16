"""Pre-post gate: the last deterministic check before anything could post.

`gate(item, knowledge, policy, history, now=...) -> GateDecision`. This is the
hard stop that runs on every approved/scheduled QueueItem. It reproduces the
operator's "should this actually go out right now" judgment as code: QA verdict,
disclosure, posting caps, cooldown, account pause, and content-side claim
support. BLOCKING findings make `ok` False; WARN findings never block.

No real posting happens here. Pure logic: callers pass `now` and `history`
explicitly so every decision is deterministic and testable.

Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and defines a dataclass; the future-annotations +
dataclass combo crashes at import in that load path. Plain runtime types only.
"""
import importlib.util
import pathlib
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _load_claim_check():
    """Load autopilot/claim_check.py by path (path-loaded sibling module)."""
    path = pathlib.Path(__file__).resolve().parent / "claim_check.py"
    spec = importlib.util.spec_from_file_location("autopilot_claim_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_claim_check = _load_claim_check()


DEFAULT_POLICY = {
    "disclosure": True,
    "max_per_day": 2,
    "max_per_subreddit_week": 1,
    "cooldown_hours": 48,
    "paused": False,
}

_DISCLOSURE_CUES = ("disclos", "full disclosure")
_THIN_WORD_THRESHOLD = 60


@dataclass
class GateDecision:
    ok: bool = True
    blocking: list = field(default_factory=list)
    warn: list = field(default_factory=list)


def _now_dt(now):
    if now is None:
        return datetime.now(timezone.utc)
    return _parse_iso(now)


def _parse_iso(value):
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt


def _date_of(value):
    return _parse_iso(value).date()


def _norm_sub(name):
    s = (name or "").strip().lstrip("/").lower()
    if s.startswith("r/"):
        s = s[2:]
    return s.strip("/")


def _has_disclosure(text):
    low = (text or "").lower()
    return any(cue in low for cue in _DISCLOSURE_CUES)


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def gate(item, knowledge, policy, history, now=None):
    """Run every blocking and warn check on a single queue item.

    history: list of prior post records [{subreddit, posted_at}] used for caps,
    cooldown, and per-day counts. `now` is passed in for testability.
    """
    pol = dict(DEFAULT_POLICY)
    pol.update(policy or {})
    now_dt = _now_dt(now)

    decision = GateDecision()
    final_comment = _get(item, "final_comment", "") or ""

    # -- account paused (kill switch) ------------------------------------
    if pol.get("paused"):
        decision.blocking.append("account-paused")

    # -- QA verdict ------------------------------------------------------
    verdict = (_get(item, "qa_verdict", "") or "").strip().upper()
    if verdict != "PASS":
        approval = _get(item, "approval", None) or {}
        mode = approval.get("mode") if isinstance(approval, dict) else None
        override = bool(_get(item, "override", False))
        if not (mode == "item" and override):
            decision.blocking.append("qa-not-pass")

    # -- disclosure ------------------------------------------------------
    if pol.get("disclosure", True) and not _has_disclosure(final_comment):
        decision.blocking.append("no-disclosure")

    # -- posting caps + cooldown from history ----------------------------
    history = history or []
    sub = _norm_sub(_get(item, "subreddit", ""))
    now_date = now_dt.date()
    cooldown_hours = pol.get("cooldown_hours", DEFAULT_POLICY["cooldown_hours"])

    same_day = 0
    sub_week = 0
    cooldown_hit = False
    for rec in history:
        posted_at = rec.get("posted_at")
        if not posted_at:
            continue
        try:
            rec_dt = _parse_iso(posted_at)
        except (ValueError, TypeError):
            continue
        if rec_dt.date() == now_date:
            same_day += 1
        rec_sub = _norm_sub(rec.get("subreddit", ""))
        delta_hours = abs((now_dt - rec_dt).total_seconds()) / 3600.0
        if rec_sub == sub:
            if delta_hours <= 24 * 7:
                sub_week += 1
            if cooldown_hours and delta_hours < cooldown_hours:
                cooldown_hit = True

    if same_day + 1 > pol.get("max_per_day", DEFAULT_POLICY["max_per_day"]):
        decision.blocking.append("cap-daily")
    if sub_week + 1 > pol.get(
        "max_per_subreddit_week", DEFAULT_POLICY["max_per_subreddit_week"]
    ):
        decision.blocking.append("cap-subreddit-week")
    if cooldown_hit:
        decision.blocking.append("cooldown")

    # -- content-side claim support --------------------------------------
    claim_issues = _claim_check.check(final_comment, knowledge)
    if claim_issues:
        decision.blocking.append("unsupported-claim")

    # -- WARN (non-blocking) ---------------------------------------------
    if _get(item, "low_confidence_target", False):
        decision.warn.append("low-confidence-target")
    if len(final_comment.split()) < _THIN_WORD_THRESHOLD:
        decision.warn.append("thin-comment")

    decision.ok = not decision.blocking
    return decision
