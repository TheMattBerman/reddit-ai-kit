#!/usr/bin/env bash
# install-cron.sh: print (and optionally install) a crontab line that runs the
# autopilot loop on a cadence.
#
# By default this PRINTS the crontab line and guidance and changes nothing.
# Pass --install to append the line to the current user's crontab.
#
# SAFETY: the generated line runs the autopilot at L2 with the Playwright
# adapter and --live, which is the only configuration that posts to Reddit
# unattended. Only install this once you have:
#   1. pip install playwright && playwright install chromium
#   2. exported KIT_REDDIT_PROFILE_DIR to a browser profile already logged into
#      the ONE Reddit account you post from
#   3. set generous-but-real caps in your policy.json (max_per_day,
#      max_per_subreddit_week, cooldown_hours) and confirmed disclosure is on
#   4. run a DRY-RUN first (drop --live) and read the printed summary
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CADENCE="0 15 * * 2,5"   # default: 15:00 every Tuesday and Friday
INSTALL=0
POLICY=""
KNOWLEDGE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install) INSTALL=1; shift ;;
    --cadence) CADENCE="$2"; shift 2 ;;
    --policy) POLICY="$2"; shift 2 ;;
    --knowledge) KNOWLEDGE="$2"; shift 2 ;;
    -h|--help)
      echo "usage: install-cron.sh [--install] [--cadence '<cron expr>'] [--policy FILE] [--knowledge FILE]"
      echo "  default cadence: '$CADENCE' (Tue + Fri at 15:00)"
      echo "  default: PRINT only. --install appends to your crontab."
      exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

CMD="cd $ROOT && python3 scripts/autopilot.py --autonomy L2 --adapter playwright --live"
if [[ -n "$KNOWLEDGE" ]]; then CMD="$CMD --knowledge $KNOWLEDGE"; fi
if [[ -n "$POLICY" ]]; then CMD="$CMD --policy $POLICY"; fi
CMD="$CMD --run-dir $ROOT/runs/\$(date +\%Y-\%m-\%d)"

LINE="$CADENCE $CMD >> $ROOT/autopilot-cron.log 2>&1"

echo "# Reddit AI Kit autopilot crontab line:"
echo "$LINE"
echo
echo "# Notes:"
echo "#  - Posting is UNATTENDED at L2 with --live. Remove --live for a dry run."
echo "#  - Requires KIT_REDDIT_PROFILE_DIR in the cron environment (logged-in Reddit profile)."
echo "#  - The run dir must already be harvested (run-kit.py ... run --harvest) before this fires,"
echo "#    or schedule a harvest step ahead of it."
echo "#  - Caps, disclosure, cooldown, and the kill switch (policy.paused=true) all still apply."

if [[ "$INSTALL" -eq 1 ]]; then
  TMP="$(mktemp)"
  crontab -l 2>/dev/null > "$TMP" || true
  if grep -Fq "scripts/autopilot.py" "$TMP"; then
    echo
    echo "autopilot cron line already present; not adding a duplicate." >&2
    rm -f "$TMP"
    exit 0
  fi
  echo "$LINE" >> "$TMP"
  crontab "$TMP"
  rm -f "$TMP"
  echo
  echo "installed. review with: crontab -l"
fi
