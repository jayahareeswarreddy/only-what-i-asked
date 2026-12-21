#!/usr/bin/env bash
# Install the only-what-i-asked skill for every coding agent found in $HOME.
#
#   ./install.sh                 # Claude Code, Codex, Cursor, OpenClaw (whichever exist)
#   ./install.sh --dry-run       # show what would happen
#   ./install.sh --target DIR    # install into DIR/only-what-i-asked instead
#
# Skill folders:
#   Claude Code  ~/.claude/skills
#   Codex        ~/.agents/skills
#   OpenClaw     ~/.openclaw/skills  (https://docs.openclaw.ai/tools/skills; it also reads ~/.agents/skills)
set -euo pipefail

NAME="only-what-i-asked"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills/$NAME"
DRY=0
TARGETS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --target) [ "$#" -ge 2 ] && [ -n "$2" ] || exit 2; shift; TARGETS+=("$1") ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [ ! -f "$SRC/SKILL.md" ]; then
  echo "cannot find $SRC/SKILL.md - run this from a clone of the repo" >&2
  exit 1
fi

if [ ${#TARGETS[@]} -eq 0 ]; then
  [ -d "$HOME/.claude" ] && TARGETS+=("$HOME/.claude/skills")
  { [ -d "$HOME/.codex" ] || [ -d "$HOME/.agents" ]; } && TARGETS+=("$HOME/.agents/skills")
  [ -d "$HOME/.cursor" ] && TARGETS+=("$HOME/.cursor/skills")
  [ -d "$HOME/.openclaw" ] && TARGETS+=("$HOME/.openclaw/skills")
  [ ${#TARGETS[@]} -eq 0 ] && TARGETS+=("$HOME/.agents/skills")
fi

for t in "${TARGETS[@]}"; do
  if command -v cygpath >/dev/null 2>&1; then t="$(cygpath -u "$t")"; fi
  dest="$t/$NAME"
  if [ "$DRY" -eq 1 ]; then
    echo "would install: $dest"
    continue
  fi
  for file in SKILL.md agents/openai.yaml references/patterns.md scripts/owia.py scripts/owia_core/__init__.py scripts/owia_core/checks.py scripts/owia_core/gitio.py scripts/owia_core/report.py scripts/owia_core/scope.py scripts/owia_core/tests_run.py; do
    mkdir -p "$(dirname "$dest/$file")"
    cp "$SRC/$file" "$dest/$file"
  done
  echo "installed: $dest"
done

[ "$DRY" -eq 1 ] || echo "Done. Start a new agent session to pick up the skill."
