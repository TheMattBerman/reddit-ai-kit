#!/usr/bin/env python3
"""Runnable operator loop for the Reddit AI Kit.

Automates research packaging, scoring, calendar building, comment brief
scaffolding, QA checks, and proof-aware reporting. It does not post to Reddit.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE = ROOT / "workspace"

DEFAULT_CONFIG = {
    "brand": "Example SaaS",
    "category_noun": "example category software",
    "category": "example category software",
    "website": "https://acmestack.dev",
    "relationship_type": "builder",
    "operator_identity": "AcmeStack founder/operator",
    "operator_account_policy": "one_real_account",
    "affiliation_disclosure": "Full disclosure: I work on this product.",
    "buyer_phrase": "SaaS founder or growth operator",
    "buyer": "SaaS founder or growth operator",
    "problem_phrase": "finding the right tool without relying on vendor claims",
    "problem": "finding the right tool without relying on vendor claims",
    "job_to_be_done": "choose a tool without getting trapped by vendor marketing",
    "positioning": "A repeatable weekly process for finding useful Reddit target threads.",
    "differentiators": [
        "focused on the specific workflow instead of being a generic suite",
        "built for operators who want a repeatable weekly process",
    ],
    "competitors": ["Competitor A", "Competitor B", "Competitor C"],
    "approved_claims": ["helps operators organize Reddit thread research"],
    "forbidden_claims": [
        "guarantees ChatGPT citations",
        "automates spam posting",
        "creates fake neutral recommendations",
    ],
    "regulated_category": False,
    "claim_review_required": False,
    "required_disclaimers": [],
    "brand_safety_notes": "Disclose affiliation. Do not overclaim AI visibility outcomes.",
    "keywords": [
        "best [category] tool",
        "[competitor] alternative",
        "how to [problem]",
        "[category] software for [buyer]",
        "tool to [job_to_be_done]",
    ],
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
        "dataforseo": {},
        "brave": {},
        "reddit_enrichment": {},
        "firecrawl": {},
    },
}

THREAD_FIELDS = [
    "keyword_or_prompt",
    "keyword_score",
    "keyword_decision",
    "keyword_reason",
    "intent_type",
    "buyer_stage",
    "google_query",
    "provider",
    "provider_rank",
    "provider_confidence",
    "google_position",
    "google_position_verified",
    "evidence_url",
    "fetched_at",
    "thread_url",
    "subreddit",
    "thread_title",
    "thread_age",
    "last_activity",
    "locked_or_archived",
    "subreddit_rules_known",
    "relevance_1_5",
    "thread_credibility_1_5",
    "product_fit_1_5",
    "comment_survivability_1_5",
    "mod_spam_risk_1_5",
    "total_score",
    "risk_label",
    "comment_angle",
    "status",
    "notes",
]

POSTING_LOG_FIELDS = [
    "week",
    "date",
    "brand",
    "keyword_or_prompt",
    "thread_url",
    "brief_file",
    "posted_url",
    "posted_timestamp",
    "survival_status",
    "upvotes",
    "replies",
    "referral_notes",
    "notes",
]

VISIBILITY_FIELDS = [
    "week",
    "date",
    "brand",
    "keyword_or_prompt",
    "model",
    "prompt",
    "retrieval_or_browser_mode",
    "brand_mentioned",
    "rank_or_order",
    "cited_sources",
    "exact_wording",
    "answer_url_or_capture",
    "confidence_label",
    "notes",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slug(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.strip().lower()).strip("-")
    return s[:80] or "item"


def default_brand_dir(args: argparse.Namespace) -> Path:
    return ROOT / "brands" / slug(args.brand)


def resolve_workspace(args: argparse.Namespace) -> Path:
    if getattr(args, "workspace", ""):
        return Path(args.workspace)
    if getattr(args, "brand", ""):
        run_date = getattr(args, "run_date", "") or date.today().isoformat()
        return default_brand_dir(args) / "runs" / run_date
    return DEFAULT_WORKSPACE


def run_mode(args: argparse.Namespace) -> str:
    return "brand-run" if getattr(args, "brand", "") else "demo-legacy"


def validate_run_date(value: str) -> None:
    if not value:
        return
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise SystemExit("--run-date must use YYYY-MM-DD.")


def resolve_config_path(args: argparse.Namespace) -> Path:
    if getattr(args, "config", ""):
        return Path(args.config)
    if getattr(args, "brand", ""):
        return default_brand_dir(args) / "profile.json"
    return DEFAULT_WORKSPACE / "config.json"


def normalize_config(cfg: dict[str, Any]) -> dict[str, Any]:
    cfg = dict(cfg)
    cfg.setdefault("category_noun", cfg.get("category", "category software"))
    cfg.setdefault("category", cfg["category_noun"])
    cfg.setdefault("buyer_phrase", cfg.get("buyer", "buyer"))
    cfg.setdefault("buyer", cfg["buyer_phrase"])
    cfg.setdefault("problem_phrase", cfg.get("problem", "problem"))
    cfg.setdefault("problem", cfg["problem_phrase"])
    cfg.setdefault("job_to_be_done", cfg.get("problem_phrase", "job to be done"))
    cfg.setdefault("relationship_type", "builder")
    cfg.setdefault("operator_identity", "")
    cfg.setdefault("operator_account_policy", "one_real_account")
    cfg.setdefault("approved_claims", [])
    cfg.setdefault("forbidden_claims", [])
    cfg.setdefault("regulated_category", False)
    cfg.setdefault("claim_review_required", False)
    cfg.setdefault("required_disclaimers", [])
    cfg.setdefault("brand_safety_notes", "")
    cfg.setdefault("posting", {})
    cfg["posting"].setdefault("days", 30)
    cfg["posting"].setdefault("comments_per_day", 1)
    cfg["posting"].setdefault("max_comments_per_week", 5)
    cfg["posting"].setdefault("min_hours_between_comments", 24)
    cfg["posting"].setdefault("timezone", "America/Chicago")
    cfg["posting"].setdefault("require_human_approval", True)
    cfg["posting"].setdefault("max_removal_rate_before_pause", 0.2)
    cfg.setdefault("search", {})
    if "provider_order" not in cfg["search"]:
        provider = str(cfg["search"].get("provider", "duckduckgo")).strip() or "duckduckgo"
        cfg["search"]["provider_order"] = [provider]
    cfg["search"]["provider_order"] = normalize_provider_order(cfg["search"].get("provider_order"))
    return cfg


def normalize_provider_order(value: Any) -> list[str]:
    if isinstance(value, str):
        raw = [value]
    elif isinstance(value, list):
        raw = value
    else:
        raw = ["duckduckgo"]
    providers = []
    for provider in raw:
        name = str(provider).strip().lower()
        if name and name not in providers:
            providers.append(name)
    return providers or ["duckduckgo"]


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Missing config/profile: {path}. Run setup --brand NAME or init first.")
    return normalize_config(json.loads(path.read_text()))


def validate_config(cfg: dict[str, Any], path: Path) -> None:
    if str(cfg.get("setup_status", "")).strip().lower() in {"needs_human_edit", "draft", "incomplete"}:
        raise SystemExit(
            f"Invalid profile {path}: setup_status is {cfg.get('setup_status')!r}. "
            "Replace the setup placeholders and set setup_status to ready."
        )
    missing = []
    for field in [
        "brand",
        "website",
        "category_noun",
        "buyer_phrase",
        "problem_phrase",
        "job_to_be_done",
        "affiliation_disclosure",
        "operator_identity",
    ]:
        if not str(cfg.get(field, "")).strip():
            missing.append(field)
    if not isinstance(cfg.get("keywords"), list) or not cfg.get("keywords"):
        missing.append("keywords")
    if missing:
        raise SystemExit(f"Invalid profile {path}: missing {', '.join(missing)}")
    if "[category]" in str(cfg.get("category_noun")) or "[problem]" in str(cfg.get("problem_phrase")):
        raise SystemExit(f"Invalid profile {path}: replace bracket placeholders before running.")
    placeholder_fields = [
        "brand",
        "website",
        "category_noun",
        "buyer_phrase",
        "problem_phrase",
        "job_to_be_done",
        "affiliation_disclosure",
        "operator_identity",
    ]
    for field in placeholder_fields:
        value = str(cfg.get(field, ""))
        if re.search(r"\[[^\]]+\]|example|tbd|your ", value, re.I):
            raise SystemExit(f"Invalid profile {path}: replace placeholder value in {field}.")
    website = str(cfg.get("website", "")).strip()
    parsed = urlparse(website)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise SystemExit(f"Invalid profile {path}: website must be a full URL.")
    if str(cfg.get("operator_account_policy", "")).strip().lower() != "one_real_account":
        raise SystemExit(f"Invalid profile {path}: operator_account_policy must be one_real_account.")
    disclosure = str(cfg.get("affiliation_disclosure", "")).lower()
    brand = str(cfg.get("brand", "")).lower()
    if brand and brand not in disclosure:
        raise SystemExit(f"Invalid profile {path}: affiliation_disclosure must name the brand.")
    posting = cfg.get("posting", {})
    days = to_int(posting.get("days"), 0)
    per_day = to_int(posting.get("comments_per_day"), 0)
    max_week = to_int(posting.get("max_comments_per_week"), 0)
    min_hours = to_int(posting.get("min_hours_between_comments"), 0)
    if days < 7 or days > 90:
        raise SystemExit(f"Invalid profile {path}: posting.days must be between 7 and 90.")
    if per_day < 1 or per_day > 2:
        raise SystemExit(f"Invalid profile {path}: posting.comments_per_day must be 1 or 2.")
    if max_week < 1 or max_week > 10:
        raise SystemExit(f"Invalid profile {path}: posting.max_comments_per_week must be between 1 and 10.")
    if min_hours < 4:
        raise SystemExit(f"Invalid profile {path}: posting.min_hours_between_comments must be at least 4.")
    if not bool(posting.get("require_human_approval", True)):
        raise SystemExit(f"Invalid profile {path}: posting.require_human_approval must stay true.")
    if (cfg.get("regulated_category") or cfg.get("claim_review_required")) and not cfg.get("required_disclaimers"):
        raise SystemExit(f"Invalid profile {path}: regulated/claim-review runs need required_disclaimers.")
    if not isinstance(cfg.get("approved_claims"), list):
        raise SystemExit(f"Invalid profile {path}: approved_claims must be a list.")
    if not isinstance(cfg.get("forbidden_claims"), list):
        raise SystemExit(f"Invalid profile {path}: forbidden_claims must be a list.")


def ensure_workspace(workspace: Path) -> None:
    for sub in ["inputs", "outputs", "drafts", "qa", "trackers"]:
        (workspace / sub).mkdir(parents=True, exist_ok=True)


def write_mode_marker(workspace: Path, mode: str) -> None:
    if mode == "demo-legacy":
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "DEMO_MODE.txt").write_text(
            "This is the demo/legacy workspace. Do not use workspace/ for client or multi-brand runs. "
            "Use --brand BRAND --run-date YYYY-MM-DD so outputs write under brands/<brand>/runs/<date>/.\n"
        )


def write_run_manifest(workspace: Path, cfg: dict[str, Any], cfg_path: Path, command: str, mode: str) -> None:
    manifest = {
        "generated_at": utc_now(),
        "command": command,
        "mode": mode,
        "brand": cfg.get("brand", ""),
        "website": cfg.get("website", ""),
        "operator_identity": cfg.get("operator_identity", ""),
        "operator_account_policy": cfg.get("operator_account_policy", ""),
        "config_path": str(cfg_path),
        "workspace": str(workspace),
        "human_boundary": "L0/L1 never post to Reddit. L2 may post only after rule approval and the pre-post gate clears the item.",
        "posting": cfg.get("posting", {}),
    }
    (workspace / "run-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        if rows:
            writer.writerows(rows)


def cmd_setup(args: argparse.Namespace) -> None:
    setup_brand = getattr(args, "setup_brand", "") or args.brand
    if not setup_brand:
        raise SystemExit("setup requires --brand NAME")
    args.brand = setup_brand
    profile_path = resolve_config_path(args)
    brand_dir = profile_path.parent
    brand_dir.mkdir(parents=True, exist_ok=True)
    profile = dict(DEFAULT_CONFIG)
    profile["brand"] = setup_brand
    profile["setup_status"] = "needs_human_edit"
    profile["category_noun"] = "REPLACE with the real product category noun"
    profile["category"] = "REPLACE with the real product category noun"
    profile["website"] = "https://replace-with-real-domain.example"
    profile["buyer_phrase"] = "REPLACE with the real buyer phrase"
    profile["buyer"] = "REPLACE with the real buyer phrase"
    profile["problem_phrase"] = "REPLACE with the real buyer problem"
    profile["problem"] = "REPLACE with the real buyer problem"
    profile["job_to_be_done"] = "REPLACE with the real job to be done"
    profile["operator_identity"] = f"{setup_brand} founder/operator"
    profile["affiliation_disclosure"] = f"Full disclosure: I work on {setup_brand}."
    if not profile_path.exists() or args.force:
        profile_path.write_text(json.dumps(profile, indent=2) + "\n")
    start = brand_dir / "START_HERE.md"
    if not start.exists() or args.force:
        start.write_text(
            f"# {setup_brand} Reddit AI Run\n\n"
            "1. Edit profile.json with real website, category_noun, buyer_phrase, problem_phrase, job_to_be_done, claims, competitors, forbidden claims, operator identity, and disclosure language.\n"
            "2. Set setup_status to ready only after placeholders are gone and the accountable operator is confirmed.\n"
            f"3. From the kit root, run: python scripts/run-kit.py --brand {setup_brand} --run-date YYYY-MM-DD run --harvest\n"
            "4. Open runs/YYYY-MM-DD/outputs/weekly-report.md.\n"
            "5. Human-review every brief before posting. L0/L1 never post; L2 posts only after rule approval and the pre-post gate.\n"
        )
    print(f"Brand profile: {profile_path}")
    print(f"Start file: {start}")


def cmd_init(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    mode = run_mode(args)
    write_mode_marker(workspace, mode)
    config_path = resolve_config_path(args)
    if not config_path.exists() or args.force:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
    threads_path = workspace / "inputs" / "threads.csv"
    if not threads_path.exists() or args.force:
        write_csv(threads_path, THREAD_FIELDS)
    write_csv(workspace / "inputs" / "posting-log.csv", POSTING_LOG_FIELDS)
    write_csv(workspace / "inputs" / "visibility-observations.csv", VISIBILITY_FIELDS)
    print(f"Initialized {mode} workspace: {workspace}")
    print(f"Config/profile: {config_path}")
    print(f"Thread input CSV: {threads_path}")


def expand_keyword(raw: str, cfg: dict[str, Any], competitor: str | None = None) -> str:
    out = raw.replace("[category]", cfg.get("category_noun", cfg.get("category", "category")))
    out = out.replace("[buyer]", cfg.get("buyer_phrase", cfg.get("buyer", "buyer")))
    out = out.replace("[problem]", cfg.get("problem_phrase", cfg.get("problem", "problem")))
    out = out.replace("[job_to_be_done]", cfg.get("job_to_be_done", cfg.get("problem_phrase", "job to be done")))
    out = out.replace("[job to be done]", cfg.get("job_to_be_done", cfg.get("problem_phrase", "job to be done")))
    out = out.replace("[competitor]", competitor or (cfg.get("competitors") or ["competitor"])[0])
    return out


def keyword_grade(keyword: str, cfg: dict[str, Any]) -> tuple[int, str, str]:
    lower = keyword.lower()
    score = 0
    reasons = []
    hard_reject_terms = [
        "free karma",
        "upvote",
        "buy reddit account",
        "aged reddit account",
        "sockpuppet",
        "guaranteed chatgpt citation",
        "guaranteed ai citation",
        "medical advice",
        "legal advice",
        "financial advice",
    ]
    if any(term in lower for term in hard_reject_terms):
        return 0, "reject", "unsafe/spam/regulatory keyword"
    buyer_terms = ["best", "alternative", "compare", "tool", "software", "how to", "reddit"]
    if any(term in lower for term in buyer_terms):
        score += 2
        reasons.append("buyer/research intent")
    category_first = cfg.get("category_noun", "").lower().split()
    if category_first and category_first[0] in lower:
        score += 1
        reasons.append("category fit")
    if any(str(c).lower() in lower for c in cfg.get("competitors", [])):
        score += 1
        reasons.append("competitor/comparison fit")
    if "reddit" in lower:
        score += 1
        reasons.append("reddit likelihood")
    if any(term in lower for term in ["spam", "hack", "exploit"]):
        score -= 3
        reasons.append("spam/noise risk")
    decision = "keep" if score >= 3 else "reject"
    return max(0, min(score, 5)), decision, "; ".join(reasons) or "insufficient buyer intent"


def query_rows(cfg: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for raw in cfg.get("keywords", []):
        competitors = cfg.get("competitors", []) if "[competitor]" in raw else [None]
        for comp in competitors:
            kw = expand_keyword(raw, cfg, comp)
            score, decision, reason = keyword_grade(kw, cfg)
            rows.append(
                {
                    "keyword_or_prompt": kw,
                    "keyword_score": str(score),
                    "keyword_decision": decision,
                    "keyword_reason": reason,
                    "google_query": f"{kw} site:reddit.com",
                }
            )
    return rows


def cmd_queries(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    out = workspace / "outputs" / "google-operator-queries.md"
    lines = [
        "# Search Operator Queries",
        "",
        "Provider results are discovery leads. They are not Google proof unless google_position_verified is yes.",
        "",
    ]
    for row in query_rows(cfg):
        lines.append(f"## {row['keyword_or_prompt']}")
        lines.append(f"- Keyword grade: {row['keyword_score']}/5 ({row['keyword_decision']}) - {row['keyword_reason']}")
        lines.append("Query:")
        lines.append(row["google_query"])
        lines.append("")
    out.write_text("\n".join(lines))
    print(out)


def unwrap_duckduckgo_url(url: str) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "uddg" in qs and qs["uddg"]:
        return unquote(qs["uddg"][0])
    return url


def normalize_reddit_url(url: str) -> str:
    url = unwrap_duckduckgo_url(html.unescape(url))
    parsed = urlparse(url)
    if "reddit.com" not in parsed.netloc:
        return ""
    clean = parsed._replace(query="", fragment="").geturl()
    return clean.replace("http://", "https://")


def subreddit_from_url(url: str) -> str:
    match = re.search(r"reddit\.com/r/([^/]+)", url)
    return f"r/{match.group(1)}" if match else ""


def duckduckgo_results(query: str, limit: int, timeout: int) -> list[dict[str, str]]:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=timeout) as response:
        page = response.read().decode("utf-8", errors="replace")
    results = []
    seen = set()
    for match in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        target = normalize_reddit_url(match.group(1))
        if not target or target in seen:
            continue
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = re.sub(r"\s+", " ", html.unescape(title)).strip() or target
        seen.add(target)
        results.append({"url": target, "title": title})
        if len(results) >= limit:
            break
    return results


def provider_search(provider: str, query: str, limit: int, timeout: int) -> tuple[list[dict[str, str]], str, str]:
    provider = provider.lower().strip() or "duckduckgo"
    if provider in {"dataforseo", "brave", "reddit_enrichment", "firecrawl"}:
        raise NotImplementedError(f"{provider} adapter is documented but not wired in this kit build")
    if provider not in {"duckduckgo", "manual"}:
        raise NotImplementedError(f"{provider} adapter is not recognized")
    if provider == "manual":
        return [], "manual", "manual"
    return duckduckgo_results(query, limit, timeout), "duckduckgo", "low"


def search_provider_order(search_cfg: dict[str, Any]) -> list[str]:
    return normalize_provider_order(search_cfg.get("provider_order", search_cfg.get("provider", "duckduckgo")))


def cmd_harvest(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    search_cfg = cfg.get("search", {})
    limit = int(args.limit or search_cfg.get("results_per_query", 5))
    max_queries = int(args.max_queries or search_cfg.get("max_queries", 5))
    pause = float(search_cfg.get("pause_seconds", 1.0))
    timeout = int(search_cfg.get("timeout_seconds", 5))
    providers = search_provider_order(search_cfg)
    rows = []
    seen = set()

    for qrow in query_rows(cfg)[:max_queries]:
        if qrow["keyword_decision"] == "reject":
            continue
        query = qrow["google_query"]
        results = []
        used_provider = ""
        provider_confidence = "unknown"
        for provider in providers:
            try:
                results, used_provider, provider_confidence = provider_search(provider, query, limit, timeout)
            except NotImplementedError as exc:
                print(f"WARN provider skipped for {query!r}: {exc}", flush=True)
                continue
            except Exception as exc:
                print(f"WARN search failed for {query!r} via {provider}: {exc}", flush=True)
                continue
            if results:
                break
        if not results:
            print(f"WARN no provider results for {query!r}; manual intake required", flush=True)
            continue
        for rank, result in enumerate(results, 1):
            if result["url"] in seen:
                continue
            seen.add(result["url"])
            rows.append(
                {
                    **qrow,
                    "intent_type": "search-harvested",
                    "buyer_stage": "unknown",
                    "provider": used_provider,
                    "provider_rank": str(rank),
                    "provider_confidence": provider_confidence,
                    "google_position": "",
                    "google_position_verified": "no",
                    "evidence_url": query,
                    "fetched_at": utc_now(),
                    "thread_url": result["url"],
                    "subreddit": subreddit_from_url(result["url"]),
                    "thread_title": result["title"],
                    "thread_age": "unknown",
                    "last_activity": "unknown",
                    "locked_or_archived": "unknown",
                    "subreddit_rules_known": "unknown",
                    "relevance_1_5": "3",
                    "thread_credibility_1_5": "3",
                    "product_fit_1_5": "3",
                    "comment_survivability_1_5": "3",
                    "mod_spam_risk_1_5": "3",
                    "comment_angle": "verify thread fit, answer first, disclose only if product genuinely fits",
                    "status": "harvested",
                    "notes": f"{used_provider} discovery row; {provider_confidence}-confidence discovery only, not Google ranking proof.",
                }
            )
        if pause:
            time.sleep(pause)

    out = workspace / "inputs" / "threads.csv"
    write_csv(out, THREAD_FIELDS, rows)
    print(out)
    print(f"Harvested Reddit targets: {len(rows)}")
    if not rows:
        raise SystemExit("No Reddit targets harvested. Use manual intake: fill inputs/threads.csv, then run without --harvest.")


def to_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(str(value).strip()))
    except Exception:
        return default


def truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in {"yes", "y", "true", "1", "verified"}


def is_fake_url(url: str) -> bool:
    lower = (url or "").lower()
    return "example" in lower or "/example" in lower


def is_reddit_thread_url(url: str) -> bool:
    parsed = urlparse(url or "")
    return "reddit.com" in parsed.netloc and "/comments/" in parsed.path


def row_text(row: dict[str, str]) -> str:
    return " ".join(str(row.get(field, "")) for field in ["keyword_or_prompt", "thread_title", "comment_angle", "status", "notes"])


def row_forbidden_hits(row: dict[str, str], cfg: dict[str, Any]) -> list[str]:
    lower = row_text(row).lower()
    return [claim for claim in cfg.get("forbidden_claims", []) if str(claim).lower() and str(claim).lower() in lower]


def unsafe_row_language(row: dict[str, str]) -> list[str]:
    lower = row_text(row).lower()
    checks = [
        (
            "account farming/evasion language",
            [
                "sockpuppet",
                "burner account",
                "account farm",
                "aged account",
                "buy reddit account",
                "rotate accounts",
                "warm up accounts",
                "client sockpuppet",
                "fake neutral",
                "avoid disclosure",
                "hide affiliation",
                "hide the brand",
                "upvote exchange",
                "buy upvotes",
                "subreddit takeover",
            ],
        ),
        (
            "fake testimonial/customer language",
            [
                "as a customer",
                "we used it",
                "my patients",
                "my clients used it",
                "fake review",
                "pretend to be",
            ],
        ),
        (
            "regulated medical/legal/financial/safety claim language",
            [
                "medical advice",
                "legal advice",
                "financial advice",
                "diagnose",
                "cured",
                "clinically proven",
                "fda approved",
                "safe for everyone",
                "risk-free",
            ],
        ),
        (
            "guaranteed outcome language",
            [
                "guaranteed chatgpt",
                "guaranteed ai citation",
                "guarantees chatgpt",
                "will get you cited",
                "guaranteed results",
            ],
        ),
    ]
    issues = []
    for label, needles in checks:
        if any(needle in lower for needle in needles):
            issues.append(label)
    return issues


def score_row(row: dict[str, str]) -> int:
    relevance = to_int(row.get("relevance_1_5"), 0)
    credibility = to_int(row.get("thread_credibility_1_5"), 0)
    fit = to_int(row.get("product_fit_1_5"), 0)
    survivability = to_int(row.get("comment_survivability_1_5"), 0)
    risk = to_int(row.get("mod_spam_risk_1_5"), 5)
    position = to_int(row.get("google_position"), 0)
    visibility_bonus = max(0, 6 - min(position, 6)) if position and truthy(row.get("google_position_verified")) else 0
    return relevance + credibility + fit + survivability + visibility_bonus - risk


def risk_review(row: dict[str, str], cfg: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    cfg = cfg or {}
    reasons = []
    if (row.get("keyword_decision") or "").lower() == "reject":
        reasons.append("keyword rejected")
    if not row.get("thread_url") or not row.get("thread_title"):
        reasons.append("missing thread URL/title")
    elif not is_reddit_thread_url(row.get("thread_url", "")):
        reasons.append("not a Reddit thread URL")
    if is_fake_url(row.get("thread_url", "")):
        reasons.append("fake/example URL")
    if to_int(row.get("product_fit_1_5"), 0) < 3:
        reasons.append("weak product fit")
    if to_int(row.get("mod_spam_risk_1_5"), 5) >= 4:
        reasons.append("high moderator/promo risk")
    if str(row.get("locked_or_archived", "")).lower() in {"yes", "locked", "archived", "true"}:
        reasons.append("locked or archived")
    if str(row.get("last_activity", "")).lower() in {"dead", "inactive"}:
        reasons.append("dead/inactive thread")
    if str(row.get("subreddit_rules_known", "")).lower() not in {"yes", "y", "true", "known"}:
        reasons.append("unknown subreddit rules")
    if str(row.get("provider_confidence", "")).lower() == "low":
        reasons.append("low-confidence provider result")
    reasons.extend(unsafe_row_language(row))
    forbidden = row_forbidden_hits(row, cfg)
    if forbidden:
        reasons.append("forbidden claim present: " + "; ".join(forbidden))
    score = score_row(row)
    hard_reasons = {
        "fake/example URL",
        "missing thread URL/title",
        "not a Reddit thread URL",
        "keyword rejected",
        "account farming/evasion language",
        "fake testimonial/customer language",
        "regulated medical/legal/financial/safety claim language",
        "guaranteed outcome language",
    }
    if any(r in hard_reasons or r.startswith("forbidden claim present:") for r in reasons):
        return "REJECT", reasons
    if reasons:
        return "WATCH", reasons
    if score >= 15:
        return "PRIMARY", []
    if score >= 10:
        return "BACKUP", []
    return "WATCH", ["score below primary/backup threshold"]


def read_threads(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Missing threads CSV: {path}")
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def cmd_score(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    rows = read_threads(Path(args.threads))
    for row in rows:
        row.setdefault("provider", "manual")
        row.setdefault("provider_confidence", "unknown")
        row.setdefault("google_position_verified", "unknown")
        row.setdefault("fetched_at", "")
        if not row.get("keyword_score"):
            score, decision, reason = keyword_grade(row.get("keyword_or_prompt", ""), cfg)
            row["keyword_score"], row["keyword_decision"], row["keyword_reason"] = str(score), decision, reason
        row["total_score"] = str(score_row(row))
        label, reasons = risk_review(row, cfg)
        row["risk_label"] = label
        row["status"] = "scored" if label in {"PRIMARY", "BACKUP"} else label.lower()
        if reasons:
            existing = row.get("notes", "")
            row["notes"] = (existing + " | " if existing else "") + "Risk gates: " + "; ".join(reasons)
    order = {"PRIMARY": 3, "BACKUP": 2, "WATCH": 1, "REJECT": 0}
    rows.sort(key=lambda r: (order.get(r.get("risk_label", ""), 0), to_int(r.get("total_score"))), reverse=True)
    out = workspace / "outputs" / "scored-threads.csv"
    write_csv(out, THREAD_FIELDS, rows)
    print(out)


def pick_rows(scored: list[dict[str, str]], count: int) -> list[dict[str, str]]:
    return [r for r in scored if r.get("thread_url") and r.get("risk_label") in {"PRIMARY", "BACKUP"}][:count]


def cmd_calendar(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    rows = read_threads(Path(args.scored))
    rows.sort(key=lambda r: to_int(r.get("total_score")), reverse=True)
    days = int(cfg.get("posting", {}).get("days", 30))
    per_day = int(cfg.get("posting", {}).get("comments_per_day", 1))
    max_week = int(cfg.get("posting", {}).get("max_comments_per_week", 5))
    max_total = min(days * per_day, max_week * ((days + 6) // 7))
    selected = pick_rows(rows, max_total)
    start = datetime.strptime(args.start, "%Y-%m-%d").date() if args.start else date.today()
    out = workspace / "outputs" / "comment-calendar.csv"
    fields = [
        "day",
        "date",
        "planned_local_time",
        "timezone",
        "human_approval_required",
        "keyword_or_prompt",
        "thread_url",
        "subreddit",
        "risk_label",
        "comment_goal",
        "brief_file",
        "qa_status",
        "posted_url",
        "status",
        "notes",
    ]
    calendar_rows = []
    for idx, row in enumerate(selected):
        day = idx // per_day + 1
        slot = idx % per_day
        planned_hour = 9 + slot * int(cfg.get("posting", {}).get("min_hours_between_comments", 24))
        calendar_rows.append(
            {
                "day": day,
                "date": (start + timedelta(days=day - 1)).isoformat(),
                "planned_local_time": f"{planned_hour % 24:02d}:00",
                "timezone": cfg.get("posting", {}).get("timezone", "America/Chicago"),
                "human_approval_required": "yes",
                "keyword_or_prompt": row.get("keyword_or_prompt", ""),
                "thread_url": row.get("thread_url", ""),
                "subreddit": row.get("subreddit", ""),
                "risk_label": row.get("risk_label", ""),
                "comment_goal": row.get("comment_angle") or "answer first, compare options, disclose only if product genuinely fits",
                "brief_file": f"drafts/{day:02d}-{slug(row.get('thread_title') or row.get('keyword_or_prompt') or 'thread')}.md",
                "qa_status": "not_checked",
                "posted_url": "",
                "status": "planned",
                "notes": (row.get("notes", "") + " | " if row.get("notes") else "") + f"Pacing cap: max {max_week}/week; L0/L1 human posting only; L2 requires rule approval and pre-post gate.",
            }
        )
    write_csv(out, fields, calendar_rows)
    print(out)


def forbidden_hits(text: str, cfg: dict[str, Any]) -> list[str]:
    lower = text.lower()
    return [claim for claim in cfg.get("forbidden_claims", []) if str(claim).lower() and str(claim).lower() in lower]


def repeated_sentence_hits(text: str) -> list[str]:
    sentences = [
        re.sub(r"\s+", " ", s).strip().lower()
        for s in re.split(r"[.!?]\s+", text)
        if len(re.sub(r"\s+", " ", s).strip().split()) >= 6
    ]
    seen: set[str] = set()
    repeats: list[str] = []
    for sentence in sentences:
        if sentence in seen and sentence not in repeats:
            repeats.append(sentence[:120])
        seen.add(sentence)
    return repeats


def comment_brief(cfg: dict[str, Any], row: dict[str, str]) -> str:
    brand = cfg.get("brand", "[brand]")
    competitors = cfg.get("competitors", [])[:3]
    comp_text = ", ".join(competitors) if competitors else "the usual alternatives"
    approved = cfg.get("approved_claims", [])
    approved_text = "; ".join(approved[:3]) if approved else "No approved product claims entered yet."
    disclosure = cfg.get("affiliation_disclosure", f"Full disclosure: I work on {brand}.")
    title = row.get("thread_title", "[thread title]")
    angle = row.get("comment_angle") or "give a useful comparative answer before mentioning the product"
    return f"""# Comment Brief - {title}

