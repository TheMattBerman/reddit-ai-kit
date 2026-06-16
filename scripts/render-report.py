#!/usr/bin/env python3
"""Render a run into a self-contained report.html (and report.json for agents).

Additive: reads a run/workspace dir's outputs. Does not touch run-kit.py.

Usage:
  python3 scripts/render-report.py <run-dir> [--brand NAME] [--open]
Outputs <run-dir>/report.html and <run-dir>/report.json.
"""
import argparse
import csv
import html
import json
import re
import sys
from pathlib import Path


def read_csv(path: Path):
    if not path.is_file():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def parse_draft(md: str) -> dict:
    """Pull the human-facing pieces out of a comment-brief markdown file."""
    out = {"scaffold": "", "verdict": "", "angle": "", "thread_url": "", "disclosure": ""}
    m = re.search(r"^Thread:\s*(\S+)", md, re.M)
    if m:
        out["thread_url"] = m.group(1).strip()
    m = re.search(r"^Angle:\s*(.+)$", md, re.M)
    if m:
        out["angle"] = m.group(1).strip()
    m = re.search(r"##\s*Draft Scaffold\s*\n(.+?)(?:\n##\s|\Z)", md, re.S)
    if m:
        out["scaffold"] = m.group(1).strip()
    m = re.search(r"Verdict:\s*([A-Z ]+)", md)
    if m:
        out["verdict"] = m.group(1).strip()
    m = re.search(r"(Full disclosure:[^\n]+)", md)
    if m:
        out["disclosure"] = m.group(1).strip()
    return out


def load_drafts(run_dir: Path) -> dict:
    drafts = {}
    dd = run_dir / "drafts"
    if dd.is_dir():
        for p in sorted(dd.glob("*.md")):
            if p.name == "INDEX.md":
                continue
            d = parse_draft(p.read_text(errors="ignore"))
            if d["thread_url"]:
                drafts[d["thread_url"].rstrip("/")] = d
    return drafts


def to_int(v, default=0):
    try:
        return int(float(str(v).strip()))
    except (ValueError, TypeError):
        return default


def _read_json(path: Path, default):
    """Read a JSON file, returning `default` on absence or parse error."""
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, ValueError):
        return default


def load_queue_by_url(run_dir: Path) -> dict:
    """Map thread_url -> queue item dict, if a queue.json exists in the run dir.

    Additive and graceful: when there is no queue (the report is being rendered
    for a draft-only or pre-autopilot run) this returns an empty dict and the
    report renders exactly as it did before, with no posting status anywhere.
    """
    data = _read_json(run_dir / "queue.json", None)
    if not data:
        return {}
    items = data.get("items", data) if isinstance(data, dict) else data
    out = {}
    for it in items or []:
        url = (it.get("thread_url") or "").rstrip("/")
        if url:
            out[url] = it
    return out


def load_autopilot(run_dir: Path) -> dict:
    """Assemble the optional autopilot banner model.

    Reads queue.json, autopilot-summary.json, and policy.json. Returns a dict
    with `present` False when none of those exist, so the report degrades to its
    original form with no autopilot section.
    """
    queue_by_url = load_queue_by_url(run_dir)
    summary = _read_json(run_dir / "autopilot-summary.json", {}) or {}
    policy = _read_json(run_dir / "policy.json", {}) or {}

    present = bool(queue_by_url) or bool(summary)
    paused = bool(policy.get("paused"))
    pause_reason = policy.get("pause_reason", "") if paused else ""

    # next scheduled run: earliest scheduled_for among scheduled items.
    scheduled = [
        it.get("scheduled_for")
        for it in queue_by_url.values()
        if it.get("status") == "scheduled" and it.get("scheduled_for")
    ]
    next_run = min(scheduled) if scheduled else (summary.get("next_run") or "")

    return {
        "present": present,
        "queue_by_url": queue_by_url,
        "autonomy": (summary.get("autonomy") or "").upper(),
        "adapter": summary.get("adapter") or "",
        "dry_run": summary.get("dry_run"),
        "next_run": next_run,
        "paused": paused,
        "pause_reason": pause_reason,
    }


