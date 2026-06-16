#!/usr/bin/env python3
"""Apply prior corrections back into a run's drafts (close the loop).

The correction-capture script (scripts/capture-correction.py) logs operator
overrides of QA verdicts to a write-only corpus. That corpus only compounds if
something reads it back. This script is the consumer: for each draft in a run it
finds prior corrections that match the draft's thread (or, failing that, its
subreddit) and appends an "Applied Corrections (learned from past runs)" section
that surfaces the operator's prior judgment. The next run's drafts now carry
what was learned, so the human and the agent both see it before approval.

This script does NOT post to Reddit and does NOT modify scripts/run-kit.py. It
reads the corpus via the same load_corrections API that capture-correction.py
writes. Stdlib only. Importable and runnable as a CLI.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import re
import sys

APPLIED_HEADER = "## Applied Corrections (learned from past runs)"

# A draft carries its thread URL on a "Thread:" line and its subreddit on a
# "Subreddit:" line (see comment_brief in scripts/run-kit.py).
_THREAD_RE = re.compile(r"^Thread:\s*(.+?)\s*$", re.MULTILINE)
_SUBREDDIT_RE = re.compile(r"^Subreddit:\s*(.+?)\s*$", re.MULTILINE)


def _load_capture_module():
    """Load scripts/capture-correction.py by path (its name has a hyphen)."""
    path = pathlib.Path(__file__).resolve().parent / "capture-correction.py"
    spec = importlib.util.spec_from_file_location("capture_correction", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_cc = _load_capture_module()


def resolve_corpus(corpus: str | None = None) -> pathlib.Path:
    """Resolve the corrections corpus dir.

    Order: explicit --corpus arg, then env KIT_CORRECTIONS_DIR, then repo-root
    corrections/. Mirrors capture-correction.py so producer and consumer agree.
    """
    if corpus:
        return pathlib.Path(corpus)
    env = os.environ.get("KIT_CORRECTIONS_DIR")
    if env:
        return pathlib.Path(env)
    return pathlib.Path(__file__).resolve().parent.parent / "corrections"


def _norm_thread(url: str) -> str:
    """Normalize a thread URL for matching: lowercase, strip scheme/trailing slash."""
    s = (url or "").strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = re.sub(r"^www\.", "", s)
    return s.rstrip("/")


def _norm_subreddit(name: str) -> str:
    """Normalize a subreddit name: lowercase, drop a leading r/ and slashes."""
    s = (name or "").strip().lower()
    s = s.lstrip("/")
    if s.startswith("r/"):
        s = s[2:]
    return s.strip("/")


def _subreddit_from_thread(url: str) -> str:
    """Pull the subreddit slug out of a reddit thread URL if present."""
    m = re.search(r"reddit\.com/r/([^/]+)", (url or "").lower())
    return m.group(1) if m else ""


def _phrase(rec: dict) -> str:
    """Render one prior correction as a human line for the applied section."""
    machine = rec.get("machine_verdict", "?")
    operator = rec.get("operator_verdict", "?")
    why = rec.get("why", "").strip() or "(no reason recorded)"
    ts = rec.get("ts", "")
    when = f" ({ts[:10]})" if ts else ""
    return (
        f"- Operator previously {operator} a {machine} here{when}. "
        f"Why: {why}"
    )


def corrections_for(corpus, thread_url: str, subreddit: str | None = None) -> list:
    """Return prior corrections matching this thread (or subreddit), newest-first.

    Primary match is on the thread URL (normalized). If no thread match is found
    and a subreddit is supplied (or can be derived from the thread URL), fall
    back to a looser match on the subreddit so lessons generalize across threads
    in the same community.
    """
    records = _cc.load_corrections(corpus, limit=-1)
    target = _norm_thread(thread_url)

    thread_matches = [
        r for r in records if target and _norm_thread(r.get("thread", "")) == target
    ]
    if thread_matches:
        return thread_matches

    sub = _norm_subreddit(subreddit or "") or _norm_subreddit(
        _subreddit_from_thread(thread_url)
    )
    if not sub:
        return []
    sub_matches = []
    for r in records:
        rec_sub = _norm_subreddit(_subreddit_from_thread(r.get("thread", "")))
        if rec_sub and rec_sub == sub:
            sub_matches.append(r)
    return sub_matches


def _read_draft_fields(text: str) -> tuple[str, str]:
    """Extract (thread_url, subreddit) from a draft's body."""
    t = _THREAD_RE.search(text)
    s = _SUBREDDIT_RE.search(text)
    return (t.group(1).strip() if t else "", s.group(1).strip() if s else "")


def _render_section(matches: list) -> str:
    lines = [
        APPLIED_HEADER,
        "",
        "Prior operator overrides on this thread or subreddit. Read these before "
        "approving; they are the kit's memory of where the automated QA was wrong.",
        "",
    ]
    lines.extend(_phrase(r) for r in matches)
    return "\n".join(lines) + "\n"


def apply_to_run(run_dir, corpus) -> dict:
    """Inject matching prior corrections into every draft in run_dir/drafts.

    For each drafts/*.md (skipping INDEX.md), find matching corrections and, if
    any, append the Applied Corrections section. Idempotent: a draft that already
    has the section is left unchanged. Also writes corrections-applied.json into
    the run dir with a summary. Returns that summary dict.
    """
    run_path = pathlib.Path(run_dir)
    drafts_dir = run_path / "drafts"

    summary = {
        "drafts_annotated": 0,
        "corrections_matched": 0,
        "by_thread": {},
    }

    if drafts_dir.is_dir():
        for draft in sorted(drafts_dir.glob("*.md")):
            if draft.name == "INDEX.md":
                continue
            text = draft.read_text(encoding="utf-8")
            thread_url, subreddit = _read_draft_fields(text)
            if not thread_url:
                continue
            matches = corrections_for(corpus, thread_url, subreddit)
            if not matches:
                continue
            # Record what we matched regardless of whether we (re)write, so the
            # summary reflects the true state of the run.
            summary["by_thread"][thread_url] = {
                "draft": draft.name,
                "matched": len(matches),
            }
            summary["corrections_matched"] += len(matches)
            if APPLIED_HEADER in text:
                # Idempotent: already injected, do not double-append.
                continue
            section = _render_section(matches)
            new_text = text.rstrip("\n") + "\n\n" + section
            draft.write_text(new_text, encoding="utf-8")
            summary["drafts_annotated"] += 1

    out = run_path / "corrections-applied.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="apply-corrections.py",
        description=(
            "Inject prior operator corrections back into a run's drafts. Run this "
            "after drafts are produced and before approval so each draft carries "
            "what past runs learned."
        ),
    )
    p.add_argument(
        "run_dir",
        help="The run/workspace dir whose drafts/ should be annotated.",
    )
    p.add_argument(
        "--corpus",
        default=None,
        help=(
            "Corrections corpus dir. Defaults to env KIT_CORRECTIONS_DIR, else "
            "repo-root corrections/."
        ),
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    run_dir = pathlib.Path(args.run_dir)
    if not run_dir.is_dir():
        print(f"error: run dir not found: {run_dir}", file=sys.stderr)
        return 2
    corpus = resolve_corpus(args.corpus)
    summary = apply_to_run(run_dir, corpus)
    print(
        f"applied corrections: {summary['drafts_annotated']} draft(s) annotated, "
        f"{summary['corrections_matched']} correction(s) matched"
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
