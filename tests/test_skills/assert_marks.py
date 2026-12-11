"""The status marks (引燃 / 冻结), task 006 wave A.

Covers plan 5: the burn mark of the field, the freeze that stands the
monsters still, the freeze that wins over the knockback (the ice cracks
instead, Lead D1), the settlement order of a frozen monster in the fire
(Lead D2: thaw first, then the fire damage, then the burn mark), the ghost
shell of a dead monster (Edge 3) and the boss, whose freeze only locks the
movement (Lead Q8).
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


def mark_visuals():
    return suite.rt.eval(
        "const m = sceneTree.nodes.get('skill_system');"
        "return 0;")


print("== the field applies the burn mark ==")
clear()
suite.solo("scorching_field", 1)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
suite.cast("scorching_field")
suite.tick(0.6)

monster = suite.enemy("charger")
check(monster is not None, "the monster is alive")
check(monster["statuses"].get("burn", 0) > 0,
      f"the burn mark is on the monster ({monster['statuses']})")
check(monster["burning"] is True, f"the monster is burning ({monster['burning']})")
check(monster["statusVisual"] == "burning",
      f"the burn is visible ({monster['statusVisual']})")
suite.dump("marks_burn.json", monster)

print("== the freeze stands the monster still ==")
clear()
suite.spawn("charger", BASE["x"] + 200, BASE["y"])
suite.settle()
suite.calm_player()
enemy_id = suite.enemy("charger")["id"]
suite.freeze(enemy_id, 2.0)

before = suite.enemy("charger")
suite.tick(0.5)
after = suite.enemy("charger")
check(abs(after["x"] - before["x"]) < 0.5 and abs(after["y"] - before["y"]) < 0.5,
      f"the frozen monster did not move ({before['x']:.1f} -> {after['x']:.1f})")
check(after["frozen"] is True, f"the monster is frozen ({after['frozen']})")
check(after["statusVisual"] == "frozen", f"the ice shell is visible ({after['statusVisual']})")
suite.dump("marks_freeze.json", after)

print("== the freeze wins over the knockback (the ice cracks) ==")
clear()
suite.spawn("charger", BASE["x"] + 200, BASE["y"])
suite.settle()
suite.calm_player()
enemy_id = suite.enemy("charger")["id"]
suite.freeze(enemy_id, 2.0)
before = suite.enemy("charger")
suite.knockback(enemy_id, 1, 0, 120)
after = suite.enemy("charger")
check(abs(after["x"] - before["x"]) < 0.5,
      f"the frozen monster was not pushed ({before['x']:.1f} -> {after['x']:.1f})")
check(after["statusCracks"] == before["statusCracks"] + 1,
      f"the ice cracked ({before['statusCracks']} -> {after['statusCracks']})")
check(after["statuses"].get("freeze", 0) > 0,
      f"the freeze mark is still there ({after['statuses']})")
suite.dump("marks_crack.json", after)

print("== a frozen monster thaws before the fire damage (Lead D2) ==")
clear()
# The thermal shatter synergy needs both the field and the frost nova.
suite.solo_skills({"scorching_field": 1, "frost_nova": 1})
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
enemy_id = suite.enemy("charger")["id"]
suite.freeze(enemy_id, 5.0)
suite.cast("scorching_field")
suite.tick(0.6)

monster = suite.enemy("charger")
check(monster is not None, "the monster is alive")
check(monster["statuses"].get("freeze", 0) == 0,
      f"the monster thawed ({monster['statuses']})")
check(monster["statuses"].get("burn", 0) > 0,
      f"the burn mark was applied ({monster['statuses']})")
close_to(monster["hp"], 24 - 4.5, 0.01, "the fire hit the frozen monster for 3 x 1.5")
suite.dump("marks_thermal_shatter.json", monster)

print("== the same fire without the synergy ==")
clear()
suite.solo_skills({"scorching_field": 1, "frost_nova": 0})
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.calm_player()
enemy_id = suite.enemy("charger")["id"]
suite.freeze(enemy_id, 5.0)
suite.cast("scorching_field")
suite.tick(0.6)
monster = suite.enemy("charger")
close_to(monster["hp"], 24 - 3.0, 0.01, "the plain fire hit for 3")

print("== a dead monster leaves no ice shell behind ==")
clear()
suite.spawn("charger", BASE["x"] + 200, BASE["y"])
suite.settle()
suite.calm_player()
enemy_id = suite.enemy("charger")["id"]
suite.freeze(enemy_id, 5.0)
suite.tick(0.1)
visuals_before = suite.rt.eval(
    "return sceneTree.findByTag('enemy').length;")
suite.kill(enemy_id)
suite.tick(0.1)
ghosts = suite.rt.eval(
    "return sceneTree.findByTag('enemy').filter(e => e.statusVisual === 'frozen').length;")
check(ghosts == 0, f"no ghost ice shell is left ({ghosts})")

print("== the boss: the freeze only locks the movement ==")
clear()
suite.rt.eval("sceneTree.nodes.get('wave_director').debugSetPhase('boss'); return 'ok';")
suite.settle(4)
boss = suite.rt.eval("return sceneTree.nodes.get('wave_director').bossNode?.runtimeState?.() || null;")
check(boss is not None, f"the boss is on the field ({boss and boss['state']})")

# Move the player next to the boss and wait for the arrival to be over.
boss_pos = suite.rt.eval(
    "const b = sceneTree.nodes.get('wave_director').bossNode;"
    "const o = b.getPhysicsObject(); return {x: o.x, y: o.y};")
suite.move_player(boss_pos["x"] - 150, boss_pos["y"])
suite.calm_player()
suite.rt.eval("sceneTree.nodes.get('wave_director').debugForceBossPhase(2); return 'ok';")
suite.tick(2.0)

boss = suite.rt.eval("return sceneTree.nodes.get('wave_director').bossNode.runtimeState();")
check(boss["phase"] == 2, f"the boss is in phase 2 ({boss['phase']})")
check(boss["invulnerable"] is False,
      f"the phase switch is over ({boss['invulnerable']})")

suite.rt.eval(
    "const b = sceneTree.nodes.get('wave_director').bossNode;"
    "b.debugFreeze(3); return 'ok';")
suite.tick(0.2)
boss = suite.rt.eval("return sceneTree.nodes.get('wave_director').bossNode.runtimeState();")
check(boss["frozen"] is True, f"the boss is frozen ({boss['frozen']})")
check(boss["statusVisual"] == "frozen", f"the boss has an ice shell ({boss['statusVisual']})")

# The super armor ignores the knockback, but the damage and the marks still
# settle (Lead D5).
hp_before = boss["hp"]
suite.solo("chain_lightning", 1)
suite.cast("chain_lightning")
suite.tick(0.2)
boss = suite.rt.eval("return sceneTree.nodes.get('wave_director').bossNode.runtimeState();")
check(boss["hp"] < hp_before, f"the skill damaged the armoured boss ({hp_before} -> {boss['hp']})")
check(boss["statuses"].get("freeze", 0) > 0,
      f"the freeze mark survives the super armor ({boss['statuses']})")
suite.dump("marks_boss.json", boss)

print("== the end of the run drops every skill effect (Edge 19) ==")
clear()
suite.solo("returning_blades", 2)
suite.spawn("charger", BASE["x"] + 90, BASE["y"])
suite.settle()
suite.cast("returning_blades")
suite.tick(0.1)
check(len(suite.blades()) > 0, "the blades are on the field")

suite.rt.eval("sceneTree.nodes.get('game_manager').endRun('retreat'); return 'ok';")
suite.tick(0.1)
check(len(suite.blades()) == 0, f"no blade is left ({len(suite.blades())})")
effects = suite.effects()
check(effects["counts"]["total"] == 0,
      f"the effect pool is empty ({effects['counts']})")
suite.dump("marks_clear_all.json", effects)

print("MARKS_OK")
