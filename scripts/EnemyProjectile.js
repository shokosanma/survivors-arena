import { Node } from '../engine/Node.js'

const EPS = 1e-3

/**
 * Enemy projectile (抛物线石弹).
 *
 * The rock is a visual-only node: it never joins a physics collision layer, so
 * arena geometry cannot stop it (Edge 20 - obstacles block a charger's dash,
 * but they must not block a slinger's arc).
 *
 * The landing warning circle appears at the same moment the rock leaves the
 * slinger's hand, so the circle is visible for exactly the flight time.
 */
export default class EnemyProjectile extends Node {
  ready() {
    const config = this.config || {}
    const visual = this.getVisualObject()
    const obj = visual || this.gameObject

    this.startX = Number(config.startX ?? config.x ?? 0)
    this.startY = Number(config.startY ?? config.y ?? 0)
    this.targetX = Number(config.targetX ?? this.startX)
    this.targetY = Number(config.targetY ?? this.startY)
    this.flightSeconds = Number(config.flightSeconds ?? 0.6)
    this.damage = Number(config.damage ?? 10)
    this.impactRadius = Number(config.impactRadius ?? 28)
    this.apexHeight = Number(config.apexHeight ?? 90)
    this.damageSource = config.damageSource || '投石手的石弹'

    this.state = 'fly'
    this.elapsed = 0
    this.resolved = false
    this._destroyed = false
    this._warning = null

    this._createWarning()
    this._place(0)
    this._ready = true
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready || this._destroyed) return
    this.elapsed += dt
    const t = this.flightSeconds > 0 ? Math.min(1, this.elapsed / this.flightSeconds) : 1
    this._place(t)
    if (t >= 1) {
      this._resolve()
      return
    }
    if (this.elapsed > this.flightSeconds + 0.5) this._remove()
  }

  runtimeState() {
    const obj = this.getVisualObject() || this.gameObject
    return {
      id: this.id,
      state: this.state,
      x: obj?.x ?? 0,
      y: obj?.y ?? 0,
      targetX: this.targetX,
      targetY: this.targetY,
      damage: this.damage,
      impactRadius: this.impactRadius,
      flightSeconds: this.flightSeconds,
      resolved: this.resolved,
      age: this.elapsed,
    }
  }

  destroy() {
    this._destroyed = true
    this._ready = false
    if (this._warning) {
      this._warning.destroy()
      this._warning = null
    }
  }

  // === internals ===

  /** The landing marker on the ground. */
  _createWarning() {
    const scene = this.scene
    if (!scene) return
    const circle = scene.add.circle(this.targetX, this.targetY, this.impactRadius, 0x1a0f08, 0.22)
    circle.setStrokeStyle(2, 0xd8b57e, 0.85)
    circle.setDepth(2)
    this._warning = circle
  }

  /** Interpolate the ground position and lift the rock along the arc. */
  _place(t) {
    const obj = this.getVisualObject() || this.gameObject
    if (!obj) return
    const x = this.startX + (this.targetX - this.startX) * t
    const y = this.startY + (this.targetY - this.startY) * t
    const height = this.apexHeight * 4 * t * (1 - t)
    obj.setPosition?.(x, y - height)
  }

  /** One-shot landing check. */
  _resolve() {
    if (this.resolved) return
    this.resolved = true
    this.state = 'resolved'
    const player = this.sceneTree?.nodes?.get('player')
    const playerObj = player?.getPhysicsObject?.()
    if (playerObj && this.damage > 0) {
      const dx = playerObj.x - this.targetX
      const dy = playerObj.y - this.targetY
      if (Math.hypot(dx, dy) <= this.impactRadius + (player.contactRadius ?? 0)) {
        // The damage lands on the landing marker, so the source of the hit
        // is the landing point - the same point the knockback vector is
        // measured from (`dx` is `player - target`).
        player.takeDamage?.(this.damage, dx, dy, this.damageSource, {
          x: this.targetX,
          y: this.targetY,
        })
      }
    }
    this.emit('projectile_resolved', { projectile: this })
    this._remove()
  }

  _remove() {
    if (this._destroyed) return
    this._destroyed = true
    if (this._warning) {
      this._warning.destroy()
      this._warning = null
    }
    try {
      this.removeSelf()
    } catch {
      // The node may already be gone.
    }
  }
}
