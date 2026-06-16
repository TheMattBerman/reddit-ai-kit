import importlib.util
import json
import pathlib

_P = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "render-report.py"
_spec = importlib.util.spec_from_file_location("renderreport", _P)
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

SCORED_HEADER = (
    "keyword_or_prompt,risk_label,subreddit,thread_title,thread_url,total_score,"
    "google_position,google_position_verified,provider_confidence,provider,comment_angle,notes\n"
)


def _make_run(tmp_path):
    run = tmp_path / "run"
    (run / "outputs").mkdir(parents=True)
    (run / "drafts").mkdir()
    (run / "outputs" / "scored-threads.csv").write_text(
        SCORED_HEADER
        + "best widget tool,PRIMARY,r/SaaS,Best widget tool for teams?,https://reddit.com/r/SaaS/comments/p1/best/,23,2,yes,high,manual,answer first then disclose,Manual fixture.\n"
        + "widget alternatives,WATCH,r/startups,Widget alternatives?,https://reddit.com/r/startups/comments/w1/alt/,16,,no,low,duckduckgo,compare options,Risk gates: unknown subreddit rules; low-confidence provider result\n"
        + "fake one,REJECT,r/x,Fake thread,https://acmestack.dev/fake,10,,no,medium,manual,n/a,Risk gates: not a Reddit thread URL; fake/example URL\n"
    )
    (run / "drafts" / "01-best.md").write_text(
        "# Comment Brief - Best widget tool for teams?\n\n"
        "Thread: https://reddit.com/r/SaaS/comments/p1/best/\n"
        "Angle: answer first then disclose\n\n"
        "## Draft Scaffold\n\n"
        "I would compare three real options first.\n\n"
        "Full disclosure: I build Acme.\n\n"
        "## Automated QA\n\nVerdict: REVISE\n"
    )
    return run


def test_build_model_counts_and_sort(tmp_path):
    run = _make_run(tmp_path)
    m = rr.build_model(run, "Acme")
    assert m["brand"] == "Acme"
    assert m["total"] == 3
    assert m["counts"] == {"PRIMARY": 1, "BACKUP": 0, "WATCH": 1, "REJECT": 1}
    assert m["postable"] == 1
    assert m["targets"][0]["label"] == "PRIMARY"  # primary sorts first


def test_render_html_has_the_magic(tmp_path):
    run = _make_run(tmp_path)
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "Get <span" in h and "Acme" in h
    assert "recommended by ChatGPT" in h
    assert "Best widget tool for teams?" in h
    assert "Full disclosure: I build Acme." in h
    assert 'class="disc"' in h  # disclosure highlighted
    assert "REVISE" in h
    assert "Google #2" in h
    assert "buyers ask on Reddit" in h  # the wedge


def test_main_writes_html_and_json(tmp_path):
    run = _make_run(tmp_path)
    rc = rr.main([str(run), "--brand", "Acme"])
    assert rc == 0
    assert (run / "report.html").is_file()
    data = json.loads((run / "report.json").read_text())
    assert data["counts"]["PRIMARY"] == 1
    assert data["targets"][0]["title"] == "Best widget tool for teams?"


def test_missing_run_dir_returns_error(tmp_path):
    assert rr.main([str(tmp_path / "nope"), "--brand", "X"]) == 2