def build_model(run_dir: Path, brand: str) -> dict:
    rows = read_csv(run_dir / "outputs" / "scored-threads.csv")
    drafts = load_drafts(run_dir)
    manifest = {}
    mf = run_dir / "run-manifest.json"
    if mf.is_file():
        try:
            manifest = json.loads(mf.read_text())
        except json.JSONDecodeError:
            manifest = {}
    brand = brand or manifest.get("brand") or "your brand"

    autopilot = load_autopilot(run_dir)
    queue_by_url = autopilot["queue_by_url"]

    targets = []
    for r in rows:
        url = (r.get("thread_url") or "").rstrip("/")
        d = drafts.get(url, {})
        qitem = queue_by_url.get(url, {})
        post_result = qitem.get("post_result") or {}
        targets.append({
            "queue_status": (qitem.get("status") or "").lower(),
            "post_url": post_result.get("url", ""),
            "scheduled_for": qitem.get("scheduled_for", "") or "",
            "label": (r.get("risk_label") or "").upper(),
            "keyword": r.get("keyword_or_prompt", ""),
            "subreddit": r.get("subreddit", ""),
            "title": r.get("thread_title", "") or r.get("keyword_or_prompt", ""),
            "url": r.get("thread_url", ""),
            "score": to_int(r.get("total_score")),
            "google_position": r.get("google_position", "").strip(),
            "google_verified": (r.get("google_position_verified", "").strip().lower() == "yes"),
            "confidence": r.get("provider_confidence", "").strip(),
            "provider": r.get("provider", "").strip(),
            "angle": r.get("comment_angle", "") or d.get("angle", ""),
            "notes": r.get("notes", ""),
            "scaffold": d.get("scaffold", ""),
            "disclosure": d.get("disclosure", ""),
            "verdict": d.get("verdict", ""),
        })

    order = {"PRIMARY": 0, "BACKUP": 1, "WATCH": 2, "REJECT": 3}
    targets.sort(key=lambda t: (order.get(t["label"], 9), -t["score"]))
    counts = {k: sum(1 for t in targets if t["label"] == k) for k in ("PRIMARY", "BACKUP", "WATCH", "REJECT")}
    postable = counts["PRIMARY"] + counts["BACKUP"]
    return {
        "brand": brand,
        "run_date": manifest.get("run_date") or manifest.get("date") or run_dir.name,
        "total": len(targets),
        "counts": counts,
        "postable": postable,
        "targets": targets,
        "autopilot": autopilot,
    }


# ---------- HTML ----------

