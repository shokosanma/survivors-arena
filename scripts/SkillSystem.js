import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { getSkillImpl, SKILL_IMPLS } from './skillRegistry.js'
import { SkillPool } from './skillPool.js'
import { SkillSynergy } from './skillSynergy.js'
import { tickClock, resetClock, currentFrame } from './skillClock.js'
import { detectPlatform, platformValue } from './platform.js'
import { random } from './random.js'
import * as marks from './skillMarks.js'

/**
 * The skill system.
 *
 * Every active skill owns an independent cooldown timer. A skill only fires
 * when a valid target is inside its search radius; without a target it does
 * not fire and its cooldown does not advance (PRD 2.3 "no target, no
 * release").
 *
 * Auto-aim (PRD 2.3):
 *   - nearest: the closest living enemy to the player; on a tie the enemy that
 *     currently threatens the player wins.
 *   - lowestHp: the living enemy with the lowest HP inside the radius.
 *
 * The behaviour of a skill lives in scripts/skillRegistry.js: this node only
 * owns the cooldowns, the targeting, the effect pool and the cleanup.
 *
 * Damage source convention (plan 5.2): every skill that deals damage calls
 * `BuildState.dealDamage(target, amount, { sourcePoint, source })` with the
 * world origin of the skill as the source point. The target judges its own
 * front arc from that point, so an area skill can be blocked by a shield in
 * front and still land on a shield behind (Edge 2). The returning blade passes
 * the blade position instead, because it orbits around the player.
 */

const MIN_COOLDOWN = 0.8

export default class SkillSystem extends Node {
  async ready() {
    const cfg = await loadJson('config/skills.json')
    this.cfg = cfg.skills || {}
    this.limitsCfg = cfg.limits || {}

    this.build = null
    this.slots = {}
    for (const [id, def] of Object.entries(this.cfg)) {
      this.slots[id] = {
        id,
        label: def.label,
        placeholder: !!def.placeholder,
        level: 0,
        cooldownRemaining: 0,
        cooldownTotal: 0,
        state: 'ready',
        targetId: null,
        casts: 0,
        lastCastFrame: 0,
      }
    }

    this.synergy = new SkillSynergy(cfg.synergies || [])
    this.platform = detectPlatform(this.sceneTree)
    this.pool = new SkillPool(this, this._limitsFor(this.platform))
    // The game clock of the skill system (the marks share it).
    this.elapsed = 0

    this._ready = true
  }

  // === public API ===

  /** The cooldown a skill would use right now (build-aware, floored). */
  cooldownFor(id) {
    const params = this._params(id)
    if (!params) return 0
    const base = params.cooldown ?? 3
    const multiplier = this.build?.cooldownMultiplier ?? 1
    return Math.max(MIN_COOLDOWN, base * multiplier)
  }

  /** Every living enemy, the boss included. */
  livingEnemies() {
    return this.sceneTree.findByTag('enemy').filter((enemy) => enemy && !enemy.dead)
  }

