#!/usr/bin/env bash
# Task 010: the readable feedback (prd.md sections 1-7).
#
# Contract: PORT comes from the environment; every artifact lands in
# evidence/; a failed assertion leaves the runtime alive for inspection.
#
#   export PORT=8765
#   export NO_PROXY="127.0.0.1,localhost,0.0.0.0"
#   tests/test_readable_feedback/test.sh
#
# The files follow the acceptance points of prd.md:
#   assert_pickup_ring.py    1  the pickup radius ring
#   assert_damage_indicator.py 2  the direction of the damage source
#   assert_notices.py        3 + 4a  the boss intro and the phase notice
#   assert_demo_attack.py    4b  the demonstration of the new attack
#   assert_portrait_notice.py 5  the rules of the portrait degraded mode
#   assert_result_panel.py   6  the settlement panel
#   assert_title_info.py     7  the title screen
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
export NO_PROXY="${NO_PROXY:-127.0.0.1,localhost,0.0.0.0}"
export no_proxy="$NO_PROXY"

python3 "$DIR/assert_pickup_ring.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_damage_indicator.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_notices.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_demo_attack.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_portrait_notice.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_result_panel.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_title_info.py" "$EVIDENCE" || exit 1
echo "TEST_READABLE_FEEDBACK_OK"
