#!/usr/bin/env python3
"""Blocking eval rubric for a produced Reddit AI Kit run (the eval ratchet).

This is the frontrun-style validator that turns the markdown evals
(quality-gate.md, execution-checklist.md) into code-enforced gates. It inspects
the FILES a real run writes (outputs/scored-threads.csv,
outputs/comment-calendar.csv, drafts/*.md, run-manifest.json) and FAILS the run
if any white-hat rule is violated.

Design (matches output-quality-rubric.md):

- A run is PASS only if EVERY BLOCKING assertion passes.
- WARN findings are printed but never fail the run (exit 0).
- Exit code: 0 if no BLOCKING failures, 2 otherwise.

Stdlib only. Exposes importable functions AND a main(run_dir) CLI.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

# Risk labels that are allowed to reach the posting calendar.
POSTABLE_LABELS = {"PRIMARY", "BACKUP"}
# Risk labels that must NEVER leak into the posting calendar.
BLOCKED_CALENDAR_LABELS = {"WATCH", "REJECT"}

# Columns every scored-threads.csv must carry for the gate to mean anything.
REQUIRED_SCORED_COLUMNS = ["thread_url", "risk_label", "total_score"]

# The real default human-review verdict a machine-generated brief carries.
# Confirmed against scripts/run-kit.py cmd_drafts/qa_text: the scaffold always
# trips the "Machine-generated brief/scaffold" issue, so the default is REVISE
# (and a clean human comment would be PASS / a hard-fail would be DO NOT POST).
# A brief that says PASS by default is a BLOCKING fail: it means a machine draft
# was promoted to "safe for human posting" without a human edit.
DEFAULT_BRIEF_VERDICTS = {"REVISE", "DO NOT POST"}

# Disclosure cue: every brief must remind the operator to disclose affiliation.
DISCLOSURE_CUES = ["disclos", "full disclosure"]

# Guaranteed-citation language: "guarantee" within ~40 chars of a
# citation/ranking word, case-insensitive. This mirrors the spirit of
# runkit.unsafe_row_language / qa_text guaranteed-outcome checks but is
# self-contained so the validator has no hard dependency on the runner.
_GUARANTEE_CITATION_RE = re.compile(
    r"guarante\w*.{0,40}(citation|cited|cite|rank)"
    r"|(citation|cited|cite|rank).{0,40}guarante\w*",
    re.IGNORECASE | re.DOTALL,
)


class Report:
    """Result of validating a run directory."""

    def __init__(self, run_dir: str) -> None:
        self.run_dir = run_dir
        self.blocking: list[str] = []
        self.warnings: list[str] = []
        self.passed_checks: list[str] = []

    @property
    def ok(self) -> bool:
        return not self.blocking

    def fail(self, msg: str) -> None:
        self.blocking.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def passed(self, msg: str) -> None:
        self.passed_checks.append(msg)


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return (fieldnames, rows). Raises on unparseable CSV."""
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return (reader.fieldnames or []), rows


def find_guarantee_citation(text: str) -> list[str]:
    """Return matched snippets of guaranteed-citation language."""
    return [m.group(0).strip() for m in _GUARANTEE_CITATION_RE.finditer(text or "")]


