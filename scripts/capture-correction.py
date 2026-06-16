#!/usr/bin/env python3
"""Correction-capture loop for the Reddit AI Kit.

When the operator overrides a QA verdict (approves something the machine
flagged, or rejects something it passed), log that disagreement here. Each
record is one line of JSON appended to corrections/YYYY-MM-DD.jsonl.

The corpus is the kit's memory of where the automated QA was wrong. Over time
the QA heuristics in scripts/run-kit.py and the examples in
templates/comment-builder.md get sharpened from these records. This is the
correction-capture mechanism, one of the three parts of a compounding kit
(alongside the eval ratchet in evals/validate_run.py and the baseline
comparison).

This script does NOT post to Reddit and does NOT modify run-kit.py. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from datetime import date, datetime

# The machine produces one of these QA verdicts (see qa_text + cmd_drafts in
# scripts/run-kit.py): briefs default to REVISE, qa_text returns PASS or the
# blocking "DO NOT POST". We normalize the space-form to DO_NOT_POST on the CLI.
MACHINE_VERDICTS = {"REVISE", "PASS", "DO_NOT_POST"}

# The operator's call on the same comment.
OPERATOR_VERDICTS = {"APPROVED", "REJECTED", "REVISED"}


def resolve_corpus(corpus: str | None = None) -> pathlib.Path:
    """Resolve the corrections corpus dir.

    Order: explicit --corpus arg, then env KIT_CORRECTIONS_DIR, then the
    repo-root corrections/ dir next to this script's parent.
    """
    if corpus:
        return pathlib.Path(corpus)
    env = os.environ.get("KIT_CORRECTIONS_DIR")
    if env:
        return pathlib.Path(env)
    return pathlib.Path(__file__).resolve().parent.parent / "corrections"


def append_correction(
    corpus,
    *,
    thread: str,
    machine_verdict: str,
    operator_verdict: str,
    why: str,
    ts: str | None = None,
) -> dict:
    """Append one correction record to corpus/YYYY-MM-DD.jsonl.

    Validates the two verdicts against the allowed sets. Returns the written
    record. The corpus dir is created if missing.
    """
    if machine_verdict not in MACHINE_VERDICTS:
        raise ValueError(
            f"machine_verdict must be one of {sorted(MACHINE_VERDICTS)}, "
            f"got {machine_verdict!r}"
        )
    if operator_verdict not in OPERATOR_VERDICTS:
        raise ValueError(
            f"operator_verdict must be one of {sorted(OPERATOR_VERDICTS)}, "
            f"got {operator_verdict!r}"
        )

    if ts is None:
        ts = datetime.now().isoformat(timespec="seconds")

    record = {
        "thread": thread,
        "machine_verdict": machine_verdict,
        "operator_verdict": operator_verdict,
        "why": why,
        "ts": ts,
    }

    corpus_dir = pathlib.Path(corpus)
    corpus_dir.mkdir(parents=True, exist_ok=True)
    # Bucket by the record's own date so the file name matches the ts.
    day = ts[:10] if len(ts) >= 10 else date.today().isoformat()
    target = corpus_dir / f"{day}.jsonl"
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def load_corrections(corpus, limit: int = 20) -> list[dict]:
    """Load correction records, newest-first by ts, bounded by limit.

    Tolerant: a missing corpus dir returns [], and corrupt JSON lines are
    skipped rather than raising.
    """
    corpus_dir = pathlib.Path(corpus)
    if not corpus_dir.is_dir():
        return []

    records: list[dict] = []
    for path in sorted(corpus_dir.glob("*.jsonl")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(rec, dict):
                records.append(rec)

    records.sort(key=lambda r: r.get("ts", ""), reverse=True)
    if limit is not None and limit >= 0:
        return records[:limit]
    return records


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="capture-correction.py",
        description=(
            "Log an operator override of a QA verdict to the corrections "
            "corpus. Run this whenever you disagree with the machine: approve "
            "something it flagged, or reject something it passed."
        ),
    )
    p.add_argument(
        "--thread",
        required=True,
        help="Reddit thread URL or id the corrected comment targets.",
    )
    p.add_argument(
        "--machine-verdict",
        required=True,
        help="The QA verdict the machine produced: REVISE, PASS, or DO_NOT_POST.",
    )
    p.add_argument(
        "--operator-verdict",
        required=True,
        help="Your call: APPROVED, REJECTED, or REVISED.",
    )
    p.add_argument(
        "--why",
        required=True,
        help="One line: why you overrode the machine.",
    )
    p.add_argument(
        "--corpus",
        default=None,
        help=(
            "Corpus dir. Defaults to env KIT_CORRECTIONS_DIR, else repo-root "
            "corrections/."
        ),
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    machine_verdict = args.machine_verdict.strip().upper().replace(" ", "_")
    operator_verdict = args.operator_verdict.strip().upper()

    if machine_verdict not in MACHINE_VERDICTS:
        print(
            f"error: --machine-verdict must be one of "
            f"{sorted(MACHINE_VERDICTS)}, got {args.machine_verdict!r}",
            file=sys.stderr,
        )
        return 2
    if operator_verdict not in OPERATOR_VERDICTS:
        print(
            f"error: --operator-verdict must be one of "
            f"{sorted(OPERATOR_VERDICTS)}, got {args.operator_verdict!r}",
            file=sys.stderr,
        )
        return 2

    corpus = resolve_corpus(args.corpus)
    record = append_correction(
        corpus,
        thread=args.thread,
        machine_verdict=machine_verdict,
        operator_verdict=operator_verdict,
        why=args.why,
    )
    day = record["ts"][:10]
    print(f"logged correction to {corpus / (day + '.jsonl')}")
    print(json.dumps(record, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
