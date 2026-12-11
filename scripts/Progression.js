import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { random } from './random.js'

/**
 * Progression — experience, levels, orb drops and the upgrade card pool.
 *
 * This node owns the run's economy: orbs are spawned here, experience is
 * counted here and the three-card upgrade choice is rolled here. Everything
 * else (HUD, settlement screen, build state) reads the numbers from here.
 *
 * The card roll uses the shared seeded PRNG (plan D21), so a run with a fixed
 * seed always offers the same choices.
 */

const MAX_ORBS = 120
const MAX_LEVEL_GUARD = 200

// Passive icons are semantic names in config/passives.json; the card face
// needs a 16x16 glyph, so the six shapes live here.
const PASSIVE_ICONS = {
  stride: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M9 1h3v3H9zM4 5h3v6H4zM9 6h3v3H9zM10 11h3v4h-3z"/></svg>',
  blood: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M7 1h2v5h2v3h2v4H9v2H7v-2H5V9h2z"/></svg>',
  scavenge: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M7 1h2v3h3v3h-2v3H7v3H5v-4H2V6h3V3h2z"/></svg>',
  cast: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M9 1L4 8h3l-1 7 6-8H9z"/></svg>',
  crit: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M7 1h2v6l4-3 1 2-4 3 4 3-1 2-4-3v4H7z"/></svg>',
  sharpen: '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><path d="M3 9l6-6 2 2-6 6zM9 15l4-4 2 2-4 4zM11 1l4 4-2 2-4-4z"/></svg>',
}

export default class Progression extends Node {
  async ready() {
    this.cfg = await loadJson('config/progression.json')
    this.skillCfg = (await loadJson('config/skills.json')).skills || {}
    this.passiveCfg = (await loadJson('config/passives.json')).passives || {}

    this.xp = 0
    this.level = 1
    this.pickups = 0
    this.kills = 0
    this.pendingUpgrades = 0
    this.upgradeCount = 0
    this.options = []
    this._rng = random
    this._spawnOrder = 0
    this._ready = true
  }

  // === public API ===

  /** Experience needed to reach the next level. */
  get xpToNext() {
    return this.xpToNextFor(this.level)
  }

  xpToNextFor(level) {
    const curve = this.cfg.xpCurve || {}
    const base = curve.base ?? 20
    const step = curve.step ?? 15
    return base + step * (Math.max(1, Math.floor(level) || 1) - 1)
  }

  /** Experience progress in [0, 1]. */
  get xpRate() {
    const need = this.xpToNext
    if (!need) return 0
    return Math.max(0, Math.min(1, this.xp / need))
  }

  /** An orb was absorbed. */
  collectOrb(value, orb) {
    const amount = Number(value) || 0
    this.pickups += 1
    this.addXp(amount)

    // 拾荒直觉: every pickup has a chance to drop one extra orb.
    const build = this.sceneTree.nodes.get('build_state')
    const chance = build?.extraDropChance ?? 0
    if (chance > 0 && this._rng() < chance) {
      const obj = orb?.getPhysicsObject?.()
      if (obj) this.spawnOrb(obj.x, obj.y, this.cfg.orbValue ?? 5)
    }
  }

  /** Add experience and queue the upgrades it earns. */
  addXp(amount) {
    if (!Number.isFinite(amount) || amount <= 0) return 0
    this.xp += amount
    let gained = 0
    let guard = 0
    while (this.xp >= this.xpToNext && guard < MAX_LEVEL_GUARD) {
      this.xp -= this.xpToNext
      this.level += 1
      this.pendingUpgrades += 1
      gained += 1
      guard += 1
      // The audio layer plays the level-up chime.
      this.emit('level_up', { level: this.level })
    }
    return gained
  }

  /** Spawn one experience orb in the world. */
  spawnOrb(x, y, value) {
    if (this.orbCount() >= (this.cfg.maxOrbs ?? MAX_ORBS)) {
      // The cap never swallows a drop: the oldest orb flies to the player
      // (GDD "同屏经验珠上限 120，超出时最旧的自动飞向玩家"). The new drop is
      // refused, so the field never grows past the cap.
      this._oldestOrb()?.forceHoming?.()
      return null
    }
    const amount = Number(value) || (this.cfg.orbValue ?? 5)
    const promise = this.instantiate('entities/xp_orb.node.json', {
      x, y, value: amount, pickupTag: 'xp_orb', spawnOrder: this._spawnOrder++,
    })
    promise
      .then((node) => {
        // instantiateNode() does not register the node; tag queries and the
        // orb count assertions need it (plan D6).
        this.sceneTree.register(node)
      })
      .catch((err) => console.error('Progression: orb spawn failed', err))
    return promise
  }

  /** Live orbs on the field. */
  orbCount() {
    return this.sceneTree.findByTag('xp_orb').filter((n) => n && !n._collected).length
  }

  /** The oldest living orb (it flies to the player when the cap is hit). */
  _oldestOrb() {
    let oldest = null
    let oldestOrder = Infinity
    for (const orb of this.sceneTree.findByTag('xp_orb')) {
      if (!orb || orb._collected) continue
      // The instance field only exists once the node is ready; the config
      // carries the order from the moment the node is built.
      const order = orb.spawnOrder ?? orb.config?.spawnOrder ?? 0
      if (order < oldestOrder) {
        oldest = orb
        oldestOrder = order
      }
    }
    return oldest
  }

