"""Task 010 section 1: the pickup radius ring (prd.md 1.1 - 1.3).

What the PRD asks for (the acceptance points of prd.md 1.3):

  * the ring shows the current pickup radius (about 90 px at the start),
  * the ring grows with the passive "拾荒直觉" (scavenging_intuition),
  * the ring takes part in no collision and in no judgement - the magnet
    radius of the experience orbs stays the number of the build.

The ring is read from the Runtime State Contract of plan.md section 5:
the node `pickup_ring` publishes `radius`, `visible`, `x` and `y`.

The visual part of the claim ("a warm sand coloured outline, not a solid
block, below the monsters") cannot be asserted from the state: it needs the
screenshots this file writes (`ring_start.png`, `ring_scavenging.png`) and a
human / VLM look at them (prd.md 1.2).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check, close_to  # noqa: E402
from feedbackkit import RING_NODE, Suite  # noqa: E402

suite = Suite(EVIDENCE)

BASE_RADIUS = 90          # config/player.json -> pickupRadius
SCAVENGING = "scavenging_intuition"
PLAYER_X = 1200.0
PLAYER_Y = 900.0


def magnet_state(distance):
    """The state of an experience orb that waits `distance` px away.

    The magnet range of an orb is the pickup radius of the build
    (scripts/XpOrb.js): inside the range the orb homes to the player, outside
    it stays idle.  The state of the orb is therefore the judgement itself.
    """
    player = suite.player()
    x = player["x"] + distance
    y = player["y"]
    suite.rt.eval(
        "sceneTree.nodes.get('progression').spawnOrb(%f, %f, 5);"
        "return 'ok';" % (x, y)
    )
    # The orb is built asynchronously, so it needs a real frame to exist.
    suite.rt.continue_frames(2)
    orbs = suite.rt.eval(
        "return sceneTree.findByTag('xp_orb').map(o => o.runtimeState());"
    )
    state = None
    best = None
    for orb in orbs:
        gap = abs(orb["x"] - x) + abs(orb["y"] - y)
        if best is None or gap < best[0]:
            best = (gap, orb)
    if best is not None and best[0] < 12:
        state = best[1]["state"]
    # Clean the field up again, so the next probe starts from zero.
    suite.rt.eval(
        "for (const o of sceneTree.findByTag('xp_orb')) o.removeSelf?.();"
        "return 'ok';"
    )
    return state


print("== the ring shows the pickup radius of the run ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
build = suite.build()
check(build["pickupRadius"] == BASE_RADIUS,
      f"the build starts with the base radius ({build['pickupRadius']})")

ring = suite.ring()
check(ring is not None,
      f"the node {RING_NODE} is in the runtime state ({ring})")
if ring is None:
    raise SystemExit(1)
check("radius" in ring and "visible" in ring,
      f"the ring publishes radius and visible ({ring})")
close_to(ring["radius"], BASE_RADIUS, 1.0,
         "the ring radius at the start of the run")
check(ring["visible"] is True, f"the ring is drawn ({ring})")
suite.dump("ring_start.json", {"ring": ring, "build": build})
suite.shot("ring_start.png")

print("== the ring follows the player ==")
suite.move_player(PLAYER_X, PLAYER_Y)
suite.tick(0.2)
ring = suite.ring()
player = suite.player()
close_to(ring["x"], player["x"], 2.0, "the centre of the ring is on the player")
close_to(ring["y"], player["y"], 2.0, "the centre of the ring is on the player")

print("== the ring follows the passive 拾荒直觉 ==")
suite.set_passive(SCAVENGING, 1)
suite.tick(0.2)
build = suite.build()
check(build["pickupRadiusMultiplier"] > 1.0,
      f"the passive widens the pickup radius ({build['pickupRadiusMultiplier']})")
close_to(build["pickupRadius"], BASE_RADIUS * 1.25, 0.01,
         "the passive of level 1 multiplies the radius by 1.25")
ring = suite.ring()
close_to(ring["radius"], build["pickupRadius"], 1.0,
         "the ring radius after 拾荒直觉")
check(ring["radius"] > BASE_RADIUS,
      f"the ring grew with the passive ({ring['radius']} > {BASE_RADIUS})")
suite.dump("ring_scavenging.json", {"ring": ring, "build": build})
suite.shot("ring_scavenging.png")

print("== a radius of 40 or less is not drawn (prd.md Edge 2) ==")
suite.set_pickup_radius(30)
suite.tick(0.2)
ring = suite.ring()
check(ring["visible"] is False,
      f"a radius of 30 px is not drawn ({ring})")
check(ring["radius"] <= 40,
      f"the ring reports no radius when it is not drawn ({ring})")
suite.set_pickup_radius(BASE_RADIUS)
suite.tick(0.2)

print("== the ring takes part in no collision ==")
node = suite.rt.eval(
    "const n = sceneTree.nodes.get(%s);"
    "return n ? {physics: !!n.physicsObject, body: !!(n.physicsObject && n.physicsObject.body),"
    "  colliders: n.colliders ? n.colliders.length : null} : null;" % repr(RING_NODE)
)
check(node is not None, f"the node {RING_NODE} exists ({node})")
check(node and node["body"] is False,
      f"the ring has no physics body ({node})")
check(node and not node["colliders"],
      f"the ring registers no collider ({node})")

print("== the magnet radius of the orbs is the number of the build ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
build = suite.build()
radius = build["pickupRadius"]
inside = magnet_state(radius - 6)
outside = magnet_state(radius + 6)
check(inside == "homing",
      f"an orb inside the pickup radius flies to the player ({inside})")
check(outside == "idle",
      f"an orb outside the pickup radius stays where it is ({outside})")
suite.dump("ring_magnet.json", {
    "pickupRadius": radius,
    "inside": inside,
    "outside": outside,
})

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("PICKUP_RING_OK")
