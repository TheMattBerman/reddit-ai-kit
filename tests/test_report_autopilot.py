import importlib.util
import json
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_P = _ROOT / "scripts" / "render-report.py"
_spec = importlib.util.spec_from_file_location("renderreport", _P)
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

SCORED_HEADER = (
    "keyword_or_prompt,risk_label,subreddit,thread_title,thread_url,total_score,"
    "google_position,google_position_verified,provider_confidence,provider,comment_angle,notes\n"
)

POSTED_URL = "https://reddit.com/r/SaaS/comments/p1/best/c/posted1"
THREAD_URL = "https://reddit.com/r/SaaS/comments/p1/best/"


def _make_run(tmp_path, with_queue=True, with_summary=True):
    run = tmp_path / "run"
    (run / "outputs").mkdir(parents=True)
    (run / "drafts").mkdir()
    (run / "outputs" / "scored-threads.csv").write_text(
        SCORED_HEADER
        + f"best widget tool,PRIMARY,r/SaaS,Best widget tool for teams?,{THREAD_URL},23,2,yes,high,manual,answer first then disclose,Manual fixture.\n"
        + "widget alternatives,BACKUP,r/startups,Widget alternatives?,https://reddit.com/r/startups/comments/w1/alt/,18,,no,low,manual,compare options,Backup fixture.\n"
    )
    if with_queue:
        queue = {
            "items": [
                {
                    "id": "t1",
                    "thread_url": THREAD_URL,
                    "subreddit": "r/SaaS",
                    "status": "posted",
                    "post_result": {"url": POSTED_URL, "posted_at": "2026-06-11T12:00:00", "outcome": "posted"},
                },
                {
                    "id": "t2",
                    "thread_url": "https://reddit.com/r/startups/comments/w1/alt/",
                    "subreddit": "r/startups",
                    "status": "scheduled",
                    "scheduled_for": "2026-06-13T15:00:00",
                },
            ]
        }
        (run / "queue.json").write_text(json.dumps(queue))
    if with_summary:
        (run / "autopilot-summary.json").write_text(json.dumps({
            "autonomy": "L2",
            "adapter": "mock",
            "dry_run": True,
        }))
    return run


def test_report_shows_posted_status_and_url(tmp_path):
    run = _make_run(tmp_path)
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "POSTED" in h
    assert POSTED_URL in h


def test_report_shows_scheduled_chip(tmp_path):
    run = _make_run(tmp_path)
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "SCHEDULED" in h


def test_report_shows_autopilot_banner(tmp_path):
    run = _make_run(tmp_path)
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "AUTOPILOT" in h
    assert "L2" in h
    assert "mock" in h


def test_report_renders_without_queue(tmp_path):
    """No queue.json -> report still renders, no autopilot section, no crash."""
    run = _make_run(tmp_path, with_queue=False, with_summary=False)
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "Best widget tool for teams?" in h
    # No posting status chips when there is no queue.
    assert "AUTOPILOT" not in h
    assert "POSTED" not in h


def test_report_shows_paused_badge(tmp_path):
    run = _make_run(tmp_path)
    # account-health marks the loop paused via the policy file the gate reads.
    (run / "policy.json").write_text(json.dumps({"paused": True, "pause_reason": "removal detected"}))
    m = rr.build_model(run, "Acme")
    h = rr.render_html(m)
    assert "PAUSED" in h


def test_main_still_writes_with_queue(tmp_path):
    run = _make_run(tmp_path)
    rc = rr.main([str(run), "--brand", "Acme"])
    assert rc == 0
    assert (run / "report.html").is_file()
    assert "POSTED" in (run / "report.html").read_text()
