"""Playwright posting adapter (L2 unattended).

This is the ONLY adapter in the kit that can complete a Reddit post with no
human clicking submit. It drives a real browser via Playwright against the
operator's own persistent Reddit profile (one logged-in account, the same one a
human uses) and types the prepared comment with human-like pacing.

It is deliberately the most guarded piece in the kit:

- Playwright is an OPTIONAL dependency. It is imported LAZILY inside the methods
  that need it, never at module top level. Importing this module therefore costs
  nothing and never touches a browser. Tests can import it freely.
- Constructing a PlaywrightAdapter launches NOTHING. It only records the profile
  dir and pacing settings.
- post(item, dry_run=True) returns outcome "staged" WITHOUT importing or
  launching Playwright, so the dry-run path is exercisable even where Playwright
  is absent. Only a real (dry_run=False) post imports Playwright and drives a
  browser.
- If Playwright is missing, the guard raises a clear, actionable RuntimeError
  telling the operator exactly how to install it and log in once.

This adapter never posts to real Reddit in CI. The test suite only checks the
construction, the dry-run staging path, and the missing-dependency guard; it
never launches a browser.

Stdlib only at import time (Playwright is a lazy, optional runtime dependency).

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and the package it imports defines dataclasses;
the future-annotations + dataclass combo crashes at import in that load path.
"""
import importlib.util
import pathlib
import sys
from datetime import datetime, timezone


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


# Reddit markup changes often. These selectors are the brittle part of this
# adapter and are the most likely thing to need updating when Reddit ships a UI
# change. They are kept here as named constants for exactly that reason. They
# are only ever USED inside the lazy, live (non-dry-run) code path.
REPLY_BOX_SELECTORS = (
    "shreddit-composer textarea",
    "div[contenteditable='true']",
    "textarea[name='comment']",
)
SUBMIT_BUTTON_SELECTORS = (
    "button[type='submit']",
    "button:has-text('Comment')",
    "shreddit-composer button[slot='submit-button']",
)
POSTED_COMMENT_SELECTOR = "shreddit-comment"

# Human-like typing: per-character delay range in milliseconds.
DEFAULT_MIN_KEY_DELAY_MS = 35
DEFAULT_MAX_KEY_DELAY_MS = 140

_MISSING_MESSAGE = (
    "Playwright is not installed. Run: pip install playwright && "
    "playwright install chromium, then log into Reddit once in the persistent "
    "profile dir."
)


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _import_playwright():
    """Probe for the Playwright package. Isolated so tests can simulate the
    package being absent without uninstalling anything. Returns the imported
    sync_api module. Raises ImportError if Playwright is not installed."""
    from playwright.sync_api import sync_playwright  # noqa: F401

    return sync_playwright


class PlaywrightAdapter(PostingAdapter):
    """Drives the operator's own logged-in Reddit profile to post unattended.

    Construction launches nothing. Only a real (non-dry-run) post() or a
    verify() imports Playwright and opens a browser.
    """

    name = "playwright"

    def __init__(
        self,
        profile_dir=None,
        *,
        min_key_delay_ms=DEFAULT_MIN_KEY_DELAY_MS,
        max_key_delay_ms=DEFAULT_MAX_KEY_DELAY_MS,
        headless=False,
        now=None,
    ):
        # The operator's persistent Reddit browser profile. A human logs into
        # Reddit there once; this adapter reuses that session. NEVER launches on
        # construction.
        self.profile_dir = str(profile_dir) if profile_dir is not None else None
        self.min_key_delay_ms = min_key_delay_ms
        self.max_key_delay_ms = max_key_delay_ms
        self.headless = headless
        self._now = now

    def _require_playwright(self):
        """Ensure Playwright is importable, or raise an actionable error.

        Does NOT launch a browser. Called only on the live paths (real post and
        verify). The dry-run path never calls this, so staging works even where
        Playwright is absent."""
        try:
            return _import_playwright()
        except ImportError as exc:
            raise RuntimeError(_MISSING_MESSAGE) from exc

    def post(self, item, *, dry_run):
        # Dry-run must work with Playwright absent: stage without importing or
        # launching anything.
        if dry_run:
            return PostResult(
                ok=True, url=None, posted_at=None, outcome="staged", error=None
            )

        # Live path: require Playwright, then drive the browser.
        sync_playwright = self._require_playwright()
        if not self.profile_dir:
            return PostResult(
                ok=False,
                url=None,
                posted_at=None,
                outcome="error",
                error="no profile_dir configured (set KIT_REDDIT_PROFILE_DIR)",
            )

        thread_url = _get(item, "thread_url", "") or ""
        comment = _get(item, "final_comment", "") or ""
        try:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    self.profile_dir, headless=self.headless
                )
                try:
                    page = context.new_page()
                    page.goto(thread_url)
                    box = self._open_reply_box(page)
                    self._type_human(page, box, comment)
                    self._submit(page)
                    url = self._capture_comment_url(page)
                finally:
                    context.close()
            return PostResult(
                ok=True,
                url=url,
                posted_at=self._now or _now_iso(),
                outcome="posted",
                error=None,
            )
        except Exception as exc:  # noqa: BLE001 - any live failure is reported, not raised
            return PostResult(
                ok=False, url=None, posted_at=None, outcome="error", error=str(exc)
            )

    # -- live browser helpers (only reached on the non-dry-run path) ----------
    def _open_reply_box(self, page):
        for selector in REPLY_BOX_SELECTORS:
            box = page.query_selector(selector)
            if box is not None:
                box.click()
                return box
        raise RuntimeError("could not find the reply box (Reddit markup changed?)")

    def _type_human(self, page, box, text):
        import random

        for ch in text:
            box.type(ch)
            delay = random.uniform(self.min_key_delay_ms, self.max_key_delay_ms)
            page.wait_for_timeout(delay)

    def _submit(self, page):
        for selector in SUBMIT_BUTTON_SELECTORS:
            btn = page.query_selector(selector)
            if btn is not None:
                btn.click()
                return
        raise RuntimeError("could not find the submit button (Reddit markup changed?)")

    def _capture_comment_url(self, page):
        page.wait_for_selector(POSTED_COMMENT_SELECTOR, timeout=15000)
        node = page.query_selector(POSTED_COMMENT_SELECTOR)
        if node is not None:
            permalink = node.get_attribute("permalink") or node.get_attribute("href")
            if permalink:
                if permalink.startswith("http"):
                    return permalink
                return "https://www.reddit.com" + permalink
        return page.url

    def verify(self, item):
        # Live-only: reload the recorded comment URL and check it is present.
        sync_playwright = self._require_playwright()
        post_result = _get(item, "post_result", None) or {}
        url = post_result.get("url") if isinstance(post_result, dict) else None
        if not url:
            return Survival(checked_at=self._now, removed=None, replies=0, score=None)
        try:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    self.profile_dir, headless=self.headless
                )
                try:
                    page = context.new_page()
                    page.goto(url)
                    present = page.query_selector(POSTED_COMMENT_SELECTOR) is not None
                finally:
                    context.close()
            return Survival(
                checked_at=self._now or _now_iso(),
                removed=not present,
                replies=0,
                score=None,
            )
        except Exception:  # noqa: BLE001
            return Survival(checked_at=self._now, removed=None, replies=0, score=None)

    def can_run_unattended(self):
        return True