  /** Drop the orbs an enemy leaves behind. */
  dropFromEnemy(enemy) {
    // Every corpse that reaches the progression is a kill (the boss reports
    // itself through the same death pipeline).
    this.kills += 1
    const type = enemy?.type || 'charger'
    const entry = this.cfg.dropTable?.[type]
    if (!entry) return 0
    const count = entry.dropCount ?? 0
    if (count <= 0) return 0
    const obj = enemy?.getPhysicsObject?.()
    if (!obj) return 0
    for (let i = 0; i < count; i++) {
      const spread = i === 0 ? 0 : 12
      this.spawnOrb(obj.x + (i ? (i % 2 ? spread : -spread) : 0), obj.y, entry.orbValue ?? 5)
    }
    return count
  }

  /**
   * Roll the three upgrade cards.
   *
   * The first `guaranteedNewSkillUpgrades` upgrades always offer at least one
   * skill the player has not picked yet (the card is marked NEW).
   */
  rollOptions() {
    const pool = this.buildCardPool()
    if (pool.length === 0) return []

    const choiceCount = this.cfg.upgradeCardPool?.choiceCount ?? 3
    const guaranteed = this.cfg.upgradeCardPool?.guaranteedNewSkillUpgrades ?? 3
    const needNew = this.upgradeCount < guaranteed
    const newSkills = pool.filter((opt) => opt.kind === 'skill' && opt.isNew)

    const chosen = []
    const taken = new Set()

    if (needNew && newSkills.length > 0) {
      const pick = newSkills[Math.floor(this._rng() * newSkills.length) % newSkills.length]
      chosen.push(pick)
      taken.add(pick.key)
    }

    const rest = pool.filter((opt) => !taken.has(opt.key))
    while (chosen.length < choiceCount && rest.length > 0) {
      const index = Math.floor(this._rng() * rest.length) % rest.length
      chosen.push(rest.splice(index, 1)[0])
    }

    this.options = chosen
    return chosen
  }

  /** Every upgrade the player may take right now. */
  buildCardPool() {
    const build = this.sceneTree.nodes.get('build_state')
    const pool = []

    for (const [id, def] of Object.entries(this.skillCfg)) {
      const level = build?.skills?.[id] ?? 0
      const maxLevel = def.maxLevel ?? 5
      if (level >= maxLevel) continue
      const next = level + 1
      const entry = (def.levels || []).find((l) => l.level === next)
      pool.push({
        key: `skill:${id}`,
        kind: 'skill',
        id,
        category: def.category || 'offense',
        icon: def.icon || '◈',
        label: level === 0 ? `NEW · ${def.label || id}` : `${def.label || id} Lv${level}→Lv${next}`,
        desc: entry?.desc || '',
        level: next,
        isNew: level === 0,
        maxLevel,
      })
    }

    for (const [id, def] of Object.entries(this.passiveCfg)) {
      const level = build?.passives?.[id] ?? 0
      const maxLevel = def.maxLevel ?? 5
      if (level >= maxLevel) continue
      const next = level + 1
      const entry = (def.levels || []).find((l) => l.level === next)
      pool.push({
        key: `passive:${id}`,
        kind: 'passive',
        id,
        category: def.category || 'utility',
        icon: PASSIVE_ICONS[def.icon] || '◆',
        label: level === 0 ? `NEW · ${def.label || id}` : `${def.label || id} Lv${level}→Lv${next}`,
        desc: entry?.desc || '',
        level: next,
        isNew: level === 0,
        maxLevel,
      })
    }

    return pool
  }

  /** Apply the chosen card to the build. */
  applyOption(option) {
    if (!option) return false
    const build = this.sceneTree.nodes.get('build_state')
    if (!build) return false
    const ok = option.kind === 'skill'
      ? build.setSkill(option.id, option.level)
      : build.setPassive(option.id, option.level)
    if (ok) {
      this.upgradeCount += 1
      this.pendingUpgrades = Math.max(0, this.pendingUpgrades - 1)
    }
    return ok
  }

  /** Reset the economy for a new run. */
  reset() {
    this.xp = 0
    this.level = 1
    this.pickups = 0
    this.kills = 0
    this.pendingUpgrades = 0
    this.upgradeCount = 0
    this.options = []
    this._spawnOrder = 0
  }

  runtimeState() {
    return {
      xp: this.xp,
      level: this.level,
      xpToNext: this.xpToNext,
      xpRate: this.xpRate,
      pickups: this.pickups,
      kills: this.kills,
      orbCount: this.orbCount(),
      upgrade: {
        visible: this.sceneTree.nodes.get('upgrade_choice')?.isVisible?.() ?? false,
        pending: this.pendingUpgrades,
        options: this.options.map((o) => o.key),
      },
    }
  }

  // === debug hooks (tests only) ===

  /** Set the experience total directly. */
  debugSetXp(amount) {
    const value = Number(amount)
    if (!Number.isFinite(value) || value < 0) return false
    this.xp = value
    this.level = 1
    this.pendingUpgrades = 0
    return true
  }

  /** Force the extra-drop roll (tests need a deterministic outcome). */
  debugForceDropRoll(chance) {
    const value = Number(chance)
    if (!Number.isFinite(value)) return false
    this._rng = () => value
    return true
  }
}
