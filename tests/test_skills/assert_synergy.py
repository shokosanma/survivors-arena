"""The synergies (协同), task 006 wave B.

Covers plan 6: the six rows of the synergy matrix, Edge 14 (a synergy needs
both skills) and Edge 15 (a high level synergy needs both skills at the
required level).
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
# A run starts with the returning blade at Lv1, and the blade cuts every
# monster inside its ring. The synergy rows measure the damage of the other
# skills, so the blade is locked. The rows that test the blade synergy switch
# it back on with set_skill().
suite.rt.lock_skill("returning_blades")
suite.quiet_field()

BASE = {"x": 400.0, "y": 900.0}


def clear():
    suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
    suite.quiet_field()
    suite.move_player(BASE["x"], BASE["y"])
    suite.calm_player()


def spawn_at(dx, dy, hp=24, stun=30.0):
    """One stunned monster at an offset of the player.

    The monster that was just spawned is returned (not the first one of the
    field), so a test can address every monster of a row.
    """
    before = {e["id"] for e in suite.enemies_of("charger")}
    suite.spawn("charger", BASE["x"] + dx, BASE["y"] + dy,
                {"hp": hp, "state": "stun", "timer": stun})
    suite.settle()
    suite.calm_player()
    fresh = [e for e in suite.enemies_of("charger") if e["id"] not in before]
    return fresh[0] if fresh else None


def distance_to_player(monster):
    player = suite.player_pos()
    return ((monster["x"] - player["x"]) ** 2 + (monster["y"] - player["y"]) ** 2) ** 0.5


def active_synergies():
    return suite.synergies()["active"]


def reason_of(synergy_id):
    for row in suite.synergies()["inactive"]:
        if row["id"] == synergy_id:
            return row["reason"]
    return None


print("== thermal_shatter: the fire breaks a frozen monster (x1.5) ==")
clear()
suite.set_skill("scorching_field", 1)
monster = spawn_at(90, 0)
suite.freeze(monster["id"], 5.0)
suite.cast("scorching_field")
suite.tick(0.6)
without = suite.enemy("charger")["hp"]
close_to(without, 24 - 3, 0.01, "without the synergy the fire deals 3 damage")

clear()
suite.set_skill("scorching_field", 1)
suite.set_skill("frost_nova", 1)
check("thermal_shatter" in active_synergies(),
      f"both skills are unlocked ({active_synergies()})")
monster = spawn_at(90, 0)
suite.freeze(monster["id"], 5.0)
suite.cast("scorching_field")
suite.tick(0.6)
with_bonus = suite.enemy("charger")["hp"]
close_to(with_bonus, 24 - 4.5, 0.01, "the synergy multiplies the fire damage by 1.5")
suite.dump("synergy_thermal_shatter.json",
           {"without": without, "with": with_bonus})

print("== swarm_scythe_refund: a scythe kill gives the swarm its cooldown back ==")
clear()
suite.set_skill("blood_scythe", 1)
suite.set_skill("stinger_swarm", 1)
check("swarm_scythe_refund" in active_synergies(),
      f"both skills are unlocked ({active_synergies()})")
spawn_at(60, 0, hp=12)
# The cooldown is set after the spawn: the settle frames of the spawn would
# otherwise eat a part of it.
suite.set_cooldown("stinger_swarm", 10.0)
suite.cast("blood_scythe")
slot = suite.skills()["stinger_swarm"]
close_to(slot["cooldownRemaining"], 9.5, 0.01,
         "the scythe kill refunded half a second of the swarm cooldown")

# Edge 14: without the swarm the synergy is asleep and nothing is refunded.
clear()
suite.set_skill("blood_scythe", 1)
suite.set_skill("stinger_swarm", 0)
check("swarm_scythe_refund" not in active_synergies(),
      f"the synergy waits for the swarm ({active_synergies()})")
check(reason_of("swarm_scythe_refund") == "locked",
      f"the reason is the locked skill ({reason_of('swarm_scythe_refund')})")
spawn_at(60, 0, hp=12)
suite.set_cooldown("stinger_swarm", 10.0)
before = suite.skills()["stinger_swarm"]["cooldownRemaining"]
suite.cast("blood_scythe")
after = suite.skills()["stinger_swarm"]["cooldownRemaining"]
check(before == after, f"the locked swarm was not refunded ({before} -> {after})")
suite.dump("synergy_swarm_scythe_refund.json", {"before": before, "after": after})

print("== ember_chain: the lightning jumps farther into the fire ==")
# The chain range of Lv4 is 300 (task 009 section 2.2); the burning monster
# stands 330 away from the first jump point: out of reach on its own, inside
# the reach of the synergy (+60).
clear()
suite.set_skill("chain_lightning", 4)
suite.set_skill("scorching_field", 0)
spawn_at(60, 0)
far = spawn_at(390, 0)
suite.burn(far["id"], 10.0)
suite.cast("chain_lightning")
suite.tick(0.1)
damaged = [e for e in suite.enemies_of("charger") if e["hp"] < 24]
check(len(damaged) == 1,
      f"without the synergy the burning monster is out of reach ({len(damaged)})")

clear()
suite.set_skill("chain_lightning", 4)
suite.set_skill("scorching_field", 1)
check("ember_chain" in active_synergies(),
      f"both skills are unlocked ({active_synergies()})")
spawn_at(60, 0)
far = spawn_at(390, 0)
suite.burn(far["id"], 10.0)
suite.cast("chain_lightning")
suite.tick(0.1)
damaged = [e for e in suite.enemies_of("charger") if e["hp"] < 24]
check(len(damaged) == 2,
      f"the synergy lets the lightning reach the burning monster ({len(damaged)})")
suite.dump("synergy_ember_chain.json", damaged)

print("== frozen_blade: the blades cut a frozen monster harder (x1.25) ==")
# The blades of Lv3 never leave the orbit, so the monster stands on the
# orbit ring and every blade cuts it exactly once.
clear()
suite.set_skill("returning_blades", 3)
suite.set_skill("frost_nova", 0)
spawn_at(100, 0)
suite.cast("returning_blades")
suite.tick(1.0, step=0.02)
plain = 24 - suite.enemy("charger")["hp"]
check(plain > 0, f"the blades hit the monster ({plain})")

clear()
suite.set_skill("returning_blades", 3)
suite.set_skill("frost_nova", 3)
check("frozen_blade" in active_synergies(),
      f"both skills are unlocked ({active_synergies()})")
monster = spawn_at(100, 0)
suite.freeze(monster["id"], 10.0)
suite.cast("returning_blades")
suite.tick(1.0, step=0.02)
frozen = 24 - suite.enemy("charger")["hp"]
check(frozen > plain, f"the frozen monster takes more damage ({frozen} vs {plain})")
close_to(frozen / plain, 1.25, 0.01, "the frozen bonus is 25%")
suite.dump("synergy_frozen_blade.json", {"plain": plain, "frozen": frozen})

print("== pillar_stake: a frozen monster is immune to the pillar pull ==")
# The synergy needs both skills at Lv5 (Edge 15).
clear()
suite.set_skill("scorching_field", 5)
suite.set_skill("frost_nova", 4)
check("pillar_stake" not in active_synergies(),
      f"Lv4 + Lv5 does not wake the synergy ({active_synergies()})")
check(reason_of("pillar_stake") == "level",
      f"the reason is the level ({reason_of('pillar_stake')})")
monster = spawn_at(55, 0)
suite.freeze(monster["id"], 10.0)
suite.cast("scorching_field")
suite.tick(0.6)
pulled = distance_to_player(suite.enemy("charger"))

clear()
suite.set_skill("scorching_field", 5)
suite.set_skill("frost_nova", 5)
check("pillar_stake" in active_synergies(),
      f"Lv5 + Lv5 wakes the synergy ({active_synergies()})")
monster = spawn_at(55, 0)
suite.freeze(monster["id"], 10.0)
suite.cast("scorching_field")
suite.tick(0.6)
staked = distance_to_player(suite.enemy("charger"))
check(staked > pulled + 10,
      f"the staked monster stays in the pillar ({staked:.1f} vs {pulled:.1f})")
suite.dump("synergy_pillar_stake.json", {"pulled": pulled, "staked": staked})

print("== swarm_chain: the lightning gets one more bounce ==")
clear()
suite.set_skill("chain_lightning", 1)
suite.set_skill("stinger_swarm", 0)
for i in range(5):
    spawn_at(60 + i * 50, 0)
suite.cast("chain_lightning")
suite.tick(0.1)
damaged = [e for e in suite.enemies_of("charger") if e["hp"] < 24]
check(len(damaged) == 4,
      f"the chain of Lv1 reaches four monsters ({len(damaged)})")

clear()
suite.set_skill("chain_lightning", 1)
suite.set_skill("stinger_swarm", 1)
check("swarm_chain" in active_synergies(),
      f"both skills are unlocked ({active_synergies()})")
for i in range(5):
    spawn_at(60 + i * 50, 0)
suite.cast("chain_lightning")
suite.tick(0.1)
damaged = [e for e in suite.enemies_of("charger") if e["hp"] < 24]
check(len(damaged) == 5,
      f"the synergy adds one more bounce ({len(damaged)})")
suite.dump("synergy_swarm_chain.json", damaged)

print("== Edge 14: a synergy without both skills leaves nothing behind ==")
clear()
suite.set_skill("scorching_field", 1)
for other in ["returning_blades", "chain_lightning", "stinger_swarm",
              "frost_nova", "blood_scythe"]:
    suite.set_skill(other, 0)
state = suite.synergies()
check("thermal_shatter" not in state["active"],
      f"the synergy is asleep ({state['active']})")
check(len(suite.effect_nodes()) == 0, "no stray effect was left on the field")

print("SYNERGY_OK")
