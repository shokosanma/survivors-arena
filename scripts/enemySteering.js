/**
 * Shared steering helpers for the enemy behaviours.
 *
 * Ordinary JavaScript helpers (not Nodes). Every monster reuses this base so
 * the obstacle whiskers, the stuck detector, the separation force and the
 * knockback sweep exist exactly once (plan 3.0, Edge 22 / 23 / 24).
 *
 * The steering is deliberately simple: no path finding, only a whisker probe
 * plus a reverse fallback, because the arena is a static tile map.
 */
import { random } from './random.js'

const DEG = Math.PI / 180
const EPS = 1e-3

/** Whisker offsets around the desired direction, in degrees. */
const PROBE_OFFSETS = [0, 35, -35, 70, -70]

/** World position of an enemy node. */
export function enemyPosition(enemy) {
  const obj = enemy.getPhysicsObject?.()
  return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
}

/** World position of the player node. */
export function playerPosition(ctx) {
  const obj = ctx?.player?.getPhysicsObject?.()
  return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
}

/** Stop the body of an enemy. */
export function stopEnemy(enemy) {
  enemy.body?.setVelocity?.(0, 0)
}

/** Set the body velocity from a direction and a speed. */
export function setVelocity(enemy, dirX, dirY, speed) {
  enemy.body?.setVelocity?.(dirX * speed, dirY * speed)
}

/**
 * True when the straight path ahead is blocked by the arena.
 *
 * A dash is fast enough to overlap a pillar inside a single frame, and
 * Phaser only reports `body.blocked` once the overlap already happened, so a
 * monster that only trusts `blocked` ends up standing inside the obstacle
 * (Edge 21). This lookahead keeps the body outside.
 */
export function isBlockedAhead(enemy, dirX, dirY, distance) {
  const arena = enemy.sceneTree?.nodes?.get('arena_builder')
  if (!arena?.isBlockedAt) return false
  const obj = enemy.getPhysicsObject?.()
  if (!obj) return false
  const length = Math.hypot(dirX, dirY)
  if (!(length > EPS)) return false
  const radius = enemy.colliderRadius ?? 12
  const ux = dirX / length
  const uy = dirY / length
  const step = 8
  let travelled = 0
  while (travelled < distance) {
    const stepLen = Math.min(step, distance - travelled)
    const nx = obj.x + ux * stepLen
    const ny = obj.y + uy * stepLen
    if (arena.isBlockedAt(nx, ny, radius)) return true
    travelled += stepLen
  }
  return false
}

/**
 * Probe the neighbourhood of the desired direction and return the first
 * walkable direction. Returns null when every whisker is blocked.
 *
 * A monster that already overlaps an obstacle (it walked into the corner of
 * the altar) may not keep pushing straight ahead: the straight whisker is
 * skipped in that case, so the monster slides along the stone instead of
 * pressing its nose into it.
 */
export function probeDirection(enemy, here, desiredX, desiredY, distance) {
  const arena = enemy.sceneTree?.nodes?.get('arena_builder')
  if (!arena?.isBlockedAt) return { x: desiredX, y: desiredY }
  const radius = enemy.colliderRadius ?? 12
  const base = Math.atan2(desiredY, desiredX)
  const overlapping = arena.isBlockedAt(here.x, here.y, radius)
  for (const offset of PROBE_OFFSETS) {
    if (overlapping && offset === 0) continue
    const angle = base + offset * DEG
    const x = Math.cos(angle)
    const y = Math.sin(angle)
    if (!arena.isBlockedAt(here.x + x * distance, here.y + y * distance, radius)) {
      return { x, y }
    }
  }
  return null
}

/**
 * The push away from nearby enemies. Enemies have no physics collision with
 * each other, so this soft force is what keeps a pack from stacking up.
 */
export function separationVector(enemy, radius = 40, weight = 0.35) {
  const list = enemy.sceneTree?.findByTag?.('enemy') || []
  const obj = enemy.getPhysicsObject?.()
  if (!obj) return { x: 0, y: 0 }
  let sx = 0
  let sy = 0
  for (const other of list) {
    if (!other || other === enemy || other.dead) continue
    const otherObj = other.getPhysicsObject?.()
    if (!otherObj) continue
    const dx = obj.x - otherObj.x
    const dy = obj.y - otherObj.y
    const distance = Math.hypot(dx, dy)
    if (distance >= radius || distance < EPS) continue
    const push = (1 - distance / radius) * weight
    sx += (dx / distance) * push
    sy += (dy / distance) * push
  }
  return { x: sx, y: sy }
}

/**
 * Sample a walkable point around the enemy (the last resort of the stuck
 * fallback: teleport out of a deadlock).
 */
export function findFreePoint(enemy, radii = [24, 40, 60], samples = 12) {
  const arena = enemy.sceneTree?.nodes?.get('arena_builder')
  const obj = enemy.getPhysicsObject?.()
  if (!arena?.isBlockedAt || !obj) return null
  const radius = enemy.colliderRadius ?? 12
  for (const r of radii) {
    for (let i = 0; i < samples; i++) {
      const angle = (Math.PI * 2 * i) / samples
      const x = obj.x + Math.cos(angle) * r
      const y = obj.y + Math.sin(angle) * r
      if (!arena.isBlockedAt(x, y, radius)) return { x, y }
    }
  }
  return null
}

