#!/usr/bin/env bash
set -u
umask 077

HOME_DIR="${HOME:?HOME must be set}"
# Resolve the repo from this script's location so the checkout can live anywhere.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="$HOME_DIR/.local/state/livefile-comment-cron"
LOG="$STATE_DIR/cron.log"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
mkdir -p "$STATE_DIR"

if [ -f "$LOG" ] && [ "$(stat -c%s "$LOG" 2>/dev/null || echo 0)" -gt $((10 * 1024 * 1024)) ]; then
  for index in 4 3 2 1; do
    [ -f "$LOG.$index" ] && mv "$LOG.$index" "$LOG.$((index + 1))"
  done
  mv "$LOG" "$LOG.1"
fi

# Spread load away from top-of-hour jobs (17 */2 * * *).
sleep $((RANDOM % 120))
cd "$REPO" || exit 1

CMD=("$REPO/.venv/bin/python" -m comment_cron.run)
CONFIG="$REPO/comment_cron/config.json"
if [ ! -f "$CONFIG" ]; then
  CONFIG="$REPO/comment_cron/config.example.json"
fi
CMD+=(--config "$CONFIG")
if command -v systemd-run >/dev/null 2>&1; then
  systemd-run --user --scope -p MemoryMax=512M -p CPUQuota=50% \
    -- nice -n 19 ionice -c3 "${CMD[@]}" >> "$LOG" 2>&1 && exit 0
fi
nice -n 19 ionice -c3 "${CMD[@]}" >> "$LOG" 2>&1