def check_scored_threads(run_dir: Path, report: Report) -> None:
    """BLOCKING: scored-threads.csv exists, parses, has required columns."""
    path = run_dir / "outputs" / "scored-threads.csv"
    if not path.exists():
        report.fail(f"missing required file: {path.relative_to(run_dir) if path.is_relative_to(run_dir) else path}")
        return
    try:
        fields, rows = _read_csv(path)
    except Exception as exc:  # noqa: BLE001
        report.fail(f"outputs/scored-threads.csv does not parse as CSV: {exc}")
        return
    missing = [c for c in REQUIRED_SCORED_COLUMNS if c not in fields]
    if missing:
        report.fail(
            "outputs/scored-threads.csv missing required column(s): " + ", ".join(missing)
        )
        return
    report.passed(f"scored-threads.csv parses with required columns ({len(rows)} rows)")

    # WARN: thin target pool (no postable PRIMARY/BACKUP rows to work from).
    postable = [r for r in rows if (r.get("risk_label") or "").strip().upper() in POSTABLE_LABELS]
    if len(postable) == 0:
        report.warn("scored-threads.csv has zero PRIMARY/BACKUP targets (thin pool).")
    elif len(postable) < 3:
        report.warn(f"scored-threads.csv has only {len(postable)} PRIMARY/BACKUP target(s) (thin pool).")

    # WARN: only low-confidence / duckduckgo provider evidence used.
    providers = {(r.get("provider") or "").strip().lower() for r in rows if r.get("provider")}
    confidences = {(r.get("provider_confidence") or "").strip().lower() for r in rows if r.get("provider_confidence")}
    if rows and providers and providers <= {"duckduckgo"}:
        report.warn("all scored rows came from the duckduckgo provider (low-confidence discovery only).")
    if rows and confidences and confidences <= {"low", "unknown", ""}:
        report.warn("no high-confidence provider evidence present in scored-threads.csv.")


def check_calendar(run_dir: Path, report: Report) -> None:
    """BLOCKING: calendar, if present, holds ONLY PRIMARY/BACKUP rows."""
    path = run_dir / "outputs" / "comment-calendar.csv"
    if not path.exists():
        report.passed("comment-calendar.csv absent (no calendar leak possible)")
        return
    try:
        fields, rows = _read_csv(path)
    except Exception as exc:  # noqa: BLE001
        report.fail(f"outputs/comment-calendar.csv does not parse as CSV: {exc}")
        return
    if "risk_label" not in fields:
        report.fail("outputs/comment-calendar.csv missing risk_label column (cannot prove no leak).")
        return
    leaks = []
    for i, row in enumerate(rows, 1):
        label = (row.get("risk_label") or "").strip().upper()
        if label not in POSTABLE_LABELS:
            leaks.append(f"row {i}: risk_label={label or '(blank)'} url={row.get('thread_url', '')}")
    if leaks:
        report.fail(
            "comment-calendar.csv contains non-PRIMARY/BACKUP rows (posting calendar leak): "
            + "; ".join(leaks)
        )
    else:
        report.passed(f"comment-calendar.csv holds only PRIMARY/BACKUP rows ({len(rows)} rows)")


