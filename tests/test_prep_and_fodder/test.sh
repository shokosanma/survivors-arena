#!/usr/bin/env bash
# Task 009: the run preparation (level budget, difficulty, starter skill) and
# the low threat fodder.
# Contract: PORT comes from the environment; every artifact lands in
# evidence/; a failed assertion leaves the runtime alive for inspection.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_card_pool.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_skill_shapes.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_berserk.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_boss_budget.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_difficulty.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_starter_skill.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_fodder.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_icons.py" "$EVIDENCE" || exit 1
echo "TEST_PREP_AND_FODDER_OK"
