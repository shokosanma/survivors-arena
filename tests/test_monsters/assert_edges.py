"""The robustness edges of task 004 (wave A).

Plan 8.3, Edge 20 (a slinger's arc ignores the terrain), Edge 21 (a charger
stops at a wall and does not touch the player while it is stunned), Edge 22 (a
monster never gets stuck in an obstacle), Edge 23 (a knockback never pushes a
monster into an obstacle), Edge 24 (two monsters never lock each other) and
Edge 25 (the quality tier never changes a judgement).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check  # noqa: E402
from monsterkit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
PROJECT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
suite = Suite(EVIDENCE)
rt = suite.rt

# The altar pillar of the plaza: one solid cell at (1200, 720).
PILLAR_X = 1200
PILLAR_Y = 720
PLAYER_X = 1200
PLAYER_Y = 900

suite.reset()
suite.start_combat()
suite.quiet_field()

print("== a slinger's arc ignores the terrain (Edge 20) ==")
suite.calm_player()
suite.move_player(PLAYER_X, PLAYER_Y)
blocked = rt.eval(
    "const a = sceneTree.nodes.get('arena_builder');"
    "return {pillar: a.isBlockedAt(%d, %d, 12), open: a.isBlockedAt(%d, %d, 12)};"
    % (PILLAR_X, PILLAR_Y, PLAYER_X, PLAYER_Y)
)
check(blocked["pillar"] is True, f"a pillar really stands between them ({blocked})")
check(blocked["open"] is False, f"the landing spot is open ({blocked})")
suite.spawn("slinger", PILLAR_X, PILLAR_Y - 120)
suite.settle()
slinger = suite.enemy("slinger")
suite.set_state(slinger["id"], "aim", 0.6)
suite.tick(0.1)
rocks = rt.eval("return sceneTree.findByTag('enemy_projectile').map(p => p.runtimeState());")
check(len(rocks) == 1, f"the rock is in the air ({rocks})")
check(abs(rocks[0]["targetX"] - PLAYER_X) < 1 and abs(rocks[0]["targetY"] - PLAYER_Y) < 1,
      f"the rock aims past the pillar ({rocks})")
no_body = rt.eval(
    "const p = sceneTree.findByTag('enemy_projectile')[0];"
    "return {body: p.getPhysicsObject() ? !!p.getPhysicsObject().body : false};"
)
check(no_body["body"] is False, f"the rock has no physics body ({no_body})")
hp_before = suite.player()["hp"]
suite.tick(0.8)
hp_after = suite.player()["hp"]
check(hp_after == hp_before - 10, f"the rock landed on the player ({hp_before} -> {hp_after})")
suite.dump("edges_rock.json", rocks)

print("== a charger stops at a wall and rests (Edge 21) ==")
suite.quiet_field()
suite.calm_player()
suite.move_player(PILLAR_X, PILLAR_Y - 70)
# The plaza pillar spans roughly y 680..800 at this column, so the charger has
# to start SOUTH of it (y 780 would be inside the obstacle).
suite.spawn("charger", PILLAR_X, PILLAR_Y + 140)
suite.settle()
suite.tick(0.1)
charger = suite.enemy("charger")
check(charger["state"] == "windup", f"the charger winds up ({charger['state']})")
suite.set_state(charger["id"], "windup", 0.05)
# The dash covers 13.3px per frame, so it needs a few frames to reach the
# pillar: 12 frames leave room for the windup hand-off as well.
rt.continue_frames(12)
charger = suite.enemy("charger")
check(charger is not None, "the charger is still on the field")
check(charger["state"] == "stun", f"the charger is stunned by the wall ({charger['state']})")
inside = rt.eval(
    "const a = sceneTree.nodes.get('arena_builder');"
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'charger');"
    "const o = e.getPhysicsObject();"
    "return {x: o.x, y: o.y, blocked: a.isBlockedAt(o.x, o.y, 12)};"
)
check(inside["blocked"] is False, f"the charger stopped in front of the wall ({inside})")
check(inside["y"] > PILLAR_Y + 30, f"the charger stayed south of the pillar ({inside})")
suite.calm_player()
suite.move_player(PILLAR_X, inside["y"] + 15)
hp_before = suite.player()["hp"]
suite.tick(0.2)
hp_after = suite.player()["hp"]
check(hp_after == hp_before, f"the stunned charger does not touch the player ({hp_before} -> {hp_after})")

print("== a monster never gets stuck in an obstacle (Edge 22) ==")
suite.quiet_field()
suite.calm_player()
suite.move_player(PILLAR_X, PILLAR_Y - 70)
# Start SOUTH of the plaza pillar (y 680..800): spawning inside an
# obstacle is not a legal state (the director never does it either).
suite.spawn("splitter", PILLAR_X, PILLAR_Y + 140)
suite.settle()
start = suite.enemy("splitter")
rt.continue_frames(60)
splitter = suite.enemy("splitter")
moved = ((splitter["x"] - start["x"]) ** 2 + (splitter["y"] - start["y"]) ** 2) ** 0.5
check(moved > 20, f"the splitter escaped the pillar ({moved:.1f} px)")
free = rt.eval(
    "const a = sceneTree.nodes.get('arena_builder');"
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'splitter');"
    "const o = e.getPhysicsObject();"
    "return a.isBlockedAt(o.x, o.y, 12);"
)
check(free is False, f"the splitter is not inside the obstacle ({free})")
suite.dump("edges_stuck.json", {"start": start, "end": splitter, "moved": moved})

print("== a knockback never pushes a monster into an obstacle (Edge 23) ==")
suite.quiet_field()
suite.calm_player()
suite.move_player(PILLAR_X, PILLAR_Y - 70)
# Start SOUTH of the plaza pillar (y 680..800): spawning inside an
# obstacle is not a legal state (the director never does it either).
suite.spawn("splitter", PILLAR_X, PILLAR_Y + 140)
suite.settle()
splitter = suite.enemy("splitter")
pushed = rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'splitter');"
    "const before = {x: e.getPhysicsObject().x, y: e.getPhysicsObject().y};"
    "const moved = e.debugApplyKnockback(0, -1, 200);"
    "const o = e.getPhysicsObject();"
    "const a = sceneTree.nodes.get('arena_builder');"
    "return {moved, before, after: {x: o.x, y: o.y}, blocked: a.isBlockedAt(o.x, o.y, 12)};"
)
check(pushed["moved"] is True, f"the knockback moved the monster ({pushed})")
check(pushed["blocked"] is False, f"the monster did not land inside the obstacle ({pushed})")
check(pushed["after"]["y"] > PILLAR_Y + 30, f"the sweep stopped at the pillar ({pushed})")

print("== two monsters never lock each other (Edge 24) ==")
suite.quiet_field()
suite.calm_player()
suite.move_player(PLAYER_X, PLAYER_Y)
suite.spawn("splitter", 1400, PLAYER_Y)
suite.spawn("circler", 1400, PLAYER_Y)
suite.settle()
before = {e["type"]: (e["x"], e["y"]) for e in suite.enemies()}
rt.continue_frames(30)
after = {e["type"]: (e["x"], e["y"]) for e in suite.enemies()}
for monster in ("splitter", "circler"):
    moved = ((after[monster][0] - before[monster][0]) ** 2
             + (after[monster][1] - before[monster][1]) ** 2) ** 0.5
    check(moved > 5, f"the {monster} kept moving ({moved:.1f} px)")
suite.dump("edges_lock.json", {"before": before, "after": after})

print("== the quality tier never changes a judgement (Edge 25) ==")
judgement_scripts = [
    "Enemy", "enemyBehaviors", "enemySteering", "EnemyProjectile",
    "BossEnemy", "WaveDirector", "BuildState", "Blade",
    # Task 006: the skill side judgement scripts.
    "SkillSystem", "skillRegistry", "skillPool", "skillMarks",
    "skillSynergy", "skillClock", "ChainArc", "ScorchField", "SkillEffect",
]
offenders = []
for name in judgement_scripts:
    path = os.path.join(PROJECT, "scripts", f"{name}.js")
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if re.search(r"quality|QualityManager|qualityTier", line, re.IGNORECASE):
                offenders.append(f"scripts/{name}.js:{number}: {line.strip()}")
check(not offenders, f"no judgement script reads the quality tier ({offenders})")


def scenario(tier):
    rt.eval("sceneTree.nodes.get('game_manager').setQualityTier('%s'); return 'ok';" % tier)
    suite.quiet_field()
    suite.calm_player()
    suite.move_player(PLAYER_X, PLAYER_Y)
    suite.spawn("charger", PLAYER_X + 200, PLAYER_Y)
    suite.spawn("splitter", PLAYER_X + 260, PLAYER_Y)
    suite.settle()
    rt.continue_frames(20)
    return sorted(
        (e["type"], e["state"], e["hp"]) for e in suite.enemies()
    )


high = scenario("high")
low = scenario("low")
suite.dump("edges_quality.json", {"high": high, "low": low})
check(high == low, f"the same input produces the same judgement ({high} != {low})")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("EDGES_OK")