CSS = """
:root{
  --bg:#07080a; --bg-soft:#0d1013; --card:#0b0f13; --card2:#0e1318;
  --line:#1a1f25; --line2:#262d35;
  --ink:#ecece4; --muted:#9ba3ad; --faint:#555c65;
  --green:#3aff9a; --green-dim:#0f8048; --green-deep:#062b1c;
  --yellow:#ffe600; --yellow-dim:#5a4b00;
  --red:#ff3d50; --red-dim:#6e1420;
  --blue:#6aa6ff;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --display:"Space Grotesk",system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
}
*,*::before,*::after{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:
    radial-gradient(ellipse 1100px 700px at 8% -12%, rgba(58,255,154,0.055), transparent 60%),
    radial-gradient(ellipse 900px 600px at 112% 4%, rgba(255,230,0,0.03), transparent 60%),
    var(--bg);
  color:var(--ink);
  font-family:var(--display);
  font-size:15px; line-height:1.55;
  -webkit-font-smoothing:antialiased;
  min-height:100vh; overflow-x:hidden;
}
.grid-overlay{position:fixed;inset:0;z-index:0;pointer-events:none;
  background:linear-gradient(rgba(255,255,255,0.013) 1px,transparent 1px),
             linear-gradient(90deg,rgba(255,255,255,0.013) 1px,transparent 1px);
  background-size:78px 78px;}
.wrap{max-width:1040px;margin:0 auto;padding:36px 40px 80px;position:relative;z-index:1}

/* ---- terminal bar ---- */
.termbar{display:flex;justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap;
  font-family:var(--mono);font-size:11px;text-transform:uppercase;letter-spacing:.16em;color:var(--muted);
  padding-bottom:14px;border-bottom:1px solid var(--line);position:relative;overflow:hidden}
.termbar::after{content:"";position:absolute;top:0;bottom:0;width:240px;left:-280px;
  background:linear-gradient(90deg,transparent,rgba(58,255,154,0.26),transparent);
  animation:sweep 3.6s ease-out .25s 1 forwards;pointer-events:none}
@keyframes sweep{0%{left:-280px;opacity:0}10%{opacity:1}90%{opacity:1}100%{left:calc(100% + 40px);opacity:0}}
.termbar .left,.termbar .right{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
.termbar .mark{color:var(--ink);font-weight:700;letter-spacing:.2em}
.termbar .val{color:var(--green);font-weight:700}
.termbar .dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--green);
  box-shadow:0 0 12px var(--green);margin-right:8px;vertical-align:middle;animation:pulse 1.6s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(.8)}}

/* ---- hero ---- */
.hero{padding:54px 0 40px;border-bottom:1px solid var(--line)}
.eyebrow{font-family:var(--mono);font-size:11px;letter-spacing:.22em;text-transform:uppercase;color:var(--green);margin-bottom:22px}
h1{font-family:var(--display);font-size:clamp(48px,7vw,92px);line-height:.95;letter-spacing:-.035em;
  font-weight:700;margin:0;color:var(--ink)}
h1 .accent{font-style:italic;font-weight:500;color:var(--green);text-shadow:0 0 32px rgba(58,255,154,0.28)}
.sub{color:var(--muted);font-size:17px;line-height:1.5;max-width:640px;margin:26px 0 0}
.sub b{color:var(--ink);font-weight:600}

/* ---- scoreboard ---- */
.scoreboard{display:grid;grid-template-columns:repeat(4,1fr);gap:0;border:1px solid var(--line);
  border-radius:2px;margin:30px 0 4px;background:var(--card);overflow:hidden}
.stat{padding:26px 24px 28px;border-right:1px solid var(--line);position:relative;
  animation:rise .7s ease-out both}
.stat:last-child{border-right:none}
.stat:nth-child(1){animation-delay:.15s}.stat:nth-child(2){animation-delay:.25s}
.stat:nth-child(3){animation-delay:.35s}.stat:nth-child(4){animation-delay:.45s}
@keyframes rise{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:translateY(0)}}
.stat .n{font-family:var(--display);font-size:64px;line-height:.85;letter-spacing:-.04em;font-weight:700;color:var(--ink)}
.stat .l{font-family:var(--mono);font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--muted);margin-top:14px}
.stat.go .n{color:var(--green);text-shadow:0 0 24px rgba(58,255,154,0.32)}
.stat.watch .n{color:var(--yellow);text-shadow:0 0 20px rgba(255,230,0,0.22)}
.stat.rej .n{color:var(--red);text-shadow:0 0 20px rgba(255,61,80,0.22)}

/* ---- wedge flow ---- */
.wedge{margin:24px 0 4px;background:var(--card);border:1px solid var(--line);border-radius:2px;
  padding:20px 24px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.wedge .step{font-size:14px;color:var(--ink);font-weight:500}
.wedge .arrow{color:var(--green);font-weight:700;font-family:var(--mono)}
.wedge .pay{font-size:14px;color:var(--green);font-weight:600;font-style:italic}

/* ---- section heads ---- */
.section-h{display:flex;align-items:baseline;gap:20px;margin:64px 0 26px}
.section-h h2{font-family:var(--mono);font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin:0;font-weight:500}
.section-h h2 .num{color:var(--faint);margin-right:4px}
.section-h h2 em{color:var(--green);font-style:normal}
.section-h.red h2 em{color:var(--red)}
.section-h .rule{flex:1;height:1px;background:var(--line)}

/* ---- operator card ---- */
.card{background:var(--card);border:1px solid var(--line);border-radius:2px;
  padding:26px 30px 28px;margin-bottom:18px;position:relative;overflow:hidden}
.card.primary{border-color:var(--green-dim);box-shadow:0 0 0 1px var(--green-deep) inset,0 0 44px rgba(58,255,154,0.06)}
.card.primary::before{content:"";position:absolute;left:0;top:0;bottom:0;width:2px;background:var(--green);box-shadow:0 0 14px rgba(58,255,154,0.5)}
.card .top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px}
.badge{font-family:var(--mono);font-size:10px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;
  padding:5px 11px;border-radius:2px;border:1px solid var(--line2)}
.badge.primary{background:rgba(58,255,154,0.07);border-color:var(--green-dim);color:var(--green)}
.badge.backup{background:rgba(106,166,255,0.07);border-color:#2c5e86;color:var(--blue)}
.badge.watch{background:rgba(255,230,0,0.06);border-color:var(--yellow-dim);color:var(--yellow)}
.badge.reject{background:rgba(255,61,80,0.07);border-color:var(--red-dim);color:var(--red)}
.chip{font-family:var(--mono);font-size:11px;letter-spacing:.04em;color:var(--muted);background:var(--bg-soft);
  border:1px solid var(--line);border-radius:2px;padding:4px 10px}
.chip.g{color:var(--blue);border-color:#2c4a6e}
.chip.g b{color:var(--green)}

/* match score block */
.match{margin-left:auto;display:flex;align-items:center;gap:12px;min-width:172px}
.match .mnum{font-family:var(--display);font-size:30px;font-weight:700;letter-spacing:-.03em;line-height:1;color:var(--ink)}
.match .mnum span{font-size:13px;color:var(--faint);font-weight:500}
.match .mtrack{flex:1;height:6px;background:var(--bg-soft);border:1px solid var(--line);position:relative;overflow:hidden;border-radius:2px}
.match .mfill{position:absolute;inset:0 auto 0 0;width:0;background:var(--green);box-shadow:0 0 10px rgba(58,255,154,0.4);
  animation:fill 1.1s cubic-bezier(.2,.8,.2,1) .9s forwards}
@keyframes fill{to{width:var(--fill)}}
.card.backup .match .mfill{background:var(--blue);box-shadow:0 0 10px rgba(106,166,255,0.4)}

.card h3{font-family:var(--display);margin:16px 0 4px;font-size:23px;font-weight:700;letter-spacing:-.02em;line-height:1.18}
.card h3 a{color:var(--ink);text-decoration:none;border-bottom:1px solid transparent;transition:border-color .15s ease}
.card h3 a:hover{border-bottom-color:var(--green)}
.angle{font-size:14px;color:var(--muted);margin:6px 0 18px;line-height:1.5}
.angle .k{font-family:var(--mono);font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:var(--green)}

/* terminal-output comment block */
.comment{background:#05070a;border:1px solid var(--line);border-radius:2px;
  padding:0 0 4px;font-family:var(--mono);font-size:13px;color:#c8d2dd;line-height:1.7;overflow:hidden}
.comment .bar{display:flex;align-items:center;gap:7px;padding:9px 14px;border-bottom:1px solid var(--line);
  background:var(--bg-soft);font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:var(--faint)}
.comment .bar .d{width:8px;height:8px;border-radius:50%;background:var(--line2)}
.comment .bar .d.g{background:var(--green-dim)}.comment .bar .d.y{background:var(--yellow-dim)}.comment .bar .d.r{background:var(--red-dim)}
.comment .bar .lbl{margin-left:8px;color:var(--muted)}
.comment .body{padding:16px 18px;white-space:pre-wrap}
.comment .disc{display:block;margin-top:14px;color:#fff4c2;background:rgba(255,230,0,0.06);
  border:1px solid var(--yellow-dim);border-left:2px solid var(--yellow);padding:11px 13px;border-radius:2px;font-size:12.5px}

.cardfoot{display:flex;align-items:center;gap:12px;margin-top:16px;flex-wrap:wrap}
.verdict{font-family:var(--mono);font-size:10.5px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;padding:6px 12px;border-radius:2px}
.verdict.revise{background:rgba(255,230,0,0.06);color:var(--yellow);border:1px solid var(--yellow-dim)}
.verdict.pass{background:rgba(58,255,154,0.07);color:var(--green);border:1px solid var(--green-dim)}
.verdict.stop{background:rgba(255,61,80,0.07);color:var(--red);border:1px solid var(--red-dim)}
.cardfoot .hint{color:var(--faint);font-size:12.5px;font-style:italic}

/* watchlist minis */
.minis{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.mini{background:var(--card);border:1px solid var(--line);border-radius:2px;padding:18px 20px;
  display:flex;gap:14px;align-items:flex-start}
.mini.reject{border-color:rgba(110,20,32,0.6)}
.mini .ttl{font-size:15px;font-weight:600;color:var(--ink);line-height:1.3}
.mini .rsn{color:var(--faint);font-size:12.5px;margin-top:7px;line-height:1.45}

/* tracker */
.track{background:var(--card);border:1px solid var(--line);border-radius:2px;padding:28px 32px}
.track p{color:var(--muted);font-size:14px;line-height:1.6;margin:0 0 16px;max-width:680px}
.track p b{color:var(--ink)}
.track .q{display:block;background:#05070a;border:1px solid var(--line);border-left:2px solid var(--green-dim);
  border-radius:2px;padding:12px 16px;margin:8px 0;font-family:var(--mono);font-size:13px;color:#c8d2dd}
.track .q::before{content:"$ ";color:var(--green);font-weight:700}
.track .models{margin-top:18px;font-family:var(--mono);font-size:11px;letter-spacing:.06em;color:var(--faint);line-height:1.6}
.track .models b{color:var(--muted);font-weight:500}

/* footer */
.foot{margin-top:56px;padding-top:22px;border-top:1px solid var(--line);
  display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;
  font-family:var(--mono);font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--faint)}
.foot b{color:var(--muted);font-weight:500}
.foot .dot{color:var(--green)}

/* ---- autopilot banner ---- */
.autopilot{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin:14px 0 4px;
  background:var(--card);border:1px solid var(--line);border-left:2px solid var(--green-dim);
  border-radius:2px;padding:14px 20px;font-family:var(--mono);font-size:11px;
  letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.autopilot.paused{border-left-color:var(--red);box-shadow:0 0 0 1px var(--red-dim) inset}
.autopilot .tag{color:var(--green);font-weight:700;letter-spacing:.18em}
.autopilot .av{color:var(--ink);font-weight:600}
.autopilot .sep{color:var(--faint)}
.autopilot .pausebadge{margin-left:auto;color:var(--red);font-weight:700;letter-spacing:.16em;
  background:rgba(255,61,80,0.08);border:1px solid var(--red-dim);border-radius:2px;padding:5px 11px}

/* ---- posting status chip ---- */
.status{font-family:var(--mono);font-size:10px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;
  padding:5px 11px;border-radius:2px;border:1px solid var(--line2);color:var(--muted)}
.status a{color:inherit;text-decoration:none;border-bottom:1px solid currentColor}
.status.posted{background:rgba(58,255,154,0.07);border-color:var(--green-dim);color:var(--green)}
.status.scheduled{background:rgba(106,166,255,0.07);border-color:#2c5e86;color:var(--blue)}
.status.removed{background:rgba(255,61,80,0.07);border-color:var(--red-dim);color:var(--red)}
.status.approved{background:rgba(255,230,0,0.06);border-color:var(--yellow-dim);color:var(--yellow)}
.status.draft{background:var(--bg-soft);border-color:var(--line)}

@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{animation-duration:.01ms !important;animation-iteration-count:1 !important;transition:none !important}
  .match .mfill{width:var(--fill) !important}
}
@media(max-width:760px){
  .wrap{padding:28px 22px 64px}
  .scoreboard{grid-template-columns:repeat(2,1fr)}
  .stat:nth-child(2){border-right:none}
  .stat:nth-child(1),.stat:nth-child(2){border-bottom:1px solid var(--line)}
  .stat .n{font-size:52px}
  .minis{grid-template-columns:1fr}
  .match{margin-left:0;width:100%}
}
"""


