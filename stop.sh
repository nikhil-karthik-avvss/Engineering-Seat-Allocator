#!/usr/bin/env bash
# Stop the Engineering Seat Allocator started by ./start.sh. Demo data is kept;
# use ./start.sh --reset to start again from fresh data.
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$DIR/.run/server.pid"

PIDS=""
if [[ -f "$PID_FILE" ]]; then
  PIDS="$(cat "$PID_FILE")"
fi
# Also catch a server whose PID file was lost (matches only this project's manage.py)
PIDS="$PIDS $(pgrep -f "$DIR/manage.py runserver" || true)"
PIDS="$(echo $PIDS | tr ' ' '\n' | sort -u | xargs)"

STOPPED=0
for pid in $PIDS; do
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    for _ in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.25
    done
    kill -0 "$pid" 2>/dev/null && kill -9 "$pid"
    echo "Stopped server (PID $pid)."
    STOPPED=1
  fi
done

rm -f "$PID_FILE"
[[ "$STOPPED" == 1 ]] || echo "Server was not running."
