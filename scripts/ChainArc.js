import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'

/**
 * Chain lightning arc (链式闪电的雷弧).
 *
 * The arc is the visible proof of which monsters the chain holds: the player
 * reads the build off the screen (PRD 2.3). At Lv5 the arc stays alive for
 * a couple of seconds and hurts everything on it every tick.
 */

const ARC_COLOR = 0xbdf0ff
const ARC_EDGE = 0xffffff

export default class ChainArc extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(27)
    this._gfx?.setVisible?.(false)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.x1 = Number(c.x1 ?? 0)
    this.y1 = Number(c.y1 ?? 0)
    this.x2 = Number(c.x2 ?? 0)
    this.y2 = Number(c.y2 ?? 0)
    this.damage = Number(c.damage ?? 4)
    this.tick = Number(c.tick ?? 0.5)
    this.duration = Number(c.duration ?? 2.5)
    this.width = Number(c.width ?? 6)
    this.age = 0
    this.tickTimer = this.tick
    this.tickCount = 0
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
    if (this.age >= this.duration) {
      this.deactivate()
      return
    }
    this.tickTimer -= dt
    if (this.tickTimer <= 0) {
      this.tickTimer += this.tick
      this.tickCount += 1
      this._applyTick()
    }
    this._draw()
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      x1: this.x1,
      y1: this.y1,
      x2: this.x2,
      y2: this.y2,
      damage: this.damage,
      tickCount: this.tickCount,
      age: this.age,
      duration: this.duration,
    }
  }

  // === internals ===

  /** Everything on the arc takes the shock damage. */
  _applyTick() {
    const system = this.config.system
    const build = this.config.build
    const enemies = system?.livingEnemies?.() || []
    for (const enemy of enemies) {
      if (!enemy || enemy.dead) continue
      const obj = enemy.getPhysicsObject?.()
      if (!obj) continue
      const reach = this.width + (enemy.contactRadius ?? 12)
      if (this._distanceToSegment(obj.x, obj.y) > reach) continue
      build?.dealDamage?.(enemy, this.damage, {
        sourcePoint: { x: this.x1, y: this.y1 },
        source: 'chain_lightning',
      })
    }
  }

  /** The distance of a point to the arc segment. */
  _distanceToSegment(px, py) {
    const dx = this.x2 - this.x1
    const dy = this.y2 - this.y1
    const lengthSquared = dx * dx + dy * dy
    if (lengthSquared <= 0) return Math.hypot(px - this.x1, py - this.y1)
    let t = ((px - this.x1) * dx + (py - this.y1) * dy) / lengthSquared
    t = Math.max(0, Math.min(1, t))
    return Math.hypot(px - (this.x1 + dx * t), py - (this.y1 + dy * t))
  }

  /** Draw the arc between the two chained monsters. */
  _draw() {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const fade = Math.max(0, 1 - this.age / this.duration)
    graphics.lineStyle(this.width, ARC_COLOR, 0.85 * fade)
    graphics.lineBetween(this.x1, this.y1, this.x2, this.y2)
    graphics.lineStyle(this.width * 0.4, ARC_EDGE, 0.9 * fade)
    graphics.lineBetween(this.x1, this.y1, this.x2, this.y2)
    // The end caps are glow. The width of the arc itself is the hit
    // reach, so it never follows the tier.
    graphics.fillStyle(ARC_COLOR, 0.5 * fade)
    graphics.fillCircle(this.x1, this.y1, glowWidth(this, this.width * 0.8))
    graphics.fillCircle(this.x2, this.y2, glowWidth(this, this.width * 0.8))
  }
}
