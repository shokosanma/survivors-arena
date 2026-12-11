#!/usr/bin/env bash
# Task 006: the active skills.
#   - the returning blade (Lv2 - Lv5)
#   - the chain lightning (Lv1 - Lv5)
#   - the scorching field (Lv1 - Lv5)
#   - the status marks (burn / freeze) and the boss
#   - the stinger swarm (Lv1 - Lv5)
#   - the frost nova (Lv1 - Lv5)
#   - the blood scythe (Lv1 - Lv5)
#   - the synergy matrix (Edge 14 / Edge 15)
#   - the object pool, the caps and the end of the run (Edge 7 / 16 / 17 / 19)
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_blades.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_chain.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_field.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_marks.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_swarm.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_nova.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_scythe.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_synergy.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_limits.py" "$EVIDENCE" || exit 1
echo "TEST_SKILLS_OK"
