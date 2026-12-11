#!/usr/bin/env bash
# Task 005: the real art is wired in, the quality tier never changes a
# judgement, the degraded portrait mode is honest and the phone layout holds.
#   - the manifest is complete and every path really exists
#   - the sprites are the ones the runtime asks for (player / 8 monsters / boss)
#   - the colliders did not follow the art
#   - at the density cap the game still runs and the effects stay capped
#   - high and low agree on every gameplay value
#   - the portrait mask has a rotate icon, the degraded mode thins the spawn
#     rate and every overlay button is big enough for a thumb
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_manifest.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_art_runtime.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_perf_quality.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_mobile.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_audio.py" "$EVIDENCE" || exit 1
echo "TEST_POLISH_OK"
