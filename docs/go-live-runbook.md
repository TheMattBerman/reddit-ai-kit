# Go-Live Runbook: turning on the autopilot

This is the step-by-step to take the kit from dry-run to actually posting on a
schedule. Read it once before you flip `--live`. Nothing here posts until the
final step, and even then only comments you approved.

The model: the **brain** (the agent + this kit) finds threads, scores them,
drafts comments, and gates them. The **hands** (a posting adapter) submit only
what passed the gate. You stay in the loop at the approval step.

---

## 0. One-time setup

### Install the kit and the browser hands

```bash
cd ~/Documents/Github/reddit-ai-kit
bash install.sh                 # installs the skill into ~/.claude and ~/.codex
bash doctor.sh                  # should end: doctor: PASS

# the unattended adapter needs Playwright + a Chromium
pip install playwright
playwright install chromium
```

### Log into Reddit once, in a dedicated browser profile

You have two posting "hands". Pick one and log into it one time, by hand.

#### Option A: Playwright

The Playwright adapter drives a persistent browser profile that stays logged in.
Pick a directory and log in there one time, by hand:

```bash
export KIT_REDDIT_PROFILE_DIR="$HOME/.config/reddit-ai-kit/profile"
mkdir -p "$KIT_REDDIT_PROFILE_DIR"
# open that profile and log into your real, accountable Reddit account once:
python3 - <<'PY'
import os
from playwright.sync_api import sync_playwright
d = os.environ["KIT_REDDIT_PROFILE_DIR"]
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(d, headless=False)
    ctx.new_page().goto("https://www.reddit.com/login")
    input("Log in in the window, then press Enter here to save the session...")
    ctx.close()
PY
```

#### Option B: agent-browser (Vercel CLI)

The `agent-browser-cli` adapter drives Vercel's `agent-browser` Bash CLI. Install
it once (the operator does this, not the kit):

```bash
npm install -g agent-browser && agent-browser install
```

Then log into Reddit one time, by hand, in a named session that the adapter
reuses on every run:

```bash
agent-browser --session reddit-ai-kit --headed open https://www.reddit.com/login
# log in by hand in the window that opens
```

After that, select this hand with `--adapter agent-browser-cli` in both the
dry-run and `--live` commands below (it replaces `--adapter playwright`). No
`KIT_REDDIT_PROFILE_DIR` is needed for this option; the agent-browser session
holds the login.

Session-persistence caveat for unattended cron: scheduled runs only work if your
agent-browser version persists that logged-in session across separate
invocations. Confirm it does before scheduling. If the session does not persist,
a cron run lands on the login wall, finds no reply box, and records "error"
(never a false "posted").

Use ONE real account you can stand behind. The kit is built around a single
accountable identity, not a farm.

#### Option C: CDP attach (recommended, drive your real logged-in browser)

This is the most reliable and most ban-resistant hand. Instead of launching a
fresh automation browser (which trips Reddit's bot challenge), the `cdp` adapter
attaches over the Chrome DevTools Protocol to your own already-running, logged-in
browser and drives your real Reddit session. That real session sails through the
checks a fresh browser fails. Validated live against Reddit.

Install the Node helper's one dependency once (the operator does this, not the
kit). No browser download is needed: it connects to your running browser.

```bash
npm install -g playwright-core
# or, local to the kit: npm install playwright-core
```

Launch your browser with the remote debugging port, then log into Reddit normally
in that window:

```bash
# Google Chrome:
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9222
# or any Chromium-based browser, e.g. Comet:
/Applications/Comet.app/Contents/MacOS/Comet --remote-debugging-port=9222
# then log into Reddit by hand in that window
```

After that, select this hand with `--adapter cdp` in both the dry-run and
`--live` commands below (it replaces `--adapter playwright`). The adapter reads
`KIT_CDP_URL` if set, defaulting to `http://localhost:9222`. No
`KIT_REDDIT_PROFILE_DIR` is needed for this option; your running browser holds the
login.

Dry-run is plan-only by default. To actually stage the comment in the live
browser during a dry run (a useful preview, no submit), set `KIT_CDP_STAGE=1`.

Unattended caveat: scheduled runs only work if your browser stays running with
the debug port open across runs. If the browser is closed or the port is down,
the helper records "error" (never a false "posted").

Security note: the debug port exposes browser control to anything on localhost.
Close the browser (or stop the debug port) when you are done.

### Provider keys (discovery)

Discovery needs one search provider. Set the keys in your shell or a sourced
env file:

- DataForSEO (best, real Google rank): `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`
- or ScrapeCreators (real Reddit search): `SCRAPECREATORS_API_KEY`

---

## 1. Set up the brand

```bash
python3 scripts/run-kit.py --brand <brand> setup
# edit brands/<brand>/profile.json: real positioning, competitors, approved_claims,
# the disclosure line, your real keywords. set setup_status: ready
```

Optional but recommended, the comment-quality fuel:

```bash
# crawl the brand and let the agent fill brand-knowledge.json (see scripts/brand-learn.py)
python3 scripts/brand-learn.py --brand <brand> --website https://<brand-domain>
```

---

## 2. Discover real threads