  /** The world position of the player. */
  playerPosition() {
    const obj = this.sceneTree.nodes.get('player')?.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  /** The active effect counts and the caps that apply right now. */
  effectState() {
    return {
      counts: this.pool.counts(),
      limits: { ...this.pool.limits },
      platform: this.platform,
    }
  }

  /** The live synergies and the ones that are still asleep. */
  synergyState() {
    return {
      active: this.synergy.active(),
      inactive: this.synergy.inactive(),
    }
  }

  /**
   * Drop every skill effect (the run ended, Edge 19). After this call no
   * blade, bee, arc or field may damage anything any more.
   */
  clearAll() {
    for (const impl of Object.values(SKILL_IMPLS)) {
      try {
        impl.clear?.(this._contextFor(impl.id))
      } catch (err) {
        console.error('SkillSystem: clear failed', impl.id, err)
      }
    }
    this.pool.clearAll()
    return this.pool.counts()
  }

  /**
   * Reset one slot. An upgrade only makes the upgraded skill ready again
   * (Lead Q4): resetting every cooldown would be a free bypass of the
   * cooldown rule.
   */
  resetSlot(id) {
    const slot = this.slots[id]
    if (!slot) return false
    slot.cooldownRemaining = 0
    slot.cooldownTotal = 0
    slot.state = 'ready'
    slot.targetId = null
    this.onSkillLevelChanged(id)
    return true
  }

  /** Reset every cooldown (used when a run starts or restarts). */
  reset() {
    for (const slot of Object.values(this.slots)) {
      slot.cooldownRemaining = 0
      slot.cooldownTotal = 0
      slot.state = 'ready'
      slot.targetId = null
      slot.casts = 0
      slot.lastCastFrame = 0
    }
    this.clearAll()
    resetClock()
    this.elapsed = 0
  }

  /** A skill changed level: rebuild whatever it keeps alive. */
  onSkillLevelChanged(id) {
    const impl = getSkillImpl(id)
    if (!impl) return false
    const slot = this.slots[id]
    if (!slot) return false
    impl.onLevelChanged?.(this._context(slot))
    impl.ensurePersistent?.(this._context(slot))
    return true
  }

  /** A monster died: the kill driven synergies look at this. */
  onEnemyDeath(enemy, meta) {
    for (const impl of Object.values(SKILL_IMPLS)) {
      try {
        impl.onEnemyDeath?.(enemy, meta, this._contextFor(impl.id))
      } catch (err) {
        console.error('SkillSystem: enemy death hook failed', impl.id, err)
      }
    }
  }

  /**
   * Take seconds off the cooldown of a skill (the kill refund of the swarm).
   * The cooldown never goes below zero.
   */
  reduceCooldown(id, seconds) {
    const slot = this.slots[id]
    if (!slot) return false
    const value = Number(seconds)
    if (!Number.isFinite(value) || value <= 0) return false
    slot.cooldownRemaining = Math.max(0, slot.cooldownRemaining - value)
    return true
  }

  /** Make a skill ready again (the kill refresh of the scythe). */
  refreshCooldown(id) {
    const slot = this.slots[id]
    if (!slot) return false
    slot.cooldownRemaining = 0
    slot.cooldownTotal = 0
    slot.state = 'ready'
    return true
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return
    // Outside of the fight the skills are silent: after the run ended there
    // must be no blade, no bee and no arc left on the field (Edge 19).
    const manager = this.sceneTree.nodes.get('game_manager')
    const sceneState = manager?.getSceneState?.()
    if (sceneState && sceneState !== 'combat') return
    const build = this.sceneTree.nodes.get('build_state')
    if (build) this.build = build
    this.synergy.setBuild(this.build)
    this._syncPlatform()

    // The frame number is what makes "not twice in the same frame" possible.
    tickClock()
    this.elapsed += dt
    marks.advanceMarks(dt)

    for (const slot of Object.values(this.slots)) {
      const level = this.build?.skills?.[slot.id] ?? 0
      slot.level = level
      if (level <= 0) {
        slot.state = 'ready'
        slot.cooldownRemaining = 0
        continue
      }

      const impl = getSkillImpl(slot.id)
      const ctx = this._context(slot, dt)
      const target = impl?.selectTarget ? impl.selectTarget(ctx) : this._findTarget(slot)
      slot.targetId = target?.id ?? null

      // A skill that cannot fire right now does not advance its cooldown.
      const ok = impl?.canCast ? impl.canCast(ctx, target) : !!target
      if (!ok) {
        slot.state = 'noTarget'
        continue
      }

      if (slot.cooldownRemaining > 0) {
        slot.cooldownRemaining = Math.max(0, slot.cooldownRemaining - dt)
        slot.state = 'cooling'
        if (slot.cooldownRemaining > 0) {
          // The early trigger of the frost nova: the player may spend the
          // ready cycle by standing still. It never bypasses the cooldown:
          // the trigger consumes a whole cycle and may only fire once per
          // cycle (Edge 8).
          if (impl?.earlyTrigger?.(ctx) && !slot.earlyTriggerUsed) {
            // The cycle is armed before the cast, so a kill inside the cast
            // (the blood scythe at Lv5) can refresh it and survive.
            slot.cooldownRemaining = this.cooldownFor(slot.id)
            slot.cooldownTotal = slot.cooldownRemaining
            impl.cast(ctx, target)
            slot.casts += 1
            slot.lastCastFrame = currentFrame()
            this.emit('skill_cast', { id: slot.id })
            slot.earlyTriggerUsed = true
          }
          continue
        }
        // A new cycle begins: the early trigger is available again.
        slot.earlyTriggerUsed = false
      }

      slot.state = 'ready'
      // The cooldown is armed before the cast: a kill inside the cast (the
      // blood scythe at Lv5) refreshes it, and the refresh must survive the
      // cast that caused it.
      slot.cooldownRemaining = this.cooldownFor(slot.id)
      slot.cooldownTotal = slot.cooldownRemaining
      if (impl) {
        impl.cast(ctx, target)
        slot.casts += 1
        slot.lastCastFrame = currentFrame()
        this.emit('skill_cast', { id: slot.id })
        // The stationary timer of the early trigger starts over: the player
        // has to stand still again for the next early release.
        slot.stationarySeconds = 0
      }
      slot.state = slot.cooldownRemaining > 0 ? 'cooling' : 'ready'
    }

    // The persistent part of a skill (a field that follows, a scythe that
    // orbits) runs every frame, independently of the cooldown.
    for (const slot of Object.values(this.slots)) {
      const impl = getSkillImpl(slot.id)
      if (!impl) continue
      if ((this.build?.skills?.[slot.id] ?? 0) <= 0) continue
      impl.ensurePersistent?.(this._context(slot, dt))
      impl.update?.(dt, this._context(slot, dt))
    }
  }

  runtimeState() {
    const out = {}
    for (const [id, slot] of Object.entries(this.slots)) {
      out[id] = {
        id,
        level: slot.level,
        state: slot.state,
        cooldownRemaining: slot.cooldownRemaining,
        cooldownTotal: slot.cooldownTotal,
        placeholder: slot.placeholder,
        label: slot.label,
        targetId: slot.targetId,
        casts: slot.casts,
      }
    }
    return out
  }

  // === debug hooks (tests only, never called by the gameplay path) ===

  /** Fire a skill right now (clears the cooldown and casts once). */
  debugCast(id) {
    const slot = this.slots[id]
    if (!slot) return false
    const impl = getSkillImpl(id)
    if (!impl) return false
    const ctx = this._context(slot)
    const target = impl.selectTarget ? impl.selectTarget(ctx) : this._findTarget(slot)
    if (impl.canCast ? !impl.canCast(ctx, target) : !target) return false
    // The cooldown is armed before the cast, so a kill inside the cast can
    // refresh it (the blood scythe at Lv5).
    slot.cooldownRemaining = this.cooldownFor(id)
    slot.cooldownTotal = slot.cooldownRemaining
    impl.cast(ctx, target)
    slot.casts += 1
    this.emit('skill_cast', { id })
    slot.lastCastFrame = currentFrame()
    slot.state = slot.cooldownRemaining > 0 ? 'cooling' : 'ready'
    return true
  }

  /** Set a skill level and rebuild what it keeps alive. */
  debugSetSkillLevel(id, level) {
    const ok = this.build?.setSkill?.(id, level)
    if (!ok) return false
    const slot = this.slots[id]
    if (slot) {
      slot.level = this.build.skills[id] ?? 0
      slot.cooldownRemaining = 0
      slot.cooldownTotal = 0
    }
    this.onSkillLevelChanged(id)
    return true
  }

  /** Drop every effect (Edge 19). */
  debugClearAll() {
    return this.clearAll()
  }

  /** Squeeze the effect pool (Edge 7). */
  debugSetLimits(limits) {
    return this.pool.setLimits(limits)
  }

  /** Force a cooldown value (debug hook, tests only). */
  debugSetCooldown(id, seconds) {
    const slot = this.slots[id]
    if (!slot) return false
    const value = Number(seconds)
    if (!Number.isFinite(value)) return false
    slot.cooldownRemaining = Math.max(0, value)
    return true
  }

  // === internals ===

  /** The context of a skill (never carries the presentation tier). */
  _context(slot, dt = 0) {
    return {
      system: this,
      build: this.build,
      player: this.sceneTree.nodes.get('player'),
      origin: this.playerPosition(),
      params: this._params(slot.id) || {},
      level: slot.level,
      slot,
      dt,
      time: this.elapsed,
      enemies: () => this.livingEnemies(),
      random: () => random(),
      pool: this.pool,
      marks,
      synergy: this.synergy,
    }
  }

  /** A context for a skill id (used by the hooks that have no slot). */
  _contextFor(id) {
    return this._context(this.slots[id] || { id, level: 0 })
  }

  _params(id) {
    const build = this.build || this.sceneTree.nodes.get('build_state')
    return build?.skillParams?.(id) || null
  }

  /** The caps that apply on the current platform. */
  _limitsFor(platform) {
    const table = this.limitsCfg.platform || this.limitsCfg
    return platformValue(table, platform, { projectile: 120, zone: 60, total: 180 })
  }

  /** The platform only changes the caps, never a judgement. */
  _syncPlatform() {
    const platform = detectPlatform(this.sceneTree)
    if (platform === this.platform) return
    this.platform = platform
    this.pool.setLimits(this._limitsFor(platform))
  }

  /**
   * Pick the target for a slot.
   * @param {object} slot
   * @returns {object|null}
   */
  _findTarget(slot) {
    const def = this.cfg[slot.id]
    const params = this._params(slot.id)
    if (!def || !params) return null

    const here = this.playerPosition()
    const radius = def.searchRadius ?? 0
    if (radius <= 0) return null

    const candidates = []
    for (const enemy of this.livingEnemies()) {
      const obj = enemy.getPhysicsObject?.()
      if (!obj) continue
      const dist = Math.hypot(obj.x - here.x, obj.y - here.y)
      if (dist > radius) continue
      candidates.push({ enemy, dist, obj })
    }
    if (candidates.length === 0) return null

    const mode = params.targeting ?? def.targeting ?? 'nearest'
    if (mode === 'lowestHp') {
      candidates.sort((a, b) => (a.enemy.hp ?? 0) - (b.enemy.hp ?? 0))
      return candidates[0].enemy
    }

    // Nearest wins; on a tie the enemy currently threatening the player wins.
    candidates.sort((a, b) => {
      if (Math.abs(a.dist - b.dist) > 0.5) return a.dist - b.dist
      const threat = (this._isThreatening(b.enemy) ? 1 : 0) - (this._isThreatening(a.enemy) ? 1 : 0)
      if (threat !== 0) return threat
      return a.dist - b.dist
    })
    return candidates[0].enemy
  }

  /** True while the enemy is winding up or dashing at the player. */
  _isThreatening(enemy) {
    const state = enemy?.state
    return state === 'windup' || state === 'dash' || state === 'charge'
  }
}
