import SkillEffect from './SkillEffect.js'

/**
 * Bloodstain (血痕) — the scar a blood scythe leaves behind.
 *
 * At Lv3 the swing does not stop at the first monster and the path of the
 * swing keeps hurting: the scar is a zone that ticks while it lives.
 */

const STAIN_COLOR = 0x8f2f22

export default class Bloodstain extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(3)
    this._gfx?.setVisible?.(false)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.x = Number(c.x ?? 0)
    this.y = Number(c.y ?? 0)
    this.angle = Number(c.angle ?? 0)
    this.length = Number(c.length ?? 0)
    this.width = Number(c.width ?? 40)
    this.damage = Number(c.damage ?? 0)
    this.tick = Number(c.tick ?? 0.5)
    this.duration = Number(c.duration ?? 3)
    this.build = c.build || null
    this.system = c.system || null
    this.source = c.source || 'blood_scythe'
    this.age = 0
    this.tickTimer = this.tick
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
      this._applyTick()
    }
    this._draw()
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      x: this.x,
      y: this.y,
      angle: this.angle,
      length: this.length,
      width: this.width,
      damage: this.damage,
      age: this.age,
      duration: this.duration,
    }
  }

  // === internals ===

  /** Everything on the scar takes the damage. */
  _applyTick() {
    if (this.damage <= 0) return
    const enemies = this.system?.livingEnemies?.() || []
    for (const enemy of enemies) {
      if (!enemy || enemy.dead) continue
      const obj = enemy.getPhysicsObject?.()
      if (!obj) continue
      if (!this._contains(obj.x, obj.y)) continue
      this.build?.dealDamage?.(enemy, this.damage, {
        sourcePoint: { x: this.x, y: this.y },
        source: this.source,
      })
    }
  }

  /** Is the point on the scar? (a rectangle along the swing path) */
  _contains(x, y) {
    const dx = x - this.x
    const dy = y - this.y
    const along = dx * Math.cos(this.angle) + dy * Math.sin(this.angle)
    if (along < 0 || along > this.length) return false
    const across = Math.abs(-dx * Math.sin(this.angle) + dy * Math.cos(this.angle))
    return across <= this.width / 2
  }

  /** The scar on the ground. */
  _draw() {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const fade = Math.max(0, 1 - this.age / Math.max(0.01, this.duration))
    const half = this.width / 2
    const nx = -Math.sin(this.angle) * half
    const ny = Math.cos(this.angle) * half
    const ex = Math.cos(this.angle) * this.length
    const ey = Math.sin(this.angle) * this.length
    graphics.fillStyle(STAIN_COLOR, 0.3 * fade)
    graphics.fillPoints([
      { x: this.x + nx, y: this.y + ny },
      { x: this.x + ex + nx, y: this.y + ey + ny },
      { x: this.x + ex - nx, y: this.y + ey - ny },
      { x: this.x - nx, y: this.y - ny },
    ], true)
  }
}
