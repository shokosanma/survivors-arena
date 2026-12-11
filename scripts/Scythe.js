import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'

/**
 * Blood scythe (血镰).
 *
 * Two shapes share the script:
 *   - `swing`: the red arc of a timed swing. The damage of the swing is
 *     settled by the skill itself, the node only draws the arc;
 *   - `orbit`: one of the two scythes that live at the player's side from
 *     Lv4 on. Every `orbitTick` it judges the monsters in its half of the
 *     circle. That judgement never touches the timed cooldown (Edge 11).
 */

const SCYTHE_COLOR = 0xb8452f
const SCYTHE_EDGE = 0xff8a6a
const ORBIT_COLOR = 0xd95a4a

export default class Scythe extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(29)
    this._gfx?.setVisible?.(false)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.mode = c.mode || 'swing'
    this.x = Number(c.x ?? 0)
    this.y = Number(c.y ?? 0)
    this.angle = Number(c.angle ?? 0)
    this.arcDegrees = Number(c.arcDegrees ?? 180)
    this.range = Number(c.range ?? 150)
    this.swingSeconds = Number(c.swingSeconds ?? 0.3)
    this.orbitRadius = Number(c.orbitRadius ?? 90)
    this.orbitIndex = Number(c.orbitIndex ?? 0)
    this.orbitCount = Number(c.orbitCount ?? 2)
    this.orbitTick = Number(c.orbitTick ?? 1)
    this.orbitDamage = Number(c.orbitDamage ?? 0)
    this.build = c.build || null
    this.system = c.system || null
    this.source = c.source || 'blood_scythe'
    this.age = 0
    this.orbitAngle = this.angle
    this.tickTimer = this.orbitTick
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
    if (this.mode === 'orbit') {
      this._updateOrbit(dt)
      return
    }
    if (this.age >= this.swingSeconds) this.deactivate()
    else this._drawSwing()
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      mode: this.mode,
      x: this.x,
      y: this.y,
      angle: this.angle,
      orbitAngle: this.orbitAngle,
      swingCount: this.swingCount ?? 0,
      orbitTick: this.tickTimer,
    }
  }

  // === internals ===

  /** The scythe that lives at the player's side. */
  _updateOrbit(dt) {
    const player = this.system?.playerPosition?.() || { x: this.x, y: this.y }
    this.x = player.x
    this.y = player.y
    // The scythes are opposite each other, so together they cover the circle.
    const step = (Math.PI * 2 * dt) / Math.max(0.5, this.orbitTick) * 0.35
    this.orbitAngle = (this.orbitAngle ?? 0) + step
    const angle = this.orbitAngle + (Math.PI * 2 * this.orbitIndex) / Math.max(1, this.orbitCount)

    this.tickTimer -= dt
    if (this.tickTimer <= 0) {
      this.tickTimer += this.orbitTick
      this._judge(angle)
      this.swingCount = (this.swingCount ?? 0) + 1
    }
    this._drawOrbit(angle)
  }

  /**
   * The judgement of one orbiting scythe: the monsters in its half of the
   * circle, at the orbit radius.
   */
  _judge(angle) {
    if (this.orbitDamage <= 0) return
    const enemies = this.system?.livingEnemies?.() || []
    const half = (this.arcDegrees / 2) * (Math.PI / 180)
    for (const enemy of enemies) {
      if (!enemy || enemy.dead) continue
      const obj = enemy.getPhysicsObject?.()
      if (!obj) continue
      const dx = obj.x - this.x
      const dy = obj.y - this.y
      const distance = Math.hypot(dx, dy)
      if (distance > this.range + (enemy.contactRadius ?? 12)) continue
      let diff = Math.abs(Math.atan2(dy, dx) - angle) % (Math.PI * 2)
      if (diff > Math.PI) diff = Math.PI * 2 - diff
      if (diff > half) continue
      this.build?.dealDamage?.(enemy, this.orbitDamage, {
        sourcePoint: { x: this.x, y: this.y },
        source: this.source,
      })
    }
  }

  /** The red arc of a timed swing. */
  _drawSwing() {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const fade = Math.max(0, 1 - this.age / Math.max(0.01, this.swingSeconds))
    const half = (this.arcDegrees / 2) * (Math.PI / 180)
    const points = [{ x: this.x, y: this.y }]
    const segments = 12
    for (let i = 0; i <= segments; i++) {
      const a = this.angle - half + (2 * half * i) / segments
      points.push({ x: this.x + Math.cos(a) * this.range, y: this.y + Math.sin(a) * this.range })
    }
    // The wide stroke is the glow around the swing: it follows the tier,
    // the bright core does not (the shape of the hit has to stay readable
    // on every tier).
    graphics.lineStyle(glowWidth(this, 14), SCYTHE_COLOR, 0.55 * fade)
    graphics.strokePoints(points, false, false)
    graphics.lineStyle(4, SCYTHE_EDGE, 0.9 * fade)
    graphics.strokePoints(points, false, false)
  }

  /** The scythe that orbits the player. */
  _drawOrbit(angle) {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const x = this.x + Math.cos(angle) * this.orbitRadius
    const y = this.y + Math.sin(angle) * this.orbitRadius
    graphics.lineStyle(glowWidth(this, 3), ORBIT_COLOR, 0.75)
    graphics.strokeCircle(x, y, 12)
    graphics.fillStyle(ORBIT_COLOR, 0.5)
    graphics.fillCircle(x, y, 5)
  }
}
