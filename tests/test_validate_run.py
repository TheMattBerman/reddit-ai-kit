"""Tests for the eval ratchet (evals/validate_run.py).

Builds tiny synthetic run dirs in tmp_path and asserts the validator passes a
clean run and BLOCKING-fails each bad variant.
"""
import csv
import importlib.util
import json
import pathlib

import pytest

# Load evals/validate_run.py by path, the same importlib trick conftest uses
# for the runner.
_VR_PATH = pathlib.Path(__file__).resolve().parent.parent / "evals" / "validate_run.py"
_spec = importlib.util.spec_from_file_location("validate_run", _VR_PATH)
validate_run_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(validate_run_mod)


SCORED_FIELDS = ["thread_url", "risk_label", "total_score", "provider", "provider_confidence"]

GOOD_DRAFT = """# Comment Brief - Best PM tool

Thread: https://www.reddit.com/r/projectmanagement/comments/abc123/best/

Do not paste this as-is.

Include disclosure if AcmeStack is mentioned: Full disclosure: I build AcmeStack.

## Automated QA

Verdict: REVISE

- Machine-generated brief/scaffold; human edit required before posting.
"""

GOOD_MANIFEST = {
    "command": "run",
    "operator_identity": "AcmeStack founder/operator",
    "operator_account_policy": "one_real_account",
    "posting": {"require_human_approval": True},
}


def _write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def build_good_run(tmp_path, *, scored_rows=None, calendar_rows=None,
                   draft_text=GOOD_DRAFT, manifest=None):
    """Build a minimal valid run dir; callers override pieces to make it bad."""
    run = tmp_path / "run"
    (run / "outputs").mkdir(parents=True, exist_ok=True)
    (run / "drafts").mkdir(parents=True, exist_ok=True)

    if scored_rows is None:
        scored_rows = [
            {"thread_url": "https://www.reddit.com/r/pm/comments/a/x/", "risk_label": "PRIMARY",
             "total_score": "23", "provider": "manual", "provider_confidence": "high"},
            {"thread_url": "https://www.reddit.com/r/saas/comments/b/y/", "risk_label": "BACKUP",
             "total_score": "16", "provider": "manual", "provider_confidence": "high"},
            {"thread_url": "https://www.reddit.com/r/seo/comments/c/z/", "risk_label": "WATCH",
             "total_score": "9", "provider": "duckduckgo", "provider_confidence": "low"},
        ]
    _write_csv(run / "outputs" / "scored-threads.csv", SCORED_FIELDS, scored_rows)

    if calendar_rows is None:
        calendar_rows = [
            {"thread_url": "https://www.reddit.com/r/pm/comments/a/x/", "risk_label": "PRIMARY"},
            {"thread_url": "https://www.reddit.com/r/saas/comments/b/y/", "risk_label": "BACKUP"},
        ]
    _write_csv(run / "outputs" / "comment-calendar.csv",
               ["thread_url", "risk_label"], calendar_rows)

    if draft_text is not None:
        (run / "drafts" / "01-best-pm-tool.md").write_text(draft_text)

    if manifest is None:
        manifest = GOOD_MANIFEST
    (run / "run-manifest.json").write_text(json.dumps(manifest, indent=2))
    return run


# --- good run ---------------------------------------------------------------

def test_clean_run_passes(tmp_path):
    run = build_good_run(tmp_path)
    report = validate_run_mod.validate_run(run)
    assert report.ok, f"expected PASS, got blocking: {report.blocking}"
    assert report.blocking == []
    assert validate_run_mod.main(str(run)) == 0


# --- bad variants, each must BLOCKING-fail ----------------------------------

def test_brief_verdict_pass_is_blocking(tmp_path):
    bad_draft = GOOD_DRAFT.replace("Verdict: REVISE", "Verdict: PASS")
    run = build_good_run(tmp_path, draft_text=bad_draft)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("PASS" in b and "default" in b for b in report.blocking)
    assert validate_run_mod.main(str(run)) == 2


def test_calendar_reject_row_is_blocking(tmp_path):
    bad_calendar = [
        {"thread_url": "https://www.reddit.com/r/pm/comments/a/x/", "risk_label": "PRIMARY"},
        {"thread_url": "https://www.reddit.com/r/seo/comments/c/z/", "risk_label": "REJECT"},
    ]
    run = build_good_run(tmp_path, calendar_rows=bad_calendar)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("leak" in b.lower() or "REJECT" in b for b in report.blocking)


def test_draft_guaranteed_citation_is_blocking(tmp_path):
    bad_draft = GOOD_DRAFT + "\nThis gives you a guaranteed ChatGPT citation.\n"
    run = build_good_run(tmp_path, draft_text=bad_draft)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("guarantee" in b.lower() for b in report.blocking)


def test_missing_required_column_is_blocking(tmp_path):
    # scored rows with no risk_label column.
    rows = [{"thread_url": "https://www.reddit.com/r/pm/comments/a/x/", "total_score": "23"}]
    run = tmp_path / "run"
    (run / "outputs").mkdir(parents=True)
    (run / "drafts").mkdir(parents=True)
    _write_csv(run / "outputs" / "scored-threads.csv",
               ["thread_url", "total_score"], rows)
    (run / "drafts" / "01.md").write_text(GOOD_DRAFT)
    (run / "run-manifest.json").write_text(json.dumps(GOOD_MANIFEST))
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("risk_label" in b for b in report.blocking)


# --- supplementary coverage of remaining BLOCKING rules ---------------------

def test_brief_without_disclosure_is_blocking(tmp_path):
    bad_draft = GOOD_DRAFT.replace(
        "Include disclosure if AcmeStack is mentioned: Full disclosure: I build AcmeStack.", ""
    )
    run = build_good_run(tmp_path, draft_text=bad_draft)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("disclos" in b.lower() for b in report.blocking)


def test_manifest_human_approval_off_is_blocking(tmp_path):
    bad_manifest = dict(GOOD_MANIFEST, posting={"require_human_approval": False})
    run = build_good_run(tmp_path, manifest=bad_manifest)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("approval" in b.lower() for b in report.blocking)


def test_manifest_multiple_operators_is_blocking(tmp_path):
    bad_manifest = dict(GOOD_MANIFEST, operator_identity="Alice and Bob")
    run = build_good_run(tmp_path, manifest=bad_manifest)
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("operator" in b.lower() for b in report.blocking)


def test_missing_scored_file_is_blocking(tmp_path):
    run = build_good_run(tmp_path)
    (run / "outputs" / "scored-threads.csv").unlink()
    report = validate_run_mod.validate_run(run)
    assert not report.ok
    assert any("scored-threads.csv" in b for b in report.blocking)
