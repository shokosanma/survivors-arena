#!/usr/bin/env bash
# The round-2 combat loop: experience, level-up cards, skills, boss, settlement.
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_combat_loop.py" "$EVIDENCE"
