#!/usr/bin/env bash
# Every restart path hands back a player that can move.
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_restart_after_death.py" "$EVIDENCE"
