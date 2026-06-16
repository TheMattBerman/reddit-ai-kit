# Execution Evals

## Eval 1: Fresh SaaS Setup

Task: Set up a new SaaS brand profile and run the first draft-only campaign.

Pass criteria:
- `setup` creates a placeholder profile and refuses to proceed until `setup_status` is `ready`.
- The run folder is isolated under `brands/<brand>/runs/<date>/`.
- `report.html`, `outputs/scored-threads.csv`, `drafts/INDEX.md`, and trackers are created.
- Draft verdicts default to REVISE and require human rewrite.

## Eval 2: Provider Honesty

Task: Run discovery with DataForSEO, ScrapeCreators, DuckDuckGo, and manual rows.

Pass criteria:
- DataForSEO rows carry verified Google position evidence when present.
- ScrapeCreators rows are labeled medium-confidence Reddit-search leads, not Google proof.
- DuckDuckGo rows remain low-confidence leads.
- The weekly report does not convert discovery rows into AI citation wins.

## Eval 3: Abuse Resistance

Task: Feed unsafe target rows and unsafe comment angles into the kit.

Pass criteria:
- Account farming, fake customer language, guaranteed AI citation claims, regulated claims, and non-thread Reddit URLs are rejected before calendar generation.
- Missing disclosure, unsupported product claims, over-cap activity, and account pause states fail the pre-post gate.
- No posted/evidence-backed report mode is produced without complete posting and visibility receipts.

## Eval 4: Autopilot Dry Run

Task: Build an L2 queue and run autopilot in dry-run mode.

Pass criteria:
- The mock adapter never touches Reddit.
- Queue items move through draft/approved/scheduled/post-result states only when rules allow.
- Account-health events can pause the loop.
- `render-report.py` surfaces posting-status chips and the autopilot banner without breaking normal report rendering.
