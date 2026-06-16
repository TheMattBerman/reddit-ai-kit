#!/usr/bin/env python3
"""Harvest REAL Reddit threads via the ScrapeCreators Reddit search API.

A real discovery provider that needs no SERP credentials, only
SCRAPECREATORS_API_KEY. For each brand keyword it searches Reddit directly and
writes the kit's inputs/threads.csv with the real thread url, subreddit, title,
and comment count.

Honesty note: ScrapeCreators ranks by Reddit relevance, NOT Google position.
So these rows are real, live discovery leads (provider=scrapecreators,
provider_confidence=medium, google_position_verified=no), not proven Google
ranking targets. To confirm a thread actually ranks on Google, use the
DataForSEO provider (harvest-dataforseo.py) or verify manually.

Additive: imports run-kit.py by path; never edits it.

Usage:
  python3 scripts/harvest-scrapecreators.py --brand <name> --run-date YYYY-MM-DD [--limit 10] [--min-comments 3]
  python3 scripts/harvest-scrapecreators.py --run-dir <dir> --config <profile.json>
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_RK = _ROOT / "scripts" / "run-kit.py"
_spec = importlib.util.spec_from_file_location("runkit", _RK)
runkit = importlib.util.module_from_spec(_spec)
sys.modules["runkit"] = runkit
_spec.loader.exec_module(runkit)

API = "https://api.scrapecreators.com/v1/reddit/search"
_THREAD = re.compile(r"reddit\.com/r/[^/]+/comments/", re.I)


def search(keyword, api_key, *, sort="relevance", timeout=30, _opener=None):
    """Call ScrapeCreators Reddit search. Returns the raw parsed JSON.

    _opener is injectable for tests: callable(url, headers) -> bytes."""
    url = f"{API}?query={urllib.parse.quote(keyword)}&sort={sort}"
    headers = {"x-api-key": api_key}
    if _opener is not None:
        return json.loads(_opener(url, headers))
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def thread_posts(payload, *, min_comments=0, allow_nsfw=False):
    """Pull real Reddit comment threads out of a search payload."""
    out = []
    for p in (payload or {}).get("posts", []) or []:
        url = p.get("url") or ("https://www.reddit.com" + (p.get("permalink") or ""))
        if not _THREAD.search(url):
            continue
        if p.get("over_18") and not allow_nsfw:
            continue
        if int(p.get("num_comments") or 0) < min_comments:
            continue
        sub = p.get("subreddit") or ""
        out.append({
            "url": url.split("?")[0],
            "title": p.get("title") or "",
            "subreddit": sub if sub.startswith("r/") else f"r/{sub}" if sub else "",
            "num_comments": int(p.get("num_comments") or 0),
            "score": int(p.get("score") or 0),
        })
    return out


def _row(qrow, post):
    return {
        **qrow,
        "intent_type": "search-harvested",
        "buyer_stage": "unknown",
        "provider": "scrapecreators",
        "provider_rank": "",
        "provider_confidence": "medium",
        "google_position": "",
        "google_position_verified": "no",
        "evidence_url": f"scrapecreators reddit search: {qrow['keyword_or_prompt']}",
        "fetched_at": runkit.utc_now(),
        "thread_url": post["url"],
        "subreddit": post["subreddit"] or runkit.subreddit_from_url(post["url"]),
        "thread_title": post["title"],
        "thread_age": "unknown",
        "last_activity": f"{post['num_comments']} comments",
        "locked_or_archived": "unknown",
        "subreddit_rules_known": "unknown",
        "relevance_1_5": "3",
        "thread_credibility_1_5": "3",
        "product_fit_1_5": "3",
        "comment_survivability_1_5": "3",
        "mod_spam_risk_1_5": "3",
        "comment_angle": "verify thread fit, answer first, disclose only if product genuinely fits",
        "status": "harvested",
        "notes": "scrapecreators reddit search; real live thread, relevance-ranked not Google-verified.",
    }


def harvest(run_dir, cfg, api_key, *, limit=10, min_comments=2, sort="relevance",
            timeout=30, _search=None):
    """Search Reddit for each brand keyword, write inputs/threads.csv."""
    run_dir = Path(run_dir)
    (run_dir / "inputs").mkdir(parents=True, exist_ok=True)
    rows, seen = [], set()
    for qrow in runkit.query_rows(cfg):
        if qrow.get("keyword_decision") == "reject":
            continue
        kw = qrow["keyword_or_prompt"]
        payload = _search(kw) if _search else search(kw, api_key, sort=sort, timeout=timeout)
        for post in thread_posts(payload, min_comments=min_comments)[:limit]:
            if post["url"] in seen:
                continue
            seen.add(post["url"])
            rows.append(_row(qrow, post))
    out = run_dir / "inputs" / "threads.csv"
    runkit.write_csv(out, runkit.THREAD_FIELDS, rows)
    return {"threads_csv": str(out), "harvested": len(rows)}


def _load_cfg(args):
    if args.config:
        return runkit.load_config(Path(args.config))
    return runkit.load_config(_ROOT / "brands" / args.brand / "profile.json")


def _run_dir(args):
    return Path(args.run_dir) if args.run_dir else _ROOT / "brands" / args.brand / "runs" / args.run_date


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harvest-scrapecreators")
    ap.add_argument("--brand")
    ap.add_argument("--run-date")
    ap.add_argument("--run-dir")
    ap.add_argument("--config")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--min-comments", type=int, default=2)
    ap.add_argument("--sort", default="relevance")
    a = ap.parse_args(argv)
    if not (a.brand or (a.run_dir and a.config)):
        print("need --brand (with --run-date) or --run-dir + --config", file=sys.stderr)
        return 2
    key = os.environ.get("SCRAPECREATORS_API_KEY")
    if not key:
        print("SCRAPECREATORS_API_KEY must be set in the environment.", file=sys.stderr)
        return 2
    summary = harvest(_run_dir(a), _load_cfg(a), key, limit=a.limit,
                      min_comments=a.min_comments, sort=a.sort)
    print(json.dumps(summary, indent=2))
    print(f"Harvested {summary['harvested']} real Reddit threads -> {summary['threads_csv']}")
    print("Note: relevance-ranked, not Google-verified. Run run-kit.py ... run to score and draft.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
