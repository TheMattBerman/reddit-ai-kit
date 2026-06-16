# Autopilot routine

This documents how to run the kit's posting loop on a schedule, either as a
plain cron job or as a Claude Code scheduled routine. The loop itself is
`scripts/autopilot.py`; this file is the operator-facing wrapper.

## What the loop does

`scripts/autopilot.py` orchestrates the additive pieces built in earlier phases.
It does NOT discover, score, or draft. Run the harvest first:

```
python3 scripts/run-kit.py --brand <Brand> --workspace runs/<date> --config <profile.json> run --harvest
```

That produces `outputs/scored-threads.csv` and `drafts/*.md`. Then the autopilot
loop takes over at one of three autonomy levels:

| Level | Behavior |
| ----- | -------- |
| L0 | Draft-only. Build the queue. No approval, no posting. Adapter never called. The safe default. |
| L1 | Assisted. Build the queue, leave items for per-comment human approval. No auto-posting. |
| L2 | Unattended. Build the queue, auto-approve per rules (allow-list + caps + disclosure), gate, then post with the configured adapter. |

Dry-run is the default at every level. Posting only happens at L2 with `--live`.

## Cron (plain)

```
bash scripts/install-cron.sh            # prints the crontab line + guidance
bash scripts/install-cron.sh --install  # appends it to your crontab
```

Default cadence is `0 15 * * 2,5` (Tuesday and Friday at 15:00). Override with
`--cadence '<expr>'`, and point at your files with `--policy` / `--knowledge`.

## Claude Code routine (equivalent)

The same loop runs as a scheduled Claude Code routine. Schedule a routine on the
cadence you want that runs:

```
python3 scripts/autopilot.py \
  --run-dir runs/<date> \
  --autonomy L2 \
  --adapter playwright \
  --knowledge brands/<brand>/brand-knowledge.json \
  --policy brands/<brand>/policy.json \
  --live
```

Drop `--live` while you are validating; read the printed summary and
`autopilot-summary.json` before you trust it unattended.

## Safety notes

- **Caps.** `policy.json` carries `max_per_day`, `max_per_subreddit_week`, and
  `cooldown_hours`. The pre-post gate enforces them per run AND across the
  posting history you pass in. Keep them conservative.
- **Auto-pause / kill switch.** Set `policy.paused = true` to block every post
  at the gate without changing the schedule. This is the emergency stop.
- **Disclosure toggle.** `policy.disclosure` defaults to true. Every posted
  comment must carry a disclosure cue or the gate blocks it. Do not turn this
  off to post faster.
- **One account.** The Playwright adapter posts from the single logged-in Reddit
  profile at `KIT_REDDIT_PROFILE_DIR`. There is no account rotation here by
  design; account farming is out of scope and the QA gate rejects it.
- **Idempotent.** A second run on the same dir does not re-post already-posted
  items, so an overlapping schedule will not double-post.
- **Adapters.** `mock` (tests, never posts), `agent-browser` (L1, a human clicks
  submit), `playwright` (L2 unattended, optional dependency). Only `playwright`
  with `--live` posts to real Reddit with no human in the loop.
