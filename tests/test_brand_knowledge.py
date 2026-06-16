import importlib.util
import pathlib

_P = (
    pathlib.Path(__file__).resolve().parent.parent
    / "autopilot"
    / "brand_knowledge.py"
)
_spec = importlib.util.spec_from_file_location("brand_knowledge", _P)
bk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bk)


def _complete_dict():
    return {
        "brand": "AcmeStack",
        "website": "https://acmestack.dev",
        "category": "Reddit marketing software",
        "positioning": "Find Reddit threads that already rank and review them weekly.",
        "icp": ["SaaS founder", "growth operator"],
        "jobs_to_be_done": ["find commercially relevant Reddit threads"],
        "differentiators": [
            {
                "claim": "packages buyer-intent threads into a weekly review queue",
                "evidence_url": "https://acmestack.dev/how-it-works",
            },
            {
                "claim": "keeps discovery automated while comments stay human-written",
                "evidence_url": "https://acmestack.dev/workflow",
            },
        ],
        "honest_limitations": ["does not post for you", "no guaranteed citations"],
        "pricing": "$49/mo",
        "competitors": [
            {
                "name": "GummySearch",
                "positioning": "audience research",
                "where_we_win": "weekly review queue",
                "where_we_lose": "deeper audience analytics",
            }
        ],
        "voice_notes": "plain, operator-to-operator, no hype",
        "approved_claims": [
            "helps operators organize Reddit thread research",
            "keeps target discovery separate from human-written comments",
        ],
        "forbidden_claims": ["guarantees ChatGPT citations", "automates Reddit posting"],
        "disclosure_line": "Full disclosure: I build AcmeStack.",
        "sources": ["https://acmestack.dev", "https://acmestack.dev/how-it-works"],
    }


def test_round_trip_preserves_nested(tmp_path):
    k = bk.BrandKnowledge.from_dict(_complete_dict())
    path = tmp_path / "brand-knowledge.json"
    k.save(path)
    loaded = bk.BrandKnowledge.load(path)
    assert loaded == k
    # Nested differentiators and competitors survive intact.
    assert loaded.differentiators[0]["claim"] == (
        "packages buyer-intent threads into a weekly review queue"
    )
    assert (
        loaded.differentiators[0]["evidence_url"] == "https://acmestack.dev/how-it-works"
    )
    assert loaded.competitors[0]["name"] == "GummySearch"
    assert loaded.competitors[0]["where_we_lose"] == "deeper audience analytics"
    # to_dict / from_dict round-trip too.
    assert bk.BrandKnowledge.from_dict(k.to_dict()) == k


def test_validate_flags_missing_and_empty():
    k = bk.BrandKnowledge.from_dict(
        {
            "brand": "",
            "website": "",
            "approved_claims": [],
            "disclosure_line": "",
        }
    )
    issues = k.validate()
    joined = " ".join(issues).lower()
    assert any("brand" in i.lower() for i in issues)
    assert any("website" in i.lower() for i in issues)
    assert any("approved_claims" in i.lower() for i in issues)
    assert any("disclosure" in i.lower() for i in issues)


def test_complete_validates_clean():
    k = bk.BrandKnowledge.from_dict(_complete_dict())
    assert k.validate() == []
