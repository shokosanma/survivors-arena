#!/usr/bin/env bash
# Task 004: the monster roster (seven monsters) + the three phase boss.
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_monsters.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_charger.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_shield.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_edges.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_boss.py" "$EVIDENCE" || exit 1
echo "TEST_MONSTERS_OK"
