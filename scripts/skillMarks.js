/**
 * The status mark system (burn / freeze / slow).
 *
 * This module is the single reader and writer of the marks, so there is
 * never a second source of truth: `enemy.statuses` holds the mark durations
 * (it is the interface the seven monsters and the boss already share), and a
 * weak map holds the slow factors (a slow is an area effect, not a mark).
 *
 * Settlement order for fire on a frozen enemy (Lead D2): thaw first, then
 * the fire damage, then the burn mark. A frozen enemy hit by the field must
 * thaw, otherwise the "thermal shatter" synergy could never trigger.
 *
 * Frozen versus knockback (Lead D1): the freeze wins. A frozen monster does
 * not move; the knockback is expressed as a crack on the ice shell instead of
 * a displacement, so nothing is silently swallowed.
 */

const BURN = 'burn'
const FREEZE = 'freeze'

const BURN_COLOR = 0xff8a3d
const FREEZE_COLOR = 0x9fd8e8
const CRACK_COLOR = 0xffffff

/** enemy -> { burn: object|null, freeze: object|null } */
const visuals = new WeakMap()
/** enemy -> Map<sourceId, {factor, expires}> */
const slows = new WeakMap()
/** How many mark visuals are alive right now (the ghost shell check). */
let visualCount = 0
/** The game clock of the marks (the skill system advances it). */
let gameTime = 0

/**
 * Advance the clock of the marks. The skill system calls this once per
 * frame, so a timed slow expires with the game and not with the wall clock.
 */
export function advanceMarks(dt) {
  gameTime += Number(dt) || 0
  return gameTime
}

/** The current game time of the marks. */
export function marksTime() {
  return gameTime
}

// === reading ===

/** True while the enemy carries a freeze mark. */
export function isFrozen(enemy) {
  return (enemy?.statuses?.[FREEZE] ?? 0) > 0
}

/** True while the enemy carries a burn mark. */
export function isBurning(enemy) {
  return (enemy?.statuses?.[BURN] ?? 0) > 0
}

/** The visible state of the enemy: none / burning / frozen. */
export function statusVisual(enemy) {
  if (isFrozen(enemy)) return 'frozen'
  if (isBurning(enemy)) return 'burning'
  return 'none'
}

/**
 * The speed factor of the enemy: 1 means untouched, 0 means standing still.
 * A frozen enemy is always 0, whatever the areas say.
 */
export function speedFactor(enemy) {
  if (isFrozen(enemy)) return 0
  const sources = slows.get(enemy)
  if (!sources || sources.size === 0) return 1
  let worst = 0
  const now = gameTime
  for (const source of sources.values()) {
    if (source.expires <= now) continue
    worst = Math.max(worst, source.factor)
  }
  return Math.max(0, 1 - worst)
}

// === writing ===

/** Apply the burn mark (refreshes the duration). */
export function applyBurn(enemy, duration) {
  if (!enemy) return false
  const ok = enemy.applyStatus?.(BURN, duration)
  if (ok) ensureVisual(enemy, 'burn')
  return !!ok
}

/** Apply the freeze mark (refreshes the duration). */
export function applyFreeze(enemy, duration) {
  if (!enemy) return false
  const ok = enemy.applyStatus?.(FREEZE, duration)
  if (ok) ensureVisual(enemy, 'freeze')
  return !!ok
}

/**
 * Remove the freeze mark. The ice shell melts, so the player can see that
 * the enemy is free again (Edge 2).
 */
export function thaw(enemy) {
  if (!enemy?.statuses) return false
  if (!isFrozen(enemy)) return false
  delete enemy.statuses[FREEZE]
  removeVisual(enemy, 'freeze')
  return true
}

/**
 * The frozen enemy is pushed: the position does not change, the ice cracks
 * (Lead D1). The counter is observable so a test can assert that the
 * knockback was expressed, not swallowed.
 */
export function crackIce(enemy) {
  if (!enemy) return false
  enemy.statusCracks = (enemy.statusCracks ?? 0) + 1
  const visual = visuals.get(enemy)?.freeze
  if (visual) {
    visual.setStrokeStyle?.(3, CRACK_COLOR, 1)
    const scene = enemy.scene
    if (scene?.tweens?.add) {
      scene.tweens.add({
        targets: visual,
        alpha: 0.55,
        duration: 90,
        yoyo: true,
        onComplete: () => visual.setStrokeStyle?.(3, FREEZE_COLOR, 0.95),
      })
    }
  }
  return true
}

/**
 * Register a slow from an area effect. Several sources may overlap; the
 * strongest one wins. A slow without a duration lasts until its source
 * clears it, a slow with a duration expires on its own.
 */
export function setSlow(enemy, sourceId, factor, duration = 0) {
  if (!enemy) return false
  const value = Number(factor)
  if (!Number.isFinite(value) || value <= 0) return false
  const seconds = Number(duration)
  if (!Number.isFinite(seconds) || seconds < 0) return false
  let sources = slows.get(enemy)
  if (!sources) {
    sources = new Map()
    slows.set(enemy, sources)
  }
  sources.set(sourceId, {
    factor: Math.min(1, value),
    expires: seconds > 0 ? gameTime + seconds : Infinity,
  })
  return true
}

