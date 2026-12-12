import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { random } from './random.js'

/**
 * Build state — the single source of truth for the player's build.
 *
 * Skill and passive levels, the derived combat numbers and the damage
 * pipeline all live here, so the HUD, the skill system and the settlement
 * screen never compute the same passive twice.
 *
 * The numeric tables live in config/passives.json and config/skills.json;
 * this script only reads them.
 */

const SKILL_DEFS = [
  { id: 'returning_blades', label: '回旋刃', maxLevel: 5 },
  { id: 'chain_lightning', label: '链式闪电', maxLevel: 5 },
  { id: 'scorching_field', label: '灼热领域', maxLevel: 5 },
  { id: 'stinger_swarm', label: '追猎蜂群', maxLevel: 5 },
  { id: 'frost_nova', label: '冰封新星', maxLevel: 5 },
  { id: 'blood_scythe', label: '血镰', maxLevel: 5 },
]

const PASSIVE_DEFS = [
  { id: 'swift_stride', label: '迅捷步伐', maxLevel: 5 },
  { id: 'bloodline', label: '血脉', maxLevel: 5 },
  { id: 'scavenging_intuition', label: '拾荒直觉', maxLevel: 5 },
  { id: 'swift_casting', label: '迅捷施法', maxLevel: 5 },
  { id: 'fatal_weakness', label: '致命弱点', maxLevel: 5 },
  { id: 'sharpening', label: '锐化', maxLevel: 5 },
]

const MAX_HP_CAP = 200

export default class BuildState extends Node {
  async ready() {
    this.passiveCfg = (await loadJson('config/passives.json')).passives || {}
    this.skillCfg = (await loadJson('config/skills.json')).skills || {}
    this.playerCfg = await loadJson('config/player.json')

    this.skills = {}
    for (const def of SKILL_DEFS) this.skills[def.id] = 0
    // The starter skill is injected by the game manager when the run starts;
    // the build state itself never decides which skill the player gets.
    this.starterSkill = null

    this.passives = {}
    for (const def of PASSIVE_DEFS) this.passives[def.id] = 0

    // The shared seeded PRNG drives every combat roll (plan D21).
    this.random = random

    this.recompute()
    this._ready = true
  }

  // === public API ===

  /** Recompute every derived number from the passive levels. */
  recompute() {
    let cooldownReduction = 0
    let critChance = 0
    let critMultiplier = 1
    let damageBonus = 0
    let moveSpeedMultiplier = 1
    let maxHpBonus = 0
    let pickupRadiusMultiplier = 1
    let regenPerInterval = 0
    let regenInterval = 10
    let extraDropChance = 0
    let knockbackImmune = false
    let critSplashRadius = 0
    let critSplashRatio = 0

    for (const [id, level] of Object.entries(this.passives)) {
      const entry = this._passiveEntry(id, level)
      if (!entry) continue
      const v = entry.values || {}
      cooldownReduction += v.cooldownReduction ?? 0
      critChance += v.critChance ?? 0
      critMultiplier = Math.max(critMultiplier, v.critMultiplier ?? 1)
      damageBonus += v.damageBonus ?? 0
      moveSpeedMultiplier *= v.moveSpeedMultiplier ?? 1
      maxHpBonus += v.maxHpBonus ?? 0
      pickupRadiusMultiplier *= v.pickupRadiusMultiplier ?? 1
      if (v.regenPerInterval) {
        regenPerInterval = Math.max(regenPerInterval, v.regenPerInterval)
        regenInterval = v.regenInterval ?? regenInterval
      }
      extraDropChance = Math.max(extraDropChance, v.extraDropChance ?? 0)
      if (v.knockbackImmune === true) knockbackImmune = true
      if (v.critSplashRadius) {
        critSplashRadius = Math.max(critSplashRadius, v.critSplashRadius)
        critSplashRatio = Math.max(critSplashRatio, v.critSplashRatio ?? 0)
      }
    }

    this.cooldownMultiplier = Math.max(0.7, 1 - cooldownReduction)
    this.critChance = Math.min(0.4, critChance)
    this.critMultiplier = critMultiplier
    this.damageBonus = damageBonus
    this.moveSpeedMultiplier = moveSpeedMultiplier
    this.maxHpBonus = maxHpBonus
    this.pickupRadiusMultiplier = pickupRadiusMultiplier
    this.regenPerInterval = regenPerInterval
    this.regenInterval = regenInterval
    this.extraDropChance = extraDropChance
    this.knockbackImmune = knockbackImmune
    this.critSplashRadius = critSplashRadius
    this.critSplashRatio = critSplashRatio
  }

