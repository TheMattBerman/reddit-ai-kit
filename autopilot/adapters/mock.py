"""Mock posting adapter: the only adapter exercised in CI.

MockAdapter records every post() call but never touches the network. It exists
so the runner and pre-post gate can be tested end to end without any real
Reddit posting. A dry-run post stages (records, returns outcome "staged", no
synthetic url). A live post returns a synthetic, obviously-fake reddit.com url
and outcome "posted". `now` is injectable so no datetime.now leaks into logic.

Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and the package it imports defines dataclasses;
the future-annotations + dataclass combo crashes at import in that load path.
"""
import importlib.util
import pathlib
import sys


def _load_base():
    """Load base.py by path so this works whether imported as a package or by
    file path (tests/conftest pattern loads hyphenated/sibling modules by path,
    where relative `from . import base` is unavailable).

    We cache under a stable name in sys.modules so PostResult/Survival are the
    SAME class objects every loader sees (path-loading twice would otherwise
    create distinct, isinstance-incompatible classes).
    """
    cached = sys.modules.get("autopilot_adapters_base")
    if cached is not None:
        return cached
    path = pathlib.Path(__file__).resolve().parent / "base.py"
    spec = importlib.util.spec_from_file_location("autopilot_adapters_base", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["autopilot_adapters_base"] = module
    spec.loader.exec_module(module)
    return module


_base = _load_base()
PostResult = _base.PostResult
Survival = _base.Survival
PostingAdapter = _base.PostingAdapter


_FIXED_STAMP = "2026-01-01T00:00:00"


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _norm_sub(name):
    s = (name or "").strip().lstrip("/").lower()
    if s.startswith("r/"):
        s = s[2:]
    return s.strip("/")


class MockAdapter(PostingAdapter):
    """An in-memory adapter that records calls and never posts to Reddit."""

    name = "mock"

    def __init__(self, now=None):
        self._now = now
        self.calls = []

    def post(self, item, *, dry_run):
        sub = _norm_sub(_get(item, "subreddit", ""))
        item_id = _get(item, "id", "")
        self.calls.append({"item_id": item_id, "subreddit": sub, "dry_run": dry_run})

        if dry_run:
            return PostResult(
                ok=True, url=None, posted_at=None, outcome="staged", error=None
            )

        posted_at = self._now or _FIXED_STAMP
        url = f"https://reddit.com/r/{sub}/comments/mock/{item_id}"
        return PostResult(
            ok=True, url=url, posted_at=posted_at, outcome="posted", error=None
        )

    def verify(self, item):
        return Survival(
            checked_at=self._now, removed=False, replies=0, score=None
        )

    def can_run_unattended(self):
        return True