/** Remove one slow source. */
export function clearSlow(enemy, sourceId) {
  const sources = slows.get(enemy)
  if (!sources) return false
  const ok = sources.delete(sourceId)
  if (sources.size === 0) slows.delete(enemy)
  return ok
}

/** Drop every mark and every visual of an enemy (it died or left the field). */
/**
 * Drop every mark, every slow and every visual of an enemy.
 *
 * A monster that dies leaves no ice shell and no frozen state behind
 * (Edge 3). The kill driven synergies read the state from the snapshot that
 * is taken *before* this call, so the order matters: read first, then clear.
 */
export function clearAll(enemy) {
  if (!enemy) return
  clearVisuals(enemy)
  slows.delete(enemy)
  if (enemy.statuses) {
    delete enemy.statuses[BURN]
    delete enemy.statuses[FREEZE]
  }
}

/**
 * The mark state of an enemy at this moment.
 *
 * The death path takes the snapshot first and clears the marks afterwards:
 * the shatter synergy needs to know that the corpse was frozen, while the
 * monster itself must not keep a frozen state (Edge 3).
 */
export function snapshot(enemy) {
  if (!enemy) return { frozen: false, burning: false, freeze: 0, burn: 0 }
  const freeze = Number(enemy.statuses?.[FREEZE] ?? 0)
  const burn = Number(enemy.statuses?.[BURN] ?? 0)
  return {
    frozen: freeze > 0,
    burning: burn > 0,
    freeze,
    burn,
  }
}

/**
 * Drop only the visible marks (the monster died: the ice shell must not
 * stay behind, Edge 3). The mark durations are left alone, so a kill driven
 * synergy can still read them.
 */
export function clearVisuals(enemy) {
  const entry = visuals.get(enemy)
  if (!entry) return
  if (entry.burn) {
    entry.burn.destroy?.()
    visualCount = Math.max(0, visualCount - 1)
  }
  if (entry.freeze) {
    entry.freeze.destroy?.()
    visualCount = Math.max(0, visualCount - 1)
  }
  visuals.delete(enemy)
}

/** How many mark visuals are alive (a dead monster leaves no shell behind). */
export function countVisuals() {
  return visualCount
}

/**
 * Sync the visible marks with the mark state. Called from the enemy update,
 * so the shell follows the monster and disappears with it (Edge 3: no ghost
 * ice shell is left behind).
 */
export function syncVisual(enemy) {
  if (!enemy || enemy.dead) return
  const burning = isBurning(enemy)
  const frozen = isFrozen(enemy)
  if (!burning) removeVisual(enemy, 'burn')
  if (!frozen) removeVisual(enemy, 'freeze')
  if (burning) ensureVisual(enemy, 'burn')
  if (frozen) ensureVisual(enemy, 'freeze')

  const entry = visuals.get(enemy)
  if (!entry) return
  const obj = enemy.getPhysicsObject?.()
  const x = obj?.x ?? 0
  const y = obj?.y ?? 0
  const radius = radiusOf(enemy)
  if (entry.burn) {
    entry.burn.setPosition?.(x, y)
    entry.burn.setRadius?.(radius * 0.85)
    const pulse = 0.5 + 0.18 * Math.sin((enemy._markClock ??= 0) * 9)
    entry.burn.setAlpha?.(pulse)
  }
  if (entry.freeze) {
    entry.freeze.setPosition?.(x, y)
    entry.freeze.setRadius?.(radius + 6)
  }
}

/** Advance the mark animation clock (called from the enemy update). */
export function tickMarks(enemy, dt) {
  if (!enemy) return
  enemy._markClock = (enemy._markClock ?? 0) + (Number(dt) || 0)
}

// === internals ===

function radiusOf(enemy) {
  const radius = enemy.colliderRadius ?? enemy.contactRadius ?? 12
  return Number.isFinite(radius) && radius > 0 ? radius : 12
}

function ensureVisual(enemy, kind) {
  if (!enemy?.scene?.add) return null
  let entry = visuals.get(enemy)
  if (!entry) {
    entry = { burn: null, freeze: null }
    visuals.set(enemy, entry)
  }
  if (entry[kind]) return entry[kind]

  const obj = enemy.getPhysicsObject?.()
  const x = obj?.x ?? 0
  const y = obj?.y ?? 0
  const radius = radiusOf(enemy)
  if (kind === 'burn') {
    const circle = enemy.scene.add.circle(x, y, radius * 0.85, BURN_COLOR, 0.55)
    circle.setDepth(24)
    entry.burn = circle
    visualCount += 1
  } else {
    const circle = enemy.scene.add.circle(x, y, radius + 6, FREEZE_COLOR, 0.16)
    circle.setStrokeStyle(3, FREEZE_COLOR, 0.95)
    circle.setDepth(27)
    entry.freeze = circle
    visualCount += 1
  }
  return entry[kind]
}

function removeVisual(enemy, kind) {
  const entry = visuals.get(enemy)
  if (!entry || !entry[kind]) return
  entry[kind].destroy?.()
  entry[kind] = null
  visualCount = Math.max(0, visualCount - 1)
}

export { BURN, FREEZE }