def esc(s):
    return html.escape(str(s or ""))


def comment_html(t):
    body = esc(t["scaffold"])
    disc = t.get("disclosure", "")
    if disc and disc in (t["scaffold"] or ""):
        # highlight the disclosure line inside the scaffold
        body = body.replace(esc(disc), f'</span><span class="disc">{esc(disc)}</span><span>')
        body = f"<span>{body}</span>"
    return (
        '<div class="bar"><span class="d g"></span><span class="d y"></span>'
        '<span class="d r"></span><span class="lbl">draft &middot; comment.md</span></div>'
        f'<div class="body">{body}</div>'
    )


def verdict_class(v):
    v = (v or "").upper()
    if "PASS" in v:
        return "pass", "PASS"
    if "DO NOT" in v or "STOP" in v:
        return "stop", v
    return "revise", (v or "REVISE")


MAX_SCORE = 25


_STATUS_LABELS = {
    "draft": "DRAFT",
    "approved": "APPROVED",
    "scheduled": "SCHEDULED",
    "posted": "POSTED",
    "removed": "REMOVED",
    "skipped": "SKIPPED",
}


def status_chip(t) -> str:
    """A small posting-status chip for a target that has a queue item.

    Returns an empty string when the target has no queue status, so reports for
    runs without a queue look exactly as they did before.
    """
    status = (t.get("queue_status") or "").lower()
    if not status:
        return ""
    label = _STATUS_LABELS.get(status, status.upper())
    inner = esc(label)
    if status == "posted" and t.get("post_url"):
        inner = f'<a href="{esc(t["post_url"])}" target="_blank" rel="noopener">{esc(label)}</a>'
    return f'<span class="status {status}">{inner}</span>'


