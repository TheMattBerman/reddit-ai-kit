#!/usr/bin/env bash
# Remove installed Reddit AI Kit skill copies.
set -euo pipefail

SKILL_NAME="reddit-ai-kit"

usage() {
  cat <<'EOF'
Usage: bash uninstall.sh [--yes] [--target-root DIR]

Removes installed skill folders from:
  ~/.claude/skills/reddit-ai-kit
  ~/.codex/skills/reddit-ai-kit

This does not remove this repo or any brand run folders inside it.
EOF
}

YES=0
TARGET_ROOTS=("$HOME/.claude/skills" "$HOME/.codex/skills")

while [[ $# -gt 0 ]]; do
  case "$1" in
    --yes|-y)
      YES=1
      shift
      ;;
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

if [[ "$YES" != "1" ]]; then
  echo "This will remove installed $SKILL_NAME skill copies. Re-run with --yes to confirm." >&2
  exit 2
fi

for root in "${TARGET_ROOTS[@]}"; do
  dest="$root/$SKILL_NAME"
  if [[ -d "$dest" ]]; then
    rm -rf "$dest"
    echo "removed -> $dest"
  else
    echo "not installed -> $dest"
  fi
done
