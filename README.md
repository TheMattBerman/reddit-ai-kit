# Reddit AI Kit

![MIT License](https://img.shields.io/badge/license-MIT-black)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-black)
![Codex](https://img.shields.io/badge/Codex-ready-black)

**Get recommended by ChatGPT from the Reddit threads your buyers already read.**

Buyers ask Reddit which tools to use. Those threads rank on Google. AI assistants read them.

This kit finds the threads worth entering, scores them, writes the comment brief, and gives you the posting and measurement loop. You finish the answer in your own voice and post it from your own account.

That is the whole wedge.

Built for Claude Code, Codex, and plain local runs.

Want this done for you? [We install custom AI marketing agents that do 100% of the work. Book your build here.](https://app.youform.com/forms/tpicbmi7)

## See The Output First

Every run writes a browser report with the threads to target, why they matter, what to say, what to avoid, and the draft comment briefs to finish.

![Reddit AI Kit report preview for Notion](docs/assets/report-preview.png)

You also get clean files an agent, VA, or operator can use:

- `report.html` - the briefing you open first
- `outputs/scored-threads.csv` - ranked Reddit targets
- `outputs/comment-calendar.csv` - capped posting plan
- `drafts/*.md` - comment briefs, not final comments
- `drafts/INDEX.md` - QA verdicts
- `trackers/ai-visibility-tracker.csv` - weekly AI visibility checks
- `inputs/posting-log.csv` - the proof log after you post

## What It Does

The kit turns a brand profile and buyer keywords into a weekly Reddit citation workflow:

1. Builds Google-style `site:reddit.com` searches for your category.
2. Harvests candidate Reddit threads.
3. Scores each thread for buyer intent, Google visibility, thread health, and fit.
4. Labels each target as `PRIMARY`, `BACKUP`, `WATCH`, or `REJECT`.
5. Drafts a comment brief for each good target.
6. Runs QA before anything is eligible to post.
7. Creates a weekly tracker so you can check ChatGPT, Perplexity, Gemini, and Claude later.

Default mode is human posting. Advanced mode can schedule pre-approved comments later, but the first thing this kit should do is help you find the right threads and write better answers.

## The Answer Wedge

Most teams try to make their own site authoritative enough for AI tools to cite. That is slow.

This goes through the surface AI already reads:

```text
buyers ask questions on Reddit
  -> those threads rank on Google
  -> AI assistants retrieve them
  -> your useful answer becomes part of the answer set
```

You are not trying to spam Reddit. You are trying to leave the best answer on threads buyers and AI tools already care about.

The payoff lags. Reddit reacts first. Google and AI systems move later. Track this like a 30 to 90 day operator loop, not an instant attribution hack.

## Quick Start

Prerequisites:

- Python 3
- Bash on macOS/Linux or PowerShell on Windows
- Optional: DataForSEO or ScrapeCreators keys for live harvesting

Install as a Claude Code / Codex skill:

```bash
bash install.sh
```

Check the repo:

```bash
bash doctor.sh
```

Windows:

```powershell
.\doctor.ps1
```

Create your brand profile:

```bash
python3 scripts/run-kit.py --brand acme setup
```

Edit `brands/acme/profile.json`, remove the placeholders, and set `setup_status` to `ready`.

Run the workflow:

```bash
python3 scripts/run-kit.py --brand acme --run-date 2026-06-16 init
python3 scripts/run-kit.py --brand acme --run-date 2026-06-16 run --harvest
python3 scripts/render-report.py brands/acme/runs/2026-06-16 --brand acme --open
```

If you do not want to use API keys yet, use the sample/manual path:

```bash
python3 scripts/run-kit.py init
cp templates/config.example.json workspace/config.json
cp templates/sample-threads.csv workspace/inputs/threads.csv
python3 scripts/run-kit.py run
```

Generated run data goes into `brands/<brand>/runs/YYYY-MM-DD/` or `workspace/`. Both are gitignored so demo runs and client work do not ship in the public repo.

## Harvesting Options

You can run this with no paid APIs.

| Path | What it does | Credentials |
| --- | --- | --- |
| Manual/sample | Uses `templates/sample-threads.csv` or your own `threads.csv` | None |
| DuckDuckGo fallback | Finds Reddit leads when web search is available | None |
| DataForSEO | Pulls live Google SERP results for `site:reddit.com` queries | `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` |
| ScrapeCreators | Searches Reddit directly for live thread leads | `SCRAPECREATORS_API_KEY` |

DataForSEO is the cleanest source when you need verified Google rank. DuckDuckGo and ScrapeCreators are discovery paths; treat their rows as leads until a human checks the thread.

## Run The Operator Loop

The weekly loop is simple:

1. Open `report.html`.
2. Pick the best `PRIMARY` threads.
3. Read the thread before you write.
4. Finish the brief in your own voice.
5. Disclose the affiliation plainly.
6. Post from one real account.
7. Log the URL in `inputs/posting-log.csv`.
8. Check AI visibility weekly and record the result.

The kit does the sorting and scaffolding. The operator still owns judgment.

## Advanced: Autopilot

Autopilot is the advanced lane. Use it after you have a real profile, a few finished comments, and a feel for which subreddits are worth entering.

- `L0 draft` - build the queue and stop. No posting.
- `L1 assisted` - prepare comments for approval. You still click post.
- `L2 scheduled` - post rule-approved comments on a capped cadence.

Dry run:

```bash
python3 scripts/autopilot.py --brand acme --autonomy L0
```

Scheduled run:

```bash
python3 scripts/autopilot.py --brand acme --autonomy L2 --adapter cdp --live
```

L2 runs the pre-post gate, respects the cadence caps, and pauses if removals or mod replies show up in the account-health window. See `docs/runbooks/operator-runbook.md` for the full operating procedure.

## Guardrails

The point is not to hide the brand. The point is to write something useful enough that the thread is better with you in it.

The code enforces the boring parts:

- Disclosure is on by default.
- Comment briefs default to `REVISE`, not `PASS`.
- Aggressive cadence fails validation.
- Farmed, rotated, fake, or shared-account setups fail validation.
- Posting is blocked when QA fails.
- The loop pauses after removals or mod replies inside the account-health window.

Use one accountable account. Answer the question first. Mention the brand only where it helps. Treat unsourced stats as research leads until you have the underlying source.

## What Makes This Different

- It starts with Reddit threads that already have buyer intent.
- It separates verified Google rank from lower-confidence discovery leads.
- It writes comment briefs instead of pretending generated comments are finished.
- It keeps the default workflow human-owned.
- It has a real gate before posting.
- It produces proof files instead of vague "AI visibility" screenshots.

## Project Structure

```text
SKILL.md                  agent entrypoint
scripts/run-kit.py        setup, harvest, score, calendar, drafts, QA, reports
scripts/render-report.py  report.html and report.json renderer
scripts/autopilot.py      advanced L0/L1/L2 autopilot loop
autopilot/                queue, gate, account-health, posting adapters
templates/                starter config, sample threads, trackers, logs
examples/                 worked examples and failed-QA examples
evals/                    quality gate and readiness checklist
docs/runbooks/            operating and account-risk docs
docs/prompts/             prompt bank and Notion-style operating page
doctor.sh / doctor.ps1    repo smoke checks
```

## Honest Limits

- This does not guarantee AI citations.
- It does not make your own site authoritative.
- AI visibility is lagging signal, not instant proof.
- Reddit only works when your buyers actually ask category questions there.
- The writing still has to sound human.
- Regulated categories need their own claim review.

## More Operator Kits

This is part of the public operator-kit lane: small, practical repos that turn an AI-agent workflow into something a founder or operator can actually run.

Related kits:

- [Frontrun](https://github.com/TheMattBerman/frontrun)
- [Brand Shoot Kit](https://github.com/TheMattBerman/brand-shoot-kit)
- [Offload Kit](https://github.com/TheMattBerman/offload-kit)

## License

MIT. See `LICENSE`.

## About

Built by [Matthew Berman](https://github.com/TheMattBerman) for the Big Players newsletter and [Emerald Digital](https://emerald.digital) operator workflows.
