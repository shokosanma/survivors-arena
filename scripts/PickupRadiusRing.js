import { Node } from '../engine/Node.js'

/**
 * 拾取范围圆环 — the visible edge of the pickup radius.
 *
 * The player must be able to see how wide the pickup range is, otherwise the
 * benefit of 拾荒直觉 cannot be perceived (GDD: 拾取范围边界).
 *
 * The ring is a **read out**, never a rule:
 *   - the radius is read from `build_state.pickupRadius`, the very number the
 *     experience orbs use for their magnet range (scripts/XpOrb.js);
 *   - the node has no physics body and registers no collider, so it can not
 *     change any judgement.
 *
 * It lives on the ground layer (depth 1): below the danger telegraphs (2),
 * the monsters (25), the skill effects (27-29) and the player (30).
 */

const DEFAULT_MIN_RADIUS = 40      // below this the edge is not readable (prd 1.2)
const DEFAULT_COLOR = 0xd8b57e
const DEFAULT_TICK_COUNT = 16
const DEFAULT_TICK_LENGTH = 7

/** A config value that is a number, or the default. */
function numberOf(value, fallback) {
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}

export default class PickupRadiusRing extends Node {
  ready() {
    this._graphics = this.scene?.add?.graphics?.() || null
    this._graphics?.setDepth?.(1)
    // The look is tuned in the scene node config, the defaults are the
    // fallback for a node without a config.
    const config = this.config || {}
    this._minRadius = numberOf(config.minRadius, DEFAULT_MIN_RADIUS)
    this._color = numberOf(config.color, DEFAULT_COLOR)
    this._tickCount = numberOf(config.tickCount, DEFAULT_TICK_COUNT)
    this._tickLength = numberOf(config.tickLength, DEFAULT_TICK_LENGTH)
    this._radius = 0
    this._visible = false
    this._x = 0
    this._y = 0
    this._ready = true
  }

  // === lifecycle ===

  update() {
    if (!this._ready) return

    const manager = this.sceneTree?.nodes?.get('game_manager')
    const state = manager?.getSceneState?.()
    const build = this.sceneTree?.nodes?.get('build_state')
    const player = this.sceneTree?.nodes?.get('player')
    const obj = player?.getPhysicsObject?.()
    const radius = Number(build?.pickupRadius)

    // The ring belongs to the run (prd 1.1: it shows while the battle runs).
    if (state !== 'combat' || !obj || !Number.isFinite(radius) || radius <= this._minRadius) {
      this._hide()
      return
    }

    this._radius = radius
    this._x = obj.x
    this._y = obj.y
    this._visible = true
    this._draw(radius, obj.x, obj.y)
  }

  runtimeState() {
    return {
      visible: this._visible,
      radius: this._radius,
      x: this._x,
      y: this._y,
    }
  }

  destroy() {
    this._ready = false
    this._graphics?.destroy?.()
    this._graphics = null
  }

  // === internals ===

  _hide() {
    if (!this._visible && this._radius === 0) {
      this._graphics?.clear?.()
      return
    }
    this._radius = 0
    this._visible = false
    this._graphics?.clear?.()
  }

  /**
   * A warm sand coloured outline with short measuring ticks: a range circle
   * on the sand, never a solid block.
   */
  _draw(radius, x, y) {
    const graphics = this._graphics
    if (!graphics) return
    graphics.clear()
    graphics.lineStyle(2, this._color, 0.5)
    graphics.strokeCircle(x, y, radius)
    graphics.lineStyle(2, this._color, 0.75)
    for (let i = 0; i < this._tickCount; i++) {
      const angle = (Math.PI * 2 * i) / this._tickCount
      const cos = Math.cos(angle)
      const sin = Math.sin(angle)
      graphics.lineBetween(
        x + cos * radius,
        y + sin * radius,
        x + cos * (radius - this._tickLength),
        y + sin * (radius - this._tickLength),
      )
    }
  }
}
