"""The returning blade (回旋刃), task 006 wave A.

Covers plan 4.1: the three state machine (orbit -> fly -> home), the blade
count of Lv2, the orbit that never leaves at Lv3, the returning leg of Lv4
(with its own damage) and the trail of Lv5.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check, close_to  # noqa: E402
from skillkit import Suite  # noqa: E402

suite = Suite(EVIDENCE)
suite.reset()
suite.start_combat()
suite.quiet_field()

# A clear spot outside the plaza pillars: the line of monsters runs to the
# right, away from the altar.
BASE = {"x": 400.0, "y": 900.0}
suite.move_player(BASE["x"], BASE["y"])
suite.calm_player()

print("== the blade count follows the level (Lv2: 2 -> 3 blades) ==")
suite.solo("returning_blades", 2)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()

suite.cast("returning_blades")
suite.tick(0.1)
blades = suite.blades()
check(len(blades) == 3, f"Lv2 puts three blades on the field ({len(blades)})")
check(all(b["state"] == "orbit" for b in blades),
      f"the blades start in the orbit state ({[b['state'] for b in blades]})")
suite.dump("blades_lv2.json", blades)

print("== Lv3: the blade never leaves the orbit ==")
suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
suite.quiet_field()
suite.move_player(BASE["x"], BASE["y"])
suite.solo("returning_blades", 3)
for i in range(4):
    suite.spawn("charger", BASE["x"] + 90 + i * 60, BASE["y"])
suite.settle()
suite.calm_player()

suite.cast("returning_blades")
suite.tick(0.5)
blades = suite.blades()
check(len(blades) == 3, f"Lv3 puts three blades on the field ({len(blades)})")
check(all(b["state"] == "orbit" for b in blades),
      f"the blades never fly at Lv3 ({[b['state'] for b in blades]})")
check(all(b["mode"] == "orbit" for b in blades),
      f"the blade mode is orbit ({[b['mode'] for b in blades]})")
suite.dump("blades_lv3.json", blades)

# The blade stops when it hit four different monsters or after four seconds.
suite.tick(4.5)
blades = suite.blades()
check(len(blades) == 0, f"the orbiting blades are gone after the lifetime ({len(blades)})")

print("== Lv4: the blade flies out and comes back (the return leg) ==")
suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
suite.quiet_field()
suite.move_player(BASE["x"], BASE["y"])
suite.solo("returning_blades", 4)
# Task 009 section 2.2: the orbit radius of Lv4 is 120 now. A monster that
# stands inside the ring would be cut by the orbit (6 damage) before the
# blade comes home, so it stands outside: the blade ring is 120 px wide and
# the monster is 250 px away, the blade never gets closer than 130 px.
suite.spawn("charger", BASE["x"] + 250, BASE["y"])
suite.settle()
suite.calm_player()

# The monster stands still (the charger is stunned), so the geometry of the
# return leg is predictable.
enemy_id = suite.enemy("charger")["id"]
suite.set_state(enemy_id, "stun", 10.0)

suite.cast("returning_blades")
suite.tick_until(
    "sceneTree.findByTag('blade').some(b => b.runtimeState().state === 'home')",
    3.0)
blades = suite.blades()
states = [b["state"] for b in blades]
check("home" in states, f"a blade comes back to the player ({states})")

# Put the monster on the way home: the blade returns along the line between
# its own position and the player.
blade = [b for b in blades if b["state"] == "home"][0]
player = suite.player_pos()
dx = player["x"] - blade["x"]
dy = player["y"] - blade["y"]
length = max(1e-6, (dx * dx + dy * dy) ** 0.5)
ux, uy = dx / length, dy / length
suite.teleport(enemy_id, player["x"] - ux * 60, player["y"] - uy * 60)

hp_before = suite.enemy("charger")["hp"]
suite.tick_until(
    "sceneTree.findByTag('enemy').filter(e => !e.dead)[0].hp < %s" % hp_before,
    2.0)
hp_after = suite.enemy("charger")["hp"]
check(hp_after == hp_before - 4,
      f"the return leg deals 4 damage ({hp_before} -> {hp_after})")
suite.dump("blades_lv4_return.json", {"before": hp_before, "after": hp_after,
                                      "states": states})

print("== Lv5: the blade leaves a trail that keeps hurting ==")
suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
suite.quiet_field()
suite.move_player(BASE["x"], BASE["y"])
suite.solo("returning_blades", 5)
# A tough target: four orbiting blades hit it on the first sweep.
suite.spawn("charger", BASE["x"] + 100, BASE["y"], {"hp": 200, "state": "stun", "timer": 20.0})
suite.settle()
suite.calm_player()

enemy_id = suite.enemy("charger")["id"]
suite.set_state(enemy_id, "stun", 10.0)
suite.cast("returning_blades")
suite.tick(0.6)
blades = suite.blades()
check(len(blades) == 4, f"Lv5 puts four blades on the field ({len(blades)})")
check(all(b["mode"] == "orbit" for b in blades),
      f"the Lv5 blades orbit ({[b['mode'] for b in blades]})")

hp_start = suite.enemy("charger")["hp"]
suite.tick(1.2)
hp_end = suite.enemy("charger")["hp"]
check(hp_end < hp_start,
      f"the trail hurts the monster under it ({hp_start} -> {hp_end})")
suite.dump("blades_lv5_trail.json", {"start": hp_start, "end": hp_end})

print("== no target means no release and no cooldown ==")
suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
suite.quiet_field()
suite.solo("returning_blades", 1)
suite.set_cooldown("returning_blades", 3.0)
suite.tick(0.5)
slot = suite.skills()["returning_blades"]
check(slot["state"] == "noTarget", f"the slot reports no target ({slot['state']})")
check(abs(slot["cooldownRemaining"] - 3.0) < 0.01,
      f"the cooldown did not advance ({slot['cooldownRemaining']})")
check(len(suite.blades()) == 0, "no blade was released")

print("BLADES_OK")
