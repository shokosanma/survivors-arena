#!/usr/bin/env bash
# Player locomotion: holding move_right increases the hero's x, jump decreases
# the hero's y and the hero lands again.
#
# Usage: PORT=<runtime port> ./test.sh
# Contract: reads PORT from env, writes every artifact under ./evidence/,
# exits non-zero on assertion failure and leaves the runtime alive.
set -uo pipefail

: "${PORT:?PORT is required}"
DIR="$(cd "$(dirname "$0")" && pwd)"
EVIDENCE="$DIR/evidence"
mkdir -p "$EVIDENCE"

# The runtime is a local process: it must not be routed through an HTTP proxy.
export NO_PROXY="127.0.0.1,localhost,${NO_PROXY}"
export HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy=

play() { vibegame play --port "$PORT" "$@"; }

play activate >/dev/null || { echo "FAIL: could not activate runtime on port $PORT"; exit 1; }

# Deterministic start: respawn the hero on the stage spawn point, then let it
# settle on the platform before measuring.
play eval "const all=[...sceneTree.nodes.values()]; const h=all.find(n=>n.name==='Hero'); const st=all.find(n=>n.name==='Stage1'); const c=(st&&st.config)||{}; h.respawnTo(c.spawnX!=null?c.spawnX:120, c.spawnY!=null?c.spawnY:380); return {x:h.gameObject.x, y:h.gameObject.y};" > "$EVIDENCE/respawn.json" \
  || { echo "FAIL: respawn eval failed"; exit 1; }
play continue -f 20 >/dev/null || { echo "FAIL: continue failed"; exit 1; }
play snapshot > "$EVIDENCE/snapshot-before.json" || { echo "FAIL: snapshot failed"; exit 1; }

# --- move_right -----------------------------------------------------------
play input -a move_right --held >/dev/null || { echo "FAIL: input failed"; exit 1; }
play continue -f 12 >/dev/null || { echo "FAIL: continue failed"; exit 1; }
play snapshot > "$EVIDENCE/snapshot-move-right.json" || { echo "FAIL: snapshot failed"; exit 1; }
play screenshot -o "$EVIDENCE/move-right.png" >/dev/null || { echo "FAIL: screenshot failed"; exit 1; }

# --- release and settle ---------------------------------------------------
play input -a move_right --release >/dev/null || { echo "FAIL: input failed"; exit 1; }
play continue -f 20 >/dev/null || { echo "FAIL: continue failed"; exit 1; }
play snapshot > "$EVIDENCE/snapshot-prejump.json" || { echo "FAIL: snapshot failed"; exit 1; }

# --- jump -----------------------------------------------------------------
play input -a jump >/dev/null || { echo "FAIL: input failed"; exit 1; }
play continue -f 8 >/dev/null || { echo "FAIL: continue failed"; exit 1; }
play snapshot > "$EVIDENCE/snapshot-midjump.json" || { echo "FAIL: snapshot failed"; exit 1; }
play screenshot -o "$EVIDENCE/jump.png" >/dev/null || { echo "FAIL: screenshot failed"; exit 1; }

# --- landing --------------------------------------------------------------
play continue -f 75 >/dev/null || { echo "FAIL: continue failed"; exit 1; }
play snapshot > "$EVIDENCE/snapshot-landed.json" || { echo "FAIL: snapshot failed"; exit 1; }

python3 "$DIR/assert_move_right.py" "$EVIDENCE/snapshot-before.json" "$EVIDENCE/snapshot-move-right.json" || exit 1
python3 "$DIR/assert_jump.py" "$EVIDENCE/snapshot-prejump.json" "$EVIDENCE/snapshot-midjump.json" "$EVIDENCE/snapshot-landed.json" || exit 1

echo "PASS test_player_move (port $PORT)"
exit 0
