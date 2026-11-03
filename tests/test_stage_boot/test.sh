#!/usr/bin/env bash
# Boot smoke: the game must load into Stage 1, render a non-blank canvas and
# log no console error.
#
# Usage: PORT=<runtime port> ./test.sh
# Contract: reads PORT from env, writes every artifact under ./evidence/,
# exits non-zero on assertion failure and leaves the runtime alive.
set -uo pipefail

: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

# The runtime is a local process: it must not be routed through an HTTP proxy.
export NO_PROXY="127.0.0.1,localhost,${NO_PROXY}"
export HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy=

play() { vibegame play --port "$PORT" "$@"; }

play console --clear >/dev/null 2>&1
play activate >/dev/null || { echo "FAIL: could not activate runtime on port $PORT"; exit 1; }

play snapshot > "$EVIDENCE/snapshot-boot.json" || { echo "FAIL: snapshot failed"; exit 1; }
play screenshot -o "$EVIDENCE/boot.png" >/dev/null || { echo "FAIL: screenshot failed"; exit 1; }
play console > "$EVIDENCE/console.json" || { echo "FAIL: console read failed"; exit 1; }

python3 "$DIR/assert_stage_boot.py" "$EVIDENCE/snapshot-boot.json" || exit 1
python3 "$DIR/assert_canvas_not_blank.py" "$EVIDENCE/boot.png" || exit 1
python3 "$DIR/assert_console_no_error.py" "$EVIDENCE/console.json" || exit 1

echo "PASS test_stage_boot (port $PORT)"
exit 0
