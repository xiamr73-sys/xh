#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PID_FILE="$ROOT_DIR/data/logs/spot_inflow_monitor.pid"
LOG_FILE="$ROOT_DIR/data/logs/spot_inflow_monitor.out"

if [ -f "$PID_FILE" ]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    echo "RUNNING pid=$PID"
  else
    echo "NOT RUNNING (stale pid file pid=$PID)"
  fi
else
  echo "NOT RUNNING"
fi

if [ -f "$LOG_FILE" ]; then
  echo "---- last 20 log lines ----"
  tail -n 20 "$LOG_FILE"
fi
