---
name: reddit-ai-kit
description: >-
  Get a product mentioned in AI answers (ChatGPT, Perplexity, Gemini, Claude) by
  earning genuinely useful comments on the Reddit threads that already rank on
  Google for buyer-intent questions. Use when the user wants AI search visibility,
  Reddit GEO, to get cited by ChatGPT, or to run "The Answer Wedge". The agent
  finds and scores threads and scaffolds comment drafts; the human approves and
  finishes every comment. Triggers on: reddit ai kit, get cited in ChatGPT,
  get my product into AI answers, reddit answer wedge, reddit GEO, AI visibility.
metadata:
  openclaw:
    emoji: "R"
    user-invocable: true
    primaryEnv: DATAFORSEO_LOGIN
    requires:
      bins: ["python3", "bash"]
      env: []
---

# Reddit AI Kit

You operate The Answer Wedge: insert a genuinely useful, disclosed answer into the Reddit threads that already rank on Google and already feed AI answer surfaces, so the operator's answer becomes part of the AI's answer.

## The boundary that defines this kit

You scaffold. At L0 and L1 the human approves and posts. At L2, only rule-approved comments that pass the pre-post gate can post through an adapter. You never invent a citation or upvote, never auto-generate spray comments across many threads, and never bypass disclosure, pacing, or pause gates. If a comment would look like spam in a screenshot, you flag it REVISE, not PASS.

## What you run

The kit is a Python runner at `scripts/run-kit.py`. Drive it from the repo root. The operator owns target verification, comment rewrite/approval, and the posting step.

## Operating contract

Input required: a real brand/profile, one accountable operator identity, buyer-intent category context, and either provider credentials or manually collected thread targets.

Output produced: an isolated dated run folder with scored Reddit targets, comment briefs, QA verdicts, a rendered `report.html`, visibility trackers, posting logs, and a proof-aware weekly report.

Hard stop: no profile placeholders, no fake accounts, no disabled approval boundary, no aggressive cadence, no regulated claims without outside review, and no AI citation wins without receipts.

1. **Setup** the brand profile, then stop for the human to fill it in:
   `python3 scripts/run-kit.py --brand <brand> setup`
   Tell the operator to edit `brands/<brand>/profile.json`, remove placeholders, and set `setup_status: ready`. The runner refuses to proceed on placeholder profiles, missing operator identity, more than one accountable account, disabled human approval, or an aggressive cadence. That is intentional.
1b. **Brand-learn (recommended).** Build the comment-quality fuel once per brand: `python3 scripts/brand-learn.py --brand <brand> --website <url> [--pages u1,u2]` fetches the site and prints a structured extraction payload (prompt + schema + out_path). Use your agent or LLM workflow to fill the BrandKnowledge schema, then write it with `python3 scripts/brand-learn.py --from-json <your.json> --out brands/<brand>/brand-knowledge.json`. The script never fabricates knowledge and never calls an LLM itself. The result carries real differentiators with evidence URLs, honest limitations, and per-competitor where-we-win / where-we-lose detail. `merge_into_profile` can map it onto a runner-valid `profile.json`.
2. **Init + harvest + score** an isolated dated run:
   `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> init`
   `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> run --harvest`
   This produces `outputs/scored-threads.csv` (PRIMARY / BACKUP / WATCH / REJECT), `outputs/comment-calendar.csv`, and `drafts/*.md` (machine briefs, default verdict REVISE).
