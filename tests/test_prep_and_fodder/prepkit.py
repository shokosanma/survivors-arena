"""Shared fixtures for the task 009 regression suite (prep + fodder).

A thin layer on top of tests/lib/vgrt.py: the REST transport lives there; this
module only adds what task 009 needs:

  * the readers of the runtime state contract (plan.md section 5),
  * the run fixtures (title -> combat, quiet field, spawn helpers),
  * a logic tick that advances the game without waiting for real frames
    (`sceneTree.propagateUpdate` runs the same update path the engine uses).

Nothing here sleeps. Frames advance with `continue -f N`; the logic tick uses
the engine's own update path, so the same number of steps always produces the
same state.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402,F401

# The twelve upgrade objects of the card pool (plan.md section 5).
SKILL_IDS = [
    "returning_blades", "chain_lightning", "scorching_field",
    "stinger_swarm", "frost_nova", "blood_scythe",
]
PASSIVE_IDS = [
    "swift_stride", "bloodline", "scavenging_intuition",
    "swift_casting", "fatal_weakness", "sharpening",
]

# The four low threat fodder types of prd.md section 7.
FODDER_TYPES = ["dust_wisp", "shard", "empty_jar", "sand_husk"]

# The starter skill that is not one of the three shape skills, so a test can
# tell "the starter skill" apart from "a skill the test set up itself".
NEUTRAL_STARTER = "frost_nova"


def js(value):
    """A JSON literal for the JavaScript snippets."""
    return json.dumps(value)


def dig(obj, path):
    """Read a dotted path out of a runtime state object."""
    cur = obj
    for key in path.split("."):
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return None
    return cur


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

    # === runtime state contract (plan.md section 5) ===

    def node_state(self, node_id):
        """The runtime state of one node (the contract's own mount)."""
        return self.rt.eval(
            "return sceneTree.nodes.get(%s)?.runtimeState?.() ?? null;" % js(node_id)
        )

    def field(self, node_id, path, label=None):
        """Read one contract field.

        The contract names the script that owns a field, not the place the
        host mounts it, so the reader looks at the owning node first and then
        at the two plausible host mounts. The value is always asserted; only
        the plumbing is tolerated.
        """
        name = label or "%s.%s" % (node_id, path)
        state = self.node_state(node_id)
        value = dig(state, path)
        if value is not None:
            return value
        host = self.rt.state()
        for mount in (path, node_id):
            value = dig(host, mount)
            if value is not None:
                return value
        fail(
            "%s: the runtime state does not expose this field "
            "(plan.md section 5 contract); node state keys: %s"
            % (name, sorted((state or {}).keys()))
        )

    def boss_field(self, path, label=None):
        """Read one contract field of the boss.

        The boss is not a scene node of its own: it is the director's
        `bossNode`, so the reader looks there first and then at the host
        mirror of the boss summary.
        """
        name = label or "boss.%s" % path
        state = self.boss()
        value = dig(state, path)
        if value is not None:
            return value
        host = self.rt.state()
        value = dig(host, "director.boss." + path)
        if value is not None:
            return value
        fail(
            "%s: the runtime state does not expose this field "
            "(plan.md section 5 contract); boss state keys: %s"
            % (name, sorted((state or {}).keys()))
        )

    # === fixtures ===

    def reset(self):
        """Reload the page and take runtime control."""
        self.rt.reset()

    def set_difficulty(self, tier):
        """Pick a difficulty tier (title screen only, prd.md section 5)."""
        self.rt.eval(
            "sceneTree.nodes.get('game_manager').setDifficultyTier(%s); return 'ok';" % js(tier)
        )

    def set_starter_skill(self, value):
        """Pick the starter skill (title screen only, prd.md section 6)."""
        self.rt.eval(
            "sceneTree.nodes.get('game_manager').setStarterSkillSelection(%s); return 'ok';" % js(value)
        )

    def start_combat(self, tier="normal", starter=None):
        """Title -> combat.

        The difficulty and the starter skill are title screen settings, so
        they are written before the run starts. The defaults keep the suite
        independent of whatever a previous scenario left in localStorage.
        """
        self.set_difficulty(tier)
        if starter is not None:
            self.set_starter_skill(starter)
        self.rt.eval(
            'sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";'
        )
        self.rt.continue_frames(4)

    def back_to_title(self):
        """Leave the run and go back to the title screen."""
        self.rt.eval("sceneTree.nodes.get('game_manager').backToTitle(); return 'ok';")
        self.rt.continue_frames(2)

    def pin_seed(self, seed):
        """Pin the seed of the next run (a test only hook)."""
        self.rt.eval(
            "sceneTree.nodes.get('game_manager').debugSetRunSeed(%d); return 'ok';" % int(seed)
        )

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

    def summon_boss(self):
        """Bring the boss onto the field and leave the arrival behind."""
        self.rt.eval(
            "sceneTree.nodes.get('wave_director').debugSetPhase('boss'); return 'ok';"
        )
        self.rt.continue_frames(6)
        self.tick(2.0)

    # === actions ===

    def tick(self, seconds, step=0.05):
        """Advance the game logic without waiting for real frames."""
        self.rt.eval(
            "const s = sceneTree; const n = Math.ceil(%s / %s);"
            "for (let i = 0; i < n; i++) s.propagateUpdate(s.root, %s);"
            "return n;" % (seconds, step, step)
        )

    def tick_watching_boss(self, seconds, step=0.05):
        """Advance the logic and record every boss state on the way.

        The intermediate states are the only way to see whether a telegraph
        (the summon windup) was shown at all: the state machine passes
        through it in a fraction of a second.
        """
        return self.rt.eval(
            "const b = sceneTree.nodes.get('wave_director').bossNode;"
            "const seen = new Set();"
            "const n = Math.ceil(%s / %s);"
            "for (let i = 0; i < n; i++) {"
            "  sceneTree.propagateUpdate(sceneTree.root, %s);"
            "  if (b) seen.add(b.state);"
            "}"
            "return {states: [...seen], refused: b ? (b.summonRefusedCount ?? null) : null};"
            % (seconds, step, step)
        )

    def spawn(self, type, x, y, opts=None):
        code = ("const d = sceneTree.nodes.get('wave_director');"
                "d.debugSpawn(%s, %s, %s" % (js(type), json.dumps(float(x)), json.dumps(float(y))))
        if opts:
            code += ", " + js(opts)
        code += "); return 'ok';"
        self.rt.eval(code)

    def set_skill(self, skill_id, level):
        self.rt.eval(
            "sceneTree.nodes.get('build_state').debugSetSkill(%s, %s); return 'ok';"
            % (js(skill_id), int(level))
        )

    def set_passive(self, passive_id, level):
        self.rt.eval(
            "sceneTree.nodes.get('build_state').debugSetPassive(%s, %s); return 'ok';"
            % (js(passive_id), int(level))
        )

    def skill_params(self, skill_id):
        """The live parameters and description of a skill at its level."""
        return self.rt.eval(
            "return sceneTree.nodes.get('build_state').skillParams(%s);" % js(skill_id)
        )

    def add_xp(self, amount):
        self.rt.eval(
            "sceneTree.nodes.get('progression').addXp(%s); return 'ok';" % json.dumps(int(amount))
        )

    def open_upgrade(self):
        """Level up once and let the three-card overlay open."""
        self.add_xp(self.progression()["xpToNext"])
        self.rt.continue_frames(3)

    def pick_card(self, index=1):
        """Press the 1/2/3 shortcut of the upgrade overlay.

        The pick is verified through the pending counter: the overlay may
        reopen right away when a second upgrade is queued, so the DOM of the
        overlay is not a reliable witness.
        """
        before = self.rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;")
        self.rt.key(str(index))
        self.rt.continue_frames(3)
        after = self.rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;")
        if after >= before:
            fail("the upgrade card was not picked (pending %s -> %s)" % (before, after))

    def drain_upgrades(self, limit=8):
        """Pick every queued upgrade card so the world thaws again."""
        for _ in range(limit):
            pending = self.rt.eval("return sceneTree.nodes.get('progression').pendingUpgrades;")
            if not pending:
                return
            self.rt.continue_frames(3)
            visible = self.rt.eval("return sceneTree.nodes.get('upgrade_choice').isVisible();")
            if not visible:
                continue
            self.pick_card(1)

    def move_player(self, x, y):
        self.rt.eval(
            "const p = sceneTree.nodes.get('player');"
            "p.getPhysicsObject().body.reset(%s, %s);"
            "return 'ok';" % (json.dumps(float(x)), json.dumps(float(y)))
        )

    def make_player_untouchable(self):
        self.rt.eval(
            "sceneTree.nodes.get('player').debugSetInvuln(9999); return 'ok';"
        )

    def lock_all_skills(self):
        """Lock every active skill, so the player cannot kill anything."""
        for skill_id in SKILL_IDS:
            self.rt.lock_skill(skill_id)

    # === inspection ===

    def state(self):
        return self.rt.state()

    def progression(self):
        return self.node_state("progression")

    def build(self):
        return self.node_state("build_state")

    def player(self):
        return self.node_state("player")

    def director(self):
        return self.node_state("wave_director")

    def overlay(self):
        return self.node_state("overlay")

    def boss(self):
        return self.rt.eval(
            "const b = sceneTree.nodes.get('wave_director').bossNode;"
            "return b ? b.runtimeState() : null;"
        )

    def enemies(self):
        return self.rt.eval(
            "return sceneTree.findByTag('enemy').map(e => e.runtimeState ? e.runtimeState() : null);"
        )

    def enemies_of(self, type):
        return [e for e in self.enemies() if e and e.get("type") == type and not e.get("dead")]

    def ordinary_enemies(self):
        return [e for e in self.enemies() if e and e.get("type") != "boss" and not e.get("dead")]

    def orb_count(self):
        return self.rt.eval("return sceneTree.findByTag('xp_orb').length;")

    def cards(self):
        """The card faces of the upgrade overlay (DOM)."""
        return self.rt.eval(
            "return [...document.querySelectorAll('#upgrade-overlay .up-card')].map(c => ({"
            "  cat: c.dataset.cat,"
            "  label: (c.querySelector('.up-card-label') || {}).textContent || '',"
            "  desc: (c.querySelector('.up-card-desc') || {}).textContent || '',"
            "  iconHtml: (c.querySelector('.up-card-icon') || {}).innerHTML || '',"
            "  iconImgs: [...c.querySelectorAll('.up-card-icon img')].map(i => ({"
            "    src: i.getAttribute('src'),"
            "    complete: !!i.complete,"
            "    naturalWidth: i.naturalWidth,"
            "    naturalHeight: i.naturalHeight}))}));"
        )

    def menu_text(self, menu):
        """The visible text of a menu (read-only rows included)."""
        return self.rt.eval(
            "const el = document.querySelector('#vg-menu-%s-outer');"
            "return el ? el.textContent : null;" % menu
        )

    def menu_actions(self, menu):
        """Every data-action a menu offers."""
        return self.rt.eval(
            "const el = document.querySelector('#vg-menu-%s-outer');"
            "return el ? [...el.querySelectorAll('button[data-action]')].map(b => b.dataset.action) : [];"
            % menu
        )
