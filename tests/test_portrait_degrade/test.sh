#!/usr/bin/env bash
# Portrait guidance mask and the portrait degraded mode.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_portrait_degrade.py" "$EVIDENCE"
