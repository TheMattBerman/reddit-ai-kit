"""Agent-browser CLI posting adapter (Vercel agent-browser).

This adapter drives Vercel's `agent-browser` Bash CLI to actually place a
comment on Reddit. It is distinct from `agent_browser.py` (which only emits a
Claude-in-Chrome / Codex MANIFEST for a human to execute). Here we shell out to
the `agent-browser` binary through an injectable `runner` and walk a thread:
open -> snapshot -> fill the reply box -> click submit -> read the posted url.

The CLI interface we target (accessibility-snapshot refs):
  agent-browser [--session NAME] [--headed] open <url>
  agent-browser [--session NAME] snapshot -i --json
    -> {"success":true,"data":{"refs":{"e1":{"name":..,"role":..},..},..}}
  agent-browser [--session NAME] fill @e5 "text"
  agent-browser [--session NAME] click @e9
  agent-browser [--session NAME] get url

OPERATIONAL CAVEAT (unattended scheduling): `can_run_unattended()` returns True,
but unattended cron only works if the agent-browser session PERSISTS a logged-in
Reddit profile across invocations. The operator logs in once, by hand, with:
    agent-browser --session reddit-citation --headed open https://www.reddit.com/login
and must confirm their agent-browser version actually persists that session for
cron use. Without a persisted login, a scheduled run lands on the login wall and
will not find a reply box (it returns outcome "error", never a false "posted").

Stdlib only. Importable. The binary is NEVER run at construction; tests inject a
mock `runner`, so no test installs agent-browser or launches a browser.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and the package it imports defines dataclasses;
the future-annotations + dataclass combo crashes at import in that load path.
"""
import importlib.util
import json
import pathlib
import subprocess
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


# Reddit markup drifts; keep these heuristics in named constants so the next
# person tuning them has one place to look. Matched case-insensitively against
# the accessibility-snapshot ref name/role.
_REPLY_BOX_ROLES = ("textbox", "combobox")
_REPLY_BOX_NAME_HINTS = ("comment", "reply", "thoughts", "what are your thoughts")
_SUBMIT_BUTTON_ROLES = ("button",)
_SUBMIT_BUTTON_NAMES = ("comment", "reply", "post", "submit")


def _subprocess_runner(args):
    """Default runner: invoke the real binary. Never called by tests."""
    proc = subprocess.run(args, capture_output=True, text=True)
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout or "",
        "stderr": proc.stderr or "",
    }


