#!/usr/bin/env python3
"""Harvest REAL Google-ranked Reddit threads via the DataForSEO SERP API.

This is the first real (non-DuckDuckGo) discovery provider. It runs each brand
keyword as a `site:reddit.com` Google query through DataForSEO's live organic
SERP, keeps the Reddit thread results with their ACTUAL Google rank, and writes
the kit's inputs/threads.csv (provider=dataforseo, google_position=<rank>,
google_position_verified=yes). Then run `run-kit.py ... run` (no --harvest) to
score and draft against real, ranking targets.

Additive: imports run-kit.py by path; never edits it.

Auth: set DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD in the environment.

Usage:
  python3 scripts/harvest-dataforseo.py --brand <name> --run-date YYYY-MM-DD [--limit 10]
  python3 scripts/harvest-dataforseo.py --run-dir <dir> --config <profile.json>
  python3 scripts/harvest-dataforseo.py ... --dry-run     # show queries, no API call
"""
import argparse
import base64
import importlib.util
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_RK = _ROOT / "scripts" / "run-kit.py"
_spec = importlib.util.spec_from_file_location("runkit", _RK)
runkit = importlib.util.module_from_spec(_spec)
sys.modules["runkit"] = runkit
_spec.loader.exec_module(runkit)

API_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/regular"
_REDDIT_THREAD = re.compile(r"reddit\.com/r/[^/]+/comments/", re.I)


def _auth_header(login, password):
    return "Basic " + base64.b64encode(f"{login}:{password}".encode()).decode()


def serp(keyword, login, password, *, location="United States", language="English",
         timeout=30, _opener=None):
    """Call DataForSEO live organic SERP. Returns the raw parsed JSON envelope.

    _opener is injectable for tests (a callable(url, data, headers) -> bytes)."""
    body = json.dumps([{"keyword": keyword, "location_name": location,
                        "language_name": language}]).encode()
    headers = {"Authorization": _auth_header(login, password),
               "Content-Type": "application/json"}
    if _opener is not None:
        return json.loads(_opener(API_URL, body, headers))
    req = urllib.request.Request(API_URL, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def reddit_results(envelope):
    """Extract ranked Reddit thread results from a DataForSEO SERP envelope.

    Returns [{url, title, rank}] for organic items that are Reddit threads,
    in ascending Google rank order."""
    out = []
    for task in (envelope or {}).get("tasks", []) or []:
        for result in (task or {}).get("result", []) or []:
            for item in (result or {}).get("items", []) or []:
                if item.get("type") != "organic":
                    continue
                url = item.get("url") or ""
                if not _REDDIT_THREAD.search(url):
                    continue
                rank = item.get("rank_absolute") or item.get("rank_group")
                out.append({"url": url, "title": item.get("title") or "",
                            "rank": int(rank) if rank else None})
    out.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0))
    return out


def _row(qrow, res, used_rank):
    return {
        **qrow,
        "intent_type": "search-harvested",
        "buyer_stage": "unknown",
        "provider": "dataforseo",
        "provider_rank": str(used_rank),
        "provider_confidence": "high",
        "google_position": str(res["rank"]) if res["rank"] else "",
        "google_position_verified": "yes" if res["rank"] else "no",
        "evidence_url": qrow["google_query"],
        "fetched_at": runkit.utc_now(),
        "thread_url": res["url"],
        "subreddit": runkit.subreddit_from_url(res["url"]),
        "thread_title": res["title"],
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
        "notes": "dataforseo live Google SERP; google_position is a real verified rank.",
    }


def harvest(run_dir, cfg, login, password, *, limit=10, location="United States",
            language="English", timeout=30, _serp=None):
    """Run every non-rejected brand query through DataForSEO, write threads.csv.

    _serp is injectable for tests: callable(keyword) -> envelope."""
    run_dir = Path(run_dir)
    (run_dir / "inputs").mkdir(parents=True, exist_ok=True)
    rows, seen = [], set()
    for qrow in runkit.query_rows(cfg):
        if qrow.get("keyword_decision") == "reject":
            continue
        env = _serp(qrow["google_query"]) if _serp else serp(
            qrow["google_query"], login, password, location=location,
            language=language, timeout=timeout)
        for used_rank, res in enumerate(reddit_results(env)[:limit], 1):
            if res["url"] in seen:
                continue
            seen.add(res["url"])
            rows.append(_row(qrow, res, used_rank))
    out = run_dir / "inputs" / "threads.csv"
    runkit.write_csv(out, runkit.THREAD_FIELDS, rows)
    return {"threads_csv": str(out), "harvested": len(rows), "queries": len(seen)}


def _load_cfg(args):
    if args.config:
        return runkit.load_config(Path(args.config))
    base = _ROOT / "brands" / args.brand / "profile.json"
    return runkit.load_config(base)


def _run_dir(args):
    if args.run_dir:
        return Path(args.run_dir)
    return _ROOT / "brands" / args.brand / "runs" / args.run_date


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harvest-dataforseo")
    ap.add_argument("--brand")
    ap.add_argument("--run-date")
    ap.add_argument("--run-dir")
    ap.add_argument("--config")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--location", default="United States")
    ap.add_argument("--language", default="English")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not (a.brand or (a.run_dir and a.config)):
        print("need --brand (with --run-date) or --run-dir + --config", file=sys.stderr)
        return 2
    cfg = _load_cfg(a)
    run_dir = _run_dir(a)
    if a.dry_run:
        qs = [q["google_query"] for q in runkit.query_rows(cfg) if q.get("keyword_decision") != "reject"]
        print(json.dumps({"run_dir": str(run_dir), "queries": qs}, indent=2))
        return 0
    login, password = os.environ.get("DATAFORSEO_LOGIN"), os.environ.get("DATAFORSEO_PASSWORD")
    if not (login and password):
        print("DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD must be set in the environment.", file=sys.stderr)
        return 2
    summary = harvest(run_dir, cfg, login, password, limit=a.limit,
                      location=a.location, language=a.language)
    print(json.dumps(summary, indent=2))
    print(f"Harvested {summary['harvested']} real ranked Reddit threads -> {summary['threads_csv']}")
    print("Next: run-kit.py ... run   (no --harvest) to score and draft.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
