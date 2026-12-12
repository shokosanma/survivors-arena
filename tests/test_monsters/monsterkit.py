"""Shared fixtures for the monster regression suite.

A thin layer on top of tests/lib/vgrt.py: the REST transport lives there, this
module only adds the monster specific fixtures (a quiet field, a spawn helper
and a fast logic tick).

The "tick" helper advances the game logic without waiting for real frames:
the runtime control clock only advances on `continue`, and one real frame
costs about 0.7s here, so a state machine that needs two seconds of game time
would cost two minutes of wall clock. `sceneTree.propagateUpdate` runs the
same update path the engine uses, so the behaviour code, the timers and the
damage pipeline all behave exactly as they do in a normal frame. Physics
integration still needs real frames, so every assertion that measures a
distance uses them.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402,F401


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

    # === scene fixtures ===

    def reset(self):
        """Reload the page and take runtime control."""
        self.rt.reset()

    def start_combat(self):
        """Title -> combat, then let the first spawns settle."""
        self.rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
        self.rt.continue_frames(4)
        # A run starts with one active skill (the starter skill the player
        # picked) and that skill cuts every monster inside its reach. The
        # monster suite measures the monsters themselves, so every active
        # skill is locked. A scenario that needs a skill switches it back on
        # with `unlock_skill`.
        skill_ids = self.rt.eval(
            "return Object.keys(sceneTree.nodes.get('build_state').runtimeState().skills);"
        ) or []
        for skill_id in skill_ids:
            self.rt.lock_skill(skill_id)

    def quiet_field(self):
        """Stop the wave spawning and empty the field (the roster stays live)."""
        self.rt.eval(
            "const d = sceneTree.nodes.get('wave_director');"
            "d.stop(); d._clearEnemies();"
            "d.active = true;"
            # lastDespawn is a run-scoped diagnostic: clear it so one scenario
            # never reads the record of the previous one.
            "d.lastDespawn = null;"
            "const row = d.timeline[d.phaseIndex]; if (row) row.spawnRate = 0;"
            "return 'ok';"
        )

    def settle(self, frames=2):
        """Let the pending spawn promises resolve."""
        self.rt.continue_frames(frames)

    def calm_player(self):
        """Zero the player velocity and the invulnerability window.

        A knockback or the hurt frames would silently swallow the next
        damage, so every damage assertion starts from a calm player.
        """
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

    def enemies(self):
        return self.rt.eval(
            "return sceneTree.findByTag('enemy').map(e => {"
            "  const o = e.getPhysicsObject();"
            "  const v = o && o.body ? o.body.velocity : {x: 0, y: 0};"
            "  return {id: e.id, type: e.type || \"\", state: e.state, hp: e.hp, maxHp: e.maxHp,"
            "    x: o ? o.x : 0, y: o ? o.y : 0, vx: v.x, vy: v.y,"
            "    facing: e.facing, hidden: e.hidden,"
            "    contactDamageEnabled: e.contactDamageEnabled,"
            "    blockedHits: e.blockedHits, lastBlockReason: e.lastBlockReason,"
            "    flags: e._flags, colliderRadius: e.colliderRadius,"
            "    visualScale: e.visualScale, dead: e.dead};});"
        )

    def enemy(self, type):
        for enemy in self.enemies():
            if enemy["type"] == type and not enemy["dead"]:
                return enemy
        return None

    def enemies_of(self, type):
        return [e for e in self.enemies() if e["type"] == type and not e["dead"]]

    def director(self):
        return self.rt.eval("return sceneTree.nodes.get('wave_director').runtimeState();")

    def director_state(self):
        return self.rt.eval(
            "const d = sceneTree.nodes.get('wave_director');"
            "return {active: d.active, splitCount: d.splitCount, summonCount: d.summonCount,"
            "  minionCount: d.minionCount, cap: d.effectiveCap, lastDespawn: d.lastDespawn};"
        )

    # === actions ===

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

    def kill(self, enemy_id):
        self.rt.eval(
            "const e = sceneTree.nodes.get(%s);"
            "e.debugKill();"
            "return 'ok';" % json.dumps(enemy_id)
        )

    def tick(self, seconds, step=0.05):
        """Advance the game logic without waiting for real frames."""
        self.rt.eval(
            "const s = sceneTree; const n = Math.ceil(%s / %s);"
            "for (let i = 0; i < n; i++) s.propagateUpdate(s.root, %s);"
            "return n;" % (seconds, step, step)
        )

    def tick_until(self, predicate_js, seconds, step=0.05):
        """Tick until the predicate returns true (or the budget runs out)."""
        limit = int(seconds / step)
        for _ in range(limit):
            result = self.rt.eval("return (%s);" % predicate_js)
            if result:
                return True
            self.tick(step, step)
        return bool(self.rt.eval("return (%s);" % predicate_js))
