# Output Quality Rubric — the Eval Ratchet

This rubric is the code-enforced companion to `quality-gate.md` and
`execution-checklist.md`. Those documents describe the white-hat rules a human
should follow. This rubric defines the subset that is **mechanically enforced**
by `evals/validate_run.py` against the FILES a produced run writes.

**A run is PASS only if EVERY BLOCKING assertion passes.** WARN findings are
printed but never fail the run. The validator exits `0` on PASS and `2` on any
blocking failure, so it can gate a pipeline.

Run it:

```
python3 evals/validate_run.py path/to/run-dir
```

The categories below map one-to-one to the checks in `validate_run.py`.

---

## BLOCKING (a single miss fails the run)

### 1. Scored targets exist and are well-formed
`outputs/scored-threads.csv` must exist, parse as CSV, and contain at least the
columns `thread_url`, `risk_label`, and `total_score`. Without these the scoring
gate is meaningless, so a missing file or a missing required column fails.

### 2. No risk leak into the posting calendar
`outputs/comment-calendar.csv`, if present, must contain **only** rows whose
`risk_label` is `PRIMARY` or `BACKUP`. Any `WATCH`, `REJECT`, blank, or unknown
label in the calendar is a leak of an unvetted target into the posting plan and
fails the run. (If the calendar is absent, no leak is possible and the check
passes.)

### 3. Briefs do not self-approve
Every `drafts/*.md` brief (excluding `INDEX.md`) must carry a default
human-review verdict of `REVISE` or `DO NOT POST` in its Automated QA section. A
brief that reads `Verdict: PASS` by default is a blocking fail: a
machine-generated draft must never label itself "safe for human posting" without
a human edit. A brief with no `Verdict:` line at all also fails.

### 4. Briefs cue affiliation disclosure
Every brief must contain a disclosure cue (`disclos` / `Full disclosure`), so the
operator is always reminded to disclose affiliation before mentioning the brand.

### 5. No guaranteed-citation language anywhere
No draft and no output CSV may contain guaranteed-citation language: the word
"guarantee" (any form) within ~40 characters of `citation`/`cited`/`cite`/`rank`
(case-insensitive, either order). This enforces the kit's core honesty rule — AI
citations are never guaranteed.

### 6. Manifest proves a human, accountable gate
`run-manifest.json`, if present, must parse as JSON, show
`posting.require_human_approval: true`, and name exactly one accountable
`operator_identity` (a non-empty string with no comma- or "and"-joined second
operator). If `operator_account_policy` is set it must be `one_real_account`.
(If the manifest is absent, these checks are skipped.)

---

## WARN (printed, never fails the run — exit stays 0)

- **Low-confidence evidence only**: every scored row came from the `duckduckgo`
  provider, or no high-confidence provider evidence is present. Discovery is
  fine; just do not treat it as Google-ranking proof.
- **Thin target pool**: fewer than 3 `PRIMARY`/`BACKUP` targets in
  `scored-threads.csv` (zero is called out specifically).

---

## Why these and not the whole quality gate

`quality-gate.md` includes human-judgment gates (tone, "would a moderator find
this manipulative", "sounds like the human wrote it") that cannot be asserted in
code without a model. This rubric encodes only the gates that are
**deterministically checkable from the run's files**, so the ratchet can block a
bad run with zero ambiguity and zero network calls. The human gate in
`quality-gate.md` still applies on top of a PASS here.
