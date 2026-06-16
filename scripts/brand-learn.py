#!/usr/bin/env python3
"""Brand-learning front door for the autopilot: turn a real brand into the
comment-quality fuel the drafter and the pre-post gate consume.

This script does NOT call any LLM or API itself. It has two modes.

1. --from-json <file> --out <path>
   Load a brand-knowledge dict from JSON, validate it against the
   BrandKnowledge schema, and write a clean `brand-knowledge.json`. On
   validation failure it prints the issues to stderr and exits 2. This is the
   path tests and manual authoring use.

2. default (extraction-prompt) mode
   --brand <name> --website <url> [--pages u1,u2] [--out path]
   Fetch the homepage plus any --pages with stdlib urllib (short timeout,
   bounded text), then PRINT a structured extraction payload {prompt, schema,
   out_path} that instructs an agent (Claude / Codex) to fill the
   BrandKnowledge schema from the fetched text. This script never fabricates
   knowledge; the agent fills it and writes the file via --from-json.

   Use your agent or LLM workflow to do the actual reading and filling. The
   workflow should extract positioning, differentiators, competitor notes, and
   evidence URLs from the fetched source text.

`merge_into_profile(knowledge)` maps a BrandKnowledge onto the legacy
`brands/<brand>/profile.json` fields the runner (`scripts/run-kit.py`) already
reads, so the existing drafter and QA consume brand-knowledge with no change to
run-kit.py. The produced dict is built to pass the runner's own
`validate_config` (no bracket placeholders, non-empty approved_claims,
brand-naming disclosure, one_real_account policy).

Stdlib only. Importable and runnable as a CLI. Does NOT post to Reddit and does
NOT modify scripts/run-kit.py.
"""
import argparse
import importlib.util
import json
import pathlib
import re
import sys
from urllib.request import Request, urlopen