class AgentBrowserCliAdapter(PostingAdapter):
    """Drives Vercel's agent-browser CLI to post a Reddit comment."""

    name = "agent-browser-cli"

    def __init__(self, *, session="reddit-citation", binary="agent-browser",
                 headed=False, runner=None):
        self.session = session
        self.binary = binary
        self.headed = headed
        # Injectable: callable(args:list[str]) -> {"returncode","stdout","stderr"}.
        # NEVER invoked at construction.
        self._runner = runner or _subprocess_runner
        self.last_plan = []

    # -- CLI plumbing --------------------------------------------------------
    def _cli(self, *args):
        cmd = [self.binary, "--session", self.session]
        if self.headed:
            cmd.append("--headed")
        cmd.extend(args)
        return self._runner(cmd)

    def _argv(self, *args):
        """The full argv a _cli(*args) call would produce (for plan inspection)."""
        cmd = [self.binary, "--session", self.session]
        if self.headed:
            cmd.append("--headed")
        cmd.extend(args)
        return cmd

    # -- snapshot parsing ----------------------------------------------------
    @staticmethod
    def _refs(snapshot_json):
        if not isinstance(snapshot_json, dict):
            return {}
        data = snapshot_json.get("data") or {}
        refs = data.get("refs") or {}
        return refs if isinstance(refs, dict) else {}

    def _find_reply_ref(self, snapshot_json):
        """Locate the comment/reply TEXTBOX ref id (e.g. 'e5'), or None.

        Reddit markup drifts; matched on role + name hints (see constants)."""
        for ref_id, meta in self._refs(snapshot_json).items():
            role = (meta.get("role") or "").lower()
            name = (meta.get("name") or "").lower()
            if role in _REPLY_BOX_ROLES and any(h in name for h in _REPLY_BOX_NAME_HINTS):
                return ref_id
        return None

    def _find_submit_ref(self, snapshot_json):
        """Locate the submit/Comment/Reply BUTTON ref id, or None."""
        for ref_id, meta in self._refs(snapshot_json).items():
            role = (meta.get("role") or "").lower()
            name = (meta.get("name") or "").strip().lower()
            if role in _SUBMIT_BUTTON_ROLES and name in _SUBMIT_BUTTON_NAMES:
                return ref_id
        return None

    @staticmethod
    def _parse_snapshot(stdout):
        try:
            return json.loads(stdout)
        except (ValueError, TypeError):
            return {}

    # -- post ----------------------------------------------------------------
    def post(self, item, *, dry_run):
        thread_url = _get(item, "thread_url", "")
        comment = _get(item, "final_comment", "")

        # The intended action plan, exposed for inspection/tests. The comment is
        # passed as a SINGLE argv element, so no shell-escaping is needed.
        self.last_plan = [
            self._argv("open", thread_url),
            self._argv("snapshot", "-i", "--json"),
            self._argv("fill", "@<reply>", comment),
            self._argv("click", "@<submit>"),
            self._argv("get", "url"),
        ]

        if dry_run:
            # Plan-only stage: do NOT touch the CLI, so this works even when
            # agent-browser is not installed.
            return PostResult(
                ok=True, url=None, posted_at=None, outcome="staged", error=None
            )

        try:
            self._cli("open", thread_url)

            snap_res = self._cli("snapshot", "-i", "--json")
            snapshot = self._parse_snapshot(snap_res.get("stdout", ""))

            reply_ref = self._find_reply_ref(snapshot)
            if not reply_ref:
                return PostResult(
                    ok=False, url=None, posted_at=None, outcome="error",
                    error="reply box not found in snapshot",
                )

            # Fill the reply box. Comment is one argv element (no shell escaping).
            self._cli("fill", "@" + reply_ref, comment)

            submit_ref = self._find_submit_ref(snapshot)
            if not submit_ref:
                return PostResult(
                    ok=False, url=None, posted_at=None, outcome="error",
                    error="submit button not found in snapshot",
                )
            self._cli("click", "@" + submit_ref)

            url_res = self._cli("get", "url")
            url = (url_res.get("stdout") or "").strip() or None

            posted_at = _get(item, "posted_at", None)
            return PostResult(
                ok=True, url=url, posted_at=posted_at, outcome="posted", error=None
            )
        except Exception as exc:  # noqa: BLE001 - surface any live failure as error
            return PostResult(
                ok=False, url=None, posted_at=None, outcome="error", error=str(exc)
            )

    # -- verify --------------------------------------------------------------
    def verify(self, item):
        """Best-effort survival check: open the posted comment url and read its
        text. Tolerates any error (returns an indeterminate Survival)."""
        post_result = _get(item, "post_result", None) or {}
        url = post_result.get("url") if isinstance(post_result, dict) else None
        if not url:
            return Survival(checked_at=None, removed=None, replies=0, score=None)
        try:
            self._cli("open", url)
            res = self._cli("get", "text")
            text = (res.get("stdout") or "")
            comment = _get(item, "final_comment", "") or ""
            removed = bool(comment) and comment[:40] not in text
            return Survival(checked_at=None, removed=removed, replies=0, score=None)
        except Exception:  # noqa: BLE001 - verify is best-effort
            return Survival(checked_at=None, removed=None, replies=0, score=None)

    def can_run_unattended(self):
        # True, but see the module docstring: this only holds if the operator's
        # agent-browser session persists a logged-in Reddit profile across cron
        # invocations. Without that, runs hit the login wall and return "error".
        return True
