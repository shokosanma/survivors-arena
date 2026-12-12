import { Node } from '../engine/Node.js'

/**
 * 受击方位指示 — the direction the damage came from.
 *
 * When the player is hit, the screen flashes red and the camera shakes
 * already; what is missing is the **azimuth** of the source (GDD: 玩家受击).
 * This node draws a short lived arrow on the player that points at the
 * source.
 *
 * Rules (prd section 2):
 *   - the arrow points at the source, never at the far side of the screen;
 *   - it lasts at most 0.8s (0.7s here, so it never outlives the invulnerability
 *     window of `config/player.json → hurtInvuln`);
 *   - a second hit refreshes the arrow instead of stacking a new one;
 *   - a hit without a direction (no source point, zero vector) only flashes
 *     on the player, it never shows a random direction;
 *   - it never pauses the game and never blocks the input.
 */

const LIFETIME = 0.7
const FADE = 0.25
const OFFSET = 34        // distance of the arrow head from the player
const LENGTH = 20        // length of the arrow
const HALF_WIDTH = 7     // half width of the arrow head
const COLOR = 0xd8603c
const EPS = 1e-3

export default class DamageDirectionIndicator extends Node {
  ready() {
    this._graphics = this.scene?.add?.graphics?.() || null
    this._graphics?.setDepth?.(31)
    this._visible = false
    this._dir = { x: 0, y: 0 }
    this._angle = null
    this._remaining = 0
    this._hitCount = 0
    this._flashOnly = false
    this._ready = true
  }

  // === public API ===

  /**
   * Show the direction of the damage source.
   * @param {{x:number,y:number}|null} sourcePoint the world position of the
   *   source; when it is missing the direction falls back to the negated
   *   knockback vector.
   * @param {number} dirX the knockback vector x (source -> player)
   * @param {number} dirY the knockback vector y
   */
  showDirection(sourcePoint, dirX = 0, dirY = 0) {
    if (!this._ready) return false

    let dx = 0
    let dy = 0
    const sx = Number(sourcePoint?.x)
    const sy = Number(sourcePoint?.y)
    if (Number.isFinite(sx) && Number.isFinite(sy)) {
      const player = this.sceneTree?.nodes?.get('player')
      const obj = player?.getPhysicsObject?.()
      dx = sx - (obj?.x ?? 0)
      dy = sy - (obj?.y ?? 0)
    } else {
      // The fallback follows prd 2.2: the knockback vector points from the
      // source to the player, so the indicator uses its opposite.
      dx = -Number(dirX || 0)
      dy = -Number(dirY || 0)
    }

    const length = Math.hypot(dx, dy)
    if (length > EPS) {
      this._dir = { x: dx / length, y: dy / length }
      this._angle = Math.atan2(this._dir.y, this._dir.x)
      this._flashOnly = false
    } else {
      this._dir = { x: 0, y: 0 }
      this._angle = null
      this._flashOnly = true
    }

    this._remaining = LIFETIME
    this._hitCount += 1
    this._visible = true
    this._draw()
    return true
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return
    if (!this._visible) return
    this._remaining = Math.max(0, this._remaining - dt)
    if (this._remaining <= 0) {
      this._visible = false
      this._graphics?.clear?.()
      return
    }
    this._draw()
  }

  runtimeState() {
    return {
      visible: this._visible,
      dirX: this._dir.x,
      dirY: this._dir.y,
      angle: this._angle,
      remaining: this._remaining,
      hitCount: this._hitCount,
      flashOnly: this._flashOnly,
    }
  }

  destroy() {
    this._ready = false
    this._graphics?.destroy?.()
    this._graphics = null
  }

  // === internals ===

  /** The arrow follows the player: a knockback must not leave it behind. */
  _playerPosition() {
    const player = this.sceneTree?.nodes?.get('player')
    const obj = player?.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  _draw() {
    const graphics = this._graphics
    if (!graphics) return
    graphics.clear()

    const alpha = Math.min(1, this._remaining / FADE)
    const center = this._playerPosition()

    if (this._flashOnly) {
      // No direction to show: the player only flashes once.
      graphics.lineStyle(3, COLOR, 0.8 * alpha)
      graphics.strokeCircle(center.x, center.y, 22)
      return
    }

    const dir = this._dir
    const tipX = center.x + dir.x * OFFSET
    const tipY = center.y + dir.y * OFFSET
    const baseX = center.x + dir.x * (OFFSET - LENGTH)
    const baseY = center.y + dir.y * (OFFSET - LENGTH)
    const perpX = -dir.y * HALF_WIDTH
    const perpY = dir.x * HALF_WIDTH

    // A filled arrow head plus a short tail: the shape reads as a direction.
    graphics.fillStyle(COLOR, 0.9 * alpha)
    graphics.fillTriangle(
      tipX, tipY,
      baseX + perpX, baseY + perpY,
      baseX - perpX, baseY - perpY,
    )
    graphics.lineStyle(3, COLOR, 0.75 * alpha)
    graphics.lineBetween(
      center.x + dir.x * 8,
      center.y + dir.y * 8,
      baseX,
      baseY,
    )
  }
}