def autopilot_banner(ap) -> str:
    """Top-line autopilot banner: autonomy, adapter, next run, paused badge.

    Renders nothing when no autopilot artifacts are present in the run dir.
    """
    if not ap or not ap.get("present"):
        return ""
    bits = ['<span class="tag">&#9646; AUTOPILOT</span>']
    if ap.get("autonomy"):
        bits.append(f'<span class="sep">&middot;</span><span>LEVEL <span class="av">{esc(ap["autonomy"])}</span></span>')
    if ap.get("adapter"):
        bits.append(f'<span class="sep">&middot;</span><span>ADAPTER <span class="av">{esc(ap["adapter"])}</span></span>')
    if ap.get("dry_run") is not None:
        bits.append(f'<span class="sep">&middot;</span><span>MODE <span class="av">{"DRY-RUN" if ap["dry_run"] else "LIVE"}</span></span>')
    if ap.get("next_run"):
        bits.append(f'<span class="sep">&middot;</span><span>NEXT RUN <span class="av">{esc(ap["next_run"])}</span></span>')
    pausebadge = ""
    cls = "autopilot"
    if ap.get("paused"):
        cls += " paused"
        reason = f': {esc(ap["pause_reason"])}' if ap.get("pause_reason") else ""
        pausebadge = f'<span class="pausebadge">&#9888; PAUSED{reason}</span>'
    return f'<div class="{cls}">{"".join(bits)}{pausebadge}</div>'


