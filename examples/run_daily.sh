#!/usr/bin/env bash
# Build one day's Looki vlog and diary, logging to logs/looki-<date>.log.
# Usage: examples/run_daily.sh [YYYY-MM-DD]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DAY="${1:-$(date +%F)}"
if [ "$#" -gt 0 ]; then
    shift
fi
PYTHON="${PYTHON:-python3}"
LOG_DIR="$ROOT/logs"
LOG="$LOG_DIR/looki-${DAY}.log"

mkdir -p "$LOG_DIR" || exit 1
cd "$ROOT" || exit 1

printf '%s build started: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$DAY" >> "$LOG"
"$PYTHON" scripts/pipeline.py --date "$DAY" "$@" 2>&1 | tee -a "$LOG"
status=${PIPESTATUS[0]}
printf '%s build finished: %s (exit %s)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$DAY" "$status" >> "$LOG"
exit "$status"