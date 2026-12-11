#!/usr/bin/env bash
# Quality tiers, persistence and the "quality never changes gameplay" rule.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_settings_quality.py" "$EVIDENCE"
