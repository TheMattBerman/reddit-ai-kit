#!/usr/bin/env bash
# Install the Reddit AI Kit as a skill into Claude Code and Codex.
# Idempotent: safe to re-run. Copies the skill file plus the runner, templates,
# evals, and references the skill needs to operate.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
SKILL_NAME="reddit-ai-kit"
TARGET_ROOTS=("$HOME/.claude/skills" "$HOME/.codex/skills")

usage() {
  cat <<'EOF'
Usage: bash install.sh [--target-root DIR]

Installs the Reddit AI Kit skill into:
  ~/.claude/skills/reddit-ai-kit
  ~/.codex/skills/reddit-ai-kit

Options:
  --target-root DIR   Install into one custom skills root instead.
  --help, -h          Show this help.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target-root)
      [[ $# -ge 2 ]] || { echo "--target-root needs a directory" >&2; exit 2; }
      TARGET_ROOTS=("$2")
      shift 2
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

install_into() {
  local root="$1"
  local dest="$root/$SKILL_NAME"
  mkdir -p "$dest"
  cp "$SRC/SKILL.md" "$dest/SKILL.md"
  # Bundle what the skill drives at runtime.
  for d in scripts autopilot templates evals examples; do
    if [ -d "$SRC/$d" ]; then
      rm -rf "${dest:?}/$d"
      cp -R "$SRC/$d" "$dest/$d"
    fi
  done
  for f in doctor.sh doctor.ps1 package.json; do
    [ -f "$SRC/$f" ] && cp "$SRC/$f" "$dest/$f"
  done
  for d in docs/runbooks docs/prompts; do
    if [ -d "$SRC/$d" ]; then
      mkdir -p "$dest/$(dirname "$d")"
      rm -rf "${dest:?}/$d"
      cp -R "$SRC/$d" "$dest/$d"
    fi
  done
  echo "  installed -> $dest"
}

echo "Installing $SKILL_NAME ..."
for root in "${TARGET_ROOTS[@]}"; do
  install_into "$root"
done

cat <<'EOF'

Done. Next steps:
  1. bash doctor.sh
  2. python3 scripts/run-kit.py --brand <brand> setup
     then edit brands/<brand>/profile.json and set setup_status: ready
  3. python3 scripts/run-kit.py --brand <brand> --run-date <YYYY-MM-DD> run --harvest

The agent scaffolds threads and comment drafts. You approve and post.
EOF
