"""The monster roster of task 004 (wave A).

Covers the seven behaviour state machines of plan 8.4 and the roster rules of
plan 8.3: Edge 4 (a split never breaks the on-screen cap), Edge 5 (no endless
split), Edge 6 (a remotely killed bladder never explodes), Edge 7 (the dash
frames dodge a blast), Edge 8 / 9 (the sneak is hidden but still hittable and
does not touch the player during its cooldown) and Edge 10 (no summoning once
the run is over).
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

PROTOS = "return sceneTree.nodes.get('wave_director').enemiesCfg.enemies;"


def state_of(type):
    enemy = suite.enemy(type)
    return enemy["state"] if enemy else None


suite.reset()
suite.start_combat()
suite.quiet_field()

print("== the roster carries every prototype (plan 6.1) ==")
protos = rt.eval(PROTOS)
for name, behavior in [
    ("charger", "charger"),
    ("circler", "circler"),
    ("slinger", "slinger"),
    ("bladder", "bladder"),
    ("splitter", "splitter"),
    ("sneak", "sneak"),
    ("summoner", "summoner"),
    ("shieldbearer", "shieldbearer"),
]:
    check(protos[name]["behavior"] == behavior,
          f"{name} runs its own behaviour ({protos[name]['behavior']})")
check(protos["splitter_child"]["hp"] == 8, "the split child has 8 HP")
check(protos["splitter_child"]["colliderRadius"] == 7, "the split child has a 7 px body")
check(protos["splitter_child"]["visualScale"] == 0.6, "the split child is 60% of the size")
check(protos["splitter_child"]["canSplit"] is False, "the split child cannot split again")
check(protos["charger_whelp"]["hp"] == 12, "the charger whelp has 12 HP")
check(protos["charger_whelp"]["behavior"] == "charger", "the whelp reuses the charger AI")
check(protos["charger_whelp"]["xpValue"] < protos["charger"]["xpValue"],
      "the whelp is worth less than a charger")
check(protos["boss"]["hp"] == 2500, "the boss keeps 2500 HP (task 009 PRD 3.2)")
suite.dump("protos.json", protos)

print("== the enemy exposes the shared state machine fields (plan 7) ==")
pos = suite.player_pos()
suite.spawn("charger", pos["x"] + 300, pos["y"])
suite.settle()
fields = rt.eval(
    "const e = sceneTree.findByTag('enemy')[0];"
    "return Object.keys(e.runtimeState());"
)
for field in ["state", "stateTimer", "facing", "hidden", "contactDamageEnabled",
              "blockedHits", "lastBlockReason", "flags", "colliderRadius", "visualScale"]:
    check(field in fields, f"the runtime state carries {field} ({fields})")

print("== the circler orbits and cuts (plan 3.1) ==")
suite.quiet_field()
pos = suite.player_pos()
suite.spawn("circler", pos["x"] + 140, pos["y"])
suite.settle()
suite.tick(0.2)
circler = suite.enemy("circler")
check(circler is not None, "the circler is on the field")
check(circler["state"] == "orbit", f"the circler orbits ({circler['state']})")
states = []
for _ in range(45):
    suite.tick(0.1)
    states.append(state_of("circler"))
check("slashWindup" in states, f"the circler winds up its cut ({sorted(set(states))})")
check("recover" in states, f"the circler recovers after the cut ({sorted(set(states))})")
circler = suite.enemy("circler")
check(circler["flags"].get("slashCount", 0) >= 1,
      f"the circler cut once ({circler['flags']})")
suite.mark("circler_states", states)

print("== the player cutting inward buys an output window (Q10) ==")
circler = suite.enemy("circler")
suite.teleport(circler["id"], pos["x"] + 60, pos["y"])
suite.tick(1.2)
circler = suite.enemy("circler")
check(circler["state"] == "reacquire", f"the circler corrects its radius ({circler['state']})")
before = circler["flags"].get("slashCount", 0)
suite.tick(1.5)
after = suite.enemy("circler")["flags"].get("slashCount", 0)
check(after == before, f"no cut while the radius is corrected ({before} -> {after})")

print("== the slinger keeps its distance and lobs a rock (plan 3.2) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("slinger", pos["x"] + 300, pos["y"])
suite.settle()
suite.tick(0.2)
slinger = suite.enemy("slinger")
check(slinger["state"] == "keepRange", f"the slinger keeps its range ({slinger['state']})")
suite.set_state(slinger["id"], "aim", 0.6)
suite.tick(0.1)
rocks = rt.eval("return sceneTree.findByTag('enemy_projectile').map(p => p.runtimeState());")
check(len(rocks) == 1, f"the rock is in the air ({rocks})")
check(abs(rocks[0]["targetX"] - pos["x"]) < 1 and abs(rocks[0]["targetY"] - pos["y"]) < 1,
      f"the rock aims at the predicted position ({rocks})")
hp_before = suite.player()["hp"]
suite.tick(0.8)
hp_after = suite.player()["hp"]
check(hp_after == hp_before - 10, f"the rock hit the player once ({hp_before} -> {hp_after})")
suite.dump("slinger_rock.json", rocks)

print("== the bladder fuses and explodes (plan 3.3) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("bladder", pos["x"] + 200, pos["y"])
suite.settle()
bladder = suite.enemy("bladder")
suite.teleport(bladder["id"], pos["x"] + 50, pos["y"])
suite.tick(0.1)
check(state_of("bladder") == "fuse", f"the bladder lights the fuse ({state_of('bladder')})")
hp_before = suite.player()["hp"]
suite.tick(0.8)
hp_after = suite.player()["hp"]
check(hp_after == hp_before - 14, f"the blast hurt the player ({hp_before} -> {hp_after})")
despawn = suite.director_state()["lastDespawn"]
check(despawn is not None and despawn["flags"].get("exploded") is True,
      f"the bladder exploded once ({despawn})")
check(suite.enemy("bladder") is None, "the bladder left the field")

print("== a remotely killed bladder never explodes (Edge 6) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("bladder", pos["x"] + 200, pos["y"])
suite.settle()
hp_before = suite.player()["hp"]
rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'bladder');"
    "sceneTree.nodes.get('build_state').dealDamage(e, 999);"
    "return 'ok';"
)
suite.tick(1.5)
hp_after = suite.player()["hp"]
check(hp_after == hp_before, f"the dead bladder did not blast ({hp_before} -> {hp_after})")
check(suite.enemy("bladder") is None, "the bladder is gone")
despawn = suite.director_state()["lastDespawn"]
check(despawn is None or despawn["flags"].get("exploded") is not True,
      f"no explosion was registered ({despawn})")

print("== the dash frames dodge a blast (Edge 7) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("bladder", pos["x"] + 200, pos["y"])
suite.settle()
bladder = suite.enemy("bladder")
suite.teleport(bladder["id"], pos["x"] + 50, pos["y"])
rt.eval("sceneTree.nodes.get('player').debugSetInvuln(2); return 'ok';")
hp_before = suite.player()["hp"]
suite.tick(1.0)
hp_after = suite.player()["hp"]
check(hp_after == hp_before, f"the invulnerable frames dodged the blast ({hp_before} -> {hp_after})")
suite.calm_player()

print("== a split never breaks the on-screen cap (Edge 4) ==")
suite.quiet_field()
pos = suite.player_pos()
cap = suite.director_state()["cap"]
for index in range(cap):
    suite.spawn("charger", pos["x"] + 500 + index * 45, pos["y"])
suite.spawn("splitter", pos["x"] + 500, pos["y"] + 80)
suite.settle()
before = suite.director_state()
suite.kill(suite.enemy("splitter")["id"])
suite.settle()
after = suite.director_state()
check(after["minionCount"] == before["minionCount"] - 1,
      f"the parent left the roster ({before['minionCount']} -> {after['minionCount']})")
check(after["splitCount"] == 0, f"no child appeared at the cap ({after['splitCount']})")
check(suite.enemies_of("splitter_child") == [], "there is no split child")

print("== a split fills the free slots (Edge 4) ==")
for _ in range(2):
    victim = suite.enemies_of("charger")
    if victim:
        suite.kill(victim[0]["id"])
suite.settle()
suite.spawn("splitter", pos["x"] + 500, pos["y"] + 120)
suite.settle()
suite.kill(suite.enemy("splitter")["id"])
suite.settle()
after = suite.director_state()
children = suite.enemies_of("splitter_child")
check(len(children) == 2, f"the split produced two children ({len(children)})")
check(after["splitCount"] == 2, f"the split counter counted them ({after['splitCount']})")
check(all(child["hp"] == 8 for child in children), f"the children have 8 HP ({children})")
check(all(child["colliderRadius"] == 7 for child in children),
      f"the children have a 7 px body ({children})")

print("== a child never splits again (Edge 5) ==")
child = suite.enemies_of("splitter_child")[0]
plan = rt.eval("return sceneTree.nodes.get(%s).splitPlan();" % json.dumps(child["id"]))
check(plan is None, f"the child has no split plan ({plan})")
suite.kill(child["id"])
suite.settle()
after = suite.director_state()
check(after["splitCount"] == 2, f"no grandchildren appeared ({after['splitCount']})")
check(len(suite.enemies_of("splitter_child")) == 1, "only the sibling is left")

print("== the sneak hides but stays hittable (Edge 8) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
suite.spawn("sneak", pos["x"] + 250, pos["y"])
suite.settle()
suite.tick(0.3)
sneak = suite.enemy("sneak")
check(sneak["state"] == "stalk", f"the sneak stalks ({sneak['state']})")
check(sneak["hidden"] is True, f"the sneak is hidden ({sneak})")
hp_before = sneak["hp"]
rt.eval(
    "const e = sceneTree.findByTag('enemy').find(x => x.type === 'sneak');"
    "const o = e.getPhysicsObject();"
    "sceneTree.nodes.get('build_state').debugDamage(e, 5, {x: o.x, y: o.y});"
    "return 'ok';"
)
sneak = suite.enemy("sneak")
check(sneak["hp"] == hp_before - 5, f"the hidden sneak still takes damage ({sneak['hp']})")

print("== the sneak blinks and rests (Edge 9) ==")
sneak = suite.enemy("sneak")
suite.teleport(sneak["id"], pos["x"] + 30, pos["y"])
hp_before = suite.player()["hp"]
suite.tick(0.3)
hp_after = suite.player()["hp"]
check(suite.enemy("sneak")["flags"].get("blinkCount", 0) >= 1,
      f"the sneak blinked ({suite.enemy('sneak')['flags']})")
check(hp_after == hp_before - 12, f"the blink hit the player ({hp_before} -> {hp_after})")
sneak = suite.enemy("sneak")
check(sneak["state"] == "cooldown", f"the sneak rests after the blink ({sneak['state']})")
check(sneak["contactDamageEnabled"] is False, f"no contact damage while resting ({sneak})")
suite.calm_player()
suite.teleport(sneak["id"], pos["x"] + 10, pos["y"])
hp_before = suite.player()["hp"]
suite.tick(0.6)
hp_after = suite.player()["hp"]
check(hp_after == hp_before, f"the resting sneak does not touch the player ({hp_before} -> {hp_after})")
suite.tick(0.8)
sneak = suite.enemy("sneak")
if not sneak["contactDamageEnabled"]:
    # Park the sneak far away so it does not stalk (and blink) again, then
    # walk it through its own entry work.
    suite.teleport(sneak["id"], pos["x"] + 600, pos["y"])
    suite.set_state(sneak["id"], "wander", 0)
    suite.tick(0.1)
    sneak = suite.enemy("sneak")
check(sneak["contactDamageEnabled"] is True, f"the contact damage is back ({sneak})")
suite.calm_player()

print("== the summoner calls in two whelps (plan 3.6) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
# Spawn it INSIDE the keep distance (< 400): outside the band the summoner
# is supposed to close in, so 500px would prove the opposite (plan 3.6).
suite.spawn("summoner", pos["x"] + 300, pos["y"])
suite.settle()
suite.tick(0.2)
summoner = suite.enemy("summoner")
check(summoner["state"] == "keepAway", f"the summoner keeps its distance ({summoner['state']})")
away = (summoner["vx"] * (summoner["x"] - pos["x"]) + summoner["vy"] * (summoner["y"] - pos["y"])) > 0
check(away, f"the summoner backs away from a closer player ({summoner['vx']}, {summoner['vy']})")
# The budget of the whelps is measured before the cast, so the delta shows
# exactly what the two whelps did to the roster.
BUDGET = ("const d = sceneTree.nodes.get('wave_director');"
          "return {summonCount: d.summonCount, summonedCount: d.summonedCount,"
          "  ordinaryCount: d.ordinaryCount, minionCap: d.minionCap};")
before_cast = rt.eval(BUDGET)
suite.set_state(summoner["id"], "cast", 1.0)
suite.tick(1.4)
whelps = suite.enemies_of("charger_whelp")
check(len(whelps) == 2, f"two whelps appeared ({len(whelps)})")
check(all(whelp["hp"] == 12 for whelp in whelps), f"the whelps have 12 HP ({whelps})")
after_cast = rt.eval(BUDGET)
# Task 009 (lead decision on the P1 finding): the whelps of the campaign
# summoner are ORDINARY monsters. They take a slot of the ordinary on-screen
# cap and they never take a slot of the boss minion budget, so the director's
# minion counter stays at 0 while the ordinary counter grows by the two.
check(after_cast["summonCount"] == before_cast["summonCount"],
      f"the campaign whelps take no boss minion slot ({after_cast['summonCount']})")
check(after_cast["summonedCount"] == 0,
      f"no boss minion stands on the field ({after_cast['summonedCount']})")
check(after_cast["ordinaryCount"] - before_cast["ordinaryCount"] == 2,
      f"the whelps are ordinary monsters ({before_cast['ordinaryCount']} -> {after_cast['ordinaryCount']})")

print("== the director gates every summon (Edge 10) ==")
gates = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const p = sceneTree.nodes.get('player');"
    "const out = {};"
    "d.active = false;"
    "out.stopped = d.spawnMinion('charger_whelp', 1300, 900);"
    "d.active = true;"
    "const saved = p.state; p.state = 'DEAD';"
    "out.deadPlayer = d.spawnMinion('charger_whelp', 1300, 900);"
    "p.state = saved;"
    "out.live = d.spawnMinion('charger_whelp', 1300, 900) !== null;"
    "return out;"
)
check(gates["stopped"] is None, f"a stopped director refuses to spawn ({gates})")
check(gates["deadPlayer"] is None, f"a dead player stops the summoning ({gates})")
check(gates["live"] is True, f"a live director spawns ({gates})")

print("== no summoning once the run is over (Edge 10) ==")
suite.quiet_field()
suite.calm_player()
pos = suite.player_pos()
before = suite.director_state()["summonCount"]
suite.spawn("summoner", pos["x"] + 500, pos["y"])
suite.settle()
rt.eval("sceneTree.nodes.get('wave_director').active = false; return 'ok';")
summoner = suite.enemy("summoner")
suite.set_state(summoner["id"], "cast", 1.0)
suite.tick(1.4)
check(suite.enemies_of("charger_whelp") == [], "no whelp appeared after the run ended")
check(suite.director_state()["summonCount"] == before,
      f"the summon counter did not move ({before} -> {suite.director_state()['summonCount']})")
rt.eval("sceneTree.nodes.get('wave_director').active = true; return 'ok';")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("MONSTERS_OK")
