#!/usr/bin/env bash
# Task 011: the mobile contract of the GDD (PRD 1-11, Edge 1-23).
#   - the virtual joystick: the touch point is the origin, 60px clamp,
#     8px dead zone, no inertia, the base a quarter of the screen below the
#     player, a second finger never steals the origin
#   - the dash button: a thumb sized target, one press one dash, a visible
#     cooldown (the dimmed look and the remaining time fan)
#   - the background pause and the three second countdown
#   - the on screen caps per platform, per difficulty and in the boss phase
#   - the automatic quality downgrade (3s below 24fps, never up, locked tiers)
#   - the three card upgrade under a thumb
#   - the safe area is really avoided, not only declared
#   - the title screen really lets the player pick difficulty / skill / quality
#     (a real DOM click, not the handler behind the button)
#   - the touch targets keep their finger size on a phone scale (D7)
#   - an upright phone is playable (4:3 letterbox + the portrait HUD)
#   - the HP bar and the XP bar can be read on the sand
#   - the page does not need the internet (D8)
# Contract: PORT comes from the environment; every artifact lands in evidence/.
set -uo pipefail
: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

export PORT
python3 "$DIR/assert_joystick.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_dash.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_background_pause.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_platform_caps.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_quality_auto.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_upgrade_touch.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_safe_area.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_menu_click.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_touch_scale.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_portrait.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_status_bar.py" "$EVIDENCE" || exit 1
python3 "$DIR/assert_offline.py" "$EVIDENCE" || exit 1
echo "TEST_MOBILE_VERIFY_OK"
