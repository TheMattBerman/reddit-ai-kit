import importlib.util
import json
import pathlib
import re

import pytest

_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(name, module_name):
    spec = importlib.util.spec_from_file_location(module_name, _SCRIPTS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bl = _load("brand-learn.py", "brand_learn")

# Load run-kit.py the same way conftest does so we can assert the merged
# profile actually passes the runner's own validation.
_rk_spec = importlib.util.spec_from_file_location("runkit", _SCRIPTS / "run-kit.py")
rk = importlib.util.module_from_spec(_rk_spec)
_rk_spec.loader.exec_module(rk)


def _complete_knowledge():
    return {
        "brand": "AcmeStack",
        "website": "https://acmestack.dev",
        "category": "Reddit marketing software",
        "positioning": "Find Reddit threads that already rank and review them weekly.",
        "icp": ["SaaS founder or growth operator"],
        "jobs_to_be_done": ["find commercially relevant Reddit threads before commenting"],
        "differentiators": [
            {
                "claim": "packages buyer-intent threads into a weekly review queue",
                "evidence_url": "https://acmestack.dev/how-it-works",
            }
        ],
        "honest_limitations": ["does not post for you"],
        "pricing": "$49/mo",
        "competitors": [
            {
                "name": "GummySearch",
                "positioning": "audience research",
                "where_we_win": "weekly review queue",
                "where_we_lose": "deeper audience analytics",
            },
            {
                "name": "F5Bot",
                "positioning": "keyword alerts",
                "where_we_win": "scoring and review",
                "where_we_lose": "realtime alerting",
            },
        ],
        "voice_notes": "plain, operator-to-operator",
        "approved_claims": [
            "helps operators organize Reddit thread research",
            "keeps discovery separate from human-written comments",
        ],
        "forbidden_claims": ["guarantees ChatGPT citations", "automates Reddit posting"],
        "disclosure_line": "Full disclosure: I build AcmeStack.",
        "sources": ["https://acmestack.dev"],
    }


def test_from_json_writes_valid_and_round_trips(tmp_path):
    src = tmp_path / "knowledge-input.json"
    src.write_text(json.dumps(_complete_knowledge()), encoding="utf-8")
    out = tmp_path / "brand-knowledge.json"
    rc = bl.main(["--from-json", str(src), "--out", str(out)])
    assert rc == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["brand"] == "AcmeStack"
    assert written["differentiators"][0]["evidence_url"] == "https://acmestack.dev/how-it-works"
    assert written["competitors"][1]["name"] == "F5Bot"


def test_from_json_invalid_exits_2(tmp_path, capsys):
    bad = dict(_complete_knowledge())
    bad["brand"] = ""
    bad["approved_claims"] = []
    src = tmp_path / "bad.json"
    src.write_text(json.dumps(bad), encoding="utf-8")
    out = tmp_path / "out.json"
    rc = bl.main(["--from-json", str(src), "--out", str(out)])
    assert rc == 2
    assert not out.exists()
    err = capsys.readouterr().err.lower()
    assert "brand" in err or "approved_claims" in err


def test_merge_into_profile_is_runner_valid(tmp_path):
    profile = bl.merge_into_profile(_complete_knowledge())

    # Required profile fields present.
    for fld in [
        "brand",
        "website",
        "category_noun",
        "buyer_phrase",
        "problem_phrase",
        "job_to_be_done",
        "affiliation_disclosure",
        "operator_identity",
        "approved_claims",
        "forbidden_claims",
        "competitors",
        "differentiators",
        "operator_account_policy",
    ]:
        assert fld in profile, f"missing {fld}"

    assert profile["operator_account_policy"] == "one_real_account"
    assert profile["approved_claims"], "approved_claims must be non-empty"
    # Disclosure names the brand (validate_config requires it, lowercased).
    assert "acmestack" in profile["affiliation_disclosure"].lower()
    # Competitors mapped to names.
    assert "GummySearch" in profile["competitors"]
    # No bracket *placeholders* (e.g. [category], [competitor]) in the fields
    # validate_config inspects. JSON array brackets are fine; template
    # placeholders are not.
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
    for fld in placeholder_fields:
        assert not re.search(r"\[[^\]]+\]", str(profile[fld])), f"placeholder in {fld}"
    assert "[category]" not in json.dumps(profile["differentiators"])
    assert "[competitor]" not in json.dumps(profile["competitors"])

    # The real proof: the runner's own validator accepts it.
    cfg = rk.normalize_config(dict(profile))
    rk.validate_config(cfg, pathlib.Path("brands/acmestack/profile.json"))


def test_merge_accepts_brandknowledge_object():
    import importlib.util as _ilu

    _bk_spec = _ilu.spec_from_file_location(
        "brand_knowledge", _ROOT / "autopilot" / "brand_knowledge.py"
    )
    _bk = _ilu.module_from_spec(_bk_spec)
    _bk_spec.loader.exec_module(_bk)
    k = _bk.BrandKnowledge.from_dict(_complete_knowledge())
    profile = bl.merge_into_profile(k)
    assert profile["brand"] == "AcmeStack"


def test_extraction_prompt_assembles_offline(monkeypatch):
    # Stub the fetcher so no network is touched; assert the emitted payload
    # carries prompt + schema + out_path and the fetched text.
    def fake_fetch(url, timeout=6, limit=6000):
        return f"FETCHED<{url}>"

    monkeypatch.setattr(bl, "fetch_text", fake_fetch)
    payload = bl.build_extraction_payload(
        brand="AcmeStack",
        website="https://acmestack.dev",
        pages=["https://acmestack.dev/pricing"],
        out_path="brands/acmestack/brand-knowledge.json",
    )
    assert "prompt" in payload and "schema" in payload and "out_path" in payload
    assert payload["out_path"] == "brands/acmestack/brand-knowledge.json"
    assert "AcmeStack" in payload["prompt"]
    # Schema names the nested shapes the agent must fill.
    assert "differentiators" in payload["schema"]
    assert "where_we_lose" in payload["schema"]
    # Fetched text from both homepage and the extra page is present.
    joined = json.dumps(payload)
    assert "FETCHED<https://acmestack.dev>" in joined
    assert "FETCHED<https://acmestack.dev/pricing>" in joined


def test_extraction_prompt_notes_fetch_failure(monkeypatch):
    def fake_fetch(url, timeout=6, limit=6000):
        if "bad" in url:
            raise RuntimeError("boom")
        return f"FETCHED<{url}>"

    monkeypatch.setattr(bl, "fetch_text", fake_fetch)
    payload = bl.build_extraction_payload(
        brand="AcmeStack",
        website="https://acmestack.dev",
        pages=["https://acmestack.dev/bad"],
        out_path="x.json",
    )
    joined = json.dumps(payload).lower()
    assert "skipped" in joined or "fetch failed" in joined
