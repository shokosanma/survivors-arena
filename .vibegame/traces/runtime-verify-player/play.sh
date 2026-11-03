#!/bin/bash
# Trace: runtime-verify-player
# Recorded: 2026-11-03 17:29
#
# Edit this script to remove unnecessary steps before sharing.
set -e

TRACE_DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8765}"   # runtime port to replay against
LOG="$TRACE_DIR/logs/output.log"
mkdir -p "$TRACE_DIR/logs"

run() {
    echo "--- $* ---" >> "$LOG"
    "$@" 2>&1 | tee -a "$LOG"
}

echo "=== Trace: runtime-verify-player - $(date) ===" > "$LOG"

run vibegame play --port "$PORT" activate
run vibegame play --port "$PORT" console --clear
run vibegame play --port "$PORT" network --clear
run vibegame play --port "$PORT" refresh
run vibegame play --port "$PORT" activate
run vibegame play --port "$PORT" snapshot
run vibegame play --port "$PORT" screenshot -o "$TRACE_DIR/logs/step_006.png"
run vibegame play --port "$PORT" input -a move_right --held
run vibegame play --port "$PORT" continue -f 12
run vibegame play --port "$PORT" snapshot
run vibegame play --port "$PORT" screenshot -o "$TRACE_DIR/logs/step_010.png"
run vibegame play --port "$PORT" input -a move_right --release
run vibegame play --port "$PORT" continue -f 20
run vibegame play --port "$PORT" snapshot
run vibegame play --port "$PORT" input -a jump
run vibegame play --port "$PORT" continue -f 8
run vibegame play --port "$PORT" snapshot
run vibegame play --port "$PORT" screenshot -o "$TRACE_DIR/logs/step_017.png"
run vibegame play --port "$PORT" continue -f 75
run vibegame play --port "$PORT" snapshot
run vibegame play --port "$PORT" console

run vibegame play --port "$PORT" deactivate
echo "=== Trace complete ===" >> "$LOG"