  /** Final maximum HP, capped by the design limit. */
  get maxHp() {
    const base = this.playerCfg?.maxHp ?? 100
    return Math.min(MAX_HP_CAP, base + this.maxHpBonus)
  }

  /** Final move speed (the hollow slowdown still applies on top). */
  get moveSpeed() {
    return (this.playerCfg?.moveSpeed ?? 150) * this.moveSpeedMultiplier
  }

  /** Final pickup radius in world px. */
  get pickupRadius() {
    return (this.playerCfg?.pickupRadius ?? 90) * this.pickupRadiusMultiplier
  }

  /** Skill parameters for the current level (null when the skill is locked). */
  skillParams(id) {
    const level = this.skills[id] ?? 0
    if (level <= 0) return null
    const def = this.skillCfg[id]
    if (!def) return null
    const entry = (def.levels || []).find((l) => l.level === level)
    return entry ? { ...(entry.params || {}), level, desc: entry.desc || '' } : null
  }

  /** Passive level entry (values + description) for the current level. */
  passiveEntry(id) {
    return this._passiveEntry(id, this.passives[id] ?? 0)
  }

  /** Total number of levels the player has invested. */
  get investedLevels() {
    let total = 0
    for (const level of Object.values(this.skills)) total += level
    for (const level of Object.values(this.passives)) total += level
    return total
  }

  /**
   * The unified damage pipeline: sharpening bonus -> crit -> splash.
   * Splash never hits the same target twice (Edge 18).
   *
   * `opts.sourcePoint` is the world position the damage came from (the blade
   * position, the skill origin, ...). Every target judges its own front arc
   * from that point, so one area hit can be blocked in front and land behind
   * (Edge 1 / 2). Without it the source falls back to the player position.
   * @param {object} target primary target
   * @param {number} base base damage
   * @param {{splash?: {radius:number, ratio:number, source?:object}, sourcePoint?: {x:number,y:number}, source?:string}} [opts]
   * @returns {{damage:number, crit:boolean, hits:object[]}|null}
   */
  dealDamage(target, base, opts = {}) {
    const amount = Number(base)
    if (!Number.isFinite(amount) || amount <= 0) return null

    const hits = []
    const seen = new Set()
    const result = { damage: 0, crit: false, hits }

    const crit = this.critChance > 0 && this.random() < this.critChance
    result.crit = crit

    const scaled = amount * (1 + this.damageBonus) * (crit ? this.critMultiplier : 1)

    const sourcePoint = this._resolveSourcePoint(opts.sourcePoint)
    const damageOpts = { sourcePoint, source: opts.source }

    const primary = this._applyDamage(target, scaled, seen, hits, damageOpts)
    result.damage = primary

    // The audio layer listens to this: a hit is the most important sound
    // of the game (the player has to know that a skill connects).
    if (result.damage > 0) {
      this.emit('damage_dealt', { amount: result.damage, source: opts.source || '', crit })
    }

    // The crit splash comes from the passive table; an explicit opts.splash wins.
    const splash = opts.splash || (this.critSplashRadius > 0
      ? { radius: this.critSplashRadius, ratio: this.critSplashRatio }
      : null)
    if (splash && crit && splash.radius > 0) {
      const ratio = splash.ratio ?? 0.3
      const others = this._targetsInRadius(target, splash.radius, splash.source)
      for (const other of others) {
        if (seen.has(other)) continue
        seen.add(other)
        this._applyDamage(other, scaled * ratio, seen, hits, damageOpts)
      }
    }

    return result
  }

  /** Set a passive level (upgrade flow). */
  setPassive(id, level) {
    if (!(id in this.passives)) return false
    const max = PASSIVE_DEFS.find((d) => d.id === id)?.maxLevel ?? 5
    const value = Math.max(0, Math.min(max, Math.floor(Number(level) || 0)))
    this.passives[id] = value
    this.recompute()
    return true
  }

  /** Set a skill level (upgrade flow). */
  setSkill(id, level) {
    if (!(id in this.skills)) return false
    const max = SKILL_DEFS.find((d) => d.id === id)?.maxLevel ?? 5
    const value = Math.max(0, Math.min(max, Math.floor(Number(level) || 0)))
    this.skills[id] = value
    this.recompute()
    return true
  }

