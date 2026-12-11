"""The charger walks around the altar (task 007, PRD 2.1).

The charger used to walk straight at the player. The altar north of the
spawn point (x 1160-1280 / y 680-800) stopped it for good: the state
machine stayed in `approach` and the monster never attacked.

The suite fast-forwards the simulation (the game logic plus the physics
step) and watches the state machine of the charger.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from monsterkit import Suite  # noqa: E402

suite = Suite(EVIDENCE)
suite.reset()
suite.start_combat()
suite.quiet_field()

ALTAR = {"left": 1160, "right": 1280, "top": 680, "bottom": 800}
PLAYER = {"x": 1200, "y": 900}

print("== the charger goes around the altar ==")
suite.move_player(PLAYER["x"], PLAYER["y"])
suite.calm_player()
suite.spawn("charger", 1200, 640)
suite.settle()
start = suite.enemy("charger")
check(start is not None, "the charger is on the field")
check(start["y"] < ALTAR["top"],
      f"the charger starts north of the altar ({start['y']:.1f})")

# 15 seconds of game time: the logic update and the physics step run in the
# same loop, so the monster really walks.
run = suite.rt.eval("""
const scene = sceneTree.phaserScene;
const world = scene.physics.world;
const enemy = sceneTree.findByTag('enemy')[0];
const obj = enemy.getPhysicsObject();
const states = [];
let closest = 1e9;
let facingDot = -1;
let stuck = 0;
let lastX = obj.x;
let lastY = obj.y;
for (let i = 0; i < 900; i++) {
  sceneTree.propagateUpdate(sceneTree.root, 1 / 60);
  world.update(i * 16.6667, 16.6667);
  world.postUpdate();
  const state = enemy.runtimeState().state;
  if (states[states.length - 1] !== state) states.push(state);
  const distance = Math.hypot(obj.x - 1200, obj.y - 900);
  if (distance < closest) closest = distance;
  // While it walks, the charger has to face the player: the sand line and
  // the dash direction are read off the sprite.
  if (state === 'approach') {
    const facing = enemy.runtimeState().facing;
    const length = distance || 1;
    const dot = (facing.x * (1200 - obj.x) + facing.y * (900 - obj.y)) / length;
    if (dot > facingDot) facingDot = dot;
  }
  // A monster that stands still on the northern edge of the altar is the
  // old bug: it never moves again. Only the approach counts: the stun
  // after a dash is a deliberate pause.
  const still = Math.hypot(obj.x - lastX, obj.y - lastY) < 0.05;
  if (state === 'approach' && still) stuck++; else stuck = 0;
  lastX = obj.x;
  lastY = obj.y;
}
return {states: states, x: obj.x, y: obj.y, closest: closest, stuck: stuck,
        facingDot: facingDot};
""")

final = suite.enemy("charger")
start_distance = math.hypot(start["x"] - PLAYER["x"], start["y"] - PLAYER["y"])
suite.dump("charger_altar.json", {"states": run["states"], "start": start, "final": final,
                                  "closest": run["closest"], "stuckFrames": run["stuck"]})

check(len(run["states"]) > 1 or run["states"][0] != "approach",
      f"the charger left the approach state ({run['states']})")
check("windup" in run["states"] or "dash" in run["states"] or "stun" in run["states"],
      f"the charger charged the player ({run['states']})")
check(run["closest"] < 100,
      f"the charger reached the player (closest {run['closest']:.1f}px, "
      f"start {start_distance:.1f}px)")
check(run["stuck"] < 60,
      f"the charger never stands still on the altar ({run['stuck']} frames)")

print("== the charger faces the player while it walks ==")
check(run["facingDot"] > 0.5,
      f"the charger looks at the player while it approaches ({run['facingDot']:.2f})")

print("== the console stays clean ==")
errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("CHARGER_OK")
