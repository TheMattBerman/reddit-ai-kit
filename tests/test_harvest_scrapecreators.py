import csv
import importlib.util
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_P = _ROOT / "scripts" / "harvest-scrapecreators.py"
_spec = importlib.util.spec_from_file_location("harvest_sc", _P)
sc = importlib.util.module_from_spec(_spec)
sys.modules["harvest_sc"] = sc
_spec.loader.exec_module(sc)


def _payload(posts):
    return {"success": True, "posts": posts}


def test_thread_posts_filters_nsfw_and_min_comments():
    payload = _payload([
        {"url": "https://www.reddit.com/r/PPC/comments/a1/best/", "title": "Best ad spy tool?", "subreddit": "PPC", "num_comments": 19, "score": 8},
        {"url": "https://www.reddit.com/r/x/comments/a2/nsfw/", "title": "x", "subreddit": "x", "num_comments": 50, "over_18": True},
        {"url": "https://www.reddit.com/r/y/comments/a3/thin/", "title": "thin", "subreddit": "y", "num_comments": 0},
        {"url": "https://blog.example/not-reddit", "title": "blog", "subreddit": "z", "num_comments": 99},
    ])
    res = sc.thread_posts(payload, min_comments=2)
    assert len(res) == 1
    assert res[0]["subreddit"] == "r/PPC"
    assert res[0]["num_comments"] == 19


def test_thread_posts_builds_url_from_permalink():
    payload = _payload([
        {"permalink": "/r/marketing/comments/b1/foreplay_alt/", "title": "Foreplay alt?", "subreddit": "marketing", "num_comments": 5},
    ])
    res = sc.thread_posts(payload, min_comments=1)
    assert res[0]["url"] == "https://www.reddit.com/r/marketing/comments/b1/foreplay_alt/"


def test_harvest_writes_real_threads(tmp_path):
    cfg = sc.runkit.normalize_config({
        "brand": "acme", "website": "https://acme.example", "category_noun": "ad spy tool",
        "category": "ad spy tool", "buyer_phrase": "growth marketer", "buyer": "growth marketer",
        "problem_phrase": "finding winning ads", "problem": "finding winning ads",
        "job_to_be_done": "find winning ads", "operator_identity": "acme founder",
        "affiliation_disclosure": "Full disclosure: I work on acme.",
        "operator_account_policy": "one_real_account",
        "approved_claims": ["helps find ads"], "competitors": ["Foreplay"],
        "keywords": ["best ad spy tool"],
    })

    def fake(kw):
        return _payload([
            {"url": "https://www.reddit.com/r/PPC/comments/a1/best/?utm=x", "title": "Best ad spy tool?", "subreddit": "PPC", "num_comments": 19, "score": 8},
            {"url": "https://www.reddit.com/r/PPC/comments/a1/best/", "title": "dup", "subreddit": "PPC", "num_comments": 19},
        ])

    summary = sc.harvest(tmp_path, cfg, "K", min_comments=2, _search=fake)
    assert summary["harvested"] == 1  # deduped on normalized url
    rows = list(csv.DictReader((tmp_path / "inputs" / "threads.csv").open()))
    r = rows[0]
    assert r["provider"] == "scrapecreators"
    assert r["google_position_verified"] == "no"
    assert r["provider_confidence"] == "medium"
    assert r["subreddit"] == "r/PPC"
    assert "19 comments" in r["last_activity"]
    assert set(r.keys()) == set(sc.runkit.THREAD_FIELDS)


def test_search_uses_opener_without_network():
    captured = {}

    def opener(url, headers):
        captured["url"] = url
        captured["key"] = headers.get("x-api-key")
        return json.dumps(_payload([])).encode()

    sc.search("best ad spy tool", "KEY123", _opener=opener)
    assert "reddit/search" in captured["url"]
    assert captured["key"] == "KEY123"