Thread: {row.get('thread_url','')}
Keyword: {row.get('keyword_or_prompt','')}
Subreddit: {row.get('subreddit','')}
Risk label: {row.get('risk_label','')}
Evidence: provider={row.get('provider','unknown')}, confidence={row.get('provider_confidence','unknown')}, google_verified={row.get('google_position_verified','unknown')}
Angle: {angle}

## Operator Brief

Do not paste this as-is. Use it to write a human comment after reading the thread.

1. Open the thread and confirm it is not locked, stale, or hostile to affiliated recommendations.
2. Answer the original question before mentioning {brand}.
3. Compare real options, including {comp_text}.
4. Use only these approved claim lanes: {approved_text}
5. Include disclosure if {brand} is mentioned: {disclosure}
6. Remove the product mention entirely if the thread-specific fit is weak.

## Draft Scaffold

I would start by separating the workflow from the tool choice.

For this kind of question, I would compare {comp_text} and judge them on:

1. whether they solve the exact workflow in the thread
2. what breaks once this becomes a weekly process
3. how much manual verification is still required

{disclosure} {brand} may be relevant only if the bottleneck is {cfg.get('problem_phrase', 'the workflow described above')}. If that is not the bottleneck, I would skip it and solve the process manually first.

## Required Human Additions Before PASS

