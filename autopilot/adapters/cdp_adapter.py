"""CDP-attach posting adapter (L2 unattended).

This adapter is the reliable, ban-resistant posting hand. Instead of launching a
fresh automation browser (which trips Reddit's bot challenge), it ATTACHES over
the Chrome DevTools Protocol to the operator's ALREADY RUNNING, logged-in browser
and drives their real Reddit session. That real session sails through Reddit's
checks. This was validated live against Reddit in the operator's Comet browser.

The operator launches their Chromium-based browser with
    --remote-debugging-port=9222
and logs into Reddit normally. This adapter shells out to a small Node helper
(autopilot/adapters/cdp_post.mjs, which uses playwright-core's connectOverCDP) to
find the reply box, fill the comment, screenshot, and (only on a live post) click
submit. The Node side ALWAYS prints one JSON line and exits 0, so failures arrive
as outcome "error", never as a crash or a false "posted".

Safety + testability:
- The Node helper is NEVER spawned at construction. Tests inject a `runner`, so
  no test launches node, installs anything, hits the network, or posts to Reddit.
- Dry-run is PLAN-ONLY by default: post(dry_run=True) returns outcome "staged"
  without shelling out, and sets `last_argv` for inspection. To actually stage
  the comment in the live browser during a dry run (a useful preview), set
  KIT_CDP_STAGE=1; only then does dry-run invoke the helper WITHOUT --submit.
- A live (dry_run=False) post invokes the helper WITH --submit.

Unattended caveat: can_run_unattended() returns True, but that only holds if the
operator's browser stays running with the debug port open across runs. If the
browser is closed or the port is down, the helper returns outcome "error" (never
a false "posted").

Stdlib only. Importable. No `from __future__ import annotations` here on purpose:
this module is loaded via importlib-by-path and the package it imports defines
dataclasses; the future-annotations + dataclass combo crashes in that load path.
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile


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

DEFAULT_CDP_URL = "http://localhost:9222"


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _subprocess_runner(argv, *, input_text):
    """Default runner: invoke node. Never called by tests."""
    proc = subprocess.run(
        argv, input=input_text, capture_output=True, text=True
    )
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout or "",
        "stderr": proc.stderr or "",
    }


class CdpAdapter(PostingAdapter):
    """Drives the operator's running, logged-in browser over CDP to post."""

    name = "cdp"

    def __init__(self, *, cdp_url=None, node="node", helper=None, runner=None):
        # cdp_url precedence: explicit arg > KIT_CDP_URL env > default.
        self.cdp_url = cdp_url or os.environ.get("KIT_CDP_URL") or DEFAULT_CDP_URL
        self.node = node
        if helper is None:
            helper = pathlib.Path(__file__).resolve().parent / "cdp_post.mjs"
        self.helper = str(helper)
        # Injectable: callable(argv:list[str], *, input_text:str)
        #   -> {"returncode","stdout","stderr"}. NEVER invoked at construction.
        self._runner = runner or _subprocess_runner
        self.last_argv = []

    def _build_argv(self, thread_url, comment_path, screenshot_path, *, submit):
        argv = [
            self.node,
            self.helper,
            "--cdp-url", self.cdp_url,
            "--thread", thread_url,
            "--comment-file", comment_path,
            "--screenshot", screenshot_path,
        ]
        if submit:
            argv.append("--submit")
        return argv

    def post(self, item, *, dry_run):
        thread_url = _get(item, "thread_url", "") or ""
        comment = _get(item, "final_comment", "") or ""

        # Dry-run default is plan-only: build argv (without --submit) for
        # inspection and stage without shelling out. KIT_CDP_STAGE=1 opts into
        # actually staging the comment in the live browser (no --submit).
        stage_live = os.environ.get("KIT_CDP_STAGE") == "1"
        if dry_run and not stage_live:
            # Plan-only: a representative argv for inspection, no temp files.
            self.last_argv = self._build_argv(
                thread_url, "<comment-file>", "<screenshot>", submit=False
            )
            return PostResult(
                ok=True, url=None, posted_at=None, outcome="staged", error=None
            )

        submit = not dry_run
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        try:
            tmp.write(comment)
            tmp.close()
            screenshot_path = tmp.name + ".png"
            argv = self._build_argv(
                thread_url, tmp.name, screenshot_path, submit=submit
            )
            self.last_argv = list(argv)
            try:
                res = self._runner(argv, input_text="")
                data = self._parse(res.get("stdout", ""))
                outcome = data.get("outcome")
                if outcome == "posted":
                    return PostResult(
                        ok=True,
                        url=data.get("url"),
                        posted_at=_get(item, "posted_at", None),
                        outcome="posted",
                        error=None,
                    )
                if outcome == "staged":
                    return PostResult(
                        ok=True, url=None, posted_at=None, outcome="staged",
                        error=None,
                    )
                # outcome "error" or anything unparseable.
                return PostResult(
                    ok=False, url=None, posted_at=None, outcome="error",
                    error=data.get("error") or "helper returned no result",
                )
            except Exception as exc:  # noqa: BLE001 - surface any failure as error
                return PostResult(
                    ok=False, url=None, posted_at=None, outcome="error",
                    error=str(exc),
                )
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    @staticmethod
    def _parse(stdout):
        # The helper prints exactly one JSON line; tolerate trailing noise by
        # parsing the last non-empty line.
        for line in reversed((stdout or "").splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                return json.loads(line)
            except (ValueError, TypeError):
                return {}
        return {}

    def verify(self, item):
        # Best-effort no-op for now: an indeterminate Survival. A later revision
        # can drive the helper to reload the comment url.
        return Survival(checked_at=None, removed=None, replies=0, score=None)

    def can_run_unattended(self):
        # True, but see the module docstring: this only holds if the operator's
        # browser stays running with --remote-debugging-port open across runs.
        return True
