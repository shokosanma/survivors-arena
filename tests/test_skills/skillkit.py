"""Shared fixtures for the skill regression suite (task 006, wave A).

A thin layer on top of tests/lib/vgrt.py: the REST transport lives there, this
module only adds the skill specific fixtures (a quiet field, a spawn helper,
skill level control and a fast logic tick).

The "tick" helper advances the game logic without waiting for real frames:
`sceneTree.propagateUpdate` runs the same update path the engine uses, so the
behaviour code, the timers and the damage pipeline behave exactly as they do
in a normal frame. Physics integration still needs real frames, so every
assertion that measures a distance uses them.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402,F401

ALL_SKILLS = (
    "returning_blades",
    "chain_lightning",
    "scorching_field",
    "stinger_swarm",
    "frost_nova",
    "blood_scythe",
)


class Suite:
    def __init__(self, evidence_dir):
        self.rt = Runtime(os.environ["PORT"])
        self.evidence_dir = evidence_dir
        os.makedirs(self.evidence_dir, exist_ok=True)

    # === evidence ===

    def dump(self, name, value):
        path = os.path.join(self.evidence_dir, name)
        with open(path, "w") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False)
        return value

    def mark(self, name, value):
        """Append one record to the evidence log."""
        path = os.path.join(self.evidence_dir, "snapshot.jsonl")
        with open(path, "a") as handle:
            handle.write(json.dumps({"name": name, "value": value}, ensure_ascii=False) + "\n")

    def screenshot(self, name):
        """Save a screenshot of the current frame in the evidence folder."""
        path = os.path.join(self.evidence_dir, name)
        self.rt.screenshot(path)
        return path

    # === scene fixtures ===

    def solo(self, skill_id, level):
        """Focus the build on one skill and lock every other one.

        A run starts with the returning blade at Lv1 and the blade cuts every
        monster inside its ring, so a test that measures the damage of
        another skill has to lock it first.
        """
        for other in ALL_SKILLS:
            if other != skill_id:
                self.rt.lock_skill(other)
        self.set_skill(skill_id, level)

    def solo_skills(self, levels):
        """Focus the build on several skills at once and lock the rest.

        A synergy needs two skills on the field at the same time, so the
        single skill helper is not enough for it.
        """
        for other in ALL_SKILLS:
            if other not in levels:
                self.rt.lock_skill(other)
        for skill_id, level in levels.items():
            self.set_skill(skill_id, level)

    def reset(self):
        """Reload the page and take runtime control."""
        self.rt.reset()

    def start_combat(self):
        """Title -> combat, then let the first spawns settle."""
        self.rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
        self.rt.continue_frames(4)
        # A run starts with one active skill (the starter skill the player
        # picked), and it fires on its own. The skill suite measures one
        # skill at a time, so every skill starts locked - `set_skill` and
        # `solo_skills` switch the ones a scenario needs back on.
        for skill_id in ALL_SKILLS:
            self.rt.lock_skill(skill_id)

    def quiet_field(self):
        """Stop the wave spawning and empty the field (the roster stays live)."""
        self.rt.eval(
            "const d = sceneTree.nodes.get('wave_director');"
            "d.stop(); d._clearEnemies();"
            "d.active = true;"
            "d.lastDespawn = null;"
            "const row = d.timeline[d.phaseIndex]; if (row) row.spawnRate = 0;"
            "return 'ok';"
        )

    def settle(self, frames=2):
        """Let the pending spawn promises resolve."""
        self.rt.continue_frames(frames)

    def calm_player(self):
        """Zero the player velocity and the invulnerability window."""
        self.rt.eval(
            "const p = sceneTree.nodes.get('player');"
            "p.getPhysicsObject().body.setVelocity(0, 0);"
            "p.debugSetInvuln(0);"
            "return 'ok';"
        )

    def player(self):
        return self.rt.eval("return sceneTree.nodes.get('player').runtimeState();")

    def player_pos(self):
        return self.rt.eval(
            "const p = sceneTree.nodes.get('player').getPhysicsObject();"
            "return {x: p.x, y: p.y};"
        )

    def move_player(self, x, y):
        self.rt.eval(
            "const p = sceneTree.nodes.get('player');"
            "p.getPhysicsObject().body.reset(%s, %s);"
            "return 'ok';" % (json.dumps(float(x)), json.dumps(float(y)))
        )

    def move_player_by(self, dx, dy):
        """Move the player relative to where it is now."""
        here = self.player_pos()
        self.move_player(here["x"] + float(dx), here["y"] + float(dy))

    def set_player_velocity(self, vx, vy):
        self.rt.eval(
            "const p = sceneTree.nodes.get('player');"
            "p.getPhysicsObject().body.setVelocity(%s, %s);"
            "return 'ok';" % (json.dumps(float(vx)), json.dumps(float(vy)))
        )

    def blocked_at(self, x, y, radius=12):
        return self.rt.eval(
            "return !!sceneTree.nodes.get('arena_builder').isBlockedAt(%s, %s, %s);"
            % (json.dumps(float(x)), json.dumps(float(y)), json.dumps(float(radius)))
        )

    # === enemies ===

    def enemies(self):
        return self.rt.eval(
            "return sceneTree.findByTag('enemy').map(e => {"
            "  const o = e.getPhysicsObject();"
            "  const v = o && o.body ? o.body.velocity : {x: 0, y: 0};"
            "  const rs = e.runtimeState ? e.runtimeState() : {};"
            "  return {id: e.id, type: e.type || \"\", state: e.state, hp: e.hp, maxHp: e.maxHp,"
            "    x: o ? o.x : 0, y: o ? o.y : 0, vx: v.x, vy: v.y,"
            "    facing: e.facing, hidden: e.hidden, dead: e.dead,"
            "    statuses: rs.statuses || e.statuses || {},"
            "    frozen: rs.frozen, burning: rs.burning,"
            "    speedFactor: rs.speedFactor, statusCracks: rs.statusCracks,"
            "    statusVisual: rs.statusVisual,"
            "    lastDamageSource: rs.lastDamageSource,"
            "    contactDamageEnabled: e.contactDamageEnabled};});"
        )

    def enemy(self, type):
        for enemy in self.enemies():
            if enemy["type"] == type and not enemy["dead"]:
                return enemy
        return None

    def enemies_of(self, type):
        return [e for e in self.enemies() if e["type"] == type and not e["dead"]]

    def spawn(self, type, x, y, opts=None):
        code = "const d = sceneTree.nodes.get('wave_director');"
        code += "d.debugSpawn(%s, %s, %s" % (
            json.dumps(type), json.dumps(float(x)), json.dumps(float(y)))
        if opts:
            code += ", " + json.dumps(opts)
        code += "); return 'ok';"
        self.rt.eval(code)

    def teleport(self, enemy_id, x, y):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.getPhysicsObject().body.reset(%s, %s);"
            "return 'ok';" % (json.dumps(enemy_id), json.dumps(float(x)), json.dumps(float(y)))
        )

    def set_state(self, enemy_id, state, timer=0.0):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugSetState(%s, %s);"
            "return 'ok';" % (json.dumps(enemy_id), json.dumps(state), json.dumps(float(timer)))
        )

    def freeze(self, enemy_id, seconds):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugFreeze(%s);"
            "return 'ok';" % (json.dumps(enemy_id), json.dumps(float(seconds)))
        )

    def burn(self, enemy_id, seconds):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugBurn(%s);"
            "return 'ok';" % (json.dumps(enemy_id), json.dumps(float(seconds)))
        )

    def knockback(self, enemy_id, dx, dy, force):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugApplyKnockback(%s, %s, %s);"
            "return 'ok';" % (
                json.dumps(enemy_id), json.dumps(float(dx)), json.dumps(float(dy)),
                json.dumps(float(force)))
        )

    def kill(self, enemy_id):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugKill();"
            "return 'ok';" % (json.dumps(enemy_id))
        )

    # === skills ===

    def set_skill(self, skill_id, level):
        """Set a skill level (the same path an upgrade takes).

        The cooldown is parked afterwards, so the automatic release of the
        skill system never fires in the middle of an assertion.
        """
        self.rt.eval(
            "sceneTree.nodes.get('skill_system').debugSetSkillLevel(%s, %s);"
            "return 'ok';" % (json.dumps(skill_id), json.dumps(int(level)))
        )
        self.set_cooldown(skill_id, 60)

    def set_cooldown(self, skill_id, seconds):
        self.rt.eval(
            "sceneTree.nodes.get('skill_system').debugSetCooldown(%s, %s);"
            "return 'ok';" % (json.dumps(skill_id), json.dumps(float(seconds)))
        )

    def cast(self, skill_id):
        """Fire a skill right now, without the automatic release interfering.

        The cooldown is parked before and after the cast: the automatic
        release of the skill system must not add a second cast in the middle
        of an assertion.
        """
        self.set_cooldown(skill_id, 60)
        result = self.rt.eval(
            "return sceneTree.nodes.get('skill_system').debugCast(%s);"
            % json.dumps(skill_id)
        )
        self.set_cooldown(skill_id, 60)
        return result

    def cast_raw(self, skill_id):
        """Fire a skill without parking the cooldown afterwards.

        The parking of `cast` would hide a kill driven refresh of the
        cooldown (the blood scythe at Lv5 refreshes it on a kill).
        """
        self.set_cooldown(skill_id, 60)
        return self.rt.eval(
            "return sceneTree.nodes.get('skill_system').debugCast(%s);"
            % json.dumps(skill_id)
        )

    def skills(self):
        return self.rt.eval("return sceneTree.nodes.get('skill_system').runtimeState();")

    def effects(self):
        return self.rt.eval("return sceneTree.nodes.get('skill_system').effectState();")

    def synergies(self):
        return self.rt.eval("return sceneTree.nodes.get('skill_system').synergyState();")

    def blades(self):
        return self.rt.eval(
            "return sceneTree.findByTag('blade').map(b => b.runtimeState());"
        )

    def fields(self):
        return self.rt.eval(
            "return sceneTree.findByTag('skill_field').map(f => f.runtimeState());"
        )

    def arcs(self):
        return self.rt.eval(
            "return sceneTree.findByTag('skill_arc').map(a => a.runtimeState());"
        )

    def effect_nodes(self):
        """Every active skill effect node, whatever its tag."""
        return self.rt.eval(
            "return ['blade','skill_field','skill_arc','skill_stinger','skill_nova','skill_scythe','skill_stain']"
            ".flatMap(tag => sceneTree.findByTag(tag).map(n => n.runtimeState()));"
        )

    # === timing ===

    def tick(self, seconds, step=0.05):
        """Advance the game logic without waiting for real frames."""
        self.rt.eval(
            "const s = sceneTree; const n = Math.ceil(%s / %s);"
            "for (let i = 0; i < n; i++) s.propagateUpdate(s.root, %s);"
            "return n;" % (seconds, step, step)
        )

    def walk(self, seconds, step=0.05, speed=60.0):
        """Move the player while the logic advances.

        A logic tick does not integrate the physics, so the player is moved by
        hand. The movement keeps the player above the follow threshold, so a
        field that follows stays alive.
        """
        steps = int(seconds / step)
        for _ in range(steps):
            self.move_player_by(speed * step, 0)
            self.tick(step, step)

    def tick_until(self, predicate_js, seconds, step=0.05):
        """Tick until the predicate returns true (or the budget runs out)."""
        limit = int(seconds / step)
        for _ in range(limit):
            result = self.rt.eval("return (%s);" % predicate_js)
            if result:
                return True
            self.tick(step, step)
        return bool(self.rt.eval("return (%s);" % predicate_js))