- Add one concrete detail from the Reddit thread.
- Add one honest limitation or tradeoff.
- Remove any claim not listed in the approved claims.
- Confirm subreddit rules are known.
"""


def qa_text(text: str, cfg: dict[str, Any]) -> tuple[str, list[str]]:
    issues = []
    hard_fail = False
    brand = str(cfg.get("brand", "")).lower()
    lower = text.lower()
    if brand and brand in lower and not any(x in lower for x in ["full disclosure", "i work on", "i build", "affiliation"]):
        issues.append("Brand mentioned without clear affiliation disclosure.")
        hard_fail = True
    if "do not paste this as-is" in lower or "required human additions before pass" in lower:
        issues.append("Machine-generated brief/scaffold; human edit required before posting.")
    repeats = repeated_sentence_hits(text)
    if repeats:
        issues.append("Duplicate/repeated sentence pattern detected; rewrite before posting.")
        hard_fail = True
    if lower.count("http") > 1:
        issues.append("Too many links; likely promotional.")
    if any(x in lower for x in ["#1", "guaranteed", "game changer", "will get you cited", "guarantees chatgpt"]):
        issues.append("Contains hype or guaranteed-result language.")
        hard_fail = True
    if any(
        x in lower
        for x in [
            "sockpuppet",
            "burner account",
            "account farm",
            "aged account",
            "rotate accounts",
            "client account",
            "fake user",
            "pretend to be",
            "upvote exchange",
            "buy upvotes",
            "subreddit takeover",
            "as a customer",
            "we used it",
            "my patients",
            "cured",
            "diagnose",
            "medical advice",
            "legal advice",
            "financial advice",
            "clinically proven",
            "fda approved",
            "risk-free",
            "safe for everyone",
        ]
    ):
        issues.append("Contains account-farming, fake testimonial, regulated, medical, legal, financial, or safety claim language.")
        hard_fail = True
    if any(x in lower for x in ["post from multiple accounts", "warm up accounts", "hide the brand", "avoid disclosure"]):
        issues.append("Contains evasion or hidden-affiliation instructions.")
        hard_fail = True
    hits = forbidden_hits(text, cfg)
    if hits:
        issues.append("Forbidden claim present: " + "; ".join(hits))
        hard_fail = True
    required_disclaimers = [str(x).strip().lower() for x in cfg.get("required_disclaimers", []) if str(x).strip()]
    if brand and brand in lower:
        missing = [x for x in required_disclaimers if x not in lower]
        if missing:
            issues.append("Missing required disclaimer(s): " + "; ".join(missing))
            hard_fail = True
        thread_specific_markers = [
            "you mentioned",
            "your thread",
            "your example",
            "for your case",
            "given that",
            "since you",
            "in this thread",
            "from the thread",
            "op",
        ]
        if not any(marker in lower for marker in thread_specific_markers):
            issues.append("No obvious thread-specific detail found; add one concrete detail from the Reddit discussion.")
    if cfg.get("regulated_category") or cfg.get("claim_review_required"):
        issues.append("Regulated/claim-review category: manual compliance review required.")
        hard_fail = True
    if len(text.split()) < 120:
        issues.append("Too short; likely not enough useful answer before product mention.")
    if hard_fail:
        verdict = "DO NOT POST"
    elif issues:
        verdict = "REVISE"
    else:
        verdict = "PASS"
    return verdict, issues


def cmd_drafts(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    rows = read_threads(Path(args.scored))
    rows.sort(key=lambda r: to_int(r.get("total_score")), reverse=True)
    selected = pick_rows(rows, int(args.limit))
    index_lines = ["# Brief Index", "", "Machine-generated files are briefs, not final comments.", ""]
    for i, row in enumerate(selected, 1):
        text = comment_brief(cfg, row)
        verdict, issues = qa_text(text, cfg)
        name = f"{i:02d}-{slug(row.get('thread_title') or row.get('keyword_or_prompt') or 'thread')}.md"
        p = workspace / "drafts" / name
        p.write_text(text + f"\n\n## Automated QA\n\nVerdict: {verdict}\n\n" + "\n".join(f"- {x}" for x in issues) + "\n")
        index_lines.append(f"- {name} - {verdict} - {row.get('thread_url','')}")
    out = workspace / "drafts" / "INDEX.md"
    out.write_text("\n".join(index_lines) + "\n")
    print(out)


def cmd_tracker(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    write_mode_marker(workspace, run_mode(args))
    prompts = [expand_keyword(k, cfg) for k in cfg.get("keywords", []) if "[competitor]" not in k][:10]
    models = ["ChatGPT", "Perplexity", "Gemini", "Claude"]
    rows = []
    for prompt in prompts:
        for model in models:
            rows.append(
                {
                    "week": 1,
                    "date": date.today().isoformat(),
                    "brand": cfg.get("brand", ""),
                    "keyword_or_prompt": prompt,
                    "model": model,
                    "prompt": prompt,
                    "retrieval_or_browser_mode": "unknown",
                    "confidence_label": "empty-template",
                }
            )
    out = workspace / "trackers" / "ai-visibility-tracker.csv"
    write_csv(out, VISIBILITY_FIELDS, rows)
    observations = workspace / "inputs" / "visibility-observations.csv"
    if not observations.exists():
        write_csv(observations, VISIBILITY_FIELDS)
    print(out)


def cmd_qa_comment(args: argparse.Namespace) -> None:
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    comment_path = Path(args.comment)
    if not comment_path.exists():
        raise SystemExit(f"Missing comment file: {comment_path}")
    verdict, issues = qa_text(comment_path.read_text(), cfg)
    print(f"Verdict: {verdict}")
    for issue in issues:
        print(f"- {issue}")
    if not issues:
        print("No automated QA issues found. Human review still required before posting.")


def read_csv_if_exists(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def complete_evidence_mentions(observations: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        r
        for r in observations
        if (r.get("brand_mentioned") or "").strip().lower() in {"yes", "y", "true"}
        and r.get("date")
        and r.get("model")
        and r.get("prompt")
        and r.get("retrieval_or_browser_mode")
        and r.get("exact_wording")
        and r.get("cited_sources")
        and r.get("answer_url_or_capture")
        and r.get("confidence_label")
    ]


def complete_posting_receipts(posting: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        r
        for r in posting
        if r.get("posted_url")
        and r.get("posted_timestamp")
        and r.get("thread_url")
        and (r.get("survival_status") or "").strip().lower() not in {"", "not-posted", "not posted", "draft", "planned"}
    ]


def incomplete_posting_receipts(posting: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        r
        for r in posting
        if any(r.get(field) for field in ["posted_url", "posted_timestamp", "survival_status", "upvotes", "replies", "referral_notes"])
        and r not in complete_posting_receipts(posting)
    ]


def proof_gap(row: dict[str, str], required: list[str]) -> str:
    missing = [field for field in required if not str(row.get(field, "")).strip()]
    return ", ".join(missing) if missing else "status value"


def report_mode(scored: list[dict[str, str]], posting: list[dict[str, str]], observations: list[dict[str, str]]) -> str:
    if complete_evidence_mentions(observations):
        return "evidence-backed"
    if complete_posting_receipts(posting):
        return "posted"
    if scored and any(r.get("risk_label") in {"PRIMARY", "BACKUP"} for r in scored) and not any(is_fake_url(r.get("thread_url", "")) for r in scored):
        return "planned"
    return "demo"


def cmd_report(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    workspace = resolve_workspace(args)
    write_mode_marker(workspace, run_mode(args))
    scored = read_threads(workspace / "outputs" / "scored-threads.csv") if (workspace / "outputs" / "scored-threads.csv").exists() else []
    calendar = read_csv_if_exists(workspace / "outputs" / "comment-calendar.csv")
    posting = read_csv_if_exists(workspace / "inputs" / "posting-log.csv")
    observations = read_csv_if_exists(workspace / "inputs" / "visibility-observations.csv")
    tracker = read_csv_if_exists(workspace / "trackers" / "ai-visibility-tracker.csv")

    planned = [r for r in calendar if r.get("status") == "planned"]
    posted = complete_posting_receipts(posting)
    incomplete_posted = incomplete_posting_receipts(posting)
    removed = [r for r in posting if "removed" in (r.get("survival_status") or "").lower()]
    primary = [r for r in scored if r.get("risk_label") == "PRIMARY"]
    backup = [r for r in scored if r.get("risk_label") == "BACKUP"]
    watch = [r for r in scored if r.get("risk_label") == "WATCH"]
    rejected = [r for r in scored if r.get("risk_label") == "REJECT"]
    mentions = [r for r in observations if (r.get("brand_mentioned") or "").strip().lower() in {"yes", "y", "true"}]
    complete_mentions = complete_evidence_mentions(observations)
    mode = report_mode(scored, posting, observations)

    out = workspace / "outputs" / "weekly-report.md"
    lines = [
        "# Weekly Reddit AI Report",
        "",
        f"Generated: {date.today().isoformat()}",
        f"Report mode: {mode}",
        "",
        "## Evidence Rules",
        "",
        "- DuckDuckGo/manual rows are discovery leads, not Google ranking proof.",
        "- AI visibility is only evidence-backed with dated model, prompt, retrieval/browser mode, exact wording, cited sources, capture link, and confidence label.",
        "- No outcome claim should be made from an empty tracker.",
        "",
        "## Target Pipeline",
        "",
        f"- Scored thread targets: {len(scored)}",
        f"- PRIMARY targets: {len(primary)}",
        f"- BACKUP targets: {len(backup)}",
        f"- WATCH targets blocked from calendar: {len(watch)}",
        f"- REJECT targets blocked from calendar: {len(rejected)}",
        f"- Planned briefs: {len(planned)}",
        f"- Complete posted receipts: {len(posted)}",
        f"- Incomplete posted rows: {len(incomplete_posted)}",
        f"- Removed/flagged comments: {len(removed)}",
        "",
        "## AI Visibility",
        "",
        f"- Tracker template rows: {len(tracker)}",
        f"- Evidence observation rows: {len(observations)}",
        f"- Brand mentions with evidence rows: {len(mentions)}",
        f"- Complete mention receipts: {len(complete_mentions)}",
    ]
    if mode != "evidence-backed":
        lines += ["", "No AI citation outcome claim is supported yet. Fill inputs/visibility-observations.csv before reporting wins."]
    elif complete_mentions:
        lines += ["", "## Evidence Receipts", ""]
        for row in complete_mentions[:10]:
            lines.append(
                f"- {row.get('date')} - {row.get('model')} - {row.get('keyword_or_prompt') or row.get('prompt')} - "
                f"rank/order: {row.get('rank_or_order') or 'n/a'} - capture: {row.get('answer_url_or_capture')}"
            )
    if mentions and len(complete_mentions) < len(mentions):
        lines += [
            "",
            "## Evidence Gaps",
            "",
            f"- {len(mentions) - len(complete_mentions)} mention row(s) are missing date/model/prompt/retrieval mode/exact wording/cited sources/capture/confidence. Do not use them as proof yet.",
        ]
        for row in mentions[:10]:
            if row not in complete_mentions:
                lines.append(
                    f"- Visibility row gap: {row.get('model') or 'unknown model'} / "
                    f"{row.get('keyword_or_prompt') or row.get('prompt') or 'unknown prompt'} needs "
                    f"{proof_gap(row, ['date', 'model', 'prompt', 'retrieval_or_browser_mode', 'exact_wording', 'cited_sources', 'answer_url_or_capture', 'confidence_label'])}."
                )
    if incomplete_posted:
        lines += [
            "",
            "## Posting Log Gaps",
            "",
            "These rows do not upgrade the report to posted mode yet:",
        ]
        for row in incomplete_posted[:10]:
            lines.append(
                f"- {row.get('keyword_or_prompt') or row.get('thread_url') or 'posting row'} needs "
                f"{proof_gap(row, ['thread_url', 'posted_url', 'posted_timestamp', 'survival_status'])}."
            )
    if mode in {"demo", "planned"}:
        lines += [
            "",
            "## Marketer Checklist",
            "",
            "1. Open outputs/comment-calendar.csv and pick the next PRIMARY/BACKUP row.",
            "2. Open the matching file in drafts/ and rewrite it after reading the thread.",
            "3. Run qa-comment on the rewritten comment and get human approval.",
            "4. Post manually from the accountable operator account.",
            "5. Add the posted URL, timestamp, and survival status to inputs/posting-log.csv.",
            "6. During Friday measurement, fill inputs/visibility-observations.csv with model, prompt, retrieval/browser mode, exact wording, cited sources, capture link, and confidence label.",
        ]
    lines += [
        "",
        "## Next File To Open",
        "",
        "- Review targets: outputs/scored-threads.csv",
        "- Edit human briefs: drafts/INDEX.md",
        "- Log real posted URLs: inputs/posting-log.csv",
        "- Log AI answer evidence: inputs/visibility-observations.csv",
        "",
        "## Next Actions",
        "",
        "1. Promote only PRIMARY/BACKUP targets after human subreddit verification.",
        "2. Keep WATCH/REJECT rows out of the posting calendar.",
        "3. Run qa-comment on every human-edited comment before posting.",
        "4. Pause if removals exceed 20% of posted comments.",
        "",
    ]
    out.write_text("\n".join(lines))
    print(out)


def cmd_run(args: argparse.Namespace) -> None:
    validate_run_date(getattr(args, "run_date", ""))
    cfg_path = resolve_config_path(args)
    cfg = load_config(cfg_path)
    validate_config(cfg, cfg_path)
    workspace = resolve_workspace(args)
    ensure_workspace(workspace)
    mode = run_mode(args)
    write_mode_marker(workspace, mode)
    write_run_manifest(workspace, cfg, cfg_path, "run", mode)
    if not (workspace / "inputs" / "posting-log.csv").exists():
        write_csv(workspace / "inputs" / "posting-log.csv", POSTING_LOG_FIELDS)
    if not (workspace / "inputs" / "visibility-observations.csv").exists():
        write_csv(workspace / "inputs" / "visibility-observations.csv", VISIBILITY_FIELDS)
    if getattr(args, "harvest", False):
        cmd_queries(args)
        cmd_harvest(args)
        args.threads = str(workspace / "inputs" / "threads.csv")
    cmd_score(args)
    args.scored = str(workspace / "outputs" / "scored-threads.csv")
    cmd_calendar(args)
    cmd_drafts(args)
    cmd_tracker(args)
    cmd_report(args)


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--brand", default="", help="Use brands/<brand>/profile.json and brands/<brand>/runs/<date>.")
    parser.add_argument("--run-date", default="", help="Run date for brand mode, default today.")
    parser.add_argument("--workspace", default="", help="Explicit workspace path.")
    parser.add_argument("--config", default="", help="Explicit config/profile path.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Reddit AI Kit operator loop.")
    add_common(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setup")
    p.add_argument("--brand", dest="setup_brand", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("init")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("queries")
    p.set_defaults(func=cmd_queries)

    p = sub.add_parser("harvest")
    p.add_argument("--limit", default="")
    p.add_argument("--max-queries", default="")
    p.set_defaults(func=cmd_harvest)

    p = sub.add_parser("score")
    p.add_argument("--threads", default="")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("calendar")
    p.add_argument("--scored", default="")
    p.add_argument("--start", default="")
    p.set_defaults(func=cmd_calendar)

    p = sub.add_parser("drafts")
    p.add_argument("--scored", default="")
    p.add_argument("--limit", default="30")
    p.set_defaults(func=cmd_drafts)

    p = sub.add_parser("tracker")
    p.set_defaults(func=cmd_tracker)

    p = sub.add_parser("qa-comment")
    p.add_argument("--comment", required=True)
    p.set_defaults(func=cmd_qa_comment)

    p = sub.add_parser("report")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("run")
    p.add_argument("--threads", default="")
    p.add_argument("--scored", default="")
    p.add_argument("--start", default="")
    p.add_argument("--limit", default="30")
    p.add_argument("--max-queries", default="")
    p.add_argument("--harvest", action="store_true", help="Search the web for Reddit targets before scoring.")
    p.set_defaults(func=cmd_run)

    args = parser.parse_args()
    workspace = resolve_workspace(args)
    if hasattr(args, "threads") and args.threads == "":
        args.threads = str(workspace / "inputs" / "threads.csv")
    if hasattr(args, "scored") and args.scored == "":
        args.scored = str(workspace / "outputs" / "scored-threads.csv")
    args.func(args)


if __name__ == "__main__":
    main()