```bash
RUN=$(date +%F)
python3 scripts/run-kit.py --brand <brand> --run-date $RUN init

# real Google-ranked threads (preferred):
python3 scripts/harvest-dataforseo.py --brand <brand> --run-date $RUN --limit 8
# or real Reddit-search threads:
# python3 scripts/harvest-scrapecreators.py --brand <brand> --run-date $RUN --limit 8
```

---

## 3. Score, draft, and confirm subreddit rules

```bash
python3 scripts/run-kit.py --brand <brand> --run-date $RUN run     # score + draft
```

Harvested threads default to `WATCH` until you confirm the subreddit allows
disclosed recommendations. Open `outputs/scored-threads.csv`, and for each
subreddit you have checked, set `subreddit_rules_known` to `yes`, then re-run
`run` so those threads become postable and get drafts. This is the one human
gate you should not skip: it is what keeps you out of subreddits that remove
self-promotion.

Optional, sharpen drafts from past corrections and brand knowledge:

```bash
python3 scripts/apply-corrections.py brands/<brand>/runs/$RUN
python3 scripts/enrich-drafts.py brands/<brand>/runs/$RUN --knowledge brands/<brand>/brand-knowledge.json
```

---

## 4. Build the queue and approve

```bash
python3 scripts/build-queue.py brands/<brand>/runs/$RUN
```

Then finish each draft in your own voice and approve. Three ways:

```bash
# per comment (recommended for the first weeks):
python3 scripts/approve.py brands/<brand>/runs/$RUN --item <id> --comment "<your finished comment>"

# batch approve everything already at QA PASS:
python3 scripts/approve.py brands/<brand>/runs/$RUN --all-passing

# rule-based (L2): auto-approve PASS items in allow-listed subreddits within caps
python3 scripts/approve.py brands/<brand>/runs/$RUN --rules --policy brands/<brand>/policy.json
```

A `policy.json` controls the gate. Sensible start:

```json
{
  "disclosure": true,
  "max_per_day": 2,
  "max_per_subreddit_week": 1,
  "cooldown_hours": 48,
  "allow_subreddits": ["r/PPC", "r/FacebookAds", "r/SaaS"],
  "paused": false
}
```

---

## 5. Dry-run the post (this still posts nothing)

Always do one dry run first. It runs the pre-post gate and stages every action
without submitting:

```bash
python3 scripts/post-queue.py --run-dir brands/<brand>/runs/$RUN --adapter playwright
# (no --live, so it stages only)
```

Read `post-results.json`. Anything `blocked` tells you which gate tripped
(QA not PASS, missing disclosure, cap exceeded, paused). Fix and re-stage until
the items you want all show `staged`.

---

## 6. Go live

Only the items you approved, that passed the gate, get posted. Start small
(`--limit 1` or `2`):

```bash
python3 scripts/autopilot.py \
  --brand <brand> --run-date $RUN \
  --autonomy L2 --adapter playwright \
  --policy brands/<brand>/policy.json \
  --limit 2 --live
```

Watch the first one post in the browser window. Confirm it looks like you, not
a bot. Check the thread an hour later.

### Autonomy levels

- **L0** draft only, never posts.
- **L1** assisted: the agent stages each comment in your browser, you hit submit.
  (`--autonomy L1`, or use the `agent-browser` adapter.)
- **L2** scheduled: rule-approved comments post on a pace, with caps and
  auto-pause. This is the set-and-forget mode.

---

## 7. Schedule it (twice a week)

```bash
bash scripts/install-cron.sh                 # prints the crontab line
bash scripts/install-cron.sh --install       # installs it (default: Tue + Fri, 15:00)
```

The cron runs the full loop: discover, draft, rule-approve, gate, post the due
queue, verify survival, render the report. See `routines/autopilot.md` for the
Claude Code routine version.

---

## 8. Watch it, and the kill switch

- Every run re-renders `report.html` with posting status (POSTED / SCHEDULED /
  REMOVED) and an autopilot banner. Open it after each run.
- `account-health.py` checks survival of past posts. A single removal or mod
  reply sets `policy.paused = true`, and the pre-post gate then blocks all
  posting until you clear it. The autopilot stops itself before it digs a hole.
- Manual stop any time:

```bash
python3 - <<'PY'
import importlib.util, sys, pathlib
p = pathlib.Path("scripts").resolve()  # adjust if needed
spec = importlib.util.spec_from_file_location("ah", "autopilot/account_health.py")
# simplest: just edit brands/<brand>/policy.json and set "paused": true
PY
# or just:
#   set "paused": true in brands/<brand>/policy.json
```

To resume, set `paused` back to `false` after you have looked at why it paused.

---

## What good looks like in week one

- 2 to 4 posted comments, none removed.
- Each one answered the thread's real question before the mention.
- The visibility tracker (`trackers/ai-visibility-tracker.csv`) has the prompts
  you are checking weekly in ChatGPT, Perplexity, Gemini, and Claude.
- AI mentions lag. Expect movement in 30 to 90 days, not this week. Log evidence
  (dated model, prompt, exact wording, capture URL) when the brand shows up.

If a subreddit removes a comment, drop it from `allow_subreddits` and move on.
The point is durable, useful answers on threads that keep getting read.
