#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PID_FILE="$ROOT_DIR/data/logs/spot_inflow_monitor.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "pid file not found"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  sleep 1
  if kill -0 "$PID" 2>/dev/null; then
    kill -9 "$PID"
  fi
  echo "stopped pid=$PID"
else
  echo "process not running pid=$PID"
fi

rm -f "$PID_FILE"
