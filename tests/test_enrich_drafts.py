import importlib.util
import pathlib

_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(name, module_name, base=_SCRIPTS):
    spec = importlib.util.spec_from_file_location(module_name, base / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ed = _load("enrich-drafts.py", "enrich_drafts")


def _knowledge():
    return {
        "brand": "AcmeStack",
        "website": "https://acmestack.dev",
        "category": "Reddit marketing software",
        "positioning": "Find Reddit threads that already rank and review them weekly.",
        "differentiators": [
            {
                "claim": "packages buyer-intent threads into a weekly review queue",
                "evidence_url": "https://acmestack.dev/how-it-works",
            }
        ],
        "honest_limitations": ["does not post for you"],
        "competitors": [
            {
                "name": "GummySearch",
                "positioning": "audience research",
                "where_we_win": "weekly review queue",
                "where_we_lose": "deeper audience analytics",
            }
        ],
        "approved_claims": ["helps operators organize Reddit thread research"],
        "forbidden_claims": ["guarantees ChatGPT citations"],
        "disclosure_line": "Full disclosure: I build AcmeStack.",
    }


def _make_draft(run_dir, name):
    drafts = run_dir / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    body = (
        "# Comment Brief - test\n\n"
        "Thread: https://reddit.com/r/SEO/comments/abc/x/\n"
        "Subreddit: r/SEO\n\n"
        "## Operator Brief\n\nbrief text\n\n"
        "## Automated QA\n\nVerdict: REVISE\n"
    )
    (drafts / name).write_text(body, encoding="utf-8")
    return drafts / name


def test_appends_brand_knowledge_section(tmp_path):
    run_dir = tmp_path / "run"
    draft = _make_draft(run_dir, "01-thread.md")
    summary = ed.enrich_run(run_dir, _knowledge())

    text = draft.read_text(encoding="utf-8")
    assert "## Brand Knowledge" in text
    # Real differentiator claim + evidence URL surfaced.
    assert "packages buyer-intent threads into a weekly review queue" in text
    assert "https://acmestack.dev/how-it-works" in text
    # Honest where-we-lose vs named competitor.
    assert "GummySearch" in text
    assert "deeper audience analytics" in text
    # Approved claim lane present.
    assert "helps operators organize Reddit thread research" in text
    assert summary["drafts_enriched"] == 1


def test_idempotent(tmp_path):
    run_dir = tmp_path / "run"
    draft = _make_draft(run_dir, "01-thread.md")
    ed.enrich_run(run_dir, _knowledge())
    first = draft.read_text(encoding="utf-8")
    summary2 = ed.enrich_run(run_dir, _knowledge())
    second = draft.read_text(encoding="utf-8")
    assert second == first
    assert second.count("## Brand Knowledge") == 1
    assert summary2["drafts_enriched"] == 0


def test_skips_index(tmp_path):
    run_dir = tmp_path / "run"
    _make_draft(run_dir, "01-thread.md")
    (run_dir / "drafts" / "INDEX.md").write_text("# Brief Index\n", encoding="utf-8")
    ed.enrich_run(run_dir, _knowledge())
    index_text = (run_dir / "drafts" / "INDEX.md").read_text(encoding="utf-8")
    assert "## Brand Knowledge" not in index_text


def test_accepts_knowledge_file_path_via_cli(tmp_path):
    import json

    run_dir = tmp_path / "run"
    draft = _make_draft(run_dir, "01-thread.md")
    kfile = tmp_path / "brand-knowledge.json"
    kfile.write_text(json.dumps(_knowledge()), encoding="utf-8")
    rc = ed.main([str(run_dir), "--knowledge", str(kfile)])
    assert rc == 0
    assert "## Brand Knowledge" in draft.read_text(encoding="utf-8")
