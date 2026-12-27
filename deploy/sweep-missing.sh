#!/usr/bin/env bash
# Cron entrypoint: stage documents whose source file has stayed unreachable.
# Same conventions as comment_cron/run.sh (umask, log rotation, jitter, low priority).
set -u
umask 077

HOME_DIR="${HOME:?HOME must be set}"
LF="$HOME_DIR/.local/bin/lf"
STATE_DIR="$HOME_DIR/.local/state/livefile-sweep"
LOG="$STATE_DIR/cron.log"
mkdir -p "$STATE_DIR"

if [ -f "$LOG" ] && [ "$(stat -c%s "$LOG" 2>/dev/null || echo 0)" -gt $((10 * 1024 * 1024)) ]; then
  for index in 4 3 2 1; do
    [ -f "$LOG.$index" ] && mv "$LOG.$index" "$LOG.$((index + 1))"
  done
  mv "$LOG" "$LOG.1"
fi

# Spread load away from top-of-hour jobs.
sleep $((RANDOM % 120))

if [ ! -x "$LF" ]; then
  echo "$(date -Is) lf not found: $LF" >> "$LOG"
  exit 1
fi

nice -n 19 ionice -c3 "$LF" lifecycle sweep-missing >> "$LOG" 2>&1