3. **Render the briefing.** Run `python3 scripts/render-report.py <run-dir> --brand <brand>` to write `report.html` (the browser briefing the operator opens) and `report.json` (structured, for you). Always render it; it is the magic moment.
4. **Inject prior corrections.** Run `python3 scripts/apply-corrections.py <run-dir>` so any past operator overrides for these threads or subreddits are appended into the drafts before approval. This closes the loop: each run's drafts now carry what earlier runs learned.
4b. **Enrich drafts with brand knowledge.** If you built a `brand-knowledge.json` in step 1b, run `python3 scripts/enrich-drafts.py <run-dir> --knowledge brands/<brand>/brand-knowledge.json` to append a "## Brand Knowledge" section to each draft: the real differentiators with evidence, the honest where-we-lose comparison against named competitors, and the approved claim lanes. Now whoever finishes the comment is working from the brand's actual positioning. Idempotent.
5. **Present the drafts for approval.** Open `report.html` (or `drafts/INDEX.md` and the top PRIMARY drafts). For each, show the operator the angle, the honest comparison, the disclosure line, the QA verdict, and any Applied Corrections section. Ask them to rewrite it in their voice. Do not mark anything ready they did not approve.
6. **Set up measurement:** `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> tracker`, then point the operator to `trackers/ai-visibility-tracker.csv`. A row only counts as a win with a positive brand mention plus dated model, prompt, exact wording, cited source, and capture URL.
7. **Weekly wrap:** `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> report` writes `outputs/weekly-report.md`, a proof-aware rollup that separates planned work from evidence-backed results.

Use `bash doctor.sh` to verify the environment. DataForSEO and ScrapeCreators are wired as standalone harvesters that write the standard `inputs/threads.csv` shape:

- `python3 scripts/harvest-dataforseo.py --brand <brand> --run-date <YYYY-MM-DD>` for verified Google-ranked Reddit threads. Treat these as the canonical ranked-thread source when credentials exist.
- `python3 scripts/harvest-scrapecreators.py --brand <brand> --run-date <YYYY-MM-DD>` for real Reddit-search leads. Treat these as medium-confidence leads until Google rank is verified.

DuckDuckGo rows remain low-confidence discovery leads, never verified Google ranking proof. Brave and Firecrawl remain documented future targets.

## The standard you hold

A strong run starts with buyer questions, gives value before any mention, names one real accountable operator, targets threads that already rank, discloses affiliation plainly, compares against real alternatives, spaces activity over time, and labels AI visibility as lagging signal. Read `evals/quality-gate.md` and `templates/comment-builder.md` before approving comments. Reframe anything that fails QA; do not ship it.

## Autopilot loop and autonomy levels

The kit also runs as an autopilot loop, `scripts/autopilot.py`, which orchestrates build-queue, approve, the pre-post gate, the posting adapter, and the report refresh over a prepared run dir. You pick the autonomy level:

- **L0 draft.** Build the queue and stop. No approval, no posting. The safe default.
- **L1 assisted.** Build the queue and leave drafts for per-comment human approval. The human-approval boundary holds: nothing posts without a person finishing and approving each comment.
- **L2 scheduled.** Build the queue, auto-approve only the comments that pass the rules (allow-listed subreddits, caps, disclosure present), then post through the pre-post gate. This is rule-approved within caps, not free posting: missing disclosure, unsupported claims, non-PASS QA verdicts, and over-cap activity are blocked. Thin comments warn unless QA has already failed them. A removal or mod reply auto-pauses the loop by setting `policy.paused`, which the gate reads, and the report shows a red PAUSED badge.

Adapters: `cdp` (recommended, unattended: attaches over the Chrome DevTools Protocol to your already-running, logged-in browser and drives your real Reddit session, dodging the bot challenge a fresh browser triggers), `agent-browser` (assisted, a human clicks submit), `playwright` (unattended, drives a logged-in profile), and `agent-browser-cli` (unattended, drives Vercel's agent-browser CLI through a named logged-in session). Dry-run is the default; `--live` posts. `bash scripts/install-cron.sh` installs a twice-a-week schedule.

The human-approval boundary still holds for L0 and L1. L2 is the only level that posts without a per-comment human yes, and only for comments the rules approve, inside caps, with auto-pause on the first sign of heat. Fake or farmed accounts, AI-sprayed comments you did not write, and regulated-category promotion without claim review remain off the table at every level.