def _load_brand_knowledge():
    """Load autopilot/brand_knowledge.py by path (package import not assumed)."""
    path = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "brand_knowledge.py"
    spec = importlib.util.spec_from_file_location("brand_knowledge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_bk = _load_brand_knowledge()
BrandKnowledge = _bk.BrandKnowledge


# Default buyer-intent keyword templates the runner expands. Kept here so a
# merged profile always carries a non-empty keywords list (validate_config
# requires it) without the legacy profile author having to retype them.
DEFAULT_KEYWORDS = [
    "best [category] tool",
    "[competitor] alternative",
    "how to [problem]",
    "[category] software for [buyer]",
    "tool to [job_to_be_done]",
]

# A compact human-readable description of the schema the agent must fill.
SCHEMA_DESCRIPTION = {
    "brand": "str",
    "website": "str (full https URL)",
    "category": "str (product category noun)",
    "positioning": "str (one-line positioning, no hype)",
    "icp": ["str (who buys this, e.g. 'SaaS founder or growth operator')"],
    "jobs_to_be_done": ["str (the job the buyer hires the product for)"],
    "differentiators": [{"claim": "str", "evidence_url": "str (a page that backs the claim)"}],
    "honest_limitations": ["str (what it does NOT do; used for credible comments)"],
    "pricing": "str",
    "competitors": [
        {
            "name": "str",
            "positioning": "str",
            "where_we_win": "str (honest)",
            "where_we_lose": "str (honest, this is the credibility lever)",
        }
    ],
    "voice_notes": "str (how the brand talks)",
    "approved_claims": ["str (claims an operator may make in a comment)"],
    "forbidden_claims": ["str (claims that must never appear)"],
    "disclosure_line": "str (must name the brand, e.g. 'Full disclosure: I build X.')",
    "sources": ["str (URLs the knowledge was drawn from)"],
}


def fetch_text(url, timeout=6, limit=6000):
    """Fetch a page and return a rough text approximation, bounded to `limit`.

    Stdlib only. Strips tags/scripts/styles and collapses whitespace. Raises on
    fetch failure so the caller can note the skipped page.
    """
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (brand-learn)"})
    with urlopen(req, timeout=timeout) as response:
        raw = response.read(limit * 8).decode("utf-8", errors="replace")
    # Drop script/style blocks, then all tags.
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"(?s)<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def build_extraction_payload(brand, website, pages=None, out_path=None):
    """Assemble the {prompt, schema, out_path, fetched} payload for the agent.

    Mirrors the spirit of the kit's `--judge subagent` payload pattern: this
    code gathers the inputs and frames the task; an external agent does the
    judgment (here, the reading and schema-filling).
    """
    pages = pages or []
    out_path = out_path or f"brands/{re.sub(r'[^a-z0-9]+', '-', brand.lower()).strip('-')}/brand-knowledge.json"
    fetched = []
    targets = [website] + [p for p in pages if p]
    for url in targets:
        try:
            text = fetch_text(url)
            fetched.append({"url": url, "text": text})
        except Exception as exc:  # noqa: BLE001 - any fetch failure is non-fatal
            fetched.append({"url": url, "text": "", "note": f"fetch failed, skipped: {exc}"})

    prompt = (
        f"You are extracting brand knowledge for {brand} ({website}) so an operator "
        "can write genuinely useful, honest Reddit comments.\n\n"
        "Read the fetched page text below and fill the BrandKnowledge JSON schema. "
        "Do NOT fabricate. If a field is unknown, leave it empty or omit it. Be "
        "specific and honest, especially competitors[].where_we_lose and "
        "honest_limitations: those are what make a comment credible. Every "
        "differentiator needs an evidence_url that actually backs the claim. The "
        "disclosure_line must name the brand.\n\n"
        "Use your agent or LLM workflow to fill this extraction from the source text.\n\n"
        f"Write the result to {out_path} via:\n"
        f"  python3 scripts/brand-learn.py --from-json <your.json> --out {out_path}\n\n"
        "Fetched page text follows.\n"
    )

    return {
        "prompt": prompt,
        "schema": json.dumps(SCHEMA_DESCRIPTION, ensure_ascii=False, indent=2),
        "out_path": out_path,
        "fetched": fetched,
    }


def _as_knowledge_dict(knowledge):
    if isinstance(knowledge, BrandKnowledge):
        return knowledge.to_dict()
    if hasattr(knowledge, "to_dict"):
        return knowledge.to_dict()
    return dict(knowledge or {})


def merge_into_profile(knowledge):
    """Map a BrandKnowledge (dict or object) onto the legacy runner profile.

    The result is built to pass run-kit.py's validate_config: required fields
    populated, no bracket/placeholder values, non-empty approved_claims, a
    brand-naming affiliation_disclosure, and operator_account_policy set to
    one_real_account. setup_status is 'ready' only when the source knowledge
    validates clean; otherwise it is 'needs_human_edit' so the runner refuses
    to proceed.
    """
    k = _as_knowledge_dict(knowledge)
    obj = BrandKnowledge.from_dict(k)

    brand = str(k.get("brand", "")).strip()
    category = str(k.get("category", "")).strip()
    positioning = str(k.get("positioning", "")).strip()
    icp = [str(x).strip() for x in (k.get("icp") or []) if str(x).strip()]
    jtbd = [str(x).strip() for x in (k.get("jobs_to_be_done") or []) if str(x).strip()]
    competitors = [str(c.get("name", "")).strip() for c in (k.get("competitors") or []) if c.get("name")]
    differentiators = [str(d.get("claim", "")).strip() for d in (k.get("differentiators") or []) if d.get("claim")]
    approved_claims = [str(c).strip() for c in (k.get("approved_claims") or []) if str(c).strip()]
    forbidden_claims = [str(c).strip() for c in (k.get("forbidden_claims") or []) if str(c).strip()]
    disclosure = str(k.get("disclosure_line", "")).strip()

    buyer_phrase = icp[0] if icp else "operator evaluating tools"
    job_to_be_done = jtbd[0] if jtbd else (positioning or "choose the right tool")
    # problem_phrase: prefer a stated job, then positioning. Strip a trailing period.
    problem_phrase = (jtbd[0] if jtbd else positioning) or "finding the right tool without relying on vendor claims"
    problem_phrase = problem_phrase.rstrip(".")

    # Disclosure must name the brand for validate_config; synthesize if missing.
    if brand and brand.lower() not in disclosure.lower():
        disclosure = f"Full disclosure: I work on {brand}." if not disclosure else f"{disclosure} (I work on {brand}.)"

    profile = {
        "brand": brand,
        "website": str(k.get("website", "")).strip(),
        "category_noun": category,
        "category": category,
        "positioning": positioning,
        "relationship_type": "builder",
        "operator_identity": f"{brand} founder/operator" if brand else "",
        "operator_account_policy": "one_real_account",
        "affiliation_disclosure": disclosure,
        "buyer_phrase": buyer_phrase,
        "buyer": buyer_phrase,
        "problem_phrase": problem_phrase,
        "problem": problem_phrase,
        "job_to_be_done": job_to_be_done,
        "differentiators": differentiators,
        "competitors": competitors,
        "approved_claims": approved_claims,
        "forbidden_claims": forbidden_claims,
        "regulated_category": False,
        "claim_review_required": False,
        "required_disclaimers": [],
        "brand_safety_notes": "Disclose affiliation. Do not overclaim AI visibility outcomes.",
        "keywords": list(DEFAULT_KEYWORDS),
        "posting": {
            "days": 30,
            "comments_per_day": 1,
            "max_comments_per_week": 5,
            "min_hours_between_comments": 24,
            "timezone": "America/Chicago",
            "require_human_approval": True,
            "max_removal_rate_before_pause": 0.2,
        },
        "search": {
            "provider_order": ["duckduckgo", "manual"],
            "results_per_query": 5,
            "max_queries": 5,
            "pause_seconds": 1.0,
            "timeout_seconds": 5,
        },
        "setup_status": "ready" if not obj.validate() else "needs_human_edit",
    }
    return profile


def _cmd_from_json(args):
    src = pathlib.Path(args.from_json)
    if not src.exists():
        print(f"error: --from-json file not found: {src}", file=sys.stderr)
        return 2
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON in {src}: {exc}", file=sys.stderr)
        return 2
    knowledge = BrandKnowledge.from_dict(data)
    issues = knowledge.validate()
    if issues:
        print("error: brand-knowledge failed validation:", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 2
    out = pathlib.Path(args.out) if args.out else (
        pathlib.Path(__file__).resolve().parent.parent
        / "brands"
        / re.sub(r"[^a-z0-9]+", "-", knowledge.brand.lower()).strip("-")
        / "brand-knowledge.json"
    )
    knowledge.save(out)
    print(f"wrote brand-knowledge: {out}")
    return 0


def _cmd_extract(args):
    if not args.brand or not args.website:
        print("error: extraction mode requires --brand and --website", file=sys.stderr)
        return 2
    pages = [p.strip() for p in (args.pages or "").split(",") if p.strip()]
    payload = build_extraction_payload(
        brand=args.brand,
        website=args.website,
        pages=pages,
        out_path=args.out,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def build_parser():
    p = argparse.ArgumentParser(
        prog="brand-learn.py",
        description=(
            "Brand-learning front door. --from-json writes a validated "
            "brand-knowledge.json; default mode emits an agent extraction "
            "payload. Does not call any LLM itself and does not post."
        ),
    )
    p.add_argument("--from-json", default="", help="Write a brand-knowledge.json from this JSON dict.")
    p.add_argument("--brand", default="", help="Brand name (extraction mode).")
    p.add_argument("--website", default="", help="Brand homepage URL (extraction mode).")
    p.add_argument("--pages", default="", help="Comma-separated extra URLs to fetch.")
    p.add_argument("--out", default="", help="Output path for the knowledge file.")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.from_json:
        return _cmd_from_json(args)
    return _cmd_extract(args)


if __name__ == "__main__":
    raise SystemExit(main())
