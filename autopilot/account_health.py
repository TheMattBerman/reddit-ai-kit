"""Account health: the survival watchdog and auto-pause kill switch.

This module is the autopilot's self-preservation layer. After comments go out,
something has to watch whether they survived and stop the whole loop the moment
the account takes heat. That keeps the autopilot from compounding a mistake into
a ban. There is NO real Reddit here: survival comes from a PostingAdapter's
verify(), which is the mock in CI.

Four jobs:

- record(history_path, post_result_dict): append one post event to a JSON list
  at history_path (the per-run account-health.json event log).
- survival_sweep(queue, adapter, now): re-check every posted item via the
  adapter. Removed items flip to status "removed"; survivors keep their
  Survival. Returns {checked, removed}.
- should_pause(events, now, window_hours): True with a reason if any removal or
  mod-reply event landed inside the window. The pause signal.
- set_pause / read_pause(policy_path): persist policy.paused so the pre-post
  gate's existing "account-paused" block trips and the autopilot stops on its
  own.

Pure logic. Callers pass `now` explicitly so every decision is deterministic
and testable. Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose, matching the
sibling autopilot modules loaded via importlib-by-path.
"""
import json
from datetime import datetime, timezone
from pathlib import Path


# Event types that, inside the window, force a pause.
_PAUSE_TYPES = ("removed", "mod-reply", "mod_reply", "modmail", "shadowban")


def _parse_iso(value):
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s)


def _now_dt(now):
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, datetime):
        return now
    return _parse_iso(now)


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _read_json_list(path):
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError):
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("events", [])
    return []


def record(history_path, post_result_dict):
    """Append a post event to the JSON list at history_path.

    Stores a compact event: id, subreddit, posted_at, url. Returns the full
    event list after the append.
    """
    path = Path(history_path)
    events = _read_json_list(path)
    src = post_result_dict or {}
    event = {
        "id": src.get("id", ""),
        "subreddit": src.get("subreddit", ""),
        "posted_at": src.get("posted_at", ""),
        "url": src.get("url", ""),
    }
    events.append(event)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(events, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return events


def _survival_dict(survival, now):
    """Coerce an adapter Survival (dataclass or dict) into a plain dict."""
    if survival is None:
        return None
    checked_at = _get(survival, "checked_at", None) or (
        now if isinstance(now, str) else None
    )
    return {
        "checked_at": checked_at,
        "removed": bool(_get(survival, "removed", False)),
        "replies": _get(survival, "replies", 0),
        "score": _get(survival, "score", None),
    }


def survival_sweep(queue, adapter, now=None):
    """Verify every posted queue item; flip removed ones to status 'removed'.

    For each item with status 'posted', call adapter.verify(item). If the
    returned Survival.removed is True, transition the item to 'removed' and store
    the survival; otherwise just store the survival. Returns a summary dict
    {checked, removed}.
    """
    checked = 0
    removed = 0
    for item in queue.by_status("posted"):
        survival = adapter.verify(item)
        checked += 1
        sd = _survival_dict(survival, now)
        if sd and sd.get("removed"):
            queue.update_status(item.id, "removed", survival=sd)
            removed += 1
        else:
            queue.update_status(item.id, "posted", survival=sd)
    return {"checked": checked, "removed": removed}


def _event_type(event):
    t = (_get(event, "type", "") or "").strip().lower()
    return t.replace(" ", "-")


def _event_time(event):
    return (
        _get(event, "at", None)
        or _get(event, "posted_at", None)
        or _get(event, "checked_at", None)
    )


def should_pause(events, now=None, window_hours=168):
    """Decide whether the autopilot should pause itself.

    Returns (True, reason) if any removal or mod-reply event falls inside the
    trailing window_hours; otherwise (False, ""). Default window is 168 hours
    (one week).
    """
    now_dt = _now_dt(now)
    for event in events or []:
        etype = _event_type(event)
        if etype not in _PAUSE_TYPES:
            continue
        when = _event_time(event)
        if not when:
            continue
        try:
            when_dt = _parse_iso(when)
        except (ValueError, TypeError):
            continue
        delta_hours = (now_dt - when_dt).total_seconds() / 3600.0
        if 0 <= delta_hours <= window_hours:
            label = "mod reply" if "mod" in etype else etype
            return True, f"{label} within the last {window_hours}h; autopilot paused"
    return False, ""


def read_pause(policy_path):
    """Return policy.paused (False if the file or key is absent)."""
    p = Path(policy_path)
    if not p.exists():
        return False
    try:
        policy = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError):
        return False
    return bool(policy.get("paused", False))


def set_pause(policy_path, paused, reason=""):
    """Persist the pause flag into the policy JSON the pre-post gate reads.

    Writes policy.paused (and policy.pause_reason) without disturbing the other
    policy keys, so the next gate run blocks with 'account-paused'.
    """
    p = Path(policy_path)
    policy = {}
    if p.exists():
        try:
            policy = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, ValueError):
            policy = {}
        if not isinstance(policy, dict):
            policy = {}
    policy["paused"] = bool(paused)
    if paused:
        policy["pause_reason"] = reason or ""
    else:
        policy.pop("pause_reason", None)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return policy