/**
 * Steer an enemy toward a world point.
 *
 * The routine owns the whole "do not get stuck" contract:
 *  1. the desired direction is probed with four whiskers;
 *  2. a soft separation force keeps a pack from overlapping;
 *  3. when nothing moved for `stuckSeconds` the enemy reverses away for
 *     `unstickSeconds` (and the behaviour resets its state);
 *  4. when even that fails the enemy is teleported to a sampled free point.
 *
 * @param {Node} enemy
 * @param {number} targetX world x
 * @param {number} targetY world y
 * @param {{speed?:number, dt?:number, probeDistance?:number, separationRadius?:number,
 *          separationWeight?:number, stuckSeconds?:number, stuckDistance?:number,
 *          unstickSeconds?:number, onUnstick?:Function}} [opts]
 * @returns {{x:number,y:number}} the direction the enemy moves in
 */
export function steerToward(enemy, targetX, targetY, opts = {}) {
  const dt = opts.dt ?? 0
  const speed = opts.speed ?? enemy.speed ?? 0
  const obj = enemy.getPhysicsObject?.()
  if (!obj) return { x: 0, y: 0 }

  const here = { x: obj.x, y: obj.y }
  let dx = targetX - here.x
  let dy = targetY - here.y
  let distance = Math.hypot(dx, dy)
  if (distance < EPS) {
    stopEnemy(enemy)
    return { x: 0, y: 0 }
  }
  let ux = dx / distance
  let uy = dy / distance

  const stuck = enemy._stuck || (enemy._stuck = {
    x: here.x, y: here.y, timer: 0, unstick: 0, unstickElapsed: 0, dirX: 0, dirY: 0,
  })

  if (stuck.unstick > 0) {
    // Reverse escape: keep walking away from the deadlock.
    stuck.unstick -= dt
    stuck.unstickElapsed += dt
    ux = stuck.dirX
    uy = stuck.dirY
    if (stuck.unstick <= 0) {
      stuck.unstick = 0
      stuck.unstickElapsed = 0
      stuck.x = here.x
      stuck.y = here.y
      stuck.timer = 0
    }
  } else {
    const probed = probeDirection(enemy, here, ux, uy, opts.probeDistance ?? 40)
    if (probed) {
      ux = probed.x
      uy = probed.y
    } else {
      // Every whisker is blocked: turn around with a random side offset.
      const side = random() < 0.5 ? 1 : -1
      const angle = Math.atan2(uy, ux) + Math.PI + side * 45 * DEG
      ux = Math.cos(angle)
      uy = Math.sin(angle)
    }

    const separation = separationVector(
      enemy,
      opts.separationRadius ?? 40,
      opts.separationWeight ?? 0.35,
    )
    ux += separation.x
    uy += separation.y
    const length = Math.hypot(ux, uy) || 1
    ux /= length
    uy /= length

    // Stuck detector: no real movement for `stuckSeconds` means a deadlock.
    const moved = Math.hypot(here.x - stuck.x, here.y - stuck.y)
    if (moved < (opts.stuckDistance ?? 6)) {
      stuck.timer += dt
      if (stuck.timer >= (opts.stuckSeconds ?? 2.5)) {
        const side = random() < 0.5 ? 1 : -1
        const angle = Math.atan2(uy, ux) + Math.PI + side * 45 * DEG
        stuck.unstick = opts.unstickSeconds ?? 0.8
        stuck.unstickElapsed = 0
        stuck.dirX = Math.cos(angle)
        stuck.dirY = Math.sin(angle)
        stuck.x = here.x
        stuck.y = here.y
        stuck.timer = 0
        ux = stuck.dirX
        uy = stuck.dirY
        opts.onUnstick?.(enemy)
      }
    } else {
      stuck.timer = 0
      stuck.x = here.x
      stuck.y = here.y
    }
  }

  // Last resort: the reverse escape did not free the enemy either.
  if (stuck.unstick > 0 && stuck.unstickElapsed > 2) {
    const free = findFreePoint(enemy)
    if (free) {
      enemy.body?.reset?.(free.x, free.y)
      stuck.unstick = 0
      stuck.unstickElapsed = 0
      stuck.x = free.x
      stuck.y = free.y
      stuck.timer = 0
    }
  }

  setVelocity(enemy, ux, uy, speed)
  return { x: ux, y: uy }
}

/**
 * Move away from a point (the retreat of the summoner and the slinger).
 */
export function steerAway(enemy, fromX, fromY, opts = {}) {
  const obj = enemy.getPhysicsObject?.()
  if (!obj) return { x: 0, y: 0 }
  const dx = obj.x - fromX
  const dy = obj.y - fromY
  const distance = Math.hypot(dx, dy) || 1
  const targetX = obj.x + (dx / distance) * 120
  const targetY = obj.y + (dy / distance) * 120
  return steerToward(enemy, targetX, targetY, opts)
}

/**
 * True when the point is inside a fan (a sector) around a facing vector.
 */
export function inFan(fromX, fromY, facingX, facingY, targetX, targetY, range, halfAngleRad) {
  const dx = targetX - fromX
  const dy = targetY - fromY
  const distance = Math.hypot(dx, dy)
  if (distance > range) return false
  if (distance < EPS) return true
  const dot = (dx / distance) * facingX + (dy / distance) * facingY
  return dot >= Math.cos(halfAngleRad)
}
