/**
 * The skill behaviour registry.
 *
 * Every active skill is a plain object with the same shape; the skill system
 * dispatches to it instead of branching on the skill id (plan 3.2).
 *
 *   selectTarget(ctx)            the primary target (optional)
 *   canCast(ctx, target)         may the skill fire right now (optional)
 *   cast(ctx, target)            the one-shot action
 *   update(dt, ctx)              the per-frame work of a persistent skill
 *   ensurePersistent(ctx)        build what the skill keeps alive (optional)
 *   earlyTrigger(ctx)            may the skill fire early (optional)
 *   onEnemyDeath(enemy, meta)    a monster died (optional)
 *   clear(ctx)                   drop everything the skill owns (optional)
 *
 * The context never carries the presentation tier: the presentation channel
 * is scripts/skillFx.js and nothing else (Edge 17).
 *
 * Every number of a skill comes from config/skills.json. A parameter that the
 * configuration does not provide is a configuration bug and is reported, not
 * papered over with a default in the script (hard rule: the numbers live in
 * the configuration).
 */

import { isFrozen, isBurning } from './skillMarks.js'

const BLADE_TEMPLATE = 'entities/blade.node.json'
const ARC_TEMPLATE = 'entities/chain_arc.node.json'
const FIELD_TEMPLATE = 'entities/scorch_field.node.json'
const STINGER_TEMPLATE = 'entities/stinger.node.json'
const NOVA_TEMPLATE = 'entities/nova_ring.node.json'
const SCYTHE_TEMPLATE = 'entities/scythe.node.json'
const STAIN_TEMPLATE = 'entities/bloodstain.node.json'

const DEG = Math.PI / 180

