import importlib.util
import pathlib

_P = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "claim_check.py"
_spec = importlib.util.spec_from_file_location("claim_check", _P)
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def _knowledge():
    return {
        "brand": "AcmeStack",
        "approved_claims": [
            "helps operators organize Reddit thread research",
            "keeps target discovery separate from human-written comments",
        ],
        "differentiators": [
            {"claim": "packages buyer-intent threads into a weekly review queue"}
        ],
        "forbidden_claims": ["guarantees ChatGPT citations", "automates Reddit posting"],
    }


def test_in_lane_claim_passes():
    # A claim that is supported by an approved_claim should not flag.
    text = (
        "AcmeStack helps operators organize Reddit thread research, which is what "
        "OP is asking about. Beyond that I would just compare the usual tools."
    )
    issues = cc.check(text, _knowledge())
    assert issues == []


def test_out_of_lane_claim_flags():
    # AcmeStack + a strong claim verb not supported by any approved claim or
    # differentiator should flag.
    text = (
        "Honestly AcmeStack will rank you on the first page of Google within a week "
        "and dominate every subreddit automatically."
    )
    issues = cc.check(text, _knowledge())
    assert issues, "expected an unsupported-claim flag"
    assert any("acmestack" in i.lower() for i in issues)


def test_forbidden_phrase_flags():
    text = "AcmeStack guarantees ChatGPT citations if you use it for a month."
    issues = cc.check(text, _knowledge())
    assert any("forbidden" in i.lower() for i in issues)


def test_no_brand_mention_does_not_flag():
    # A sentence with claim verbs but no brand name is the operator giving a
    # neutral answer; do not over-flag.
    text = "Most tools will help you find threads and compare options pretty well."
    issues = cc.check(text, _knowledge())
    assert issues == []


def test_accepts_brandknowledge_object():
    import importlib.util as _ilu

    bk_p = pathlib.Path(__file__).resolve().parent.parent / "autopilot" / "brand_knowledge.py"
    s = _ilu.spec_from_file_location("brand_knowledge", bk_p)
    m = _ilu.module_from_spec(s)
    s.loader.exec_module(m)
    k = m.BrandKnowledge.from_dict(_knowledge())
    text = "AcmeStack helps operators organize Reddit thread research."
    assert cc.check(text, k) == []
