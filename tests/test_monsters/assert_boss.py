"""The boss of task 004 (wave B).

Covers the boss edges of plan 8.3: Edge 11 (the phase switch really does not
settle the damage), Edge 12 (super armor ignores the knockback but not the
status marks), Edge 13 (the summoned circlers count towards the on-screen
cap), Edge 14 (the sand storm has a readable safe zone), Edge 15 (the storm
fires once), Edge 16 (the boss dies into a victory and the remnants are
cleared), Edge 17 (the berserk clock survives a phase switch), Edge 18 (the
berserk caps at three stacks and shortens its interval) and Edge 19 (the
health bar segments follow the phase thresholds).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check  # noqa: E402
from monsterkit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

BOSS = "sceneTree.nodes.get('wave_director').bossNode"


def boss():
    return rt.eval("const b = %s; return b ? b.runtimeState() : null;" % BOSS)


def summon_boss():
    """Bring the boss onto the field and leave the arrival behind."""
    rt.eval("sceneTree.nodes.get('wave_director').debugSetPhase('boss'); return 'ok';")
    suite.settle(6)
    suite.tick(2.0)
    return boss()


# The berserk clock reads the difficulty tier (task 009): the normal tier
# waits 45 seconds for the first pulse, the easy tier 60 and the hard tier
# 30. The tier is pinned here so the interval sequence below does not depend
# on what another suite left in the local storage of the browser profile.
suite.reset()
rt.eval("localStorage.setItem('survivors:difficulty', 'normal'); return 'ok';")
suite.reset()  # the page reads the stored tier again
suite.start_combat()

print("== the boss arrives (plan 4.7) ==")
state = summon_boss()
check(state is not None, f"the boss is on the field ({state})")
check(state["maxHp"] == 2500, f"the boss keeps 2500 HP ({state['maxHp']})")
check(state["state"] != "arrival", f"the arrival is over ({state['state']})")
check(state["phase"] == 1, f"the boss starts in phase 1 ({state['phase']})")
check(state["phaseName"] == "监工", f"the phase has a name ({state['phaseName']})")
check(state["healthSegments"][0]["active"] is True, "the first health segment is lit")
suite.dump("boss_arrival.json", state)

print("== the phase switch really does not settle the damage (Edge 11) ==")
rt.eval("const b = %s; b.debugSetHp(0.5); return 'ok';" % BOSS)
state = boss()
check(state["state"] == "phaseShift", f"the boss is shifting phase ({state['state']})")
check(state["phase"] == 2, f"the boss reached phase 2 ({state['phase']})")
check(state["invulnerable"] is True, f"the boss is invulnerable ({state['invulnerable']})")
hp_before = state["hp"]
suite.tick(0.5)
bar_before = rt.eval("return sceneTree.nodes.get('hud').runtimeState().bossBarRatio;")
rt.eval("const b = %s; b.takeDamage(500); return 'ok';" % BOSS)
suite.tick(0.5)
state = boss()
bar_after = rt.eval("return sceneTree.nodes.get('hud').runtimeState().bossBarRatio;")
check(state["hp"] == hp_before, f"the damage did not settle at all ({hp_before} -> {state['hp']})")
check(state["invulnerable"] is True, "the boss is still invulnerable")
check(abs(bar_after - bar_before) < 0.0001, f"the health bar did not go backwards ({bar_before} -> {bar_after})")
suite.tick(2.0)
state = boss()
check(state["invulnerable"] is False, f"the invulnerability ends ({state['invulnerable']})")
check(state["state"] != "phaseShift", f"the boss is back to work ({state['state']})")

print("== phase 2 ignores the knockback but not the marks (Edge 12) ==")
armor = rt.eval(
    "const b = %s;"
    "const o = b.getPhysicsObject();"
    "const before = {x: o.x, y: o.y};"
    "const moved = b.applyKnockback(1, 0, 200);"
    "const after = {x: o.x, y: o.y};"
    "const marked = b.applyStatus('freeze', 2);"
    "return {moved, before, after, statuses: b.runtimeState().statuses};" % BOSS
)
check(armor["moved"] is False, f"the knockback is ignored ({armor['moved']})")
check(armor["before"] == armor["after"], f"the boss did not move ({armor})")
check(armor["statuses"].get("freeze", 0) > 0, f"the mark still applies ({armor['statuses']})")
suite.tick(2.5)
armor = rt.eval(
    "const b = %s;"
    "const o = b.getPhysicsObject();"
    "const before = {x: o.x, y: o.y};"
    "const moved = b.applyKnockback(1, 0, 200);"
    "return {moved, before, after: {x: o.x, y: o.y}};" % BOSS
)
check(armor["moved"] is False, "the knockback is still ignored in phase 2")

print("== the summoned circlers run on their own quota (Edge 13) ==")
# Task 009 section 4.2: the boss minions have their own quota (minionCap),
# they no longer share the ordinary on-screen cap. The ordinary monsters of
# the boss phase join the same roster, so the roster size is no longer the
# number that reads the quota - the summoned minions are.
quota = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const state = d.runtimeState ? d.runtimeState() : null;"
    "return d.minionCap ?? (state ? state.minionCap : null);"
)
check(isinstance(quota, (int, float)) and quota > 0,
      f"the boss has its own summon quota ({quota})")
before = suite.director_state()["minionCount"]
suite.tick(6.0)
suite.settle()
after = suite.director_state()
circlers = suite.enemies_of("circler")
check(len(circlers) == 3, f"the boss called three circlers ({len(circlers)})")
check(after["minionCount"] >= before + 3,
      f"the circlers are on the roster ({before} -> {after['minionCount']})")
check(len(circlers) <= quota,
      f"the summoned minions stay inside their own quota ({len(circlers)} <= {quota})")
suite.dump("boss_summon.json", after)

print("== the sand storm has a safe zone behind the boss (Edge 14) ==")
rt.eval(
    "const b = %s;"
    "b.debugSetPhase(3);"
    "b.getPhysicsObject().body.reset(500, 900);"
    "b.debugSetFacing(1, 0);"
    "sceneTree.nodes.get('player').getPhysicsObject().body.reset(440, 900);"
    "b.debugTriggerStorm();"
    "return 'ok';" % BOSS
)
suite.calm_player()
hp_before = suite.player()["hp"]
suite.tick(1.0)
state = boss()
check(state["state"] == "stormWarn", f"the storm is telegraphed ({state['state']})")
check(state["safeZone"] is not None, f"the safe zone is announced ({state['safeZone']})")
suite.tick(6.0)
hp_after = suite.player()["hp"]
check(hp_after == hp_before, f"the player behind the boss is safe ({hp_before} -> {hp_after})")
state = boss()
check(state["stormUsed"] is True, f"the storm fired ({state['stormUsed']})")
check(state["safeZone"] is None, "the safe zone is gone when the storm ends")
suite.dump("boss_storm_safe.json", state)

print("== the player in front of the boss burns (Edge 14) ==")
rt.eval(
    "const b = %s;"
    "b.getPhysicsObject().body.reset(500, 900);"
    "b.debugSetFacing(1, 0);"
    "sceneTree.nodes.get('player').getPhysicsObject().body.reset(560, 900);"
    "b.debugTriggerStorm();"
    "return 'ok';" % BOSS
)
suite.calm_player()
hp_before = suite.player()["hp"]
suite.tick(8.0)
hp_after = suite.player()["hp"]
check(hp_after < hp_before, f"the storm hurts the exposed player ({hp_before} -> {hp_after})")

print("== the storm fires once (Edge 15) ==")
state = boss()
check(state["stormUsed"] is True, f"the storm is spent ({state['stormUsed']})")
rt.eval("const b = %s; return b.debugTriggerStorm();" % BOSS)
# Park the player away: the boss is in phase 3 with the berserk phase track
# (two stacks), so it hits much harder than it used to. The player is still
# hurt by the storm of the previous scenario, and a player that dies here
# would end the run and take the boss off the field with it - the scenario
# only has to prove that the storm does not start again.
suite.move_player(1800, 1500)
suite.tick(3.0)
state = boss()
check(state["state"] not in ("stormWarn", "storm"), f"the storm did not start again ({state['state']})")
check(state["stormUsed"] is True, "the flag is still spent")

print("== the berserk clock survives a phase switch (Edge 17) ==")
# A fresh boss: the storm scenarios above pushed the boss into phase 3, and
# the phase track has already handed out its berserk layers. The clock has
# to be measured on a boss that starts without a single layer, otherwise the
# phase floor of the earlier scenarios would be counted twice.
suite.reset()
suite.start_combat()
summon_boss()
# Park the player far away and make it untouchable: the returning blade
# would otherwise grind the boss down while the test looks at the berserk
# clock, and the boss sits in phase 3 with the berserk phase track (two
# stacks), so it hits much harder than it used to. `debugSetHp(1.0)` below
# drops the boss back to phase 1, and a phase switch re-arms the sand storm
# - a player that dies here would end the run and take the boss off the
# field with it.
suite.move_player(1800, 1500)
rt.eval("sceneTree.nodes.get('player').debugSetInvuln(9999); return 'ok';")
rt.eval("const b = %s; b.debugSetHp(1.0); return 'ok';" % BOSS)
suite.tick(0.2)
rt.eval("sceneTree.nodes.get('wave_director').debugSetBossElapsed(61); return 'ok';")
suite.tick(0.2)
state = boss()
check(state["berserkStacks"] == 1, f"the first berserk pulse landed ({state})")
before_in = state["nextBerserkIn"]
rt.eval("const b = %s; b.debugSetHp(0.2); return 'ok';" % BOSS)
suite.tick(2.0)
state = boss()
# Task 009 section 3.2: the phase track tops the stacks up to the floor of
# the phase. The boss jumped from phase 1 to phase 3, so the floor of phase 3
# (2) adds one layer on top of the layer of the clock.
check(state["berserkStacks"] == 2,
      f"the phase track topped the stacks up ({state['berserkStacks']})")
check(state["berserkCount"] >= 2,
      f"the topped up layer counts as a berserk ({state['berserkCount']})")
check(state["nextBerserkIn"] <= before_in + 0.5,
      f"the berserk clock kept running ({before_in} -> {state['nextBerserkIn']})")
check(state["nextBerserkIn"] < 60, f"the next pulse is not back at the start ({state['nextBerserkIn']})")

print("== the berserk caps at three stacks and shortens (Edge 18) ==")
stacks = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const out = [];"
    "for (let i = 0; i < 6; i++) {"
    "  d.debugSetBossElapsed(d.bossElapsed + 60);"
    "  out.push(d.bossState().berserkStacks);"
    "}"
    "return out;"
)
check(max(stacks) <= 3, f"the berserk stacks cap at 3 ({stacks})")
# A fresh boss so the interval sequence starts from the first pulse.
suite.reset()
suite.start_combat()
summon_boss()
# Task 009 section 3.2: the time track uses the interval of the difficulty
# (45 seconds on the normal tier) and switches to intervalAfterMax (30
# seconds) once the three stacks are reached.
gaps = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const out = [];"
    "for (const at of [45, 90, 135, 165]) {"
    "  d.debugSetBossElapsed(at);"
    "  out.push(Math.round(d.bossState().nextBerserkIn));"
    "}"
    "return out;"
)
check(gaps == [45, 45, 30, 30], f"the interval sequence shortens ({gaps})")
suite.dump("boss_berserk.json", {"stacks": stacks, "gaps": gaps})

print("== the health bar follows the phase thresholds (Edge 19) ==")
for ratio, expected in [(1.0, 1), (0.65, 2), (0.32, 3)]:
    rt.eval("const b = %s; b.debugSetHp(%f); return 'ok';" % (BOSS, ratio))
    segments = rt.eval("return %s.healthSegments();" % BOSS)
    active = [segment["id"] for segment in segments if segment["active"]]
    check(active == [expected], f"at {int(ratio * 100)}% the segment {expected} is lit ({active})")

print("== the boss dies into a victory (Edge 16) ==")
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "for (let i = 0; i < 5; i++) d.debugSpawn('charger', p.x + 420 + i * 45, p.y);"
    "return 'ok';"
)
suite.settle()
minions_before = suite.director_state()["minionCount"]
check(minions_before >= 3, f"the field has remnants ({minions_before})")
rt.eval("const b = %s; b.debugKill(); return 'ok';" % BOSS)
suite.settle(4)
state = suite.rt.state()
check(state["run"]["result"] == "victory", f"the run is a victory ({state['run']})")
check(state["sceneState"] == "result", f"the settlement is up ({state['sceneState']})")
left = rt.eval("return sceneTree.findByTag('enemy').length;")
check(left == 0, f"the remnants are cleared ({left})")
suite.dump("boss_victory.json", state["run"])

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("BOSS_OK")
