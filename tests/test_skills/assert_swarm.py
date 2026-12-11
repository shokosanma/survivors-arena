"""The stinger swarm (追猎蜂群), task 006 wave B.

Covers plan 4.4: the bee count of Lv1 and Lv2, the fan and the hit cooldown
of Lv3, the lowest health lock and the kill refund of Lv4, and the split of
Lv5 (the depth is bounded and the number of bees converges, Edge 10).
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


def bees():
    return suite.rt.eval(
        "return sceneTree.findByTag('skill_stinger').map(b => b.runtimeState());"
    )


def spawn_target(hp=100, distance=120, dx=1.0, dy=0.0):
    suite.spawn("charger", BASE["x"] + dx * distance, BASE["y"] + dy * distance,
                {"hp": hp, "state": "stun", "timer": 20.0})
    suite.settle()
    suite.calm_player()
    return suite.enemy("charger")["id"]


print("== Lv1: two bees, four damage each ==")
clear()
suite.solo("stinger_swarm", 1)
spawn_target(hp=100)
suite.cast("stinger_swarm")
suite.tick(0.05)
check(len(bees()) == 2, f"Lv1 fires two bees ({len(bees())})")
suite.tick(1.0)
target = suite.enemy("charger")
check(target is not None, "the target is alive")
close_to(target["hp"], 100 - 8, 0.01, "both bees land their four damage")
suite.dump("swarm_lv1.json", target)

print("== Lv2: three bees ==")
clear()
suite.solo("stinger_swarm", 2)
spawn_target(hp=100)
suite.cast("stinger_swarm")
suite.tick(0.05)
check(len(bees()) == 3, f"Lv2 fires three bees ({len(bees())})")
suite.tick(1.0)
target = suite.enemy("charger")
close_to(target["hp"], 100 - 12, 0.01, "three bees land their damage")
suite.dump("swarm_lv2.json", target)

print("== Lv3: the bees fan out and share one hit cooldown ==")
clear()
suite.solo("stinger_swarm", 3)
spawn_target(hp=100)
suite.cast("stinger_swarm")
suite.tick(0.05)
lanes = sorted(b["laneOffset"] for b in bees())
check(len(lanes) == 3, f"three bees are on the field ({len(lanes)})")
check(lanes[1] - lanes[0] >= 12 and lanes[2] - lanes[1] >= 12,
      f"the lanes do not overlap (spreadDegrees 24 -> {lanes})")
suite.screenshot("shot_stinger_swarm.png")
suite.tick(1.0)
target = suite.enemy("charger")
# The hit cooldown keeps the round from landing three hits at once.
close_to(target["hp"], 100 - 4, 0.01, "the round only lands one hit (0.3s cooldown)")
suite.dump("swarm_lv3.json", {"lanes": lanes, "hp": target["hp"]})

print("== Lv4: the swarm locks the lowest health target and refunds the cooldown ==")
clear()
suite.solo("stinger_swarm", 4)
suite.spawn("charger", BASE["x"] + 100, BASE["y"], {"hp": 100, "state": "stun", "timer": 20.0})
suite.spawn("charger", BASE["x"] + 220, BASE["y"], {"hp": 12, "state": "stun", "timer": 20.0})
suite.settle()
suite.calm_player()
suite.cast("stinger_swarm")
suite.tick(1.0)

enemies = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
near, far = enemies[0], enemies[1]
close_to(near["hp"], 100, 0.01, "the healthy monster is not the target")
check(far["hp"] < 12, f"the weakest monster is the target ({far['hp']})")
suite.dump("swarm_lv4_target.json", {"near": near["hp"], "far": far["hp"]})

# A kill refunds half a second of the cooldown.
clear()
suite.solo("stinger_swarm", 4)
spawn_target(hp=4)
suite.cast("stinger_swarm")
drop = 0.0
for _ in range(30):
    before = suite.skills()["stinger_swarm"]["cooldownRemaining"]
    suite.tick(0.05)
    if suite.enemy("charger") is None:
        after = suite.skills()["stinger_swarm"]["cooldownRemaining"]
        drop = before - after
        break
check(drop > 0.45, f"the kill refunded half a second of the cooldown ({drop:.2f}s)")
suite.dump("swarm_lv4_refund.json", {"drop": drop})

print("== Lv5: the bees split, and the split converges ==")
clear()
suite.solo("stinger_swarm", 5)
spawn_target(hp=100)
suite.cast("stinger_swarm")

max_generation = 0
max_count = 0
for _ in range(40):
    suite.tick(0.05)
    current = bees()
    if not current:
        continue
    max_count = max(max_count, len(current))
    for bee in current:
        max_generation = max(max_generation, bee["generation"])

check(max_generation == 2, f"the split depth stops at 2 ({max_generation})")
check(max_count <= 21, f"the number of bees converges ({max_count})")
target = suite.enemy("charger")
check(target is not None, "the target is alive")
suite.dump("swarm_lv5_split.json", {"maxGeneration": max_generation, "maxCount": max_count})

print("== no target means no release ==")
clear()
suite.solo("stinger_swarm", 1)
suite.set_cooldown("stinger_swarm", 1.2)
suite.tick(0.5)
slot = suite.skills()["stinger_swarm"]
check(slot["state"] == "noTarget", f"the slot reports no target ({slot['state']})")
check(abs(slot["cooldownRemaining"] - 1.2) < 0.01,
      f"the cooldown did not advance ({slot['cooldownRemaining']})")
check(len(bees()) == 0, "no bee was released")

print("SWARM_OK")
