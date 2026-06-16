# AGENTS.md

How an agent operates the Reddit AI Kit. The agent runs the deterministic parts and scaffolds drafts. At L0/L1 every comment requires human approval and manual posting; L2 posts only after rule approval and the pre-post gate.

## The boundary

- At L0 and L1 the agent never posts to Reddit. It never invents a citation, upvote, or metric, and never auto-generates spray comments across threads.
- The human-approval boundary holds for L0 and L1: every comment is a useful skeleton the operator finishes in their own voice and explicitly approves before posting.
- L2 is the only level that posts without a per-comment human yes, and only for comments the rules approve (allow-listed subreddits, caps, disclosure present) that clear the pre-post gate, inside caps, with auto-pause on the first removal or mod reply.
- If a draft would look like spam in a screenshot, the agent flags it REVISE, not PASS.
- Regulated categories (medical, finance, legal, safety, supplements, hormones) are an absolute stop without outside claim review, regardless of any setting.

## The run sequence

Run from the repo root.

1. `python3 scripts/run-kit.py --brand <brand> setup` then stop. Ask the human to edit `brands/<brand>/profile.json`, remove placeholders, and set `setup_status: ready`. The runner refuses placeholder profiles, missing operator identity, more than one accountable account, disabled approval, and aggressive cadence.
1b. (Recommended) `python3 scripts/brand-learn.py --brand <brand> --website <url> [--pages u1,u2]` fetches the site and prints an extraction payload (prompt + schema + out_path). Use your agent or LLM workflow to fill the BrandKnowledge schema, then write it with `python3 scripts/brand-learn.py --from-json <json> --out brands/<brand>/brand-knowledge.json`. This script never fabricates and never calls an LLM itself; it just frames the task and validates the result. The knowledge carries real differentiators with evidence, honest limitations, and per-competitor where-we-win / where-we-lose detail.
2. `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> init`
3. `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> run --harvest` produces `outputs/scored-threads.csv`, `outputs/comment-calendar.csv`, and `drafts/*.md`.
4. `python3 scripts/render-report.py <run-dir> --brand <brand>` writes `report.html` (the briefing the operator opens) and `report.json`. Always render it.
5. `python3 scripts/apply-corrections.py <run-dir>` injects any prior operator corrections for these threads or subreddits into the drafts, so each run carries what earlier runs learned before approval.
5b. (If a `brand-knowledge.json` exists) `python3 scripts/enrich-drafts.py <run-dir> --knowledge brands/<brand>/brand-knowledge.json` appends a "## Brand Knowledge" section to each draft: real differentiators with evidence, the honest where-we-lose comparison vs named competitors, and the approved claim lanes. Idempotent. `autopilot/claim_check.py` then flags any product claim a finished comment makes that is not traceable to those approved claims or differentiators.
6. Open `report.html` (or `drafts/INDEX.md` and the top PRIMARY drafts). Present each draft's angle, honest comparison, disclosure line, QA verdict, and any Applied Corrections section. Ask the operator to rewrite in their voice. Mark nothing ready they did not approve.
7. `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> tracker` sets up `trackers/ai-visibility-tracker.csv`. A row counts as a win only with a positive brand mention plus dated model, prompt, exact wording, cited source, and capture URL.
8. `python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> report` writes `outputs/weekly-report.md`.

## Autopilot loop and autonomy levels

`scripts/autopilot.py` orchestrates build-queue, approve (L2 only), the pre-post gate, the posting adapter, and the report refresh over a prepared run dir. Levels:

- **L0 draft.** Build the queue and stop. No approval, no posting. The safe default.
- **L1 assisted.** Build the queue and leave drafts for per-comment human approval. Nothing posts without a person finishing and approving each comment.
- **L2 scheduled.** Build the queue, auto-approve only rule-passing comments, then post through the pre-post gate. Rule-approved within caps, not free posting. A removal or mod reply auto-pauses the loop by setting `policy.paused`, which the gate reads; the report shows a red PAUSED badge.

Adapters: `cdp` (recommended unattended), `agent-browser` (assisted, human clicks submit), `playwright` (unattended), and `agent-browser-cli` (unattended). Dry-run is the default; `--live` posts. `bash scripts/install-cron.sh` installs a twice-a-week schedule. The report surfaces per-item posting status and an autopilot banner.

## Before approving a comment

Read `evals/quality-gate.md` and `templates/comment-builder.md`. A comment ships only if it answers the question before any mention, stays useful with the product removed, discloses affiliation plainly, and compares against real alternatives. Reframe anything that fails. Do not ship it.

## Verify

`bash doctor.sh` checks files, smoke, and regressions. DataForSEO and ScrapeCreators are wired as standalone harvesters that write the standard `inputs/threads.csv` shape; DataForSEO rows are the canonical verified Google-rank source, while ScrapeCreators rows are real Reddit-search leads that still need Google-rank verification. DuckDuckGo rows remain low-confidence leads. Brave and Firecrawl are still future targets.
