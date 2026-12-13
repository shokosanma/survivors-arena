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

const DEFAULT_LIFETIME = 0.7
const DEFAULT_FADE = 0.25
const DEFAULT_OFFSET = 34        // distance of the arrow head from the player
const DEFAULT_LENGTH = 20        // length of the arrow
const DEFAULT_HALF_WIDTH = 7     // half width of the arrow head
const DEFAULT_COLOR = 0xd8603c
const EPS = 1e-3

/** A config value that is a number, or the default. */
function numberOf(value, fallback) {
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}

export default class DamageDirectionIndicator extends Node {
  ready() {
    this._graphics = this.scene?.add?.graphics?.() || null
    this._graphics?.setDepth?.(31)
    // The look is tuned in the scene node config, the defaults are the
    // fallback for a node without a config.
    const config = this.config || {}
    this._lifetime = numberOf(config.lifetime, DEFAULT_LIFETIME)
    this._fade = numberOf(config.fade, DEFAULT_FADE)
    this._offset = numberOf(config.offset, DEFAULT_OFFSET)
    this._length = numberOf(config.length, DEFAULT_LENGTH)
    this._halfWidth = numberOf(config.halfWidth, DEFAULT_HALF_WIDTH)
    this._color = numberOf(config.color, DEFAULT_COLOR)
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

    this._remaining = this._lifetime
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

    const alpha = this._fade > 0 ? Math.min(1, this._remaining / this._fade) : 1
    const center = this._playerPosition()

    if (this._flashOnly) {
      // No direction to show: the player only flashes once.
      graphics.lineStyle(3, this._color, 0.8 * alpha)
      graphics.strokeCircle(center.x, center.y, 22)
      return
    }

    const dir = this._dir
    const tipX = center.x + dir.x * this._offset
    const tipY = center.y + dir.y * this._offset
    const baseX = center.x + dir.x * (this._offset - this._length)
    const baseY = center.y + dir.y * (this._offset - this._length)
    const perpX = -dir.y * this._halfWidth
    const perpY = dir.x * this._halfWidth

    // A filled arrow head plus a short tail: the shape reads as a direction.
    graphics.fillStyle(this._color, 0.9 * alpha)
    graphics.fillTriangle(
      tipX, tipY,
      baseX + perpX, baseY + perpY,
      baseX - perpX, baseY - perpY,
    )
    graphics.lineStyle(3, this._color, 0.75 * alpha)
    graphics.lineBetween(
      center.x + dir.x * 8,
      center.y + dir.y * 8,
      baseX,
      baseY,
    )
  }
}
