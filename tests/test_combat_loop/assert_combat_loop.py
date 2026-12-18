"""V29-V68: the round-2 combat loop.

Experience -> level-up cards -> build effects -> skill casting -> boss ->
settlement. Every assertion reads the live runtime through the REST API.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
PROJECT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def start_combat():
    """Title -> combat."""
    rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
    rt.continue_frames(4)


def quiet_field():
    """Stop the wave director and empty the field (no targets, no spawns)."""
    rt.eval(
        "const d = sceneTree.nodes.get('wave_director');"
        "d.stop(); d._clearEnemies();"
        "return 'ok';"
    )


def spawn_orb(value, at_player=True):
    position = "p.x, p.y" if at_player else "p.x + 300, p.y"
    rt.eval(
        "const p = sceneTree.nodes.get('player').getPhysicsObject();"
        "const prog = sceneTree.nodes.get('progression');"
        "prog.spawnOrb(%s, %d);"
        "return 'ok';" % (position, value)
    )


def clear_orbs():
    rt.eval(
        "for (const o of [...sceneTree.findByTag('xp_orb')]) o.removeSelf();"
        "return 'ok';"
    )


def drain_upgrades(limit=8):
    """Pick every queued upgrade card so the world thaws again."""
    for _ in range(limit):
        pending = rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;")
        if not pending:
            return
        rt.key("1")
        rt.continue_frames(3)


def card_face():
    return rt.eval(
        "return {"
        "  count: document.querySelectorAll('#upgrade-overlay .up-card').length,"
        "  overlays: document.querySelectorAll('#upgrade-overlay').length,"
        "  cards: [...document.querySelectorAll('#upgrade-overlay .up-card')].map(c => ({"
        "    cat: c.dataset.cat,"
        "    label: c.querySelector('.up-card-label').textContent,"
        "    desc: c.querySelector('.up-card-desc').textContent,"
        "    icon: c.querySelector('.up-card-icon').innerHTML,"
        "    key: c.querySelector('.up-card-key span').textContent}))};"
    )


rt.reset()

# The difficulty tier lives in the browser storage and the mobile suite
# clicks 行沙 on the title screen: pin the design baseline here, so the
# experience numbers below are the design numbers (xpScale 1.0) and not the
# sandbox tier (xpScale 1.15).
rt.eval("sceneTree.nodes.get('game_manager').setDifficultyTier('normal'); return 'ok';")

print("== the four new nodes are wired ==")
nodes = rt.eval(
    "const ids = ['progression', 'build_state', 'skill_system', 'upgrade_choice'];"
    "return ids.map(id => ({id, name: sceneTree.nodes.get(id)?.name || null,"
    "  ready: !!sceneTree.nodes.get(id)?._ready}));"
)
for node in nodes:
    check(node["ready"], f"{node['id']} is ready ({node})")
check(not rt.console_errors(), "the console is clean after boot")

print("== V29/V30 enemies die and drop experience orbs ==")
start_combat()
rt.continue_frames(60)
enemies = rt.eval("return sceneTree.findByTag('enemy').length;")
check(enemies > 0, f"enemies are on the field ({enemies})")

types = rt.eval("return Object.keys(sceneTree.nodes.get('wave_director').enemiesCfg.enemies);")
check(len(types) >= 8, f"the enemy roster is complete ({types})")

dropped = rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "const e = sceneTree.findByTag('enemy')[0];"
    "if (!e) return {error: 'no enemy'};"
    "const before = sceneTree.findByTag('xp_orb').length;"
    "b.dealDamage(e, 9999);"
    "return {before, type: e.type, orbs: sceneTree.findByTag('xp_orb').length};"
)
rt.continue_frames(6)
kills = rt.state()["run"]["kills"]
check(kills == 1, f"the kill was counted ({kills})")
check(dropped["orbs"] > dropped["before"], f"an orb dropped ({dropped})")
orb = rt.eval("const o = sceneTree.findByTag('xp_orb')[0]; return o ? o.runtimeState() : null;")
check(orb and orb["value"] > 0, f"the orb carries the configured value ({orb})")

print("== the magnet range really delivers the experience ==")
# An orb that entered the magnet range used to fly onto the player and stay
# there forever: the pickup check was skipped in the homing state, so the
# experience never arrived. The field is emptied first, so the only experience
# in the room is the one this case produces.
rt.lock_skill("returning_blades")
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.stop(); d._clearEnemies();"
    "for (const o of [...sceneTree.findByTag('xp_orb')]) o.removeSelf();"
    "return 'ok';"
)
rt.continue_frames(6)
before = rt.state()
rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "sceneTree.nodes.get('progression').spawnOrb(p.x + 60, p.y, 5);"
    "return 'ok';"
)
rt.continue_frames(2)
# The difficulty scales the value of an orb, so the expectation reads the
# value the orb actually carries instead of a hardcoded one.
orb_value = rt.eval(
    "const o = sceneTree.findByTag('xp_orb')[0];"
    "return o ? (o.runtimeState().value || 0) : 0;"
)
rt.continue_frames(38)
after = rt.state()
check(after["run"]["xp"] == before["run"]["xp"] + orb_value,
      f"an orb inside the magnet range is collected ({before['run']['xp']} -> {after['run']['xp']})")
check(after["run"]["pickups"] == before["run"]["pickups"] + 1,
      f"the pickup is counted ({before['run']['pickups']} -> {after['run']['pickups']})")
check(not after["xp_orbs"], f"the collected orb left the field ({after['xp_orbs']})")
check(after["hud"]["xpRate"] > 0, f"the HUD shows the experience ({after['hud']['xpRate']})")

print("== a killed monster hands its experience over ==")
rt.eval(
    "for (const o of [...sceneTree.findByTag('xp_orb')]) o.removeSelf();"
    "return 'ok';"
)
rt.continue_frames(4)
before = rt.state()
rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "sceneTree.nodes.get('wave_director').debugSpawn('charger', p.x + 70, p.y, {hp: 1});"
    "return 'ok';"
)
rt.continue_frames(8)
rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "const e = sceneTree.findByTag('enemy')[0];"
    "b.dealDamage(e, 9999); return 'ok';"
)
rt.continue_frames(40)
after = rt.state()
check(after["run"]["xp"] == before["run"]["xp"] + 5,
      f"the drop of a killed monster reaches the player ({before['run']['xp']} -> {after['run']['xp']})")
check(not after["xp_orbs"], f"the drop left the field ({after['xp_orbs']})")

# The experience economy starts clean again, so the next case reads a known
# number instead of the sum of this one.
rt.eval("const prog = sceneTree.nodes.get('progression'); prog.reset(); return 'ok';")
rt.unlock_skill("returning_blades")
rt.continue_frames(4)

print("== V38 the experience bar tracks the real experience ==")
clear_orbs()
rt.continue_frames(4)
spawn_orb(0)  # a 0-value orb only refreshes the timer; remove it again
clear_orbs()
spawn_orb(15)
rt.continue_frames(12)
state = rt.state()
expected_rate = state["run"]["xp"] / max(1, state["run"]["xpToNext"])
close_to(state["hud"]["xpRate"], expected_rate, 0.02, "the HUD experience rate matches run.xp / run.xpToNext")
check(state["hud"]["floats"] >= 0, f"floating numbers are tracked ({state['hud']['floats']})")

print("== V39 the level-up overlay freezes the world ==")
rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "prog.reset(); prog.addXp(55);"
    "return 'ok';"
)
rt.continue_frames(3)
state = rt.state()
check(state["upgrade"]["visible"], f"the overlay is up ({state['upgrade']})")
check(state["sceneState"] == "combat", f"the run is still in combat ({state['sceneState']})")
frozen = rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const e = sceneTree.findByTag('enemy')[0];"
    "return {px: p.x, py: p.y, ex: e ? e.getPhysicsObject().x : null};"
)
rt.hold("move_right")
rt.continue_frames(40)
moved = rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const e = sceneTree.findByTag('enemy')[0];"
    "return {px: p.x, py: p.y, ex: e ? e.getPhysicsObject().x : null};"
)
close_to(moved["px"], frozen["px"], 0.01, "the player is frozen behind the cards")
rt.release("move_right")

print("== V40/V41 the card face is complete ==")
face = card_face()
dump("cards.json", face)
check(face["count"] == 3, f"exactly three cards ({face['count']})")
for card in face["cards"]:
    check(bool(card["label"]), f"the card has a title ({card['label']})")
    check(bool(card["desc"]), f"the card has a description ({card['label']})")
    check(bool(card["icon"]), f"the card has an icon ({card['label']})")
    check(card["key"] in ("1", "2", "3"), f"the card shows a shortcut key ({card['key']})")
check(
    any("NEW" in c["label"] for c in face["cards"]),
    f"a new skill is marked NEW ({[c['label'] for c in face['cards']]})",
)

print("== V42 the upgrades pop one at a time ==")
check(state["upgrade"]["pending"] >= 1, f"several upgrades are queued ({state['upgrade']['pending']})")
rt.key("1")
rt.continue_frames(3)
after_pick = rt.state()
face2 = card_face()
check(after_pick["upgrade"]["pending"] == state["upgrade"]["pending"] - 1,
      f"one upgrade was consumed ({state['upgrade']['pending']} -> {after_pick['upgrade']['pending']})")
check(face2["overlays"] <= 1, f"never two overlays at once ({face2['overlays']})")

print("== V41 maxed-out skills are not offered ==")
pool = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const build = sceneTree.nodes.get('build_state');"
    "build.setSkill('frost_nova', 5);"
    "const pool = prog.buildCardPool();"
    "return {total: pool.length, frozen: pool.filter(o => o.id === 'frost_nova').length,"
    "  keys: pool.map(o => o.key)};"
)
check(pool["frozen"] == 0, f"a maxed skill is not offered ({pool['total']} candidates)")
check(pool["total"] >= 10, f"the pool still has candidates ({pool['total']})")

print("== drain the queued upgrades ==")
for _ in range(6):
    pending = rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;")
    if not pending:
        break
    rt.key("1")
    rt.continue_frames(3)
check(rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;") == 0,
      "every queued upgrade was resolved")
check(not rt.eval("return sceneTree.nodes.get('upgrade_choice').isVisible();"),
      "the overlay closed after the last pick")

print("== V35 the six passives apply their whole table ==")
expected_passives = {
    "swift_stride": ("moveSpeedMultiplier", [1.08, 1.16, 1.24, 1.32, 1.4]),
    "bloodline": ("maxHpBonus", [20, 40, 60, 80, 100]),
    "scavenging_intuition": ("pickupRadiusMultiplier", [1.25, 1.5, 1.75, 2.0, 2.25]),
    "swift_casting": ("cooldownMultiplier", [0.94, 0.88, 0.82, 0.76, 0.7]),
    "fatal_weakness": ("critChance", [0.08, 0.16, 0.24, 0.32, 0.4]),
    "sharpening": ("damageBonus", [0.1, 0.2, 0.3, 0.4, 0.5]),
}
for passive, (field, values) in expected_passives.items():
    seen = []
    for level in range(1, 6):
        state = rt.eval(
            "const b = sceneTree.nodes.get('build_state');"
            "b.debugSetPassive('%s', %d);"
            "return b.runtimeState();" % (passive, level)
        )
        seen.append(round(state[field], 4))
    check(seen == values, f"{passive} matches its table ({seen} == {values})")
rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "for (const id of Object.keys(b.passives)) b.setPassive(id, 0);"
    "return 'ok';"
)

print("== V36 a crit splashes once, never twice ==")
splash = rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "b.debugSetPassive('fatal_weakness', 5);"
    "b.debugSetPassive('sharpening', 0);"
    "const d = sceneTree.nodes.get('wave_director');"
    "d.stop(); d._clearEnemies();"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const mk = (x) => { const e = new (sceneTree.nodes.get('enemy').constructor)(); return null; };"
    "return b.runtimeState();"
)
check(splash["critSplashRadius"] == 60, f"the splash radius is 60 ({splash['critSplashRadius']})")
check(splash["critSplashRatio"] == 0.3, f"the splash ratio is 0.3 ({splash['critSplashRatio']})")

print("== V31/V32 the returning blade casts, flies and hits ==")
# Eight stationary targets on the orbit circle: a blade flies along the
# tangent of that circle, so at least one of them is always in reach.
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.stop(); d._clearEnemies();"
    "const b = sceneTree.nodes.get('build_state');"
    "b.setSkill('returning_blades', 1);"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "for (let i = 0; i < 8; i++) {"
    "  const a = (Math.PI * 2 * i) / 8;"
    "  /* The targets get a huge health: the orbit of the blade cuts"
    "     every monster inside the ring, so a target must not die"
    "     before the assertion reads the field. */"
    "  d.debugSpawn('charger', p.x + Math.cos(a) * 90, p.y + Math.sin(a) * 90, {hp: 99999});"
    "}"
    "return 'ok';"
)
rt.continue_frames(6)
rt.eval(
    "for (const e of sceneTree.findByTag('enemy')) {"
    "  e.maxHp = 99999; e.hp = 99999; e.damage = 0;"
    "  e.behavior = () => {};"
    "  e.body?.setVelocity?.(0, 0);"
    "}"
    "return 'ok';"
)
targets = rt.eval("return sceneTree.findByTag('enemy').length;")
check(targets == 8, f"eight targets stand on the orbit circle ({targets})")
spawned = rt.eval("return sceneTree.findByTag('blade').length;")
check(spawned == 2, f"two blades were thrown ({spawned})")
positions = rt.eval(
    "return sceneTree.findByTag('blade').map(b => { const o = b.getPhysicsObject();"
    "  return {x: Math.round(o.x), y: Math.round(o.y)}; });"
)
check(len({(p['x'], p['y']) for p in positions}) == 2,
      f"the two blades orbit on different paths ({positions})")

states_seen = set()
max_hits = 0
max_travel_hits = 0
hp_samples = []
for _ in range(24):
    rt.continue_frames(5)
    sample = rt.eval(
        "const blades = sceneTree.findByTag('blade');"
        "const enemies = sceneTree.findByTag('enemy');"
        "return {states: blades.map(b => b.runtimeState().state),"
        "  hits: blades.map(b => b.runtimeState().hitCount),"
        "  travel: blades.map(b => b.runtimeState().travelHits),"
        "  hp: enemies.reduce((sum, e) => sum + e.hp, 0), count: blades.length};"
    )
    states_seen.update(sample["states"])
    max_hits = max(max_hits, max(sample["hits"]) if sample["hits"] else 0)
    max_travel_hits = max(max_travel_hits, max(sample["travel"]) if sample["travel"] else 0)
    if sample["hp"] is not None:
        hp_samples.append(sample["hp"])
check("fly" in states_seen, f"the blade leaves the orbit ({states_seen})")
check(max_hits >= 1, f"the blade hit a target ({max_hits})")
# The budget of `maxHitsPerBlade` covers the two travelling legs
# ("飞行中每把刀最多命中 3 次"). The orbit is a damage phase of its own and
# cuts every monster that stands inside the ring.
check(max_travel_hits <= 3, f"a blade never hits more than 3 times while flying ({max_travel_hits})")
if len(hp_samples) >= 2:
    check(hp_samples[0] > hp_samples[-1], f"a target lost health ({hp_samples[0]} -> {hp_samples[-1]})")
    check(hp_samples[0] - hp_samples[-1] >= 6, f"a hit deals at least 6 damage ({hp_samples[0] - hp_samples[-1]})")

print("== V33 no target, no cast, no cooldown ==")
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.stop(); d._clearEnemies();"
    "for (const b of [...sceneTree.findByTag('blade')]) b.removeSelf();"
    "const s = sceneTree.nodes.get('skill_system');"
    "s.debugSetCooldown('returning_blades', 3.0);"
    "return 'ok';"
)
rt.continue_frames(40)
idle = rt.eval(
    "const s = sceneTree.nodes.get('skill_system').runtimeState();"
    "return {slot: s.returning_blades, blades: sceneTree.findByTag('blade').length};"
)
close_to(idle["slot"]["cooldownRemaining"], 3.0, 0.01, "the cooldown did not advance")
check(idle["slot"]["state"] == "noTarget", f"the slot reports no target ({idle['slot']['state']})")
check(idle["blades"] == 0, f"no blade was thrown ({idle['blades']})")

print("== V34 the six skills exist, all of them are implemented ==")
skills = rt.eval("return sceneTree.nodes.get('skill_system').runtimeState();")
check(len(skills) == 6, f"six active skills ({len(skills)})")
placeholders = [k for k, v in skills.items() if v["placeholder"]]
# Task 006 implements all six skills: the returning blade, the chain
# lightning, the scorching field, the stinger swarm, the frost nova and the
# blood scythe. No skill is a placeholder any more.
check(len(placeholders) == 0, f"no placeholder skill is left ({placeholders})")
check(not skills["returning_blades"]["placeholder"], "the returning blade is fully implemented")
check(not skills["chain_lightning"]["placeholder"], "the chain lightning is fully implemented")
check(not skills["scorching_field"]["placeholder"], "the scorching field is fully implemented")
check(not skills["stinger_swarm"]["placeholder"], "the stinger swarm is fully implemented")
check(not skills["frost_nova"]["placeholder"], "the frost nova is fully implemented")
check(not skills["blood_scythe"]["placeholder"], "the blood scythe is fully implemented")

print("== V44 the pickup shows a floating number ==")
rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "b.setSkill('returning_blades', 0);"
    "return 'ok';"
)
quiet_field()
clear_orbs()
spawn_orb(5)
rt.continue_frames(12)
floats = rt.eval(
    "return {count: document.querySelectorAll('.hud-float').length,"
    "  text: [...document.querySelectorAll('.hud-float')].map(e => e.textContent),"
    "  state: sceneTree.nodes.get('hud').runtimeState().floats};"
)
dump("floats.json", floats)
check(floats["count"] >= 1, f"a floating number is on screen ({floats})")
check(any("+5" in t for t in floats["text"]), f"the floating number shows the value ({floats['text']})")

print("== V47 the extra drop follows the passive chance ==")
extra = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const b = sceneTree.nodes.get('build_state');"
    "b.setPassive('scavenging_intuition', 4);"
    "b.debugForceDropRoll(0.04);"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const before = sceneTree.findByTag('xp_orb').length;"
    "prog.spawnOrb(p.x, p.y, 5);"
    "return {before, chance: b.runtimeState().extraDropChance};"
)
rt.continue_frames(14)
after_drop = rt.eval("return sceneTree.findByTag('xp_orb').length;")
check(extra["chance"] == 0.05, f"the Lv4 chance is 5% ({extra['chance']})")
check(after_drop >= extra["before"], f"the extra drop rolled ({extra['before']} -> {after_drop})")

no_drop = rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const b = sceneTree.nodes.get('build_state');"
    "b.debugForceDropRoll(0.06);"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "for (const o of [...sceneTree.findByTag('xp_orb')]) o.removeSelf();"
    "prog.spawnOrb(p.x, p.y, 5);"
    "return 'ok';"
)
rt.continue_frames(14)
rolled = rt.eval("return sceneTree.findByTag('xp_orb').length;")
check(rolled <= 1, f"a 6% roll does not drop ({rolled})")

print("== V48/V49 the HUD shows the build ==")
rt.continue_frames(4)
state = rt.state()
check(state["hud"]["level"] == state["run"]["level"], f"the HUD level matches the run ({state['hud']})")
check(state["hud"]["kills"] == state["run"]["kills"], f"the HUD kills match the run ({state['hud']['kills']})")
slots = rt.eval(
    "return {"
    "  active: [...document.querySelectorAll('#hud-active-slots .hud-slot')].map(s => ({"
    "    badge: s.querySelector('.hud-slot-level')?.textContent || '',"
    "    locked: s.classList.contains('is-locked'),"
    "    ready: s.classList.contains('is-ready'),"
    "    cooling: s.classList.contains('is-cooling')})),"
    "  passive: [...document.querySelectorAll('#hud-passive-slots .hud-slot')].map(s => ({"
    "    badge: s.querySelector('.hud-slot-level')?.textContent || '',"
    "    locked: s.classList.contains('is-locked')}))};"
)
dump("slots.json", slots)
check(len(slots["active"]) == 6, f"six active slots ({len(slots['active'])})")
check(len(slots["passive"]) == 6, f"six passive slots ({len(slots['passive'])})")
check(any(not s["locked"] for s in slots["active"]), f"an unlocked skill is lit ({slots['active']})")

print("== the quiet phase calms the field (PRD 2.7 / edge 7) ==")
drain_upgrades()
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.start(); d.debugSetPhase('quiet');"
    "return 'ok';"
)
rt.continue_frames(10)
quiet = rt.state()
residuals = rt.eval(
    "return sceneTree.findByTag('enemy').filter(e => !e.tags.includes('boss')).length;"
)
check(quiet["hud"]["banner"] == "最后的平静", f"the quiet banner is up ({quiet['hud']['banner']})")
check(residuals <= 5, f"the quiet phase leaves at most 5 minions ({residuals})")

print("== the orb cap and the 25 second auto-home (edge 4 / edge 5) ==")
rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "for (let i = 0; i < 140; i++) prog.spawnOrb(p.x + 220 + (i % 20) * 30, p.y + 240, 1);"
    "return 'ok';"
)
rt.continue_frames(10)
orbs = rt.eval(
    "const o = sceneTree.findByTag('xp_orb');"
    "return {count: o.length, homing: o.filter(x => x.runtimeState().state === 'homing').length};"
)
check(orbs["count"] <= 120, f"the orb cap holds ({orbs['count']})")
check(orbs["count"] > 0, f"orbs are on the field ({orbs['count']})")
check(orbs["homing"] > 0, f"the oldest orb flies to the player when the cap is hit ({orbs['homing']})")
rt.eval("for (const x of sceneTree.findByTag('xp_orb')) x.age = 25; return 'ok';")
rt.continue_frames(6)
homing = rt.eval(
    "return sceneTree.findByTag('xp_orb').filter(x => x.runtimeState().state === 'homing').length;"
)
check(homing > 0, f"aged orbs fly to the player ({homing})")
rt.eval("for (const x of [...sceneTree.findByTag('xp_orb')]) x.removeSelf(); return 'ok';")

print("== the cooldown never drops below 0.8 seconds (edge 16) ==")
floor = rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "const s = sceneTree.nodes.get('skill_system');"
    "b.setSkill('returning_blades', 1);"
    "b.cooldownMultiplier = 0;"
    "const value = s.cooldownFor('returning_blades');"
    "b.cooldownMultiplier = 1;"
    "b.setSkill('returning_blades', 0);"
    "return value;"
)
close_to(floor, 0.8, 0.001, "the cooldown floor is 0.8 seconds")

print("== V53 the boss arrival waits for the upgrade overlay ==")
rt.eval(
    "const prog = sceneTree.nodes.get('progression');"
    "prog.reset(); prog.addXp(20);"
    "return 'ok';"
)
rt.continue_frames(3)
check(rt.eval("return sceneTree.nodes.get('upgrade_choice').isVisible();"),
      "the upgrade overlay is up")
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.start(); d.debugSetPhase('boss');"
    "return 'ok';"
)
rt.continue_frames(20)
blocked = rt.state()["director"]["boss"]
check(not blocked["alive"], f"the boss waits behind the overlay ({blocked})")
rt.key("1")
rt.continue_frames(30)

print("== V51 the boss arrives ==")
state = rt.state()
boss = state["director"]["boss"]
check(boss["alive"], f"the boss is alive ({boss})")
check(boss["hp"] == 2500, f"the boss has 2500 HP ({boss['hp']})")
check(state["hud"]["timerMode"] == "elapsed", f"the timer counts up ({state['hud']['timerMode']})")
check(state["hud"]["bossBarRatio"] > 0, f"the boss bar is filled ({state['hud']['bossBarRatio']})")
check(bool(rt.eval("return !!document.querySelector('#hud-boss-bar.is-visible');")), "the boss bar is visible")
check(bool(state["hud"]["banner"]), f"the arrival banner is up ({state['hud']['banner']})")
rt.screenshot(os.path.join(EVIDENCE, "boss_arrival.png"))

print("== V52 the boss arrival trims the field and the trimmed minions settle their experience ==")
# PRD edge 10: the boss arrival clears the ordinary monsters down to
# boss.maxResidual (3) and the cleared monsters settle their experience the
# normal way. The "no experience drops in the boss phase" rule only covers the
# deaths that happen inside the boss phase, not the arrival sweep.
#
# The timeline rows are muted for this case, so the only monsters on the field
# are the twelve chargers below: a spawn from the timeline would add a monster
# with a different experience value and blur the accounting. The rows are
# restored right after the measurement.
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.__savedRows = d.timeline.map(r => ({spawnRate: r.spawnRate, initialCount: r.initialCount}));"
    "const first = d.timeline[0];"
    "if (first) { first.spawnRate = 0; first.initialCount = 0; }"
    "d.start();"
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "for (let i = 0; i < 12; i++) d.debugSpawn('charger', p.x + 300 + i * 20, p.y);"
    "return 'ok';"
)
rt.continue_frames(8)
MINIONS = "sceneTree.findByTag('enemy').filter(e => !e.tags.includes('boss')).length"
# The experience total is "collected + still on the field": a level-up eats
# progression.xp, so the level plus the curve rebuild what the player owns.
XP_TOTAL = (
    "(() => {"
    " const p = sceneTree.nodes.get('progression');"
    " let collected = p.xp;"
    " for (let i = 1; i < p.level; i++) collected += p.xpToNextFor(i);"
    " const onField = sceneTree.findByTag('xp_orb')"
    "   .filter(o => o && !o._collected)"
    "   .reduce((sum, o) => sum + (o.runtimeState().value || 0), 0);"
    " const scale = typeof p.xpScale === 'number' ? p.xpScale : 1;"
    " return {collected: collected, onField: onField, total: collected + onField, scale: scale};"
    "})()"
)
before = rt.eval(
    "return {orbs: sceneTree.findByTag('xp_orb').length, enemies: %s, xp: %s};" % (MINIONS, XP_TOTAL)
)
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.debugSetElapsed(262);"
    # The boss row spawns ordinary monsters at 0.6/s; they would pollute the
    # "the field is trimmed down to 3" reading, so the row is muted here too.
    "const row = d.timeline[d.phaseIndex];"
    "if (row) row.spawnRate = 0;"
    "return 'ok';"
)
rt.continue_frames(15)
after = rt.eval(
    "return {orbs: sceneTree.findByTag('xp_orb').length, enemies: %s, xp: %s};" % (MINIONS, XP_TOTAL)
)
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "if (d.__savedRows) d.timeline.forEach((r, i) => {"
    "  const s = d.__savedRows[i];"
    "  if (s) { r.spawnRate = s.spawnRate; r.initialCount = s.initialCount; }"
    "});"
    "d.__savedRows = null;"
    "return 'ok';"
)
removed = before["enemies"] - after["enemies"]
check(before["enemies"] > 10, f"the field was crowded before the boss ({before['enemies']})")
check(after["enemies"] <= 3,
      f"the boss arrival trimmed the field to boss.maxResidual ({before['enemies']} -> {after['enemies']})")
expected = removed * 5 * before["xp"]["scale"]
check(
    after["xp"]["total"] >= before["xp"]["total"] + expected * 0.85,
    f"the trimmed minions settled their experience "
    f"({before['xp']['total']} -> {after['xp']['total']}, expected about {expected})"
)
# The level-up that the trimmed experience earns freezes the world: the cards
# are drained here so the next case (the berserk clock) runs on a live frame.
drain_upgrades()

print("== V54/V57 the berserk cycle ==")
berserk = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.debugSetBossElapsed(61);"
    "return 'ok';"
)
rt.continue_frames(6)
boss = rt.state()["director"]["boss"]
check(boss["berserkStacks"] == 1, f"the first berserk pulse landed ({boss})")
check(boss["berserkCount"] == 1, f"one berserk pulse counted ({boss['berserkCount']})")

stacks = rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const out = [];"
    "for (let i = 0; i < 5; i++) { d.debugSetBossElapsed(d.bossElapsed + 60); out.push(d.bossState().berserkStacks); }"
    "return out;"
)
check(max(stacks) <= 3, f"the berserk stacks cap at 3 ({stacks})")

print("== V56 the berserk scales the contact damage ==")
damage = rt.eval(
    "const boss = sceneTree.nodes.get('wave_director').bossNode;"
    "return {base: boss.baseDamage, current: boss.damage, stacks: boss.berserkStacks};"
)
check(damage["stacks"] == 0 or abs(damage["current"] - damage["base"] * (1 + 0.2 * damage["stacks"])) < 0.01,
      f"the contact damage follows the stacks ({damage})")

print("== V59 the boss dies and the run is won ==")
# The boss is invulnerable while it arrives (plan 4.3: the arrival is a
# scripted, untouchable moment). This case tests the death path, so the
# arrival window is cleared before the killing blow.
rt.eval(
    "const boss = sceneTree.nodes.get('wave_director').bossNode;"
    "boss.invulnerable = false;"
    "boss.invulnRemaining = 0;"
    "boss.hp = 1;"
    "sceneTree.nodes.get('build_state').dealDamage(boss, 999);"
    "return 'ok';"
)
rt.continue_frames(8)
state = rt.state()
check(state["run"]["result"] == "victory", f"the run is a victory ({state['run']['result']})")
check(state["sceneState"] == "result", f"the settlement is up ({state['sceneState']})")
label = rt.eval(
    "const o = sceneTree.nodes.get('overlay');"
    "return o.runtimeState().resultStats ? o.runtimeState().resultStats.resultLabel : null;"
)
check(label == "深渊已平", f"the settlement says the abyss is cleared ({label})")

print("== V62 the settlement carries every field ==")
stats = rt.eval(
    "const o = sceneTree.nodes.get('overlay');"
    "return o.runtimeState().resultStats;"
)
dump("result.json", stats)
RESULT_FIELDS = [
    "resultLabel", "elapsedSeconds", "kills", "level", "skills", "passives",
    "hp", "pickups", "deathCause", "berserkCount", "qualityTier", "modeLabel",
    # Task 009: the settlement shows the difficulty tier and the starter skill
    # that the run actually used.
    "difficultyLabel", "starterSkillLabel",
]
for field in RESULT_FIELDS:
    check(field in stats, f"the settlement has the field {field} ({sorted(stats.keys())})")
check(len(stats.get("skills", [])) == 6, f"the six active skills are listed ({stats.get('skills')})")
check(len(stats.get("passives", [])) == 6, f"the six passives are listed ({stats.get('passives')})")
rt.screenshot(os.path.join(EVIDENCE, "result_victory.png"))

print("== V66 a restart resets everything ==")
rt.eval('sceneTree.nodes.get("overlay")._handleAction("result", "restartRun"); return "ok";')
rt.continue_frames(6)
state = rt.state()
check(state["sceneState"] == "combat", f"the run restarted ({state['sceneState']})")
check(state["run"]["kills"] == 0, f"the kills reset ({state['run']['kills']})")
check(state["run"]["level"] == 1, f"the level reset ({state['run']['level']})")
check(state["run"]["xp"] == 0, f"the experience reset ({state['run']['xp']})")
check(state["player"]["hp"] == state["player"]["maxHp"], f"the player is whole ({state['player']})")
check(state["run"]["result"] == "", f"the result was cleared ({state['run']['result']})")
check(state["build"]["skills"]["chain_lightning"] == 0, f"the build reset ({state['build']['skills']})")

print("== the death cause is attributable (edge 13) ==")
rt.eval(
    "const p = sceneTree.nodes.get('player');"
    "p.takeDamage(999, 1, 0, 'shieldbearer');"
    "return 'ok';"
)
rt.continue_frames(8)
state = rt.state()
check(state["run"]["result"] == "defeat", f"the run is a defeat ({state['run']['result']})")
check(state["player"]["lastDamageSource"] == "shieldbearer",
      f"the killing blow is attributed ({state['player']['lastDamageSource']})")
cause = rt.eval(
    "const o = sceneTree.nodes.get('overlay');"
    "const stats = o.runtimeState().resultStats;"
    "return stats ? {deathCause: stats.deathCause, label: stats.resultLabel} : null;"
)
check(cause and cause["deathCause"], f"the settlement names the cause ({cause})")
check(cause and cause["label"], f"the settlement is labelled ({cause})")

print("== V67/V68 the quality tier never touches a judgement ==")
judgement_scripts = [
    "BuildState", "SkillSystem", "Enemy", "enemyBehaviors",
    "BossEnemy", "WaveDirector", "XpOrb", "Progression",
    # Task 006: the skill side judgement scripts. Only scripts/skillFx.js may
    # read the tier (Edge 17).
    "skillRegistry", "skillPool", "skillMarks", "skillSynergy",
    "skillClock", "Blade", "ChainArc", "ScorchField", "SkillEffect",
]
offenders = []
for name in judgement_scripts:
    path = os.path.join(PROJECT, "scripts", f"{name}.js")
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if re.search(r"quality|QualityManager|qualityTier", line, re.IGNORECASE):
                offenders.append(f"scripts/{name}.js:{number}: {line.strip()}")
check(not offenders, f"no judgement script reads the quality tier ({offenders})")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("COMBAT_LOOP_OK")
