import { Node } from '../engine/Node.js'

const EPS = 1e-3

/**
 * Area hazard (区域危险).
 *
 * Two shapes share one lifecycle:
 *   - telegraph: the ground marker warns where the hit will land;
 *   - active:    the damage is live;
 *   - dissipate: the marker fades away and the node leaves the field.
 *
 * `circle` is the slam shockwave (a radius around a point). `band` is the
 * sand wall: it starts at an origin and advances along an axis, so it pushes
 * the players ahead of it. The node never touches the arena collision layer;
 * it is a pure damage volume.
 */
export default class EnemyHazard extends Node {
  ready() {
    const config = this.config || {}

    this.shape = config.shape || 'circle'
    this.radius = Number(config.radius ?? 200)
    this.width = Number(config.width ?? 60)
    this.length = Number(config.length ?? 800)
    this.damage = Number(config.damage ?? 0)
    this.telegraphSeconds = Number(config.telegraphSeconds ?? 1)
    this.activeSeconds = Number(config.activeSeconds ?? 1)
    this.pushSpeed = Number(config.pushSpeed ?? 0)
    this.damageSource = config.damageSource || '深渊监工的杀招'

    this.originX = Number(config.originX ?? config.x ?? 0)
    this.originY = Number(config.originY ?? config.y ?? 0)
    const axisX = Number(config.axisX ?? 0)
    const axisY = Number(config.axisY ?? 1)
    const axisLength = Math.hypot(axisX, axisY)
    this.axisX = axisLength > EPS ? axisX / axisLength : 0
    this.axisY = axisLength > EPS ? axisY / axisLength : 1

    this.state = 'telegraph'
    this.stateTimer = this.telegraphSeconds
    this.active = false
    this.resolved = false
    this.head = 0
    this._destroyed = false
    this._graphics = null

    this._createGraphics()
    this._ready = true
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready || this._destroyed) return

    if (this.state === 'telegraph') {
      this.stateTimer -= dt
      if (this.stateTimer <= 0) {
        this.state = 'active'
        this.stateTimer = this.activeSeconds
        this.active = true
      }
    } else if (this.state === 'active') {
      this.stateTimer -= dt
      this.head = Math.min(this.length, this.head + this.pushSpeed * dt)
      this._applyDamage()
      if (this.stateTimer <= 0) {
        this.state = 'dissipate'
        this.stateTimer = 0.25
        this.active = false
      }
    } else if (this.state === 'dissipate') {
      this.stateTimer -= dt
      if (this.stateTimer <= 0) {
        this._remove()
        return
      }
    }

    this._draw()
  }

  runtimeState() {
    return {
      id: this.id,
      shape: this.shape,
      state: this.state,
      active: this.active,
      resolved: this.resolved,
      radius: this.radius,
      width: this.width,
      length: this.length,
      head: this.head,
      damage: this.damage,
      x: this.originX,
      y: this.originY,
    }
  }

  destroy() {
    this._destroyed = true
    this._ready = false
    if (this._graphics) {
      this._graphics.destroy()
      this._graphics = null
    }
  }

  // === internals ===

  _createGraphics() {
    const scene = this.scene
    if (!scene) return
    const graphics = scene.add.graphics()
    graphics.setDepth(2)
    this._graphics = graphics
  }

  /** Is the world point inside the danger volume? */
  contains(x, y) {
    if (this.shape === 'band') {
      const dx = x - this.originX
      const dy = y - this.originY
      const along = dx * this.axisX + dy * this.axisY
      if (along < 0 || along > this.head) return false
      const perp = Math.abs(-dx * this.axisY + dy * this.axisX)
      return perp <= this.width / 2
    }
    return Math.hypot(x - this.originX, y - this.originY) <= this.radius
  }

  /** The damage volume is live: hit the player if it stands inside. */
  _applyDamage() {
    if (!this.damage) return
    const player = this.sceneTree?.nodes?.get('player')
    const obj = player?.getPhysicsObject?.()
    if (!obj) return
    if (!this.contains(obj.x, obj.y)) return
    // The player frames deduplicate the repeats; the hazard keeps hitting
    // while the player stands inside the volume.
    this.resolved = true
    player.takeDamage?.(this.damage, obj.x - this.originX, obj.y - this.originY, this.damageSource, {
      x: this.originX,
      y: this.originY,
    })
  }

  _draw() {
    const graphics = this._graphics
    if (!graphics) return
    graphics.clear()
    const fading = this.state === 'dissipate'
    const alpha = fading ? Math.max(0, this.stateTimer / 0.25) : 1

    if (this.shape === 'band') {
      const half = this.width / 2
      const telegraph = this.state === 'telegraph'
      // The telegraph shows the whole lane, the active phase only the sand
      // that has already travelled.
      const reach = telegraph ? this.length : this.head
      const headX = this.originX + this.axisX * reach
      const headY = this.originY + this.axisY * reach
      const nx = -this.axisY * half
      const ny = this.axisX * half
      graphics.fillStyle(0xc9a26b, (telegraph ? 0.12 : 0.3) * alpha)
      graphics.fillPoints([
        { x: this.originX + nx, y: this.originY + ny },
        { x: headX + nx, y: headY + ny },
        { x: headX - nx, y: headY - ny },
        { x: this.originX - nx, y: this.originY - ny },
      ], true)
      graphics.lineStyle(2, telegraph ? 0xe0a870 : 0xefe0bd, 0.7 * alpha)
      graphics.strokePoints([
        { x: this.originX + nx, y: this.originY + ny },
        { x: headX + nx, y: headY + ny },
        { x: headX - nx, y: headY - ny },
        { x: this.originX - nx, y: this.originY - ny },
      ], true)
      if (!telegraph) {
        graphics.lineStyle(3, 0xefe0bd, 0.9 * alpha)
        graphics.strokeCircle(headX, headY, half)
      }
      return
    }

    // Circle: the telegraph is an outline, the active phase is filled.
    const telegraph = this.state === 'telegraph'
    graphics.fillStyle(0xb8452f, (telegraph ? 0.12 : 0.26) * alpha)
    graphics.fillCircle(this.originX, this.originY, this.radius)
    graphics.lineStyle(3, telegraph ? 0xe0a870 : 0xefe0bd, 0.85 * alpha)
    graphics.strokeCircle(this.originX, this.originY, this.radius)
  }

  _remove() {
    if (this._destroyed) return
    this._destroyed = true
    try {
      this.removeSelf()
    } catch {
      // The node may already be gone.
    }
  }
}