/** The distance between two world points. */
function dist(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

/** True when the enemy carries a mark the chain lightning prefers. */
function isMarked(enemy) {
  return isFrozen(enemy) || isBurning(enemy)
}

/**
 * The parameters of a skill must come from the configuration.
 *
 * @param {object} params the level parameters of the skill
 * @param {string[]} keys the parameters the skill needs
 * @param {string} skillId the skill (for the error message)
 * @returns {object|null} the parameters, or null when one is missing
 */
function readParams(params, keys, skillId) {
  const out = {}
  for (const key of keys) {
    const value = params?.[key]
    if (value === undefined || value === null) {
      console.error(`SkillSystem: the skill "${skillId}" is missing the parameter "${key}"`)
      return null
    }
    out[key] = value
  }
  return out
}

// === 回旋刃 (returning blades) ===

const BLADE_KEYS = [
  'damage', 'hitRadius', 'bladeCount', 'orbitRadius', 'orbitTurns',
  'orbitSecondsPerTurn', 'orbitDuration', 'mode', 'maxHitsPerBlade',
  'bladeSpeed', 'flySeconds', 'targetHits', 'trailDamage', 'trailTick',
  'trailRadius', 'trailMaxPoints', 'returnDamage',
]

export const returningBlades = {
  id: 'returning_blades',

  async cast(ctx) {
    const params = readParams(ctx.params, BLADE_KEYS, 'returning_blades')
    if (!params) return
    // The frozen blade synergy: the blades cut a frozen monster harder.
    const frozenMultiplier = ctx.synergy.bonus('frozen_blade', 1)
    const count = Math.max(1, params.bladeCount)
    const radius = params.orbitRadius
    for (let i = 0; i < count; i++) {
      const angle = (Math.PI * 2 * i) / count
      // Every blade of a cast starts at its own angle, otherwise they would
      // travel along the same path.
      await ctx.pool.acquire(BLADE_TEMPLATE, 'projectile', {
        x: ctx.origin.x + Math.cos(angle) * radius,
        y: ctx.origin.y + Math.sin(angle) * radius,
        angle,
        damage: params.damage,
        returnDamage: params.returnDamage,
        hitRadius: params.hitRadius,
        orbitRadius: radius,
        orbitTurns: params.orbitTurns,
        orbitSecondsPerTurn: params.orbitSecondsPerTurn,
        orbitDuration: params.orbitDuration,
        mode: params.mode,
        maxHitsPerBlade: params.maxHitsPerBlade,
        bladeSpeed: params.bladeSpeed,
        flySeconds: params.flySeconds,
        targetHits: params.targetHits,
        trailDamage: params.trailDamage,
        trailTick: params.trailTick,
        trailRadius: params.trailRadius,
        trailMaxPoints: params.trailMaxPoints,
        frozenMultiplier,
        bladeIndex: i,
        bladeCount: count,
      })
    }
  },
}

// === 链式闪电 (chain lightning) ===

const CHAIN_KEYS = [
  'damage', 'chainCount', 'decay', 'chainRange', 'preferMarked',
  'arcDamage', 'arcTick', 'arcDuration', 'arcWidth',
]

export const chainLightning = {
  id: 'chain_lightning',

  cast(ctx, target) {
    if (!target) return
    const params = readParams(ctx.params, CHAIN_KEYS, 'chain_lightning')
    if (!params) return
    const base = params.damage
    const decay = params.decay
    // The ember chain synergy: the lightning jumps farther to a burning
    // monster. The bonus belongs to the burning target, not to every hop.
    const emberBonus = ctx.synergy.bonus('ember_chain', 0)
    const preferMarked = params.preferMarked
    // The swarm chain synergy: one more bounce.
    const hops = params.chainCount + ctx.synergy.bonus('swarm_chain', 0)

    const hit = new Set()
    const points = [ctx.origin]
    let current = target
    let damage = base

    for (let hop = 0; hop <= hops && current; hop++) {
      const previous = points[points.length - 1]
      const here = enemyPosition(current)
      this._damage(ctx, current, damage, previous)
      this._flash(ctx, previous, here)
      hit.add(current.id)
      points.push(here)
      damage *= decay

      // The next link is searched from the last hit point (plan 4.2: the
      // candidates are the ones within the chain range of the previous jump
      // point), the damage is judged from the point before it.
      const next = this._nextTarget(ctx, here, hit, params.chainRange, preferMarked, emberBonus)
      if (!next) break
      current = next
    }

    // Lv5: the chain leaves a live arc between the chained monsters.
    if (params.arcDamage > 0) {
      for (let i = 1; i < points.length; i++) {
        ctx.pool.acquire(ARC_TEMPLATE, 'zone', {
          system: ctx.system,
          build: ctx.build,
          x1: points[i - 1].x,
          y1: points[i - 1].y,
          x2: points[i].x,
          y2: points[i].y,
          damage: params.arcDamage,
          tick: params.arcTick,
          duration: params.arcDuration,
          width: params.arcWidth,
          source: 'chain_lightning',
        })
      }
    }
  },

  /**
   * The next monster of the chain: never one that was already hit, always
   * inside the chain range. A marked monster wins when the skill forces it
   * (Lv4) or when the distances are equal (Lv1 - Lv3).
   *
   * The ember chain synergy widens the reach of a burning monster only: the
   * lightning jumps farther into the fire.
   * @private
   */
  _nextTarget(ctx, from, hit, range, preferMarked, emberBonus = 0) {
    const candidates = []
    for (const enemy of ctx.enemies()) {
      if (!enemy || enemy.dead || hit.has(enemy.id)) continue
      const here = enemyPosition(enemy)
      const distance = dist(from, here)
      const reach = range + (emberBonus > 0 && isBurning(enemy) ? emberBonus : 0)
      if (distance > reach) continue
      candidates.push({ enemy, distance, marked: isMarked(enemy) })
    }
    if (candidates.length === 0) return null

    if (preferMarked === 'force') {
      const marked = candidates.filter((row) => row.marked)
      const pool = marked.length > 0 ? marked : candidates
      pool.sort((a, b) => a.distance - b.distance)
      return pool[0].enemy
    }

    candidates.sort((a, b) => {
      if (Math.abs(a.distance - b.distance) > 0.5) return a.distance - b.distance
      if (a.marked !== b.marked) return a.marked ? -1 : 1
      return a.distance - b.distance
    })
    return candidates[0].enemy
  },

  /** One hop of damage. */
  _damage(ctx, enemy, amount, from) {
    if (!enemy || enemy.dead) return
    ctx.build?.dealDamage?.(enemy, amount, {
      sourcePoint: { x: from.x, y: from.y },
      source: 'chain_lightning',
    })
  },

  /** The short bright line between two chained monsters. */
  _flash(ctx, from, to) {
    const scene = ctx.system?.scene
    if (!scene?.add?.line) return
    const line = scene.add.line(from.x, from.y, 0, 0, to.x - from.x, to.y - from.y, 0xbdf0ff, 0.95)
    line.setDepth(27)
    scene.tweens?.add?.({
      targets: line,
      alpha: 0,
      duration: 250,
      onComplete: () => line.destroy(),
    })
  },
}

// === 灼热领域 (scorching field) ===

const FIELD_KEYS = [
  'radius', 'duration', 'tick', 'damage', 'burnDuration', 'follows',
  'followSpeedThreshold', 'followLerp', 'lingerSeconds', 'slow', 'pull',
  'pillarRadius', 'pullPerTick', 'stackBonusPerLayer', 'emberDuration',
  'emberDamage', 'emberTick',
]

export const scorchingField = {
  id: 'scorching_field',

  /**
   * A centre skill: it fires when an enemy stands inside the field radius
   * (Lead Q3). Without an enemy inside, it does not fire and the cooldown
   * does not advance.
   */
  canCast(ctx) {
    const radius = ctx.params.radius
    if (radius === undefined) return false
    for (const enemy of ctx.enemies()) {
      if (!enemy || enemy.dead) continue
      if (dist(enemyPosition(enemy), ctx.origin) <= radius) return true
    }
    return false
  },

  async cast(ctx) {
    const params = readParams(ctx.params, FIELD_KEYS, 'scorching_field')
    if (!params) return
    await ctx.pool.acquire(FIELD_TEMPLATE, 'zone', {
      x: ctx.origin.x,
      y: ctx.origin.y,
      skillId: 'scorching_field',
      system: ctx.system,
      pool: ctx.pool,
      build: ctx.build,
      player: ctx.player,
      params: { ...params },
      mode: 'field',
      radius: params.radius,
      duration: params.duration,
      tick: params.tick,
      damage: params.damage,
      burnDuration: params.burnDuration,
      follows: params.follows,
      followSpeedThreshold: params.followSpeedThreshold,
      followLerp: params.followLerp,
      lingerSeconds: params.lingerSeconds,
      slow: params.slow,
      pull: params.pull,
      pillarRadius: params.pillarRadius,
      pullPerTick: params.pullPerTick,
      stackBonusPerLayer: params.stackBonusPerLayer,
      emberDuration: params.emberDuration,
      emberDamage: params.emberDamage,
      emberTick: params.emberTick,
    })
  },
}

// === 追猎蜂群 (stinger swarm) ===

const STINGER_KEYS = [
  'damage', 'swarmCount', 'blastRadius', 'blastDamageRatio', 'beeSpeed',
  'hitCooldown', 'spreadDegrees', 'targeting', 'killRefund', 'splitCount',
  'splitDamage', 'splitDepth', 'splitSpeedMultiplier', 'beeRadius',
]

export const stingerSwarm = {
  id: 'stinger_swarm',

  cast(ctx, target) {
    const params = readParams(ctx.params, STINGER_KEYS, 'stinger_swarm')
    if (!params || !target) return
    const count = Math.max(1, params.swarmCount)
    // The hit ledger is shared by the bees of one round: it is what keeps a
    // round of bees from settling several hits on the same monster in the
    // same moment (Lv3).
    const hitLedger = new Map()
    for (let i = 0; i < count; i++) {
      // Every bee gets its own lane, so they no longer share one path.
      const laneOffset = (i - (count - 1) / 2) * params.spreadDegrees
      ctx.pool.acquire(STINGER_TEMPLATE, 'projectile', {
        x: ctx.origin.x,
        y: ctx.origin.y,
        targetId: target.id,
        damage: params.damage,
        speed: params.beeSpeed,
        generation: 0,
        splitCount: params.splitCount,
        splitDepth: params.splitDepth,
        splitDamage: params.splitDamage,
        splitSpeedMultiplier: params.splitSpeedMultiplier,
        blastRadius: params.blastRadius,
        blastDamageRatio: params.blastDamageRatio,
        hitCooldown: params.hitCooldown,
        beeRadius: params.beeRadius,
        laneOffset,
        hitLedger,
        build: ctx.build,
        system: ctx.system,
        pool: ctx.pool,
        source: 'stinger_swarm',
      })
    }
  },

  /**
   * Lv4: every kill of the swarm gives a part of the cooldown back.
   */
  onEnemyDeath(enemy, meta, ctx) {
    const params = ctx.params
    const refund = Number(params?.killRefund ?? 0)
    if (!(refund > 0)) return
    if (meta?.lastDamageSource !== 'stinger_swarm') return
    ctx.system?.reduceCooldown?.('stinger_swarm', refund)
  },
}

// === 冰封新星 (frost nova) ===

const NOVA_KEYS = [
  'radius', 'outerRadius', 'damage', 'outerDamage', 'knockback',
  'outerKnockback', 'slow', 'slowDuration', 'freeze', 'expandSeconds',
  'shatter', 'shatterRadius', 'stationaryTrigger', 'stationarySpeedThreshold',
]

export const frostNova = {
  id: 'frost_nova',

  /**
   * A centre skill: it fires when an enemy stands inside the radius
   * (Lead Q3).
   */
  canCast(ctx) {
    const radius = ctx.params.radius
    if (radius === undefined) return false
    for (const enemy of ctx.enemies()) {
      if (!enemy || enemy.dead) continue
      if (dist(enemyPosition(enemy), ctx.origin) <= radius) return true
    }
    return false
  },

  cast(ctx) {
    const params = readParams(ctx.params, NOVA_KEYS, 'frost_nova')
    if (!params) return
    ctx.pool.acquire(NOVA_TEMPLATE, 'projectile', {
      x: ctx.origin.x,
      y: ctx.origin.y,
      radius: params.radius,
      outerRadius: params.outerRadius,
      damage: params.damage,
      outerDamage: params.outerDamage,
      knockback: params.knockback,
      outerKnockback: params.outerKnockback,
      slow: params.slow,
      slowDuration: params.slowDuration,
      freeze: params.freeze,
      expandSeconds: params.expandSeconds,
      build: ctx.build,
      system: ctx.system,
      source: 'frost_nova',
    })
  },

  /**
   * Lv5: the player may spend the ready cycle by standing still.
   *
   * The trigger never bypasses the cooldown: it only fires while the skill
   * is cooling, it consumes a whole cycle and it may fire once per cycle
   * (Edge 8).
   */
  earlyTrigger(ctx) {
    const trigger = Number(ctx.params?.stationaryTrigger ?? 0)
    if (!(trigger > 0)) return false
    const threshold = Number(ctx.params?.stationarySpeedThreshold ?? 0)
    const velocity = ctx.player?.getPhysicsObject?.()?.body?.velocity
    const speed = Math.hypot(velocity?.x ?? 0, velocity?.y ?? 0)
    const slot = ctx.slot
    if (speed > threshold) {
      slot.stationarySeconds = 0
      return false
    }
    slot.stationarySeconds = (slot.stationarySeconds ?? 0) + ctx.dt
    return slot.stationarySeconds >= trigger
  },

  /**
   * Lv4: a frozen corpse bursts into shards.
   *
   * The state of the corpse is read from the snapshot of the death event, so
   * the monster itself may already be free of its marks (Edge 3).
   */
  onEnemyDeath(enemy, meta, ctx) {
    const params = ctx.params
    const shatter = Number(params?.shatter ?? 0)
    if (!(shatter > 0)) return
    if (!meta?.statuses?.frozen) return
    const radius = Number(params?.shatterRadius ?? 0)
    // The corpse is removed right after its death, so the place of the burst
    // travels with the event.
    const here = meta?.position || enemyPosition(enemy)
    for (const other of ctx.enemies()) {
      if (!other || other.dead || other.id === enemy.id) continue
      const position = enemyPosition(other)
      if (dist(position, here) > radius) continue
      ctx.build?.dealDamage?.(other, shatter, {
        sourcePoint: { x: here.x, y: here.y },
        source: 'frost_nova',
      })
    }
    this._shards(ctx, here, radius)
  },

  /** The visible burst of the shards. */
  _shards(ctx, here, radius) {
    const scene = ctx.system?.scene
    if (!scene?.add?.circle) return
    const burst = scene.add.circle(here.x, here.y, radius, 0xbfe6f5, 0.3)
    burst.setStrokeStyle(3, 0xffffff, 0.9)
    burst.setDepth(28)
    scene.tweens?.add?.({
      targets: burst,
      alpha: 0,
      scale: 0.6,
      duration: 260,
      onComplete: () => burst.destroy(),
    })
  },
}

// === 血镰 (blood scythe) ===

const SCYTHE_KEYS = [
  'damage', 'range', 'arcDegrees', 'pierce', 'mode', 'bloodstain',
  'bloodstainDuration', 'bloodstainTick', 'bloodstainWidth', 'orbit',
  'orbitCount', 'orbitRadius', 'orbitDamage', 'orbitTick', 'killRefresh',
  'swingSeconds',
]

export const bloodScythe = {
  id: 'blood_scythe',

  /**
   * The scythe aims at the nearest monster and never fires without one
   * (PRD Edge 12).
   */
  canCast(ctx, target) {
    return !!target
  },

  cast(ctx, target) {
    const params = readParams(ctx.params, SCYTHE_KEYS, 'blood_scythe')
    if (!params || !target) return
    // At Lv4 the two scythes that live at the player's side replace the
    // timed swing (Lead Q1: Lv5 keeps both).
    if (params.mode === 'orbit') return

    const here = ctx.origin
    const there = enemyPosition(target)
    const angle = Math.atan2(there.y - here.y, there.x - here.x)
    const half = (params.arcDegrees / 2) * DEG

    // The fan in front of the player; the closest monsters come first and
    // the swing stops after `pierce` of them.
    const candidates = []
    for (const enemy of ctx.enemies()) {
      if (!enemy || enemy.dead) continue
      const position = enemyPosition(enemy)
      const dx = position.x - here.x
      const dy = position.y - here.y
      const distance = Math.hypot(dx, dy)
      if (distance > params.range) continue
      let diff = Math.abs(Math.atan2(dy, dx) - angle) % (Math.PI * 2)
      if (diff > Math.PI) diff = Math.PI * 2 - diff
      if (diff > half) continue
      candidates.push({ enemy, distance })
    }
    candidates.sort((a, b) => a.distance - b.distance)
    const hits = candidates.slice(0, Math.max(1, params.pierce))
    for (const hit of hits) {
      ctx.build?.dealDamage?.(hit.enemy, params.damage, {
        sourcePoint: { x: here.x, y: here.y },
        source: 'blood_scythe',
      })
    }

    // Lv3: the path of the swing keeps hurting.
    if (params.bloodstain > 0) {
      ctx.pool.acquire(STAIN_TEMPLATE, 'zone', {
        x: here.x,
        y: here.y,
        angle,
        length: params.range,
        width: params.bloodstainWidth,
        damage: params.bloodstain,
        tick: params.bloodstainTick,
        duration: params.bloodstainDuration,
        build: ctx.build,
        system: ctx.system,
        source: 'blood_scythe',
      })
    }

    // The red arc of the swing.
    ctx.pool.acquire(SCYTHE_TEMPLATE, 'projectile', {
      mode: 'swing',
      x: here.x,
      y: here.y,
      angle,
      arcDegrees: params.arcDegrees,
      range: params.range,
      swingSeconds: params.swingSeconds,
      build: ctx.build,
      system: ctx.system,
      source: 'blood_scythe',
    })
  },

  /**
   * The two scythes that live at the player's side from Lv4 on.
   *
   * They are not bound to the timed cooldown: their judgement runs on their
   * own clock (Edge 11).
   */
  ensurePersistent(ctx) {
    const params = ctx.params
    const wanted = params?.orbit ? Math.max(0, Number(params.orbitCount) || 0) : 0
    const slot = ctx.slot
    if (slot.orbitLevel === ctx.level && slot.orbitRequested === wanted) return

    this._dropOrbit(slot)
    slot.orbitLevel = ctx.level
    slot.orbitRequested = wanted
    if (wanted <= 0) return

    for (let i = 0; i < wanted; i++) {
      ctx.pool.acquire(SCYTHE_TEMPLATE, 'zone', {
        mode: 'orbit',
        x: ctx.origin.x,
        y: ctx.origin.y,
        angle: 0,
        arcDegrees: params.arcDegrees,
        range: params.orbitRadius,
        orbitRadius: params.orbitRadius,
        orbitIndex: i,
        orbitCount: wanted,
        orbitTick: params.orbitTick,
        orbitDamage: params.orbitDamage,
        build: ctx.build,
        system: ctx.system,
        source: 'blood_scythe',
      }).then((node) => {
        if (node) slot.orbitInstances.push(node)
      })
    }
  },

  /** The scythes leave the field with the skill. */
  clear(ctx) {
    this._dropOrbit(ctx.slot)
  },

  /**
   * Lv5: a kill refreshes the scythe. The swarm refund synergy also lives
   * here: a scythe kill gives the swarm its cooldown back.
   */
  onEnemyDeath(enemy, meta, ctx) {
    const params = ctx.params
    if (meta?.lastDamageSource !== 'blood_scythe') return
    if (params?.killRefresh) ctx.system?.refreshCooldown?.('blood_scythe')
    const refund = ctx.synergy?.bonus?.('swarm_scythe_refund', 0)
    if (refund > 0) ctx.system?.reduceCooldown?.('stinger_swarm', refund)
  },

  /** Drop the scythes that live at the player's side. */
  _dropOrbit(slot) {
    const instances = slot?.orbitInstances || []
    for (const node of instances) node?.deactivate?.()
    if (slot) {
      slot.orbitInstances = []
      slot.orbitRequested = 0
      slot.orbitLevel = -1
    }
  },
}

// === registry ===

/** The implemented skills, keyed by their id. */
export const SKILL_IMPLS = {
  returning_blades: returningBlades,
  chain_lightning: chainLightning,
  scorching_field: scorchingField,
  stinger_swarm: stingerSwarm,
  frost_nova: frostNova,
  blood_scythe: bloodScythe,
}

/** The behaviour module of a skill, or null when it is still a placeholder. */
export function getSkillImpl(id) {
  return SKILL_IMPLS[id] || null
}

/** The world position of an enemy node. */
export function enemyPosition(enemy) {
  const obj = enemy?.getPhysicsObject?.()
  return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
}
