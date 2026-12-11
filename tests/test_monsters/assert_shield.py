"""The shield rule of task 004 (wave A).

The shieldbearer is the only monster that judges the direction of a hit, so
this file owns the damage pipeline: Edge 1 (the front 120 degrees really take
zero damage), Edge 2 (the judgement is per target, not per skill) and Edge 3
(the shieldbearer's own sweep is not blocked by its own shield). The last
section proves that the returning blade reports the blade position as the
damage source, so a blade that reaches the shield from behind lands.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check  # noqa: E402
from monsterkit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

suite.reset()
suite.start_combat()
suite.quiet_field()

print("== the front of a shield takes no damage at all (Edge 1) ==")
suite.calm_player()
pos = suite.player_pos()
suite.spawn("shieldbearer", pos["x"] + 60, pos["y"], {"facing": {"x": -1, "y": 0}})
suite.settle()
suite.tick(0.2)
shield = suite.enemy("shieldbearer")
check(shield is not None, "the shieldbearer is on the field")
check(shield["maxHp"] == 55, f"the shieldbearer has 55 HP ({shield['maxHp']})")
hp_before = shield["hp"]
front = rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'shieldbearer');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "e.debugSetFacing(-1, 0);"
    "sceneTree.nodes.get('build_state').debugDamage(e, 10, {x: p.x, y: p.y});"
    "return e.runtimeState();"
)
check(front["hp"] == hp_before, f"the front hit changed nothing ({front['hp']})")
check(front["blockedHits"] == 1, f"the block was counted ({front['blockedHits']})")
check(front["lastBlockReason"] == "shield", f"the block reason is the shield ({front['lastBlockReason']})")

print("== the back of a shield takes the full damage (Edge 1) ==")
back = rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'shieldbearer');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "e.debugSetFacing(-1, 0);"
    "sceneTree.nodes.get('build_state').debugDamage(e, 10, {x: p.x + 120, y: p.y});"
    "return e.runtimeState();"
)
check(back["hp"] == hp_before - 10, f"the hit from behind landed ({back['hp']})")
check(back["blockedHits"] == 1, f"the back hit was not blocked ({back['blockedHits']})")

print("== one area hit is judged per target (Edge 2) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("shieldbearer", pos["x"] + 60, pos["y"])
suite.spawn("shieldbearer", pos["x"] + 60, pos["y"] + 100)
suite.settle()
pair = rt.eval(
    "const es = sceneTree.findByTag('enemy').filter(e => e.type === 'shieldbearer');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "es[0].debugSetFacing(-1, 0);"
    "es[1].debugSetFacing(1, 0);"
    "const b = sceneTree.nodes.get('build_state');"
    "b.debugDamage(es[0], 10, {x: p.x, y: p.y});"
    "b.debugDamage(es[1], 10, {x: p.x, y: p.y});"
    "return es.map(e => e.runtimeState());"
)
check(pair[0]["hp"] == pair[0]["maxHp"], f"the facing shield blocked the shared hit ({pair[0]['hp']})")
check(pair[0]["blockedHits"] == 1, f"the facing shield counted the block ({pair[0]['blockedHits']})")
check(pair[1]["hp"] == pair[1]["maxHp"] - 10, f"the other shield took the shared hit ({pair[1]['hp']})")
check(pair[1]["blockedHits"] == 0, f"the other shield was not blocked ({pair[1]['blockedHits']})")
suite.dump("shield_pair.json", pair)

print("== the shieldbearer's own sweep is not blocked (Edge 3) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("shieldbearer", pos["x"] + 100, pos["y"], {"facing": {"x": -1, "y": 0}})
suite.settle()
suite.tick(0.2)
hp_before = suite.player()["hp"]
suite.tick(1.2)
hp_after = suite.player()["hp"]
check(hp_after == hp_before - 12, f"the sweep hit the player ({hp_before} -> {hp_after})")
shield = suite.enemy("shieldbearer")
check(shield["flags"].get("sweepCount", 0) >= 1, f"the sweep ran ({shield['flags']})")
check(shield["blockedHits"] == 0, f"the shield did not block its own sweep ({shield['blockedHits']})")

print("== the returning blade reports the blade position (Edge 2) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
# The shield stands outside the orbit ring of the blade (radius 90), so the
# wind-up of the blade cannot touch it: the only damage of this scenario is
# the hit from behind.
suite.spawn("shieldbearer", pos["x"] + 150, pos["y"], {"facing": {"x": -1, "y": 0}})
suite.settle()
suite.tick(0.1)
# The monster suite locks the returning blade so the blade does not cut the
# monsters it measures. This scenario needs the blade itself, so it is
# switched back on here.
rt.unlock_skill("returning_blades", 1)
rt.eval(
    "const s = sceneTree.nodes.get('skill_system');"
    "s.debugSetCooldown('returning_blades', 0);"
    "return 'ok';"
)
suite.tick(0.2)
blades = rt.eval("return sceneTree.findByTag('blade').map(b => b.id);")
check(len(blades) >= 1, f"the blade was thrown ({blades})")
hp_before = suite.enemy("shieldbearer")["hp"]
rt.eval(
    "const b = sceneTree.findByTag('blade')[0];"
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'shieldbearer');"
    "const o = e.getPhysicsObject();"
    "b.state = 'fly';"
    "b.flyDir = {x: -1, y: 0};"
    "b._bladeSpeed = 0;"
    "b.getPhysicsObject().setPosition(o.x + 30, o.y);"
    "return 'ok';"
)
suite.tick(0.2)
shield = suite.enemy("shieldbearer")
check(shield["hp"] == hp_before - 6, f"the blade cut the shield from behind ({shield['hp']})")
check(shield["blockedHits"] == 0, f"the back of the shield is not protected ({shield['blockedHits']})")
last = rt.eval("return sceneTree.nodes.get('build_state').lastDamageResult;")
check(last is not None and last.get("sourcePoint") is not None,
      f"the pipeline recorded the source point ({last})")
check(last["blocked"] is False, f"the pipeline saw the hit land ({last})")
suite.dump("shield_blade.json", {"shield": shield, "lastDamageResult": last})

print("== the pipeline falls back to the player position ==")
fallback = rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'shieldbearer');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "e.debugSetFacing(-1, 0);"
    "const before = e.hp;"
    "sceneTree.nodes.get('build_state').dealDamage(e, 10);"
    "return {before, after: e.hp, blockedHits: e.blockedHits};"
)
check(fallback["after"] == fallback["before"],
      f"a hit without a source point uses the player position ({fallback})")
check(fallback["blockedHits"] >= 1, f"the fallback hit was blocked ({fallback})")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("SHIELD_OK")