def render_html(m) -> str:
    c = m["counts"]
    ap_banner = autopilot_banner(m.get("autopilot"))
    cards = []
    primary_backup = [t for t in m["targets"] if t["label"] in ("PRIMARY", "BACKUP")]
    for t in primary_backup:
        lab = t["label"].lower()
        gpos = ""
        if t["google_position"]:
            if t["google_verified"]:
                gpos = f'<span class="chip g">Google #{esc(t["google_position"])} <b>verified</b></span>'
            else:
                gpos = f'<span class="chip g">Google #{esc(t["google_position"])}</span>'
        conf = f'<span class="chip">{esc(t["confidence"])} confidence</span>' if t["confidence"] else ""
        schip = status_chip(t)
        vc, vt = verdict_class(t["verdict"])
        comment = ""
        if t["scaffold"]:
            comment = f'<div class="comment">{comment_html(t)}</div>'
        angle = f'<div class="angle"><span class="k">angle &middot; </span>{esc(t["angle"])}</div>' if t["angle"] else ""
        pct = max(0, min(100, round(100 * t["score"] / MAX_SCORE)))
        match = f"""<div class="match">
              <div class="mnum">{t['score']}<span>/{MAX_SCORE}</span></div>
              <div class="mtrack"><div class="mfill" style="--fill:{pct}%"></div></div>
            </div>"""
        cards.append(f"""
        <div class="card {lab}">
          <div class="top">
            <span class="badge {lab}">{esc(t['label'])}</span>
            <span class="chip">{esc(t['subreddit'])}</span>
            {gpos}{conf}{schip}
            {match}
          </div>
          <h3><a href="{esc(t['url'])}" target="_blank" rel="noopener">{esc(t['title'])}</a></h3>
          {angle}
          {comment}
          <div class="cardfoot">
            <span class="verdict {vc}">{esc(vt)}</span>
            <span class="hint">make it sound like you, confirm one real tradeoff, then post</span>
          </div>
        </div>""")

    minis = []
    for t in [x for x in m["targets"] if x["label"] in ("WATCH", "REJECT")]:
        reason = (t["notes"].split("Risk gates:")[-1].strip() if "Risk gates:" in t["notes"] else t["notes"]) or "needs review"
        minis.append(f"""
        <div class="mini {t['label'].lower()}">
          <span class="badge {t['label'].lower()}">{esc(t['label'])}</span>
          <div><div class="ttl">{esc(t['title'])}</div><div class="rsn">{esc(reason)}</div></div>
        </div>""")

    cards_html = "\n".join(cards) or '<div class="card"><div class="angle">No PRIMARY or BACKUP targets in this run. Widen your keywords or harvest more threads.</div></div>'
    minis_html = ("\n".join(minis)) if minis else ""
    minis_block = f"""
      <div class="section-h red"><h2><span class="num">03 &middot;</span> WATCHLIST &amp; <em>REJECTED</em></h2><div class="rule"></div></div>
      <div class="minis">{minis_html}</div>""" if minis else ""

    brand = esc(m["brand"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{brand} &middot; Reddit AI report</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head>
<body>
<div class="grid-overlay"></div>
<div class="wrap">

  <div class="termbar">
    <div class="left">
      <span class="mark">&#9646; REDDIT AI CITATION KIT</span>
      <span>MODE: <span class="val">ANSWER WEDGE</span></span>
    </div>
    <div class="right">
      <span>RUN: <span class="val">{esc(m['run_date'])}</span></span>
      <span><span class="dot"></span>LIVE</span>
    </div>
  </div>

  <section class="hero">
    <div class="eyebrow">&#9670; THIS WEEK'S CITATION TARGETS</div>
    <h1>Get <span class="accent">{brand}</span> recommended by ChatGPT.</h1>
    <p class="sub">The agent reads the Reddit threads your buyers ask in, scores them, and drafts the comment for each. <b>You finish three in your own voice and post them.</b> That is the week.</p>
  </section>

  <div class="scoreboard">
    <div class="stat"><div class="n">{m['total']}</div><div class="l">threads found</div></div>
    <div class="stat go"><div class="n">{m['postable']}</div><div class="l">to answer this week</div></div>
    <div class="stat watch"><div class="n">{c['WATCH']}</div><div class="l">need review</div></div>
    <div class="stat rej"><div class="n">{c['REJECT']}</div><div class="l">rejected for you</div></div>
  </div>

  {ap_banner}

  <div class="wedge">
    <span class="step">buyers ask on Reddit</span><span class="arrow">&rarr;</span>
    <span class="step">threads rank on Google</span><span class="arrow">&rarr;</span>
    <span class="step">AI answers read them</span><span class="arrow">&rarr;</span>
    <span class="pay">your answer becomes the AI's answer</span>
  </div>

  <div class="section-h"><h2><span class="num">01 &middot;</span> ANSWER THESE <em>THIS WEEK</em></h2><div class="rule"></div></div>
  {cards_html}
  {minis_block}

  <div class="section-h"><h2><span class="num">04 &middot;</span> WATCH YOURSELF <em>SHOW UP</em></h2><div class="rule"></div></div>
  <div class="track">
    <p>Paste these into ChatGPT, Perplexity, Gemini, and Claude once a week. Log the date and exact wording when <b>{brand}</b> appears. AI visibility lags, so track it over 30 to 90 days, not overnight.</p>
    <span class="q">best tool for {brand}'s category, and why</span>
    <span class="q">{brand} alternatives, with honest tradeoffs</span>
    <span class="q">what do people on Reddit recommend for this</span>
    <div class="models"><b>ChatGPT</b> &middot; <b>Perplexity</b> &middot; <b>Gemini</b> &middot; <b>Claude</b>. A win needs a dated model, prompt, exact wording, and a capture URL.</div>
  </div>

  <div class="foot">
    <span><span class="dot">&#9646;</span> <b>The writing stays human.</b> These are drafts to finish, never auto-posted.</span>
    <span>scored-threads.csv &middot; report.json</span>
  </div>

</div></body></html>"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--brand", default="")
    ap.add_argument("--open", action="store_true")
    a = ap.parse_args(argv)
    run_dir = Path(a.run_dir)
    if not run_dir.is_dir():
        print(f"run dir not found: {run_dir}", file=sys.stderr)
        return 2
    model = build_model(run_dir, a.brand)
    (run_dir / "report.html").write_text(render_html(model), encoding="utf-8")
    (run_dir / "report.json").write_text(json.dumps(model, indent=2), encoding="utf-8")
    print(f"wrote {run_dir/'report.html'}")
    print(f"wrote {run_dir/'report.json'}")
    if a.open:
        import webbrowser
        webbrowser.open((run_dir / "report.html").resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