  /**
   * Reset the whole build back to the run start state.
   *
   * The starter skill enters the build at Lv1 and does not cost an upgrade:
   * the player still gets the same number of three-card choices, the skill
   * simply starts one level ahead (PRD "初始技能").
   * @param {string} [starterSkillId] the skill the player starts with
   */
  reset(starterSkillId = null) {
    for (const def of SKILL_DEFS) this.skills[def.id] = 0
    for (const def of PASSIVE_DEFS) this.passives[def.id] = 0
    const id = String(starterSkillId || '')
    if (id && id in this.skills) {
      this.skills[id] = 1
      this.starterSkill = id
    } else {
      this.starterSkill = null
    }
    this.recompute()
  }

  runtimeState() {
    return {
      skills: { ...this.skills },
      starterSkill: this.starterSkill,
      passives: { ...this.passives },
      cooldownMultiplier: this.cooldownMultiplier,
      critChance: this.critChance,
      critMultiplier: this.critMultiplier,
      damageBonus: this.damageBonus,
      moveSpeedMultiplier: this.moveSpeedMultiplier,
      maxHpBonus: this.maxHpBonus,
      pickupRadiusMultiplier: this.pickupRadiusMultiplier,
      maxHp: this.maxHp,
      moveSpeed: this.moveSpeed,
      pickupRadius: this.pickupRadius,
      regenPerInterval: this.regenPerInterval,
      regenInterval: this.regenInterval,
      extraDropChance: this.extraDropChance,
      knockbackImmune: this.knockbackImmune,
      critSplashRadius: this.critSplashRadius,
      critSplashRatio: this.critSplashRatio,
      lastDamageResult: this.lastDamageResult || null,
    }
  }

  // === debug hooks (tests only) ===

  /** Set a passive level directly. */
  debugSetPassive(id, level) {
    return this.setPassive(id, level)
  }

  /** Set a skill level directly. */
  debugSetSkill(id, level) {
    return this.setSkill(id, level)
  }

  /**
   * Force the extra-drop roll. The roll itself lives in Progression (the
   * drop happens when the roll is below the passive's chance), so this
   * delegates; plan V47 names the hook on the build.
   */
  debugForceDropRoll(value) {
    return this.sceneTree.nodes.get('progression')?.debugForceDropRoll?.(value) ?? false
  }

  /**
   * Deal one hit with an explicit source point (plan 8.2). Used to judge the
   * shield rule per target.
   */
  debugDamage(target, amount, sourcePoint) {
    return this.dealDamage(target, amount, { sourcePoint })
  }

  // === internals ===

  _passiveEntry(id, level) {
    if (!Number.isFinite(level) || level <= 0) return null
    const def = this.passiveCfg?.[id]
    if (!def) return null
    return (def.levels || []).find((l) => l.level === level) || null
  }

  _applyDamage(target, amount, seen, hits, opts = {}) {
    if (!target || seen.has(target)) return 0
    seen.add(target)
    const meta = {
      sourceX: opts.sourcePoint?.x,
      sourceY: opts.sourcePoint?.y,
      source: opts.source,
    }
    const applied = target.takeDamage?.(amount, meta)
    const dealt = applied === false ? 0 : amount
    hits.push({ target, damage: dealt })
    this.lastDamageResult = {
      target: target.id || null,
      type: target.type || null,
      amount,
      dealt,
      blocked: applied === false,
      reason: target.lastBlockReason || '',
      sourcePoint: opts.sourcePoint ? { x: opts.sourcePoint.x, y: opts.sourcePoint.y } : null,
    }
    return dealt
  }

  /**
   * The world point a damage came from. Falls back to the player position so
   * an unknown source is never treated as "not in front".
   */
  _resolveSourcePoint(point) {
    const x = Number(point?.x)
    const y = Number(point?.y)
    if (Number.isFinite(x) && Number.isFinite(y)) return { x, y }
    const player = this.sceneTree?.nodes?.get('player')
    const obj = player?.getPhysicsObject?.()
    if (obj) return { x: obj.x, y: obj.y }
    return null
  }

  _targetsInRadius(target, radius, source) {
    const origin = target?.getPhysicsObject?.()
    if (!origin) return []
    const found = []
    const candidates = source?.enemies
      ? source.enemies
      : this.sceneTree?.findByTag?.('enemy') || []
    for (const candidate of candidates) {
      if (!candidate || candidate === target) continue
      const obj = candidate.getPhysicsObject?.()
      if (!obj) continue
      if (Math.hypot(obj.x - origin.x, obj.y - origin.y) <= radius) found.push(candidate)
    }
    return found
  }
}

export { SKILL_DEFS, PASSIVE_DEFS, MAX_HP_CAP }
