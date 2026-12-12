#!/usr/bin/env bash
set -euo pipefail

state="$HOME/.local/state/weibu-preview"
mkdir -p "$state"
chmod 700 "$state"

if ! command -v gh >/dev/null 2>&1; then
  echo "GitHub CLI is unavailable; rebuild the Codespace container." >> "$state/supervisor.log"
  exit 0
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI is not authenticated. Run gh auth login, then restart the Codespace." >> "$state/supervisor.log"
  exit 0
fi
if pgrep -af '[p]ython tools/preview_sync.py --watch' >/dev/null 2>&1; then
  exit 0
fi

git worktree prune
nohup python tools/preview_sync.py --watch >> "$state/supervisor.log" 2>&1 </dev/null &
echo "Started Weibu preview supervisor (PID $!)." >> "$state/supervisor.log"
