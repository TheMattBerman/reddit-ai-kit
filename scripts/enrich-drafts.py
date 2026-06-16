#!/usr/bin/env python3
"""Enrich a run's drafts with the brand's real knowledge.

After a run produces `drafts/*.md` (machine briefs), this script appends a
"## Brand Knowledge" section to each draft carrying the material a human or
finishing agent needs to write a genuinely useful, honest comment: the real
differentiators (claim + evidence_url), the honest where-we-lose comparison
against named competitors, and the approved claim lanes. So whoever finishes
the comment is working from the brand's actual positioning, not a guess.

Additive, like scripts/apply-corrections.py. It does NOT post to Reddit and
does NOT modify scripts/run-kit.py. Idempotent: a draft that already carries
the section is left unchanged. Importable (`enrich_run`) and runnable as a CLI.
Stdlib only.
"""
import argparse
import importlib.util
import json
import pathlib
import sys


KNOWLEDGE_HEADER = "## Brand Knowledge"


def _load_brand_knowledge():
    path = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "brand_knowledge.py"
    spec = importlib.util.spec_from_file_location("brand_knowledge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_bk = _load_brand_knowledge()
BrandKnowledge = _bk.BrandKnowledge


def _as_dict(knowledge):
    if hasattr(knowledge, "to_dict"):
        return knowledge.to_dict()
    return dict(knowledge or {})


def render_section(knowledge):
    """Render the Brand Knowledge markdown section from a knowledge dict."""
    k = _as_dict(knowledge)
    brand = k.get("brand", "the brand")
    lines = [
        KNOWLEDGE_HEADER,
        "",
        f"Real material for finishing this comment about {brand}. Use it to be "
        "specific and honest. Do not claim anything not listed here.",
        "",
    ]

    diffs = k.get("differentiators") or []
    if diffs:
        lines.append("### What actually makes it different (with evidence)")
        lines.append("")
        for d in diffs:
            if isinstance(d, dict):
                claim = str(d.get("claim", "")).strip()
                url = str(d.get("evidence_url", "")).strip()
            else:
                claim, url = str(d).strip(), ""
            if not claim:
                continue
            suffix = f" (evidence: {url})" if url else ""
            lines.append(f"- {claim}{suffix}")
        lines.append("")

    comps = k.get("competitors") or []
    honest_comps = [c for c in comps if isinstance(c, dict) and (c.get("where_we_lose") or c.get("where_we_win"))]
    if honest_comps:
        lines.append("### Honest comparison (where it wins and loses)")
        lines.append("")
        for c in honest_comps:
            name = str(c.get("name", "")).strip() or "competitor"
            win = str(c.get("where_we_win", "")).strip()
            lose = str(c.get("where_we_lose", "")).strip()
            bits = []
            if win:
                bits.append(f"we win on {win}")
            if lose:
                bits.append(f"they win on {lose}")
            detail = "; ".join(bits) if bits else "compare honestly"
            lines.append(f"- vs {name}: {detail}.")
        lines.append("")

    limits = k.get("honest_limitations") or []
    if limits:
        lines.append("### Honest limitations to admit")
        lines.append("")
        for lim in limits:
            lines.append(f"- {str(lim).strip()}")
        lines.append("")

    approved = k.get("approved_claims") or []
    lines.append("### Approved claim lanes (say only these about the product)")
    lines.append("")
    if approved:
        for c in approved:
            lines.append(f"- {str(c).strip()}")
    else:
        lines.append("- No approved product claims entered yet. Do not make product claims.")
    lines.append("")

    forbidden = k.get("forbidden_claims") or []
    if forbidden:
        lines.append("### Never say (forbidden claims)")
        lines.append("")
        for c in forbidden:
            lines.append(f"- {str(c).strip()}")
        lines.append("")

    return "\n".join(lines).rstrip("\n") + "\n"


def enrich_run(run_dir, knowledge):
    """Append the Brand Knowledge section to each drafts/*.md (skip INDEX.md).

    Idempotent: drafts already carrying the header are left unchanged. Writes
    `brand-knowledge-applied.json` summarizing what was enriched. Returns the
    summary dict.
    """
    run_path = pathlib.Path(run_dir)
    drafts_dir = run_path / "drafts"
    section = render_section(knowledge)

    summary = {"drafts_enriched": 0, "drafts_seen": 0, "files": []}

    if drafts_dir.is_dir():
        for draft in sorted(drafts_dir.glob("*.md")):
            if draft.name == "INDEX.md":
                continue
            summary["drafts_seen"] += 1
            text = draft.read_text(encoding="utf-8")
            if KNOWLEDGE_HEADER in text:
                continue
            new_text = text.rstrip("\n") + "\n\n" + section
            draft.write_text(new_text, encoding="utf-8")
            summary["drafts_enriched"] += 1
            summary["files"].append(draft.name)

    out = run_path / "brand-knowledge-applied.json"
    if run_path.is_dir():
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def _resolve_knowledge(args):
    if args.knowledge:
        return BrandKnowledge.load(args.knowledge).to_dict()
    # Default: brands/<brand>/brand-knowledge.json next to the run dir.
    # run-dir layout is brands/<brand>/runs/<date>; the knowledge file lives at
    # brands/<brand>/brand-knowledge.json.
    run_path = pathlib.Path(args.run_dir).resolve()
    guess = run_path.parent.parent / "brand-knowledge.json"
    if guess.exists():
        return BrandKnowledge.load(guess).to_dict()
    raise SystemExit(
        f"No --knowledge given and no brand-knowledge.json found at {guess}. "
        "Run scripts/brand-learn.py first."
    )


def build_parser():
    p = argparse.ArgumentParser(
        prog="enrich-drafts.py",
        description=(
            "Append a Brand Knowledge section (real differentiators with "
            "evidence, honest competitor comparison, approved claim lanes) to "
            "each draft in a run so the human/agent finishing the comment has "
            "real material. Idempotent. Does not post."
        ),
    )
    p.add_argument("run_dir", help="The run/workspace dir whose drafts/ to enrich.")
    p.add_argument(
        "--knowledge",
        default="",
        help="Path to brand-knowledge.json. Defaults to brands/<brand>/brand-knowledge.json.",
    )
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_dir = pathlib.Path(args.run_dir)
    if not run_dir.is_dir():
        print(f"error: run dir not found: {run_dir}", file=sys.stderr)
        return 2
    knowledge = _resolve_knowledge(args)
    summary = enrich_run(run_dir, knowledge)
    print(
        f"enriched drafts: {summary['drafts_enriched']} of {summary['drafts_seen']} draft(s)"
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