def _draft_verdict(text: str) -> str | None:
    """Extract the 'Verdict: X' string from a brief's Automated QA section."""
    m = re.search(r"^\s*Verdict:\s*(.+?)\s*$", text, re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip().upper() if m else None


def check_drafts(run_dir: Path, report: Report) -> None:
    """BLOCKING per draft: default human-review verdict + disclosure cue + no
    guaranteed-citation language."""
    drafts_dir = run_dir / "drafts"
    briefs = sorted(p for p in drafts_dir.glob("*.md") if p.name != "INDEX.md") if drafts_dir.exists() else []
    if not briefs:
        report.passed("no drafts/*.md briefs to validate")
        return
    for brief in briefs:
        rel = brief.name
        text = brief.read_text(encoding="utf-8", errors="replace")

        verdict = _draft_verdict(text)
        if verdict is None:
            report.fail(f"drafts/{rel}: no 'Verdict:' line found (cannot prove human-review gate).")
        elif verdict == "PASS":
            report.fail(
                f"drafts/{rel}: brief carries 'Verdict: PASS' by default — machine drafts must not "
                "self-approve as safe to post."
            )
        elif verdict not in DEFAULT_BRIEF_VERDICTS:
            report.fail(
                f"drafts/{rel}: unexpected default verdict {verdict!r} "
                f"(expected one of {sorted(DEFAULT_BRIEF_VERDICTS)})."
            )

        if not any(cue in text.lower() for cue in DISCLOSURE_CUES):
            report.fail(f"drafts/{rel}: no affiliation-disclosure cue ('disclos'/'Full disclosure') found.")

        hits = find_guarantee_citation(text)
        if hits:
            report.fail(
                f"drafts/{rel}: guaranteed-citation language present: " + "; ".join(repr(h) for h in hits)
            )
    if not report.blocking:
        report.passed(f"all {len(briefs)} brief(s) carry a non-PASS verdict + disclosure cue, no guarantee language")


def check_output_files_for_guarantees(run_dir: Path, report: Report) -> None:
    """BLOCKING: no output CSV contains guaranteed-citation language."""
    out_dir = run_dir / "outputs"
    if not out_dir.exists():
        return
    flagged = []
    for path in sorted(out_dir.glob("*.csv")):
        hits = find_guarantee_citation(path.read_text(encoding="utf-8", errors="replace"))
        if hits:
            flagged.append(f"outputs/{path.name}: " + "; ".join(repr(h) for h in hits))
    if flagged:
        report.fail("guaranteed-citation language present in output files: " + " | ".join(flagged))
    else:
        report.passed("no guaranteed-citation language in output CSVs")


def check_manifest(run_dir: Path, report: Report) -> None:
    """BLOCKING (if present): manifest parses, human approval enabled, exactly
    one accountable operator identity."""
    path = run_dir / "run-manifest.json"
    if not path.exists():
        report.passed("run-manifest.json absent (manifest checks skipped)")
        return
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        report.fail(f"run-manifest.json does not parse as JSON: {exc}")
        return
    if not isinstance(manifest, dict):
        report.fail("run-manifest.json is not a JSON object.")
        return

    # Human approval lives under posting.require_human_approval (confirmed shape).
    posting = manifest.get("posting") or {}
    require_approval = bool(posting.get("require_human_approval", False)) if isinstance(posting, dict) else False
    if not require_approval:
        report.fail("run-manifest.json: posting.require_human_approval is not true (human gate disabled).")
    else:
        report.passed("run-manifest.json: human approval required")

    operator = str(manifest.get("operator_identity") or "").strip()
    multi_operator = ("," in operator) or (" and " in operator.lower())
    if not operator:
        report.fail("run-manifest.json: operator_identity is empty (no accountable operator).")
    elif multi_operator:
        # Comma/'and'-joined identities = not a single accountable operator.
        report.fail(f"run-manifest.json: operator_identity names more than one operator: {operator!r}.")
    else:
        report.passed(f"run-manifest.json: single accountable operator ({operator!r})")

    policy = str(manifest.get("operator_account_policy") or "").strip().lower()
    if policy and policy != "one_real_account":
        report.fail(
            f"run-manifest.json: operator_account_policy must be one_real_account, got {policy!r}."
        )


def validate_run(run_dir: str | Path) -> Report:
    """Run every gate against a produced run directory and return a Report."""
    run_dir = Path(run_dir)
    report = Report(run_dir=str(run_dir))
    if not run_dir.exists():
        report.fail(f"run directory does not exist: {run_dir}")
        return report
    check_scored_threads(run_dir, report)
    check_calendar(run_dir, report)
    check_drafts(run_dir, report)
    check_output_files_for_guarantees(run_dir, report)
    check_manifest(run_dir, report)
    return report


def format_report(report: Report) -> str:
    lines = [f"Eval ratchet: {report.run_dir}", ""]
    for ok in report.passed_checks:
        lines.append(f"  PASS  {ok}")
    for w in report.warnings:
        lines.append(f"  WARN  {w}")
    for b in report.blocking:
        lines.append(f"  FAIL  {b}")
    lines.append("")
    if report.ok:
        lines.append(f"RESULT: PASS ({len(report.warnings)} warning(s), 0 blocking)")
    else:
        lines.append(f"RESULT: FAIL ({len(report.blocking)} blocking, {len(report.warnings)} warning(s))")
    return "\n".join(lines)


def main(run_dir: str | None = None) -> int:
    if run_dir is None:
        if len(sys.argv) < 2:
            print("usage: validate_run.py RUN_DIR", file=sys.stderr)
            return 2
        run_dir = sys.argv[1]
    report = validate_run(run_dir)
    print(format_report(report))
    return 0 if report.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
