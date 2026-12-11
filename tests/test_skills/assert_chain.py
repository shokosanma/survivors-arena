"""The chain lightning (链式闪电), task 006 wave A.

Covers plan 4.2: the bounce count and the damage decay of Lv1, the full
damage of Lv3, the longer range and the forced priority for the marked
monsters of Lv4, and the live arc of Lv5.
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


def spawn_line(count, spacing=60, first=60, hp=None):
    """A line of monsters that all stand still (stunned)."""
    ids = []
    for i in range(count):
        opts = {"state": "stun", "timer": 20.0}
        if hp is not None:
            opts["hp"] = hp
        suite.spawn("charger", BASE["x"] + first + i * spacing, BASE["y"], opts)
    suite.settle()
    suite.calm_player()
    monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
    ids = [m["id"] for m in monsters]
    return ids


print("== Lv1: three bounces, the damage decays by 25% per hop ==")
clear()
suite.solo("chain_lightning", 1)
ids = spawn_line(4)
suite.cast("chain_lightning")
suite.tick(0.1)

monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
check(len(monsters) == 4, f"four monsters on the field ({len(monsters)})")
expected = [9.0, 6.75, 5.0625, 3.796875]
for index, monster in enumerate(monsters):
    close_to(monster["hp"], 24 - expected[index], 0.01,
              f"hop {index + 1} deals {expected[index]}")
suite.dump("chain_lv1.json", [{"hp": m["hp"], "x": m["x"]} for m in monsters])

print("== Lv3: every hop lands the full damage ==")
clear()
suite.solo("chain_lightning", 3)
ids = spawn_line(4)
suite.cast("chain_lightning")
suite.tick(0.1)

monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
for index, monster in enumerate(monsters):
    close_to(monster["hp"], 24 - 9.0, 0.01, f"hop {index + 1} deals the full 9")
suite.dump("chain_lv3.json", [{"hp": m["hp"], "x": m["x"]} for m in monsters])

print("== Lv4: the chain prefers a marked monster ==")
# The marked monster is farther away than the plain one: at Lv1 the plain
# monster is the second link, at Lv4 the marked one is.
clear()
suite.solo("chain_lightning", 1)
suite.spawn("charger", BASE["x"] + 80, BASE["y"], {"state": "stun", "timer": 20.0})
suite.spawn("charger", BASE["x"] + 100, BASE["y"], {"state": "stun", "timer": 20.0})
suite.spawn("charger", BASE["x"] + 200, BASE["y"], {"state": "stun", "timer": 20.0, "hp": 30})
suite.settle()
suite.calm_player()
monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
plain_far = monsters[1]
marked = monsters[2]
suite.burn(marked["id"], 5.0)
suite.cast("chain_lightning")
suite.tick(0.1)

plain_far = [m for m in suite.enemies_of("charger") if m["id"] == plain_far["id"]][0]
marked = [m for m in suite.enemies_of("charger") if m["id"] == marked["id"]][0]
tie_damage = 30 - marked["hp"]
check(abs(tie_damage - 5.0625) < 0.01,
      f"at Lv1 the marked monster is the third link ({tie_damage})")

clear()
suite.solo("chain_lightning", 4)
suite.spawn("charger", BASE["x"] + 80, BASE["y"], {"state": "stun", "timer": 20.0})
suite.spawn("charger", BASE["x"] + 100, BASE["y"], {"state": "stun", "timer": 20.0})
suite.spawn("charger", BASE["x"] + 200, BASE["y"], {"state": "stun", "timer": 20.0, "hp": 30})
suite.settle()
suite.calm_player()
monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
marked_id = monsters[2]["id"]
suite.burn(marked_id, 5.0)
suite.cast("chain_lightning")
suite.tick(0.1)

marked = [m for m in suite.enemies_of("charger") if m["id"] == marked_id][0]
forced_damage = 30 - marked["hp"]
check(abs(forced_damage - 9.0) < 0.01,
      f"at Lv4 the marked monster is the second link ({forced_damage})")
suite.dump("chain_lv4_priority.json", {"tie": tie_damage, "forced": forced_damage})

print("== Lv5: the chain leaves a live arc ==")
clear()
suite.solo("chain_lightning", 5)
suite.spawn("charger", BASE["x"] + 60, BASE["y"], {"state": "stun", "timer": 20.0})
suite.settle()
suite.calm_player()
suite.cast("chain_lightning")
suite.tick(0.1)

arcs = suite.arcs()
check(len(arcs) == 1, f"the chain left one arc behind ({len(arcs)})")
monster = suite.enemy("charger")
close_to(monster["hp"], 24 - 9.0, 0.01, "the first hop deals 9")

suite.tick(0.6)
monster = suite.enemy("charger")
close_to(monster["hp"], 24 - 9.0 - 4.0, 0.01, "the arc deals 4 every 0.5s")
arcs = suite.arcs()
check(len(arcs) == 1, f"the arc is still alive ({len(arcs)})")
suite.dump("chain_lv5_arc.json", {"hp": monster["hp"], "arcs": arcs})

suite.tick(2.2)
arcs = suite.arcs()
check(len(arcs) == 0, f"the arc is gone after 2.5s ({len(arcs)})")

print("== no target means no release ==")
clear()
suite.solo("chain_lightning", 1)
suite.set_cooldown("chain_lightning", 4.0)
suite.tick(0.5)
slot = suite.skills()["chain_lightning"]
check(slot["state"] == "noTarget", f"the slot reports no target ({slot['state']})")
check(abs(slot["cooldownRemaining"] - 4.0) < 0.01,
      f"the cooldown did not advance ({slot['cooldownRemaining']})")

print("CHAIN_OK")
