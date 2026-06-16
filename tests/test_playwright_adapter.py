"""Tests for the Playwright adapter.

CRITICAL: none of these tests launch a real browser or import Playwright into
existence. They exercise (1) that the module imports with no top-level
Playwright import, (2) construction is browser-free, (3) the dry-run staging
path works WITHOUT Playwright, and (4) the missing-dependency guard raises the
documented, actionable error.

Whether or not Playwright happens to be installed in this environment, the
absence case is simulated by monkeypatching the isolated `_import_playwright`
probe to raise ImportError. We never uninstall anything and never open a
browser.
"""
import importlib.util
import pathlib
import sys

import pytest


def _load(name, rel):
    path = pathlib.Path(__file__).resolve().parent.parent / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


q = _load("autopilot_queue", "autopilot/queue.py")
base = _load("autopilot_adapters_base", "autopilot/adapters/base.py")
pw = _load("autopilot_adapters_playwright", "autopilot/adapters/playwright_adapter.py")


def _item(**over):
    d = dict(
        id="t1",
        thread_url="https://www.reddit.com/r/projectmanagement/comments/abc/x/",
        subreddit="r/projectmanagement",
        final_comment="A disclosed, thread-specific answer. Full disclosure: I work on one.",
        status="approved",
        qa_verdict="PASS",
    )
    d.update(over)
    return q.QueueItem.from_dict(d)


def test_module_has_no_top_level_playwright_import():
    # The source must not import playwright at module top level. We read the
    # file and confirm no bare top-level `import playwright` / `from playwright`.
    src = pathlib.Path(pw.__file__).read_text(encoding="utf-8")
    for line in src.splitlines():
        stripped = line.strip()
        # Top-level imports have no leading indentation.
        if line[:1] not in (" ", "\t") and (
            stripped.startswith("import playwright")
            or stripped.startswith("from playwright")
        ):
            raise AssertionError(f"top-level playwright import found: {line!r}")


def test_module_imports_without_playwright_present(monkeypatch):
    # Even if playwright is absent, importing the module must succeed (it did,
    # above). Simulate absence and re-confirm the module object is usable.
    monkeypatch.setitem(sys.modules, "playwright", None)
    assert pw.PlaywrightAdapter is not None
    assert pw.PlaywrightAdapter.name == "playwright"


def test_construct_does_not_launch_anything(tmp_path):
    adapter = pw.PlaywrightAdapter(profile_dir=str(tmp_path / "profile"))
    assert adapter.profile_dir == str(tmp_path / "profile")
    assert adapter.name == "playwright"
    # construction recorded pacing settings, launched nothing
    assert adapter.min_key_delay_ms > 0
    assert adapter.max_key_delay_ms >= adapter.min_key_delay_ms


def test_dry_run_post_stages_without_requiring_playwright(monkeypatch, tmp_path):
    # Force the playwright probe to fail. Dry-run must STILL stage, proving it
    # never touches Playwright.
    def _boom():
        raise ImportError("no playwright")

    monkeypatch.setattr(pw, "_import_playwright", _boom)
    adapter = pw.PlaywrightAdapter(profile_dir=str(tmp_path / "profile"))
    result = adapter.post(_item(), dry_run=True)
    assert isinstance(result, base.PostResult)
    assert result.outcome == "staged"
    assert result.ok is True
    assert result.url is None
    assert result.error is None


def test_require_playwright_raises_actionable_error_when_absent(monkeypatch, tmp_path):
    def _boom():
        raise ImportError("no playwright")

    monkeypatch.setattr(pw, "_import_playwright", _boom)
    adapter = pw.PlaywrightAdapter(profile_dir=str(tmp_path / "profile"))
    with pytest.raises(RuntimeError) as exc:
        adapter._require_playwright()
    msg = str(exc.value)
    assert "playwright install" in msg
    assert "pip install playwright" in msg


def test_live_post_raises_actionable_error_when_absent(monkeypatch, tmp_path):
    # A live (dry_run=False) post with Playwright absent must surface the
    # documented guidance. The adapter catches live failures into outcome
    # "error", and the guard's RuntimeError is what flows through.
    def _boom():
        raise ImportError("no playwright")

    monkeypatch.setattr(pw, "_import_playwright", _boom)
    adapter = pw.PlaywrightAdapter(profile_dir=str(tmp_path / "profile"))
    # The guard raises before any browser work. Confirm via _require_playwright
    # (post() itself raises here because the guard is called before the
    # try/except around browser interaction).
    with pytest.raises(RuntimeError) as exc:
        adapter.post(_item(), dry_run=False)
    assert "playwright install" in str(exc.value)


def test_verify_raises_actionable_error_when_absent(monkeypatch, tmp_path):
    def _boom():
        raise ImportError("no playwright")

    monkeypatch.setattr(pw, "_import_playwright", _boom)
    adapter = pw.PlaywrightAdapter(profile_dir=str(tmp_path / "profile"))
    with pytest.raises(RuntimeError) as exc:
        adapter.verify(_item())
    assert "playwright install" in str(exc.value)


def test_can_run_unattended_true():
    assert pw.PlaywrightAdapter().can_run_unattended() is True
