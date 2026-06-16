"""Agent-browser posting adapter (L1 assisted).

This adapter does NOT drive a browser itself and does NOT post to Reddit. It
produces an action MANIFEST that an operating agent (Claude-in-Chrome, Codex
computer-use, or a human) executes: open the thread, paste the prepared
comment, then wait for a HUMAN to click submit.

The human-submit boundary is deliberate. Reddit posting is never completed by
this kit unattended. `post()` therefore ALWAYS returns outcome "staged" (never
"posted"); the actual submission happens out of band once a person approves the
pasted draft on screen. Accordingly `can_run_unattended()` is False.

Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and the package it imports defines dataclasses;
the future-annotations + dataclass combo crashes at import in that load path.
"""
import importlib.util
import pathlib
import sys


def _load_base():
    """Load base.py by a stable name so its dataclasses are shared across all
    loaders (path-loading twice would create isinstance-incompatible classes)."""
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


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


class AgentBrowserAdapter(PostingAdapter):
    """Hands a manifest to an operating agent; a human clicks submit."""

    name = "agent-browser"

    def manifest(self, item):
        """The ordered steps the operating agent performs. The final step is a
        hard stop for a human submit; this adapter never auto-submits."""
        return [
            {"action": "open", "url": _get(item, "thread_url", "")},
            {"action": "paste", "text": _get(item, "final_comment", "")},
            {"action": "await_human_submit"},
        ]

    def post(self, item, *, dry_run):
        # Always staged: the human/agent completes the submit out of band.
        return PostResult(
            ok=True, url=None, posted_at=None, outcome="staged", error=None
        )

    def verify(self, item):
        return Survival(checked_at=None, removed=None, replies=0, score=None)

    def can_run_unattended(self):
        return False
