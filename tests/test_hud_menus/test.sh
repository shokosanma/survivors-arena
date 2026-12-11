#!/usr/bin/env bash
# HUD shell, the four menus and their freeze behaviour.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_hud_menus.py" "$EVIDENCE"
