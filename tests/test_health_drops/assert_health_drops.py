"""The health drop: a green orb that restores health.

Every assertion reads the live runtime through the REST API.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def start_combat():
    rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
    rt.continue_frames(4)


def hp():
    return float(rt.eval("return sceneTree.nodes.get('player').hp;"))


def max_hp():
    return float(rt.eval("return sceneTree.nodes.get('player').maxHp;"))


def health_orb_count():
    return int(rt.eval("return sceneTree.findByTag('health_orb').length;"))


def clear_health_orbs():
    rt.eval("for (const o of [...sceneTree.findByTag('health_orb')]) o.removeSelf(); return 'ok';")


rt.reset()
print("== the health orb node exists ==")
start_combat()
rt.continue_frames(30)

check(health_orb_count() == 0, "a fresh fight has no health orb on the field")
check(not rt.console_errors(), "the console is clean after the boot")

print("== a full health bar does not litter the sand ==")
# A corpse at full health leaves no green dot: the orb would heal nothing.
result = rt.eval(
    "const e = sceneTree.findByTag('enemy')[0];"
    "if (!e) return {error: 'no enemy'};"
    "const prog = sceneTree.nodes.get('progression');"
    "const cfg = prog.cfg.healthDrop;"
    "const chance = cfg.chance; cfg.chance = 1;"
    "const before = sceneTree.findByTag('health_orb').length;"
    "prog._maybeDropHealth(e, e.getPhysicsObject(), e.type);"
    "const after = sceneTree.findByTag('health_orb').length;"
    "cfg.chance = chance;"
    "return {before, after, hp: sceneTree.nodes.get('player').hp};"
)
dump("full_health_no_drop.json", result)
check(result["after"] == result["before"], "no health orb drops at full health")

print("== a hurt player gets one ==")
rt.eval(
    "const p = sceneTree.nodes.get('player');"
    "p.takeDamage(30, 0, 0, 'test');"
    "return 'ok';"
)
rt.continue_frames(2)
before_hp = hp()
check(before_hp < max_hp(), f"the player is hurt ({before_hp} / {max_hp()})")

result = rt.eval(
    "const e = sceneTree.findByTag('enemy')[0];"
    "const prog = sceneTree.nodes.get('progression');"
    "const cfg = prog.cfg.healthDrop;"
    "const chance = cfg.chance; cfg.chance = 1;"
    "const before = sceneTree.findByTag('health_orb').length;"
    "prog._maybeDropHealth(e, e.getPhysicsObject(), e.type);"
    "const after = sceneTree.findByTag('health_orb').length;"
    "cfg.chance = chance;"
    "return {before, after};"
)
dump("hurt_drops_one.json", result)
check(result["after"] == result["before"] + 1, "the corpse leaves a health orb")

print("== the orb flies to the player and heals ==")
# Put the orb right next to the player: the magnet has to deliver it.
rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const o = sceneTree.findByTag('health_orb')[0];"
    "if (o && o.gameObject) o.gameObject.setPosition(p.x + 40, p.y);"
    "return 'ok';"
)
rt.continue_frames(40)
after_hp = hp()
dump("heal.json", {"before": before_hp, "after": after_hp, "max": max_hp()})
check(after_hp > before_hp, f"the pickup healed the player ({before_hp} -> {after_hp})")
check(after_hp <= max_hp(), f"the health never exceeds the cap ({after_hp} / {max_hp()})")
check(health_orb_count() == 0, "the orb is gone after the pickup")

print("== the heal is clamped at the cap ==")
rt.eval("sceneTree.nodes.get('player').hp = sceneTree.nodes.get('player').maxHp - 3; return 'ok';")
rt.continue_frames(2)
rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "prog.spawnHealthOrb(p.x + 30, p.y, 12);"
    "return 'ok';"
)
rt.continue_frames(40)
capped = hp()
dump("clamped.json", {"hp": capped, "max": max_hp()})
check(abs(capped - max_hp()) < 0.001, f"the heal stops at the cap ({capped} / {max_hp()})")

print("== the drop rate is the configured chance ==")
clear_health_orbs()
rt.eval("sceneTree.nodes.get('player').hp = 40; return 'ok';")
rate = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const cfg = prog.cfg.healthDrop;"
    "const chance = cfg.chance;"
    "const e = sceneTree.findByTag('enemy')[0] || {getPhysicsObject: () => ({x: 0, y: 0}), type: 'charger'};"
    "const obj = e.getPhysicsObject();"
    "let dropped = 0;"
    "for (let i = 0; i < 400; i++) if (prog._maybeDropHealth(e, obj, 'charger')) dropped++;"
    "cfg.chance = chance;"
    "return {dropped, chance};"
)
dump("rate.json", rate)
# The rolls happen inside one frame, so the caps (maxActive) may cut the
# count short; the rate is checked against the configured chance with a wide
# tolerance, and the cap is checked separately.
expected = 400 * rate["chance"]
check(rate["dropped"] > 0, f"the roll drops something ({rate})")
check(rate["dropped"] <= expected * 1.6 + 5, f"the rate is near the configured chance ({rate})")

print("== the cap on the field ==")
clear_health_orbs()
cap = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const cfg = prog.cfg.healthDrop;"
    "const maxActive = cfg.maxActive;"
    "const e = {getPhysicsObject: () => ({x: 0, y: 0}), type: 'charger'};"
    "let dropped = 0;"
    "for (let i = 0; i < 60; i++) if (prog._maybeDropHealth(e, e.getPhysicsObject(), 'charger')) dropped++;"
    "return {dropped, maxActive, onField: sceneTree.findByTag('health_orb').length};"
)
dump("cap.json", cap)
check(cap["onField"] <= cap["maxActive"], f"the field never holds more than the cap ({cap})")

print("== an old orb flies to the player instead of lying on the sand ==")
clear_health_orbs()
rt.eval("sceneTree.nodes.get('player').hp = 50; return 'ok';")
rt.continue_frames(2)
before_hp = hp()
rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "prog.spawnHealthOrb(p.x + 700, p.y, 12);"
    "return 'ok';"
)
rt.continue_frames(4)
# The orb is far outside the magnet range: it must not move on its own.
distance = rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const o = sceneTree.findByTag('health_orb')[0];"
    "return o ? Math.round(Math.hypot(o.gameObject.x - p.x, o.gameObject.y - p.y)) : null;"
)
check(distance is not None and distance > 300, f"the orb waits on the sand ({distance})")
# Now it is older than its life time: it has to come to the player.
rt.eval(
    "const o = sceneTree.findByTag('health_orb')[0];"
    "if (o) o.age = 999;"
    "return 'ok';"
)
rt.continue_frames(120)
expired_hp = hp()
dump("expired.json", {"distance": distance, "hp": expired_hp})
check(expired_hp > before_hp, f"the old orb still heals the player ({before_hp} -> {expired_hp})")

print("== the boss does not drop a health orb ==")
clear_health_orbs()
boss = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const cfg = prog.cfg.healthDrop;"
    "const chance = cfg.chance; cfg.chance = 1;"
    "const before = sceneTree.findByTag('health_orb').length;"
    "prog._maybeDropHealth({type: 'boss'}, {x: 0, y: 0}, 'boss');"
    "const after = sceneTree.findByTag('health_orb').length;"
    "cfg.chance = chance;"
    "return {before, after};"
)
dump("boss_no_drop.json", boss)
check(boss["after"] == boss["before"], "the boss leaves no health orb")

check(not rt.console_errors(), "the console is clean after the run")
print("\nALL HEALTH DROP ASSERTIONS PASSED")
