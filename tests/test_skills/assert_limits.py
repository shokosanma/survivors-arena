"""The object pool, the caps and the end of the run, task 006 wave B.

Covers plan 7: the category caps of Edge 7 (per platform, independent of the
skill level, the oldest instance is dropped when the cap is reached), Edge 16
(the upgrade overlay freezes the skill timers) and Edge 19 (the end of the run
clears every skill effect).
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

BASE = {"x": 400.0, "y": 900.0}
CONFIG = json.load(open(os.path.join(HERE, "..", "..", "config", "skills.json")))
PLATFORM_LIMITS = CONFIG["limits"]["platform"]


def clear():
    suite.rt.eval("sceneTree.nodes.get('skill_system').debugClearAll(); return 'ok';")
    suite.quiet_field()
    suite.move_player(BASE["x"], BASE["y"])
    suite.calm_player()


def spawn_at(dx, dy, hp=24):
    suite.spawn("charger", BASE["x"] + dx, BASE["y"] + dy,
                {"hp": hp, "state": "stun", "timer": 30.0})
    suite.settle()
    suite.calm_player()
    return suite.enemy("charger")


def pool_size():
    """The number of pooled instances the skill system holds (idle ones too)."""
    return suite.rt.eval(
        "return sceneTree.nodes.get('skill_system').pool.instances.length;")


print("== Edge 7: the caps follow the platform and not the skill level ==")
state = suite.effects()
platform = state["platform"]
check(platform in PLATFORM_LIMITS, f"the platform is known ({platform})")
expected = PLATFORM_LIMITS[platform]
for key in ("projectile", "zone", "total"):
    close_to(state["limits"][key], expected[key], 0.01,
             f"the {key} cap of {platform} ({state['limits'][key]})")

# The caps do not depend on the level of a skill: Lv5 only reaches them
# sooner (plan 7.2).
suite.set_skill("stinger_swarm", 5)
suite.set_skill("blood_scythe", 5)
suite.set_skill("scorching_field", 5)
lv5 = suite.effects()
for key in ("projectile", "zone", "total"):
    close_to(lv5["limits"][key], expected[key], 0.01,
             f"the {key} cap does not change with the level ({lv5['limits'][key]})")
suite.dump("limits_caps.json", {"platform": platform, "limits": state["limits"]})

print("== Edge 7: the oldest instance is dropped when the cap is reached ==")
clear()
suite.set_skill("stinger_swarm", 1)
suite.set_skill("scorching_field", 1)
# A squeezed pool: two projectiles, one zone, three in total.
suite.rt.eval(
    "sceneTree.nodes.get('skill_system').debugSetLimits("
    "{projectile: 2, zone: 1, total: 3}); return 'ok';")
spawn_at(80, 0)

size_after_first = None
for round_index in range(4):
    suite.cast_raw("stinger_swarm")
    suite.tick(0.1)
    counts = suite.effects()["counts"]
    check(counts["projectile"] <= 2,
          f"the projectile cap holds ({counts['projectile']})")
    check(counts["zone"] <= 1, f"the zone cap holds ({counts['zone']})")
    check(counts["total"] <= 3, f"the total cap holds ({counts['total']})")
    if size_after_first is None:
        size_after_first = pool_size()
    else:
        check(pool_size() <= size_after_first,
              f"the pool does not grow when the cap is reached "
              f"({size_after_first} -> {pool_size()})")

counts = suite.effects()["counts"]
suite.dump("limits_squeezed.json",
           {"counts": counts, "instances": pool_size(),
            "limits": suite.effects()["limits"]})

# The pool is back to normal after the squeeze.
suite.rt.eval(
    "const s = sceneTree.nodes.get('skill_system');"
    "s.debugSetLimits({projectile: 120, zone: 60, total: 180});"
    "return 'ok';")

print("== Edge 16: the upgrade overlay freezes the skill timers ==")
clear()
suite.set_skill("returning_blades", 1)
suite.set_skill("stinger_swarm", 1)
suite.set_cooldown("returning_blades", 10.0)
suite.set_cooldown("stinger_swarm", 8.0)
spawn_at(80, 0)
suite.cast_raw("returning_blades")
before = suite.skills()
effects_before = len(suite.effect_nodes())

suite.rt.eval("sceneTree.nodes.get('upgrade_choice').show(); return 'ok';")
visible = suite.rt.eval("return sceneTree.nodes.get('upgrade_choice').isVisible();")
check(visible, "the upgrade overlay is up")
suite.rt.continue_frames(60)

after = suite.skills()
for skill_id in ("returning_blades", "stinger_swarm"):
    close_to(after[skill_id]["cooldownRemaining"],
             before[skill_id]["cooldownRemaining"], 0.001,
             f"the cooldown of {skill_id} is frozen")
check(len(suite.effect_nodes()) == effects_before,
      f"no new effect appeared ({effects_before} -> {len(suite.effect_nodes())})")
suite.dump("limits_overlay.json",
           {"before": {k: v["cooldownRemaining"] for k, v in before.items()},
            "after": {k: v["cooldownRemaining"] for k, v in after.items()}})
suite.rt.eval("sceneTree.nodes.get('upgrade_choice').hide(); return 'ok';")
suite.rt.continue_frames(2)

print("== Edge 17: the quality tier does not change the judgement ==")


def quality_run(tier):
    """The same fight in two quality tiers: the judgement must be the same."""
    suite.rt.eval(
        "sceneTree.nodes.get('game_manager').setQualityTier(%s); return 'ok';"
        % json.dumps(tier))
    clear()
    for other in ["returning_blades", "chain_lightning", "stinger_swarm",
                  "blood_scythe"]:
        suite.set_skill(other, 0)
    suite.set_skill("frost_nova", 1)
    suite.set_skill("scorching_field", 1)
    monster = spawn_at(90, 0)
    # A frozen monster: the fire on it carries the thermal shatter synergy,
    # so the multiplier ends up in the damage.
    suite.freeze(monster["id"], 5.0)
    suite.cast_raw("scorching_field")
    suite.tick(0.6)
    monsters = sorted(suite.enemies_of("charger"), key=lambda e: e["x"])
    slots = suite.skills()
    multipliers = suite.rt.eval(
        "const s = sceneTree.nodes.get('skill_system').synergy;"
        "return {thermal: s.bonus('thermal_shatter', 1),"
        " frozen: s.bonus('frozen_blade', 1),"
        " swarm: s.bonus('swarm_chain', 0)};")
    return {
        "hp": [m["hp"] for m in monsters],
        "statuses": [m["statuses"] for m in monsters],
        "synergies": suite.synergies()["active"],
        "multipliers": multipliers,
        "cooldown": round(slots["scorching_field"]["cooldownRemaining"], 3),
    }


high = quality_run("high")
low = quality_run("low")
check(high["hp"] == low["hp"], f"the damage is the same ({high['hp']} vs {low['hp']})")
check(high["statuses"] == low["statuses"],
      f"the marks are the same ({high['statuses']} vs {low['statuses']})")
check(high["synergies"] == low["synergies"],
      f"the synergies are the same ({high['synergies']} vs {low['synergies']})")
check(high["multipliers"] == low["multipliers"],
      f"the synergy multipliers are the same ({high['multipliers']} vs {low['multipliers']})")
check(high["cooldown"] == low["cooldown"],
      f"the cooldown is the same ({high['cooldown']} vs {low['cooldown']})")
suite.dump("limits_quality.json", {"high": high, "low": low})

print("== Edge 19: the end of the run clears every skill effect ==")
clear()
suite.set_skill("stinger_swarm", 3)
suite.set_skill("scorching_field", 3)
suite.set_skill("blood_scythe", 3)
spawn_at(80, 0)
suite.cast_raw("stinger_swarm")
suite.cast_raw("scorching_field")
suite.cast_raw("blood_scythe")
suite.tick(0.2)
check(len(suite.effect_nodes()) > 0, "the field is full of skill effects")

suite.rt.eval("sceneTree.nodes.get('game_manager').endRun('death'); return 'ok';")
suite.rt.continue_frames(4)
check(len(suite.effect_nodes()) == 0,
      f"no skill effect survived the end of the run ({len(suite.effect_nodes())})")
check(suite.effects()["counts"]["total"] == 0,
      f"the pool is empty ({suite.effects()['counts']})")

# Nothing may keep hurting after the end of the run.
suite.spawn("charger", BASE["x"] + 80, BASE["y"],
            {"hp": 24, "state": "stun", "timer": 30.0})
suite.settle()
hp_before = suite.enemy("charger")["hp"]
suite.rt.continue_frames(30)
hp_after = suite.enemy("charger")["hp"]
check(hp_after == hp_before,
      f"no effect damages anything any more ({hp_before} -> {hp_after})")
suite.dump("limits_end_run.json", {"hp_before": hp_before, "hp_after": hp_after})

print("LIMITS_OK")
