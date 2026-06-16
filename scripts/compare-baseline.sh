#!/usr/bin/env bash
# compare-baseline.sh — show what the kit adds over a naive "just Google it" baseline.
#
# The baseline gives you an undifferentiated list of every harvested thread.
# The kit gives you a scored, risk-filtered, QA-gated subset. This tool reads
# the REAL output of a run (outputs/scored-threads.csv, outputs/comment-calendar.csv,
# drafts/*.md) and prints a before/after table so the operator sees the delta.
#
# Usage:
#   scripts/compare-baseline.sh [RUN_DIR]
#
# If RUN_DIR has no outputs/scored-threads.csv (or is omitted), a quick demo run
# is generated into RUN_DIR (default ./baseline-demo) using the kit's templates,
# mirroring the documented demo-run commands.
#
# This is a demonstration tool, not a gate: if a file is missing it prints a
# clear message and exits 0.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${1:-$ROOT/baseline-demo}"
SCORED="$RUN_DIR/outputs/scored-threads.csv"

# If there is no produced output, generate a quick demo run (mirrors the
# documented init + copy templates + run sequence).
if [[ ! -s "$SCORED" ]]; then
  echo "No scored-threads.csv found in $RUN_DIR — generating a quick demo run..."
  echo ""
  python3 "$ROOT/scripts/run-kit.py" --workspace "$RUN_DIR" --config "$RUN_DIR/config.json" init >/dev/null
  cp "$ROOT/templates/config.example.json" "$RUN_DIR/config.json"
  cp "$ROOT/templates/sample-threads.csv" "$RUN_DIR/inputs/threads.csv"
  python3 "$ROOT/scripts/run-kit.py" --workspace "$RUN_DIR" --config "$RUN_DIR/config.json" run --threads "$RUN_DIR/inputs/threads.csv" >/dev/null || true
fi

if [[ ! -s "$SCORED" ]]; then
  echo "Still no $SCORED — cannot build a comparison. Nothing to do."
  exit 0
fi

CALENDAR="$RUN_DIR/outputs/comment-calendar.csv"
DRAFTS_DIR="$RUN_DIR/drafts"

python3 - "$SCORED" "$CALENDAR" "$DRAFTS_DIR" <<'PY'
import csv, glob, os, sys

scored_path, calendar_path, drafts_dir = sys.argv[1], sys.argv[2], sys.argv[3]

def read_rows(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    with open(path, newline="") as f:
        return list(csv.DictReader(f))

scored = read_rows(scored_path) or []
total = len(scored)

def label(r):
    return (r.get("risk_label") or "").strip().upper()

primary = [r for r in scored if label(r) == "PRIMARY"]
backup  = [r for r in scored if label(r) == "BACKUP"]
watch   = [r for r in scored if label(r) == "WATCH"]
reject  = [r for r in scored if label(r) == "REJECT"]
postable = len(primary) + len(backup)

# Reasons a row was filtered out are recorded in the notes column as
# "Risk gates: ...". Count buyer-intent vs risk/safety rejections.
def notes(r):
    return (r.get("notes") or "").lower()

no_intent = 0
risk_filtered = 0
RISK_CUES = (
    "account farming", "fake testimonial", "regulated", "guaranteed",
    "forbidden claim", "not a reddit thread", "fake/example",
)
for r in scored:
    if label(r) in ("WATCH", "REJECT"):
        n = notes(r)
        if "below primary/backup threshold" in n or "keyword rejected" in n or "intent" in n:
            no_intent += 1
        if any(c in n for c in RISK_CUES):
            risk_filtered += 1

# Unsafe-language catches: any row whose risk gates tripped a safety/abuse cue.
unsafe_catches = sum(1 for r in scored if any(c in notes(r) for c in RISK_CUES))

# Drafts flagged REVISE / DO NOT POST by automated QA.
revise = 0
donotpost = 0
brief_count = 0
for p in sorted(glob.glob(os.path.join(drafts_dir, "*.md"))):
    if os.path.basename(p) == "INDEX.md":
        continue
    brief_count += 1
    txt = open(p, encoding="utf-8", errors="replace").read().upper()
    if "VERDICT: DO NOT POST" in txt:
        donotpost += 1
    elif "VERDICT: REVISE" in txt:
        revise += 1

cal = read_rows(calendar_path)
cal_n = len(cal) if cal is not None else None

bar = "=" * 64
print(bar)
print("BASELINE  vs  KIT  —  what the kit adds over 'just Google it'")
print(bar)
print()
print('  Baseline ("just Google it / dump the list"):')
print(f"    - candidate threads (unscored, undifferentiated) : {total}")
print()
print("  Kit (scored, risk-filtered, QA-gated):")
print(f"    - PRIMARY targets (lead with these)              : {len(primary)}")
print(f"    - BACKUP targets                                 : {len(backup)}")
print(f"    - postable subset (PRIMARY + BACKUP)             : {postable}")
print(f"    - WATCH (needs review, kept off calendar)        : {len(watch)}")
print(f"    - REJECTED (no buyer-intent or risk)             : {len(reject)}")
print(f"    - unsafe-language catches (risk gates tripped)   : {unsafe_catches}")
if brief_count:
    print(f"    - drafts flagged REVISE by QA                    : {revise}")
    print(f"    - drafts flagged DO NOT POST by QA               : {donotpost}")
else:
    print("    - drafts: none generated in this run")
if cal_n is not None:
    print(f"    - rows promoted to posting calendar              : {cal_n}")
print()
print("  Delta:")
filtered = total - postable
pct = (filtered / total * 100) if total else 0
print(f"    The baseline hands you {total} undifferentiated rows.")
print(f"    The kit narrows that to {postable} risk-cleared, QA-gated target(s),")
print(f"    filtering out {filtered} ({pct:.0f}%) as off-intent or unsafe before you touch Reddit.")
print(bar)
PY
