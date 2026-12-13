"""Shared fixture for the task 010 regression suite (readable feedback).

A thin layer on top of tests/lib/vgrt.py: the REST transport lives there; this
module only adds what task 010 needs:

  * the readers of the Runtime State Contract of task 010
    (`.vibegame/tasks/010-010-readable-feedback/plan.md` section 5),
  * the run fixtures (title -> combat, quiet field, boss, portrait mask),
  * a logic tick that advances the game without waiting for real frames
    (`sceneTree.propagateUpdate` runs the same update path the engine uses).
    The tick also advances the CSS animation clock, because the runtime clock
    does the same in `step()`; a notice that fades out with a CSS animation is
    therefore observable in the tick as well.

The contract this suite reads (plan.md section 5):

  * `PickupRadiusRing` (node `pickup_ring`): `radius`, `visible`, `x`, `y`,
  * `DamageDirectionIndicator` (node `damage_indicator`): `visible`,
    `dirX` / `dirY` (the unit vector that points at the source), `angle`
    (radians, the same direction; `null` without a direction), `remaining`,
    `hitCount`, `flashOnly`,
  * `OverlayMenus.notices.bossIntro`: `visible`, `text`, `showCount`,
  * `OverlayMenus.notices.phaseNotice`: `visible`, `text`, `stacks`,
    `showCount`,
  * `OverlayMenus.notices.portraitNotice`: `visible`, `text`, `showCount`,
  * `OverlayMenus.resultStats`: `berserkCount`, `bossElapsedSeconds`,
    `elapsedSeconds`, `qualityTier`, `qualityEffectiveTier`, `comment`,
  * `BossEnemy`: `demoAttack`, `demoShown`, `telegraph`.

The DOM contract of plan.md section 5:

  * the settlement rows: `.vg-stat-box .vg-stat-row[data-stat="<key>"]
    .vg-stat-value` with the keys `result` / `elapsed` / `bossTime` / `kills`
    / `level` / `berserk` / `quality` / `difficulty` / `starterSkill` /
    `comment` / `deathCause` / `retreat`,
  * the build slots: `.vg-build-slots[data-kind="active|passive"]
    .vg-build-slot[data-slot-id="<id>"]`,
  * the notices: `#vg-menu-<id>-panel .vg-notice-text`,
  * the title info: `#vg-title-info #vg-title-duration` and
    `#vg-title-info #vg-title-orientation`.

Nothing here sleeps: the frames advance with `continue -f N` and the logic
tick uses the engine's own update path, so the same number of steps always
produces the same state.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402,F401

# The six active skills and the six passives (config/skills.json,
# config/passives.json).  The order is the order of the configuration file:
# prd.md 6.2 (c) asks for the six active slots in that order.
SKILL_IDS = [
    "returning_blades", "chain_lightning", "scorching_field",
    "stinger_swarm", "frost_nova", "blood_scythe",
]
PASSIVE_IDS = [
    "swift_stride", "bloodline", "scavenging_intuition",
    "swift_casting", "fatal_weakness", "sharpening",
]

# The icon keys of the twelve slots (assets/manifest.json).  prd.md 6.2 (c)
# names them explicitly.
ICON_KEYS = {
    "returning_blades": "ui_icon_returning_blades",
    "chain_lightning": "ui_icon_chain_lightning",
    "scorching_field": "ui_icon_scorching_field",
    "stinger_swarm": "ui_icon_stinger_swarm",
    "frost_nova": "ui_icon_frost_nova",
    "blood_scythe": "ui_icon_blood_scythe",
    "swift_stride": "ui_icon_swift_stride",
    "bloodline": "ui_icon_bloodline",
    "scavenging_intuition": "ui_icon_scavenging_intuition",
    "swift_casting": "ui_icon_swift_casting",
    "fatal_weakness": "ui_icon_fatal_weakness",
    "sharpening": "ui_icon_sharpening",
}

# The ids of the two new nodes (plan.md section 3 and the note in section 5).
RING_NODE = "pickup_ring"
INDICATOR_NODE = "damage_indicator"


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


# ---------------------------------------------------------------------------
# The page side helpers.  They only read the DOM, they never change the game.
# ---------------------------------------------------------------------------
DOM_HELPERS = r"""
(() => {
  const classOf = (el) => (typeof el.className === 'string' ? el.className : '') || '';

  const computedOf = (el) => {
    try { return window.getComputedStyle(el); } catch (err) { return null; }
  };

  // Is the element really on screen?  The ancestors matter: a child of a
  // display:none parent still reports display:block, so the chain up to the
  // document has to be checked as well.
  const renderedDeep = (el, strict) => {
    if (!el || el.nodeType !== 1) return false;
    let node = el;
    while (node && node.nodeType === 1) {
      const style = computedOf(node);
      if (!style) return false;
      if (style.display === 'none') return false;
      if (style.visibility === 'hidden' || style.visibility === 'collapse') return false;
      if (strict && parseFloat(style.opacity || '1') <= 0.02) return false;
      node = node.parentElement;
    }
    return true;
  };

  const opacityOf = (el) => {
    let value = 1;
    let node = el;
    while (node && node.nodeType === 1) {
      const style = computedOf(node);
      const opacity = parseFloat((style && style.opacity) || '1');
      if (!Number.isFinite(opacity)) break;
      value *= opacity;
      node = node.parentElement;
    }
    return value;
  };

  // The text of an element the way a player reads it.
  const visibleTextOf = (el) => {
    if (!el) return '';
    const text = el.innerText !== undefined ? el.innerText : el.textContent;
    return (text || '').trim();
  };

  const rootOf = (selector) => {
    if (!selector) return document.body;
    return document.querySelector(selector);
  };

  // The text a player can actually read.  `strict` also rejects the elements
  // that are faded out (opacity 0).
  window.__vgVisibleText = (selector, strict) => {
    const root = rootOf(selector);
    if (!root) return '';
    if (!renderedDeep(root, strict !== false)) return '';
    const parts = [];
    const walk = (el) => {
      if (!renderedDeep(el, strict !== false)) return;
      if (!el.children || el.children.length === 0) {
        const text = visibleTextOf(el);
        if (text) parts.push(text);
        return;
      }
      for (const child of el.children) walk(child);
    };
    walk(root);
    return parts.join('\n');
  };

  // The settlement panel: the rows (key / value) and the build slots.
  window.__vgResultRows = () => {
    const outer = document.querySelector('#vg-menu-result-outer');
    const panel = document.querySelector('#vg-menu-result-panel');
    if (!outer || !panel) return null;
    const rows = [...panel.querySelectorAll('.vg-stat-row')].map((row) => {
      const key = row.querySelector('.vg-stat-key');
      const value = row.querySelector('.vg-stat-value');
      let keyText = key ? visibleTextOf(key) : '';
      let valueText = value ? visibleTextOf(value) : '';
      if (!keyText || !valueText) {
        const children = [...row.children].filter((child) => visibleTextOf(child));
        if (!keyText && children.length > 0) keyText = visibleTextOf(children[0]);
        if (!valueText && children.length > 1) valueText = visibleTextOf(children[1]);
      }
      return {
        stat: row.dataset.stat || '',
        key: keyText,
        value: valueText,
      };
    });
    return {
      visible: renderedDeep(outer, true),
      rows: rows,
      text: window.__vgVisibleText('#vg-menu-result-outer', true),
      stats: Object.fromEntries(
        [...panel.querySelectorAll('.vg-stat-row[data-stat]')].map((row) => [
          row.dataset.stat,
          visibleTextOf(row.querySelector('.vg-stat-value') || row),
        ])
      ),
    };
  };

  window.__vgResultSlots = () => {
    const outer = document.querySelector('#vg-menu-result-outer');
    const panel = document.querySelector('#vg-menu-result-panel');
    if (!outer || !panel) return null;
    const groups = [...panel.querySelectorAll('.vg-build-slots')].map((group) => ({
      kind: group.dataset.kind || '',
      slots: [...group.querySelectorAll('.vg-build-slot')].map((slot) => {
        const img = slot.querySelector('img');
        const level = slot.querySelector('.vg-build-level')
          || slot.querySelector('.vg-build-slot-level');
        const style = computedOf(slot);
        return {
          id: slot.dataset.slotId || '',
          // The manifest key (`ui_icon_<id>`) is on the image, the file name
          // (`icon_<id>.png`) is only the fallback.
          iconKey: slot.dataset.iconKey
            || (img ? (img.dataset.iconKey || '') : '')
            || (img ? (img.getAttribute('src') || '').split('/').pop() : ''),
          cls: classOf(slot),
          locked: slot.classList.contains('is-locked'),
          hasIcon: !!img,
          icon: img ? (img.getAttribute('src') || '') : '',
          iconLoaded: img ? (img.complete && img.naturalWidth > 0) : false,
          level: level ? visibleTextOf(level) : '',
          opacity: opacityOf(slot),
          filter: (style && style.filter) || '',
          text: visibleTextOf(slot),
        };
      }),
    }));
    return {
      visible: renderedDeep(outer, true),
      groups: groups,
      slots: groups.flatMap((group) => group.slots),
      text: window.__vgVisibleText('#vg-menu-result-outer', true),
    };
  };

  // The three notices, read from the DOM.
  window.__vgNoticeText = (id) => {
    const outer = document.querySelector('#vg-menu-' + id + '-outer');
    const el = document.querySelector('#vg-menu-' + id + '-panel .vg-notice-text');
    if (!el) return null;
    return {
      text: visibleTextOf(el),
      rendered: renderedDeep(el, true),
      visible: renderedDeep(outer, true),
      opacity: opacityOf(outer),
      display: outer ? computedOf(outer).display : null,
    };
  };

  // The title screen: the two lines of the plan.
  window.__vgTitleInfo = () => {
    const duration = document.querySelector('#vg-title-info #vg-title-duration');
    const orientation = document.querySelector('#vg-title-info #vg-title-orientation');
    const outer = document.querySelector('#vg-menu-title-outer');
    return {
      duration: duration ? visibleTextOf(duration) : null,
      orientation: orientation ? visibleTextOf(orientation) : null,
      durationVisible: duration ? renderedDeep(duration, true) : false,
      orientationVisible: orientation ? renderedDeep(orientation, true) : false,
      titleVisible: outer ? renderedDeep(outer, true) : false,
      text: window.__vgVisibleText('#vg-menu-title-outer', true),
    };
  };

  // The logic tick: the engine's own update path plus the CSS animation
  // clock (the runtime clock advances the animations in `step()`).
  window.__vgAdvance = (seconds, step) => {
    const dt = step || 0.05;
    const n = Math.max(1, Math.ceil(seconds / dt));
    for (let i = 0; i < n; i++) {
      sceneTree.propagateUpdate(sceneTree.root, dt);
      for (const animation of document.getAnimations()) {
        if (animation.playState === 'running' && animation.currentTime !== null) {
          animation.currentTime += dt * 1000;
        }
      }
    }
    return n;
  };

  // Watch the readable text while the game runs.  The result is the timeline
  // of the blocks in which the pattern was readable.
  window.__vgWatch = (pattern, seconds, step, selector, strict) => {
    const re = new RegExp(pattern);
    const dt = step || 0.05;
    const n = Math.max(1, Math.ceil(seconds / dt));
    const blocks = [];
    let open = null;
    let first = null;
    let last = null;
    for (let i = 0; i < n; i++) {
      window.__vgAdvance(dt, dt);
      const t = (i + 1) * dt;
      const text = window.__vgVisibleText(selector, strict !== false);
      // The phrases are matched without the white spaces: a notice may be
      // built out of several elements, and the words of a sentence may sit
      // in two of them.
      const now = re.test(text.replace(/\s+/g, ''));
      if (now) {
        if (first === null) first = t;
        last = t;
        if (!open) open = {start: t, end: t};
        else open.end = t;
      } else if (open) {
        blocks.push(open);
        open = null;
      }
    }
    if (open) blocks.push(open);
    return {blocks: blocks, first: first, last: last, samples: n};
  };

  // The damage direction indicator, sampled step by step.
  window.__vgIndicatorScan = (seconds, step) => {
    const dt = step || 0.05;
    const n = Math.max(1, Math.ceil(seconds / dt));
    const samples = [];
    for (let i = 0; i < n; i++) {
      window.__vgAdvance(dt, dt);
      const node = sceneTree.nodes.get('damage_indicator');
      const state = node && node.runtimeState ? node.runtimeState() : null;
      samples.push({
        t: (i + 1) * dt,
        state: state,
      });
    }
    return samples;
  };

  // The boss fight: the state of the boss, the ground telegraphs and the
  // hits of the player, step by step.
  window.__vgBossScan = async (seconds, step) => {
    const dt = step || 0.05;
    const n = Math.max(1, Math.ceil(seconds / dt));
    const player = sceneTree.nodes.get('player');
    let hp = player.hp;
    const samples = [];
    const events = [];
    for (let i = 0; i < n; i++) {
      window.__vgAdvance(dt, dt);
      // The hazards are spawned asynchronously (instantiate returns a
      // promise), so the micro task queue has to run before the state is
      // read.  Without this the ground warning of the sand wall would
      // never show up in the scan, although the player sees it.
      for (let k = 0; k < 40; k++) await Promise.resolve();
      const t = (i + 1) * dt;
      const boss = sceneTree.nodes.get('wave_director').bossNode;
      const state = boss && boss.runtimeState ? boss.runtimeState() : null;
      const director = sceneTree.nodes.get('wave_director').runtimeState();
      const hazards = director.hazards || [];
      const telegraphs = hazards.filter((h) => h && h.state === 'telegraph').length;
      const live = sceneTree.nodes.get('player');
      let hit = null;
      if (live.hp < hp) {
        hp = live.hp;
        hit = {t: t, hp: live.hp, source: live.lastDamageSource};
        events.push(hit);
      }
      samples.push({
        t: t,
        bossState: state ? state.state : null,
        phase: state ? state.phase : null,
        stacks: state ? state.berserkStacks : null,
        demoAttack: state ? state.demoAttack : null,
        demoShown: state ? state.demoShown : null,
        telegraph: state ? state.telegraph : null,
        telegraphs: telegraphs,
        hazardStates: hazards.map((h) => (h ? h.state : null)),
      });
    }
    return {samples: samples, events: events};
  };

  return 'ok';
})()
"""


class Suite:
    """The fixtures of the task 010 suite."""

    def __init__(self, evidence_dir):
        self.rt = Runtime(os.environ["PORT"])
        self.evidence_dir = evidence_dir
        os.makedirs(self.evidence_dir, exist_ok=True)
        self._helpers = False

    # === evidence ===

    def dump(self, name, value):
        path = os.path.join(self.evidence_dir, name)
        with open(path, "w") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False)
        return value

    def shot(self, name):
        """A screenshot of the current frame (the visual evidence)."""
        # The runtime control freezes the real frame loop (engine/RuntimeClock
        # replaces requestAnimationFrame with a controlled timer), so the
        # canvas still shows the last painted frame.  A drawing that happens
        # between two frames - the damage arrow - would be missing in the
        # picture.  One real frame first, then the screenshot.
        self.rt.eval(
            "try { window.__vibegameClock?.step(16); } catch (err) {"
            " console.warn('evidence frame failed', err); }"
            " return 'ok';"
        )
        return self.rt.screenshot(os.path.join(self.evidence_dir, name))

    # === dom helpers ===

    def helpers(self):
        # The page helpers live on `window`, and `reset()` reloads the page,
        # so the flag alone is not enough: after a reload the helpers are
        # gone and every reader would fail with "not a function".
        if not self._helpers or not self.rt.eval(
                "return typeof window.__vgVisibleText === 'function';"):
            self.rt.eval(DOM_HELPERS)
            self._helpers = True
        return self

    def visible_text(self, selector=None, strict=True):
        """The text a player can read right now."""
        self.helpers()
        return self.rt.eval(
            "return window.__vgVisibleText(%s, %s);"
            % (js(selector) if selector else "null", "true" if strict else "false")
        )

    def title_info(self):
        self.helpers()
        return self.rt.eval("return window.__vgTitleInfo();")

    def result_rows(self):
        """The rows of the settlement panel (stat key / value)."""
        self.helpers()
        return self.rt.eval("return window.__vgResultRows();")

    def result_slots(self):
        """The build slots of the settlement panel."""
        self.helpers()
        return self.rt.eval("return window.__vgResultSlots();")

    def notice_text(self, notice_id):
        """The text of one notice panel (bossIntro / phaseNotice / ...)."""
        self.helpers()
        return self.rt.eval("return window.__vgNoticeText(%s);" % js(notice_id))

    @staticmethod
    def notice_selector(notice_id):
        """The CSS selector of a notice panel.

        The outer div is the one the overlay toggles, so a text inside it is
        only readable when the notice is really on screen.
        """
        return "#vg-menu-%s-outer" % notice_id

    def watch(self, pattern, seconds, step=0.05, selector=None, strict=True):
        """Watch the readable text while the game runs.

        Returns {blocks, first, last, samples}: `blocks` are the time spans in
        which the pattern was readable, so a suite can tell "shown once" from
        "shown again".
        """
        self.helpers()
        return self.rt.eval(
            "return window.__vgWatch(%s, %s, %s, %s, %s);"
            % (js(pattern), json.dumps(float(seconds)), json.dumps(float(step)),
               js(selector) if selector else "null", "true" if strict else "false")
        )

    # === fixtures ===

    def reset(self):
        """Reload the page and take runtime control."""
        self.rt.reset()
        # The reload wiped the page helpers.
        self._helpers = False
        self.helpers()

    def start_combat(self, tier="normal", starter=None):
        """Title -> combat."""
        self.rt.eval(
            "sceneTree.nodes.get('game_manager').setDifficultyTier(%s); return 'ok';" % js(tier)
        )
        if starter is not None:
            self.rt.eval(
                "sceneTree.nodes.get('game_manager').setStarterSkillSelection(%s); return 'ok';" % js(starter)
            )
        self.rt.eval(
            'sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";'
        )
        self.rt.continue_frames(4)

    def back_to_title(self):
        self.rt.eval("sceneTree.nodes.get('game_manager').backToTitle(); return 'ok';")
        self.rt.continue_frames(2)

    def quiet_field(self):
        """Stop the wave spawning and empty the field."""
        self.rt.eval(
            "const d = sceneTree.nodes.get('wave_director');"
            "d.stop(); d._clearEnemies();"
            "d.active = true;"
            "d.lastDespawn = null;"
            "const row = d.timeline[d.phaseIndex]; if (row) row.spawnRate = 0;"
            "return 'ok';"
        )

    def summon_boss(self):
        """Bring the boss onto the field (the arrival runs in real frames)."""
        self.rt.eval(
            "sceneTree.nodes.get('wave_director').debugSetPhase('boss'); return 'ok';"
        )
        self.rt.continue_frames(4)
        return self.boss()

    def boss_scan(self, seconds, step=0.05):
        """Step through the boss fight and record what happens.

        Every step advances the game logic and reads the boss state, the
        ground telegraphs and the hits of the player, so the order of the
        events (the warning before the hit) can be checked.
        """
        self.helpers()
        return self.rt.eval(
            "return window.__vgBossScan(%s, %s);"
            % (json.dumps(float(seconds)), json.dumps(float(step)))
        )

    def tick(self, seconds, step=0.05):
        """Advance the game logic without waiting for real frames."""
        self.helpers()
        return self.rt.eval(
            "return window.__vgAdvance(%s, %s);"
            % (json.dumps(float(seconds)), json.dumps(float(step)))
        )

    def set_viewport(self, width, height):
        """Emulate a rotation.

        The runtime browser window cannot be resized from the page, so the
        orientation is emulated by overriding window.innerWidth/innerHeight
        and dispatching the resize event the game listens to.  That is exactly
        the signal a real rotation produces.
        """
        return self.rt.eval(
            "Object.defineProperty(window, 'innerWidth', {value: %d, configurable: true});"
            "Object.defineProperty(window, 'innerHeight', {value: %d, configurable: true});"
            "window.dispatchEvent(new Event('resize'));"
            "window.dispatchEvent(new Event('orientationchange'));"
            "return true;" % (int(width), int(height))
        )

    def move_player(self, x, y):
        self.rt.eval(
            "const p = sceneTree.nodes.get('player');"
            "p.getPhysicsObject().body.reset(%s, %s);"
            "return 'ok';" % (json.dumps(float(x)), json.dumps(float(y)))
        )

    def set_player_hp(self, hp):
        """Give the player a health pool that survives the observation."""
        self.rt.eval(
            "sceneTree.nodes.get('player').hp = %s; return 'ok';" % json.dumps(float(hp))
        )

    def make_player_untouchable(self):
        self.rt.eval("sceneTree.nodes.get('player').debugSetInvuln(9999); return 'ok';")

    def lock_all_skills(self):
        for skill_id in SKILL_IDS:
            self.rt.lock_skill(skill_id)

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

    def set_pickup_radius(self, radius):
        """Force the pickup radius of the build (a test only construction)."""
        self.rt.eval(
            "const b = sceneTree.nodes.get('build_state');"
            "b.playerCfg.pickupRadius = %s;"
            "b.recompute();"
            "return 'ok';" % json.dumps(float(radius))
        )

    def spawn(self, enemy_type, x, y):
        self.rt.eval(
            "sceneTree.nodes.get('wave_director').debugSpawn(%s, %s, %s); return 'ok';"
            % (js(enemy_type), json.dumps(float(x)), json.dumps(float(y)))
        )

    def boss_hp_ratio(self, ratio):
        self.rt.eval(
            "const b = sceneTree.nodes.get('wave_director').bossNode;"
            "b.debugSetHp(%f); return 'ok';" % ratio
        )

    def boss_elapsed(self, seconds):
        self.rt.eval(
            "sceneTree.nodes.get('wave_director').debugSetBossElapsed(%f); return 'ok';"
            % float(seconds)
        )

    def kill_boss(self):
        self.rt.eval(
            "const b = sceneTree.nodes.get('wave_director').bossNode;"
            "b.debugKill(); return 'ok';"
        )

    # === state ===

    def state(self):
        return self.rt.state()

    def node_state(self, node_id):
        return self.rt.eval(
            "return sceneTree.nodes.get(%s)?.runtimeState?.() ?? null;" % js(node_id)
        )

    def build(self):
        return self.node_state("build_state")

    def player(self):
        return self.node_state("player")

    def director(self):
        return self.node_state("wave_director")

    def overlay(self):
        return self.node_state("overlay")

    def hud(self):
        return self.node_state("hud")

    def boss(self):
        return self.rt.eval(
            "const b = sceneTree.nodes.get('wave_director').bossNode;"
            "return b ? b.runtimeState() : null;"
        )

    def ring(self):
        """The pickup radius ring (plan.md section 5)."""
        return self.node_state(RING_NODE)

    def indicator(self):
        """The damage direction indicator (plan.md section 5)."""
        return self.node_state(INDICATOR_NODE)

    def notices(self):
        """The three notices of the overlay (plan.md section 5)."""
        state = self.overlay() or {}
        return state.get("notices") or {}

    def notice(self, notice_id):
        return (self.notices() or {}).get(notice_id) or {}

    def result_stats(self):
        state = self.overlay() or {}
        return state.get("resultStats") or {}

    def field(self, node_id, path, label=None):
        """Read one contract field of a node."""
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
            "%s: the runtime state does not expose this field; node state keys: %s"
            % (name, sorted((state or {}).keys()))
        )
