import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'
import { applyFreeze, setSlow } from './skillMarks.js'

/**
 * Frost nova (冰封新星) — the expanding shock wave.
 *
 * The wave leaves the player and expands outwards. It is a snapshot, not a
 * zone: it never follows the player (PRD 2.6).
 *
 * Every monster is judged once, when the wave front sweeps over it:
 *   - inside the inner radius: the full damage plus the knockback, and the
 *     freeze at Lv3 and up;
 *   - in the outer ring: the lower damage plus the slow.
 *
 * A frozen monster does not move (Lead D1): the knockback cracks the ice
 * instead of pushing it.
 */

const FROST_COLOR = 0xbfe6f5
const RING_COLOR = 0xffffff

export default class NovaRing extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(4)
    this._gfx?.setVisible?.(false)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.x = Number(c.x ?? 0)
    this.y = Number(c.y ?? 0)
    this.radius = Number(c.radius ?? 0)
    this.outerRadius = Number(c.outerRadius ?? 0)
    this.damage = Number(c.damage ?? 0)
    this.outerDamage = Number(c.outerDamage ?? 0)
    this.knockback = Number(c.knockback ?? 0)
    this.outerKnockback = Number(c.outerKnockback ?? 0)
    this.slow = Number(c.slow ?? 0)
    this.slowDuration = Number(c.slowDuration ?? 0)
    this.freeze = Number(c.freeze ?? 0)
    this.expandSeconds = Number(c.expandSeconds ?? 0)
    this.build = c.build || null
    this.system = c.system || null
    this.source = c.source || 'frost_nova'
    this.age = 0
    this.currentRadius = 0
    this._judged = new Set()
  }

  activate(config) {
    super.activate(config)
    this._gfx?.setVisible?.(true)
  }

  deactivate() {
    super.deactivate()
    this._gfx?.setVisible?.(false)
  }

  // === lifecycle ===

  updateEffect(dt) {
    this.age += dt
    const reach = this.outerRadius > 0 ? this.outerRadius : this.radius
    const progress = this.expandSeconds > 0
      ? Math.min(1, this.age / this.expandSeconds)
      : 1
    this.currentRadius = reach * progress

    this._judge()

    this._draw()
    if (progress >= 1 && this.age > this.expandSeconds + 0.05) this.deactivate()
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      x: this.x,
      y: this.y,
      radius: this.radius,
      outerRadius: this.outerRadius,
      currentRadius: this.currentRadius,
      damage: this.damage,
      freeze: this.freeze,
    }
  }

  // === internals ===

  /** Every monster the wave front reached is judged once. */
  _judge() {
    const enemies = this.system?.livingEnemies?.() || []
    for (const enemy of enemies) {
      if (!enemy || enemy.dead) continue
      if (this._judged.has(enemy.id)) continue
      const obj = enemy.getPhysicsObject?.()
      if (!obj) continue
      const dx = obj.x - this.x
      const dy = obj.y - this.y
      const distance = Math.hypot(dx, dy)
      if (distance > this.currentRadius) continue
      this._judged.add(enemy.id)

      if (distance <= this.radius) {
        this._innerHit(enemy, dx, dy, distance)
      } else {
        this._outerHit(enemy)
      }
    }
  }

  /** The inner ring: the full damage, the knockback and the freeze. */
  _innerHit(enemy, dx, dy, distance) {
    if (this.damage > 0) {
      this.build?.dealDamage?.(enemy, this.damage, {
        sourcePoint: { x: this.x, y: this.y },
        source: this.source,
      })
    }
    if (this.knockback > 0 && distance > 0) {
      const length = Math.hypot(dx, dy) || 1
      // A frozen monster does not move: applyKnockback turns the push into
      // a crack on the ice (Lead D1).
      enemy.applyKnockback?.(dx / length, dy / length, this.knockback)
    }
    if (this.freeze > 0) applyFreeze(enemy, this.freeze)
  }

  /** The outer ring: the lower damage and the slow. */
  _outerHit(enemy) {
    if (this.outerDamage > 0) {
      this.build?.dealDamage?.(enemy, this.outerDamage, {
        sourcePoint: { x: this.x, y: this.y },
        source: this.source,
      })
    }
    if (this.slow > 0) setSlow(enemy, this.source, this.slow, this.slowDuration)
  }

  /** The expanding ring and the frost it leaves on the ground. */
  _draw() {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const fade = Math.max(0, 1 - this.age / Math.max(0.01, this.expandSeconds))
    // The rings are glow, the radius of the wave is not: the player has
    // to read where the wave is on every tier.
    graphics.lineStyle(glowWidth(this, 5), FROST_COLOR, 0.85 * fade)
    graphics.strokeCircle(this.x, this.y, Math.max(1, this.currentRadius))
    if (this.outerRadius > this.radius) {
      graphics.lineStyle(glowWidth(this, 2), FROST_COLOR, 0.45 * fade)
      graphics.strokeCircle(this.x, this.y, Math.max(1, this.outerRadius * fade))
    }
    graphics.fillStyle(RING_COLOR, 0.12 * fade)
    graphics.fillCircle(this.x, this.y, Math.max(1, this.currentRadius))
  }
}
