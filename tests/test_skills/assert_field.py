"""The scorching field (灼热领域), task 006 wave A.

Covers plan 4.3: the static field of Lv1, the following field of Lv2, the
leftover ground of Lv3, the slow of Lv4 and the fire pillar of Lv5.
"""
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


def field():
    fields = suite.fields()
    return fields[0] if fields else None


print("== Lv1: the field stays where it was cast ==")
clear()
suite.solo("scorching_field", 1)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
suite.tick(0.1)

current = field()
check(current is not None, "the field is on the ground")
check(current["radius"] == 120, f"the field has the Lv1 radius ({current['radius']})")
check(current["following"] is False, f"the Lv1 field does not follow ({current['following']})")
start_x, start_y = current["x"], current["y"]

suite.move_player(BASE["x"] + 220, BASE["y"])
suite.tick(0.3)
current = field()
check(current is not None, "the field is still alive")
check(abs(current["x"] - start_x) < 1 and abs(current["y"] - start_y) < 1,
      f"the static field did not move ({current['x']}, {current['y']})")
suite.dump("field_lv1_static.json", current)

print("== Lv2: the field follows the player ==")
clear()
suite.solo("scorching_field", 2)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
suite.tick(0.1)

current = field()
check(current is not None, "the field is on the ground")
start_x = current["x"]

# Walk to the right: the input keeps the player above the follow threshold,
# the position is moved by hand because a logic tick does not integrate the
# physics.
suite.rt.hold("move_right")
for _ in range(6):
    suite.move_player_by(25, 0)
    suite.tick(0.05)
suite.rt.release("move_right")

current = field()
check(current is not None, "the field is still alive")
check(current["following"] is True, f"the Lv2 field follows ({current['following']})")
player = suite.player_pos()
check(current["x"] - start_x > 40,
      f"the field followed the player ({current['x'] - start_x:.1f}px)")
check(abs(current["x"] - player["x"]) < abs(start_x - player["x"]),
      f"the field got closer to the player ({current['x']:.1f} vs {player['x']:.1f})")
suite.dump("field_lv2_follow.json", {"start": start_x, "now": current["x"],
                                    "player": player["x"]})

# Edge 6: the player stops, the field lingers and fades out. If the player
# moves again during the linger, the field follows again.
suite.tick(0.3)
current = field()
check(current is not None, "the field is still alive while it lingers")
check(current["following"] is False, f"the field stopped following ({current['following']})")
suite.rt.hold("move_right")
suite.move_player_by(25, 0)
suite.tick(0.05)
suite.rt.release("move_right")
current = field()
check(current is not None, "the field is still alive: it follows again")
check(current["following"] is True, f"the field follows again ({current['following']})")

print("== Lv3: the field leaves the leftover ground behind ==")
clear()
suite.solo("scorching_field", 3)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
suite.tick(0.1)

current = field()
check(current is not None, "the field is on the ground")
check(current["radius"] == 170, f"the field has the Lv3 radius ({current['radius']})")

# The player stands still, so the field lingers and fades out.
suite.tick(1.2)
fields = suite.fields()
embers = [f for f in fields if f["mode"] == "ember"]
check(len(embers) == 1, f"the leftover ground is burning ({len(embers)})")
check(embers and embers[0]["radius"] == 170,
      f"the leftover ground keeps the radius ({embers and embers[0]['radius']})")
suite.dump("field_lv3_ember.json", fields)

suite.tick(4.5)
embers = [f for f in suite.fields() if f["mode"] == "ember"]
check(len(embers) == 0, f"the leftover ground is gone after 4s ({len(embers)})")

print("== Lv4: the monsters in the field are slowed down ==")
clear()
suite.solo("scorching_field", 4)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
# The player keeps walking, so the field stays alive and ticks.
suite.walk(0.8)

monster = suite.enemy("charger")
check(monster is not None, "the monster is alive")
close_to(monster["speedFactor"], 0.6, 0.01, "the field slows the monster by 40%")
suite.dump("field_lv4_slow.json", monster)

print("== Lv5: the fire pillar pulls the monsters in and stacks the damage ==")
clear()
suite.solo("scorching_field", 5)
suite.spawn("charger", BASE["x"] + 30, BASE["y"])
suite.spawn("charger", BASE["x"] + 30, BASE["y"] + 25)
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
suite.walk(0.8)

monsters = suite.enemies_of("charger")
check(len(monsters) == 2, f"two monsters are in the field ({len(monsters)})")
for monster in monsters:
    close_to(monster["hp"], 24 - 7.5, 0.01,
             "the pillar stacks the damage of the two monsters")
suite.dump("field_lv5_pillar.json", monsters)

print("FIELD_OK")
