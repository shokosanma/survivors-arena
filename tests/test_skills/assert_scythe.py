"""The blood scythe (血镰), task 006 wave B.

Covers plan 4.6: the 120 degree fan of Lv1, the half circle of Lv2, the
full pierce and the bloodstain of Lv3, the two scythes that live at the
player's side at Lv4 (they judge on their own clock, Edge 11), the kill
refresh of Lv5 and the rule that the scythe never swings at nothing
(Edge 12).
"""
import math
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

BASE = {"x": 400.0, "y": 900.0}


def clear():
    suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
    suite.quiet_field()
    suite.move_player(BASE["x"], BASE["y"])
    suite.calm_player()


def scythes():
    return suite.rt.eval(
        "return sceneTree.findByTag('skill_scythe').map(s => s.runtimeState());"
    )


def stains():
    return suite.rt.eval(
        "return sceneTree.findByTag('skill_stain').map(s => s.runtimeState());"
    )


def by_distance():
    """The monsters, the closest to the player first."""
    player = suite.player_pos()
    return sorted(suite.enemies_of("charger"),
                  key=lambda e: ((e["x"] - player["x"]) ** 2 + (e["y"] - player["y"]) ** 2))


def spawn_at(angle_deg, distance, hp=24):
    """A monster at a given angle around the player."""
    angle = math.radians(angle_deg)
    suite.spawn("charger",
                BASE["x"] + math.cos(angle) * distance,
                BASE["y"] + math.sin(angle) * distance,
                {"hp": hp, "state": "stun", "timer": 30.0})
    suite.settle()
    suite.calm_player()


print("== Lv1: the swing cuts the monster in front and stops there ==")
clear()
suite.solo("blood_scythe", 1)
spawn_at(0, 60)
spawn_at(80, 100)
suite.cast("blood_scythe")
suite.tick(0.2)
front, side = by_distance()[0], by_distance()[1]
close_to(front["hp"], 24 - 12, 0.01, "the monster in front takes the hit")
close_to(side["hp"], 24, 0.01, "the swing stops after the first monster")
suite.dump("scythe_lv1.json", {"front": front["hp"], "side": side["hp"]})

print("== Lv2: the fan opens to a half circle ==")
# The fan only decides who is in reach when the swing pierces (Lv3). At Lv2
# the swing still stops after the first monster, so the wider fan is a
# shape change, not yet a different outcome.
clear()
suite.solo("blood_scythe", 2)
spawn_at(0, 60)
spawn_at(80, 100)
suite.cast("blood_scythe")
suite.tick(0.2)
front, side = by_distance()[0], by_distance()[1]
close_to(front["hp"], 24 - 12, 0.01, "the monster in front takes the hit")
close_to(side["hp"], 24, 0.01, "the swing still stops after the first monster")
suite.dump("scythe_lv2.json", {"front": front["hp"], "side": side["hp"]})

print("== Lv3: the swing pierces and leaves a bloodstain ==")
clear()
suite.solo("blood_scythe", 3)
spawn_at(0, 60)
spawn_at(80, 110)
spawn_at(120, 140)
suite.cast("blood_scythe")
suite.tick(0.2)
near, in_fan, out_fan = by_distance()
close_to(near["hp"], 24 - 12, 0.01, "the monster in front takes the hit")
close_to(in_fan["hp"], 24 - 12, 0.01, "the monster at 80 degrees is in the half circle")
close_to(out_fan["hp"], 24, 0.01, "the monster at 120 degrees is outside the fan")
check(len(stains()) == 1, f"the swing left a bloodstain ({len(stains())})")
suite.screenshot("shot_blood_scythe.png")
suite.dump("scythe_lv3.json", {"near": near["hp"], "in": in_fan["hp"], "out": out_fan["hp"]})

print("== Lv3: the bloodstain keeps hurting the path of the swing ==")
# The scar is a narrow band along the swing path (width 40), so the two
# monsters of this case both lie on it.
clear()
suite.solo("blood_scythe", 3)
spawn_at(0, 60)
spawn_at(10, 110)
suite.cast("blood_scythe")
suite.tick(0.2)
suite.tick(0.5)
near, on_path = by_distance()
close_to(near["hp"], 24 - 12 - 2, 0.01, "the bloodstain hurts the monster in front")
close_to(on_path["hp"], 24 - 12 - 2, 0.01, "the bloodstain reaches the second monster")

print("== Lv4: the two scythes that live at the player's side ==")
clear()
suite.solo("blood_scythe", 4)
spawn_at(0, 60)
suite.tick(0.1)
suite.cast("blood_scythe")
suite.tick(0.1)
orbit = [s for s in scythes() if s["mode"] == "orbit"]
check(len(orbit) == 2, f"two scythes live at the player's side ({len(orbit)})")

hp_before = suite.enemy("charger")["hp"]
suite.tick(1.1)
hp_after = suite.enemy("charger")["hp"]
check(hp_after < hp_before, f"the orbiting scythes judge every second ({hp_before} -> {hp_after})")
close_to(hp_before - hp_after, 8, 0.01, "the judgement deals 8 damage")
# The judgement runs on its own clock: it never touches the timed cooldown.
slot = suite.skills()["blood_scythe"]
check(slot["cooldownRemaining"] > 50,
      f"the timed cooldown was not consumed ({slot['cooldownRemaining']})")
suite.dump("scythe_lv4_orbit.json", {"before": hp_before, "after": hp_after,
                                     "slot": slot})

print("== Lv5: a kill refreshes the scythe ==")
clear()
suite.solo("blood_scythe", 5)
spawn_at(0, 60, hp=12)
suite.tick(0.1)
suite.cast_raw("blood_scythe")
suite.tick(0.3)
slot = suite.skills()["blood_scythe"]
check(slot["cooldownRemaining"] < 1,
      f"the kill refreshed the cooldown ({slot['cooldownRemaining']})")
orbit = [s for s in scythes() if s["mode"] == "orbit"]
check(len(orbit) == 2, f"Lv5 keeps the two scythes ({len(orbit)})")
suite.dump("scythe_lv5_refresh.json", slot)

print("== no target means no release ==")
clear()
suite.solo("blood_scythe", 1)
suite.set_cooldown("blood_scythe", 4.5)
suite.tick(0.5)
slot = suite.skills()["blood_scythe"]
check(slot["state"] == "noTarget", f"the slot reports no target ({slot['state']})")
check(abs(slot["cooldownRemaining"] - 4.5) < 0.01,
      f"the cooldown did not advance ({slot['cooldownRemaining']})")
check(len([s for s in scythes() if s["mode"] == "swing"]) == 0,
      "the scythe did not swing at nothing")

print("SCYTHE_OK")
