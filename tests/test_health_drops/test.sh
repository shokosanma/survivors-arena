#!/usr/bin/env bash
# The health drop: the green orb that restores health.
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_health_drops.py" "$EVIDENCE"
