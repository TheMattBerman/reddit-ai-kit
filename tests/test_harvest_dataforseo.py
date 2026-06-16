import importlib.util
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_P = _ROOT / "scripts" / "harvest-dataforseo.py"
_spec = importlib.util.spec_from_file_location("harvest_dfs", _P)
hd = importlib.util.module_from_spec(_spec)
sys.modules["harvest_dfs"] = hd
_spec.loader.exec_module(hd)


def _envelope(items):
    return {"tasks": [{"result": [{"items": items}]}]}


def test_reddit_results_filters_and_ranks():
    env = _envelope([
        {"type": "organic", "rank_absolute": 3, "url": "https://www.reddit.com/r/PPC/comments/abc/best_ad_spy_tool/", "title": "Best ad spy tool?"},
        {"type": "organic", "rank_absolute": 1, "url": "https://www.foreplay.co/blog/spy", "title": "not reddit"},
        {"type": "organic", "rank_absolute": 2, "url": "https://www.reddit.com/r/marketing/comments/def/foreplay_alt/", "title": "Foreplay alternative?"},
        {"type": "featured_snippet", "rank_absolute": 0, "url": "https://www.reddit.com/r/x/comments/zzz/y/", "title": "wrong type"},
    ])
    res = hd.reddit_results(env)
    assert [r["url"].split("/comments/")[1].split("/")[0] for r in res] == ["def", "abc"]  # sorted by rank
    assert res[0]["rank"] == 2 and res[1]["rank"] == 3
    assert all("reddit.com/r/" in r["url"] for r in res)


def test_harvest_writes_real_positions(tmp_path):
    cfg = hd.runkit.normalize_config({
        "brand": "acme", "website": "https://acme.example", "category_noun": "ad spy tool",
        "category": "ad spy tool", "buyer_phrase": "growth marketer", "buyer": "growth marketer",
        "problem_phrase": "finding winning ads", "problem": "finding winning ads",
        "job_to_be_done": "find winning ads", "operator_identity": "acme founder",
        "affiliation_disclosure": "Full disclosure: I work on acme.",
        "operator_account_policy": "one_real_account",
        "approved_claims": ["helps find ads"], "competitors": ["Foreplay"],
        "keywords": ["best ad spy tool"],
    })

    def fake_serp(keyword):
        return _envelope([
            {"type": "organic", "rank_absolute": 2,
             "url": "https://www.reddit.com/r/PPC/comments/abc/best_ad_spy/", "title": "Best ad spy tool?"},
            {"type": "organic", "rank_absolute": 5,
             "url": "https://www.reddit.com/r/PPC/comments/abc/best_ad_spy/", "title": "dup"},  # dedupe
            {"type": "organic", "rank_absolute": 4,
             "url": "https://blog.example/x", "title": "not reddit"},
        ])

    summary = hd.harvest(tmp_path, cfg, "L", "P", _serp=fake_serp)
    assert summary["harvested"] == 1  # deduped
    import csv
    rows = list(csv.DictReader((tmp_path / "inputs" / "threads.csv").open()))
    assert rows
    r = rows[0]
    assert r["provider"] == "dataforseo"
    assert r["google_position"] == "2"
    assert r["google_position_verified"] == "yes"
    assert r["provider_confidence"] == "high"
    assert r["subreddit"] in ("r/PPC", "PPC", "r/ppc")
    assert set(r.keys()) == set(hd.runkit.THREAD_FIELDS)


def test_auth_header():
    h = hd._auth_header("user", "pass")
    assert h.startswith("Basic ")


def test_serp_uses_opener_without_network():
    captured = {}

    def opener(url, data, headers):
        captured["url"] = url
        captured["auth"] = headers["Authorization"]
        return json.dumps(_envelope([])).encode()

    env = hd.serp("best ad spy tool site:reddit.com", "L", "P", _opener=opener)
    assert captured["url"] == hd.API_URL
    assert captured["auth"].startswith("Basic ")
    assert hd.reddit_results(env) == []
