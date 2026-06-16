"""Posting-adapter interface for the autopilot.

A `PostingAdapter` is the seam between the autopilot brain (queue + pre-post
gate) and the act of actually putting a comment on Reddit. The brain decides
WHAT and WHETHER; the adapter decides HOW. This keeps all real-world I/O behind
one swappable boundary so the rest of the kit stays pure and testable.

Adapters include:
- MockAdapter (autopilot/adapters/mock.py): the only adapter exercised in CI.
  It never touches the network.
- AgentBrowserAdapter (autopilot/adapters/agent_browser.py): an L1 assisted
  adapter that hands a manifest to an operating agent and a human clicks submit.
- PlaywrightAdapter, CdpAdapter, and AgentBrowserCliAdapter: L2 adapters that
  can post only after rule approval and the pre-post gate clears the item.

A `PostResult.outcome` is one of:
- "posted": the comment is live.
- "staged": handed off, awaiting an out-of-band human submit.
- "blocked": the pre-post gate refused it (set by the runner, not the adapter).
- "error": the adapter failed.

Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and defines dataclasses; the future-annotations +
dataclass combo crashes at import in that load path. Plain runtime types only.
"""
import abc
from dataclasses import dataclass


@dataclass
class PostResult:
    ok: bool = False
    url: str = None
    posted_at: str = None
    outcome: str = None  # "posted" | "staged" | "blocked" | "error"
    error: str = None


@dataclass
class Survival:
    checked_at: str = None
    removed: bool = None
    replies: int = 0
    score: int = None


class PostingAdapter(abc.ABC):
    """Abstract base every posting adapter implements.

    Implementations must never post to real Reddit in CI. The mock is the only
    adapter exercised by the test suite.
    """

    name = "base"

    @abc.abstractmethod
    def post(self, item, *, dry_run):
        """Attempt to post `item`. Must honor dry_run (no side effects)."""
        raise NotImplementedError

    @abc.abstractmethod
    def verify(self, item):
        """Check whether a previously-posted item survived. Returns Survival."""
        raise NotImplementedError

    @abc.abstractmethod
    def can_run_unattended(self):
        """True only if this adapter can complete a post with no human in loop."""
        raise NotImplementedError
