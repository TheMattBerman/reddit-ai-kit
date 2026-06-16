# Corrections reference: the correction-capture loop

The kit's QA is opinionated. `qa_text` in `scripts/run-kit.py` labels a comment
PASS or "DO NOT POST", and brief scaffolds default to "Verdict: REVISE". The
machine is right most of the time. It is not right every time.

When you disagree with the machine, capture it. That is the whole loop.

## When to run it

Run `scripts/capture-correction.py` whenever you override a QA verdict:

- The machine flagged a comment and you approved it anyway because the answer
  was genuinely useful and the disclosure was clean.
- The machine passed a comment and you rejected it because it read like a plug,
  or the subreddit rules made it a bad fit.
- You revised a comment the machine waved through and want to remember why.

## How to run it

```
python3 scripts/capture-correction.py \
  --thread <url-or-id> \
  --machine-verdict <REVISE|PASS|DO_NOT_POST> \
  --operator-verdict <APPROVED|REJECTED|REVISED> \
  --why "<one line>"
```

Each call appends one JSON record per line to `corrections/YYYY-MM-DD.jsonl`.
The corpus dir resolves from `--corpus`, else the `KIT_CORRECTIONS_DIR` env var,
else the repo-root `corrections/` directory.

A record is small on purpose: `thread`, `machine_verdict`, `operator_verdict`,
`why`, `ts`. The `why` line is the part that compounds, so write it like a note
to your future self.

## How the corpus is consumed (the closed loop)

Corrections are not write-only. Every run injects them back into the drafts.

After drafts are produced, run:

```
python3 scripts/apply-corrections.py <run-dir>
```

For each draft, `apply-corrections.py` reads the draft's `Thread:` URL, finds
matching prior corrections in the corpus (by thread URL, with a looser fallback
to the same subreddit), and appends an "Applied Corrections (learned from past
runs)" section to the draft. It also writes `corrections-applied.json` into the
run dir summarizing what matched. The next run's drafts now carry the operator's
prior judgment, so the human and the agent both see what was learned before
approval. The step is idempotent: re-running does not duplicate the section.

This is the injection that makes the loop compound rather than just log.

## Why it matters

The corpus is the kit's memory of where the automated QA was wrong. It is a
verdicts corpus: situation, machine call, your call, the reason.

Because corrections are now consumed via `apply-corrections.py` (auto-injected
into the next run's drafts), and not just logged, the operator's judgment shows
up where the next decision is made. Over time you also read these records back
and sharpen two things:

1. The QA heuristics in `scripts/run-kit.py` (where the machine is too strict or
   too loose).
2. The examples in `templates/comment-builder.md` (where a real approved comment
   teaches the shape better than a placeholder).

This is the kit's correction-capture mechanism. It is one of the three parts of
a compounding kit:

- The eval ratchet in `evals/validate_run.py`, which fails a run on a white-hat
  violation, plus the growing golden-run snapshot in `evals/golden/` that locks
  scoring labels and draft verdicts against regression.
- The baseline comparison, which keeps quality from drifting down between runs.
- This correction-capture loop, which feeds operator judgment back into the QA
  heuristics and the templates, and is now injected into every run's drafts via
  `apply-corrections.py`.

Capture the disagreement, and the kit gets a little less wrong each week.
