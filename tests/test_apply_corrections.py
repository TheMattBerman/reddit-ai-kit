import importlib.util
import json
import pathlib

import pytest

# apply-corrections.py and capture-correction.py both have hyphens in their
# names, so load them by path the same way conftest.py loads run-kit.py.
_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"


def _load(name, module_name):
    spec = importlib.util.spec_from_file_location(module_name, _SCRIPTS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ac = _load("apply-corrections.py", "apply_corrections")
cc = _load("capture-correction.py", "capture_correction")


THREAD = "https://reddit.com/r/SEO/comments/abc123/best_pm_tool/"


def _make_draft(run_dir, name, thread, subreddit="r/SEO", verdict="REVISE"):
    drafts = run_dir / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    body = (
        f"# Comment Brief - test\n\n"
        f"Thread: {thread}\n"
        f"Subreddit: {subreddit}\n"
        f"Risk label: PRIMARY\n\n"
        f"## Operator Brief\n\nsome brief text\n\n"
        f"## Automated QA\n\nVerdict: {verdict}\n\n- a flagged issue\n"
    )
    (drafts / name).write_text(body, encoding="utf-8")
    return drafts / name


def test_injects_section_and_why(tmp_path):
    run_dir = tmp_path / "run"
    draft = _make_draft(run_dir, "01-thread.md", THREAD)

    corpus = tmp_path / "corr"
    cc.append_correction(
        corpus,
        thread=THREAD,
        machine_verdict="REVISE",
        operator_verdict="APPROVED",
        why="answer was genuinely useful and disclosed",
        ts="2026-06-10T10:00:00",
    )

    summary = ac.apply_to_run(run_dir, corpus)

    text = draft.read_text(encoding="utf-8")
    assert "Applied Corrections" in text
    assert "answer was genuinely useful and disclosed" in text
    assert "Operator previously APPROVED a REVISE here" in text

    assert summary["drafts_annotated"] == 1
    assert summary["corrections_matched"] == 1
    assert THREAD in summary["by_thread"]
    assert summary["by_thread"][THREAD]["matched"] == 1

    # Summary is also persisted to disk.
    applied = json.loads((run_dir / "corrections-applied.json").read_text())
    assert applied["drafts_annotated"] == 1


def test_idempotent_no_double_append(tmp_path):
    run_dir = tmp_path / "run"
    draft = _make_draft(run_dir, "01-thread.md", THREAD)
    corpus = tmp_path / "corr"
    cc.append_correction(
        corpus, thread=THREAD, machine_verdict="PASS",
        operator_verdict="REJECTED", why="reads like a plug",
        ts="2026-06-10T10:00:00",
    )

    ac.apply_to_run(run_dir, corpus)
    first = draft.read_text(encoding="utf-8")
    assert first.count(ac.APPLIED_HEADER) == 1

    summary2 = ac.apply_to_run(run_dir, corpus)
    second = draft.read_text(encoding="utf-8")
    # Section header appears exactly once; body unchanged on the second pass.
    assert second.count(ac.APPLIED_HEADER) == 1
    assert second == first
    # Still reports the match, but does not annotate again.
    assert summary2["drafts_annotated"] == 0
    assert summary2["corrections_matched"] == 1


def test_unmatched_draft_left_unchanged(tmp_path):
    run_dir = tmp_path / "run"
    # Different subreddit so the subreddit fallback also does not match.
    other = "https://reddit.com/r/DifferentSub/comments/zzz999/other/"
    draft = _make_draft(run_dir, "01-thread.md", other, subreddit="r/DifferentSub")
    before = draft.read_text(encoding="utf-8")

    corpus = tmp_path / "corr"
    cc.append_correction(
        corpus, thread=THREAD, machine_verdict="REVISE",
        operator_verdict="APPROVED", why="useful",
        ts="2026-06-10T10:00:00",
    )

    summary = ac.apply_to_run(run_dir, corpus)
    after = draft.read_text(encoding="utf-8")

    assert after == before
    assert "Applied Corrections" not in after
    assert summary["drafts_annotated"] == 0
    assert summary["corrections_matched"] == 0


def test_index_md_is_skipped(tmp_path):
    run_dir = tmp_path / "run"
    _make_draft(run_dir, "01-thread.md", THREAD)
    (run_dir / "drafts" / "INDEX.md").write_text(
        f"# Brief Index\n\nThread: {THREAD}\n", encoding="utf-8"
    )
    corpus = tmp_path / "corr"
    cc.append_correction(
        corpus, thread=THREAD, machine_verdict="REVISE",
        operator_verdict="APPROVED", why="useful", ts="2026-06-10T10:00:00",
    )
    ac.apply_to_run(run_dir, corpus)
    index_text = (run_dir / "drafts" / "INDEX.md").read_text(encoding="utf-8")
    assert "Applied Corrections" not in index_text


def test_subreddit_fallback_match(tmp_path):
    run_dir = tmp_path / "run"
    # Draft thread URL differs from the corrected thread, but same subreddit.
    draft_thread = "https://reddit.com/r/SEO/comments/different/another_thread/"
    draft = _make_draft(run_dir, "01-thread.md", draft_thread, subreddit="r/SEO")

    corpus = tmp_path / "corr"
    cc.append_correction(
        corpus, thread=THREAD, machine_verdict="PASS",
        operator_verdict="REJECTED", why="subreddit rules ban product mentions",
        ts="2026-06-10T10:00:00",
    )
    summary = ac.apply_to_run(run_dir, corpus)
    text = draft.read_text(encoding="utf-8")
    assert "Applied Corrections" in text
    assert "subreddit rules ban product mentions" in text
    assert summary["corrections_matched"] == 1


def test_corrections_for_thread_priority_over_subreddit(tmp_path):
    corpus = tmp_path / "corr"
    # Same subreddit, two threads: an exact thread match must win and exclude
    # the merely-same-subreddit record.
    cc.append_correction(
        corpus, thread=THREAD, machine_verdict="REVISE",
        operator_verdict="APPROVED", why="exact thread", ts="2026-06-10T10:00:00",
    )
    cc.append_correction(
        corpus, thread="https://reddit.com/r/SEO/comments/other/x/",
        machine_verdict="PASS", operator_verdict="REJECTED",
        why="same sub only", ts="2026-06-09T10:00:00",
    )
    matches = ac.corrections_for(corpus, THREAD, "r/SEO")
    assert len(matches) == 1
    assert matches[0]["why"] == "exact thread"
