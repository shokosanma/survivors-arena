"""The frost nova (冰封新星), task 006 wave B.

Covers plan 4.5: the single ring of Lv1, the double ring of Lv2, the freeze
of Lv3, the shards of a frozen corpse at Lv4 and the early trigger of Lv5
(Edge 8: it consumes a cooldown cycle and never fires twice in one cycle).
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


def rings():
    return suite.rt.eval(
        "return sceneTree.findByTag('skill_nova').map(r => r.runtimeState());"
    )


def spawn(distance, hp=24, dx=1.0, dy=0.0):
    suite.spawn("charger", BASE["x"] + dx * distance, BASE["y"] + dy * distance,
                {"hp": hp, "state": "stun", "timer": 20.0})
    suite.settle()
    suite.calm_player()


print("== Lv1: one ring, the damage and the knockback ==")
clear()
suite.solo("frost_nova", 1)
spawn(90)
suite.cast("frost_nova")
suite.tick(0.5)
target = suite.enemy("charger")
check(target is not None, "the target is alive")
close_to(target["hp"], 24 - 8, 0.01, "the ring deals 8 damage")
# The knockback pushes the monster away from the player.
player = suite.player_pos()
distance = ((target["x"] - player["x"]) ** 2 + (target["y"] - player["y"]) ** 2) ** 0.5
check(distance > 150, f"the ring pushed the monster away ({distance:.1f}px)")
suite.dump("nova_lv1.json", {"hp": target["hp"], "distance": distance})

print("== Lv2: the double ring ==")
clear()
suite.solo("frost_nova", 2)
spawn(90)
spawn(150)
# The knockback moves the inner monster, so the two are told apart by their
# id and not by their position.
before = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
inner_id, outer_id = before[0]["id"], before[1]["id"]
suite.cast("frost_nova")
suite.tick(0.5)
by_id = {e["id"]: e for e in suite.enemies_of("charger")}
inner, outer = by_id[inner_id], by_id[outer_id]
close_to(inner["hp"], 24 - 8, 0.01, "the inner ring deals the full damage")
close_to(outer["hp"], 24 - 4, 0.01, "the outer ring deals the lower damage")
close_to(outer["speedFactor"], 0.6, 0.01, "the outer ring slows the monster")
suite.dump("nova_lv2.json", {"inner": inner["hp"], "outer": outer["hp"]})

print("== Lv3: the frozen monsters ==")
clear()
suite.solo("frost_nova", 3)
spawn(90)
suite.cast("frost_nova")
suite.tick(0.4)
target = suite.enemy("charger")
check(target["frozen"] is True, f"the monster is frozen ({target['frozen']})")
check(target["statuses"].get("freeze", 0) > 0,
      f"the freeze mark is on the monster ({target['statuses']})")
check(target["statusVisual"] == "frozen", f"the ice shell is visible ({target['statusVisual']})")
suite.screenshot("shot_frost_nova.png")
suite.dump("nova_lv3.json", target)

print("== Lv4: a frozen corpse bursts into shards ==")
clear()
suite.solo("frost_nova", 4)
spawn(90)
spawn(130)
suite.settle()
suite.calm_player()
corpses = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
suite.freeze(corpses[0]["id"], 5.0)
suite.kill(corpses[0]["id"])
suite.tick(0.2)
neighbour = suite.enemy("charger")
check(neighbour is not None, "the neighbour is alive")
close_to(neighbour["hp"], 24 - 6, 0.01, "the shards deal 6 damage")
suite.dump("nova_lv4_shatter.json", neighbour)

print("== Lv5: standing still triggers the nova early ==")
# A fresh scene: the stationary timer of the early trigger starts at zero.
suite.reset()
suite.start_combat()
suite.quiet_field()
suite.move_player(BASE["x"], BASE["y"])
suite.calm_player()
suite.solo("frost_nova", 5)
spawn(90)
suite.set_cooldown("frost_nova", 6.0)
slot = suite.skills()["frost_nova"]
before = slot["casts"]
check(before == 0, f"the nova has not fired yet ({before})")

suite.tick(0.3)
slot = suite.skills()["frost_nova"]
check(slot["casts"] == before, f"the early trigger waits for half a second ({slot['casts']})")

suite.tick(0.5)
slot = suite.skills()["frost_nova"]
check(slot["casts"] == before + 1, f"the standing player triggered the nova ({slot['casts']})")
check(len(rings()) >= 1, "the nova is on the field")
# The early trigger consumes a whole cooldown cycle: it never bypasses the
# cooldown (Edge 8).
check(slot["cooldownRemaining"] > 4.5,
      f"the cycle was consumed, not bypassed ({slot['cooldownRemaining']})")
suite.dump("nova_lv5_early.json", slot)

# It may fire once per cycle, never twice.
suite.tick(1.0)
slot = suite.skills()["frost_nova"]
check(slot["casts"] == before + 1, f"the early trigger fired only once ({slot['casts']})")

print("== no target means no release ==")
clear()
suite.solo("frost_nova", 1)
suite.set_cooldown("frost_nova", 6.0)
suite.tick(0.5)
slot = suite.skills()["frost_nova"]
check(slot["state"] == "noTarget", f"the slot reports no target ({slot['state']})")
check(abs(slot["cooldownRemaining"] - 6.0) < 0.01,
      f"the cooldown did not advance ({slot['cooldownRemaining']})")

print("NOVA_OK")
