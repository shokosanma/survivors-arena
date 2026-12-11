import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'
import { isFrozen, thaw, applyBurn, setSlow, clearSlow } from './skillMarks.js'

/**
 * Scorching field (灼热领域).
 *
 * Two shapes share the script:
 *   - `field`: the burning ground. Lv1 leaves it where it was cast, Lv2 and
 *     up follow the player. When the player stops, the field lingers for a
 *     moment and then fades out; if the player moves again during the
 *     linger, the field follows again (Edge 6).
 *   - `ember`: the leftover ground of Lv3. It does not follow, it does not
 *     apply the burn mark and it hurts less.
 *
 * The follow is an interpolation towards the player, never a jump, so a dash
 * does not leave a teleporting field behind (Edge 5).
 *
 * Fire on a frozen monster (Lead D2): thaw first, then the fire damage, then
 * the burn mark. The thermal shatter bonus is applied to that hit.
 */

const FIELD_COLOR = 0xe07a2a
const FIELD_EDGE = 0xffb066
const PILLAR_COLOR = 0xffd27a

export default class ScorchField extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(3)
    this._gfx?.setVisible?.(false)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.mode = c.mode || 'field'
    this.radius = Number(c.radius ?? 120)
    this.duration = Number(c.duration ?? 3)
    this.tick = Number(c.tick ?? 0.5)
    this.damage = Number(c.damage ?? 3)
    this.burnDuration = Number(c.burnDuration ?? 2)
    this.follows = !!c.follows
    this.followSpeedThreshold = Number(c.followSpeedThreshold ?? 40)
    this.followLerp = Number(c.followLerp ?? 12)
    this.lingerSeconds = Number(c.lingerSeconds ?? 0.6)
    this.slow = Number(c.slow ?? 0)
    this.pull = !!c.pull
    this.pillarRadius = Number(c.pillarRadius ?? 60)
    this.pullPerTick = Number(c.pullPerTick ?? 90)
    this.stackBonusPerLayer = Number(c.stackBonusPerLayer ?? 0.5)
    this.emberDuration = Number(c.emberDuration ?? 0)
    this.emberDamage = Number(c.emberDamage ?? 0)
    this.emberTick = Number(c.emberTick ?? 0.5)
    this.x = Number(c.x ?? 0)
    this.y = Number(c.y ?? 0)
    this.following = false
    this.lingerTimer = 0
    this.activeTime = 0
    this.tickTimer = this.tick
    this.tickCount = 0
    // The player position of the last frame: the field follows while the
    // player actually moves.
    this._lastPlayerX = Number(c.x ?? 0)
    this._lastPlayerY = Number(c.y ?? 0)
    // The slow is registered per instance, so the field can drop its own
    // source when it ends without touching the other areas.
    this._slowSource = `scorching_field:${this.id}`
  }

  activate(config) {
    super.activate(config)
    this._gfx?.setVisible?.(true)
  }

  deactivate() {
    this._clearSlows()
    super.deactivate()
    this._gfx?.setVisible?.(false)
  }

  // === lifecycle ===

  updateEffect(dt) {
    if (this.mode === 'ember') {
      this._updateEmber(dt)
      return
    }
    this._updateField(dt)
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      mode: this.mode,
      x: this.x,
      y: this.y,
      radius: this.radius,
      following: this.following,
      damage: this.damage,
      tickCount: this.tickCount,
      activeTime: this.activeTime,
    }
  }

  // === internals ===

  /** The burning ground. */
  _updateField(dt) {
    const playerObj = this.config.player?.getPhysicsObject?.()
    let moving = false
    if (playerObj) {
      // The player counts as moving when it still has speed (walking into a
      // wall keeps the speed) or when it actually changed position (a dash
      // or a knockback moves it further than the frame suggests).
      const velocity = playerObj.body?.velocity
      const velocitySpeed = Math.hypot(velocity?.x ?? 0, velocity?.y ?? 0)
      const dx = playerObj.x - this._lastPlayerX
      const dy = playerObj.y - this._lastPlayerY
      const movedSpeed = Math.hypot(dx, dy) / Math.max(0.001, dt)
      this._lastPlayerX = playerObj.x
      this._lastPlayerY = playerObj.y
      moving = Math.max(velocitySpeed, movedSpeed) > this.followSpeedThreshold
    }

    if (this.follows) {
      if (moving) {
        this.following = true
        this.lingerTimer = 0
        // The field slides towards the player; it never teleports.
        const k = Math.min(1, this.followLerp * dt)
        this.x += ((playerObj?.x ?? this.x) - this.x) * k
        this.y += ((playerObj?.y ?? this.y) - this.y) * k
        this.activeTime += dt
      } else {
        if (this.following) {
          this.following = false
          this.lingerTimer = 0
        }
        this.lingerTimer += dt
        if (this.lingerTimer >= this.lingerSeconds) {
          this._expire()
          return
        }
      }
    } else {
      this.activeTime += dt
    }

    if (this.activeTime >= this.duration) {
      this._expire()
      return
    }

    this._tickField(dt)
    this._draw()
  }

  /** The leftover ground (Lv3). */
  _updateEmber(dt) {
    this.activeTime += dt
    if (this.activeTime >= this.duration) {
      this.deactivate()
      return
    }
    this._tickField(dt)
    this._draw()
  }

  /** One damage tick of the area. */
  _tickField(dt) {
    this.tickTimer -= dt
    if (this.tickTimer > 0) return
    this.tickTimer += this.tick
    this.tickCount += 1

    const system = this.config.system
    const build = this.config.build
    const synergy = system?.synergy
    const center = { x: this.x, y: this.y }
    const enemies = system?.livingEnemies?.() || []

    // The fire pillar stacks the damage of everything inside it.
    let layers = 1
    if (this.pull) {
      let inside = 0
      for (const enemy of enemies) {
        if (!enemy || enemy.dead) continue
        if (this._distance(enemy, center) <= this.pillarRadius) inside += 1
      }
      layers = Math.max(1, inside)
    }
    const stackMultiplier = 1 + this.stackBonusPerLayer * (layers - 1)

    for (const enemy of enemies) {
      if (!enemy || enemy.dead) continue
      if (this._distance(enemy, center) > this.radius) continue

      if (this.pull && this._distance(enemy, center) <= this.pillarRadius) {
        const staked = synergy?.isActive?.('pillar_stake') && isFrozen(enemy)
        if (!staked) this._pull(enemy, center)
      }

      // A frozen monster thaws first, then the fire damage settles, then
      // the burn mark is applied (Lead D2).
      const wasFrozen = isFrozen(enemy)
      let multiplier = 1
      if (wasFrozen) {
        thaw(enemy)
        multiplier = synergy?.bonus?.('thermal_shatter', 1) ?? 1
      }

      const amount = this.damage * multiplier * stackMultiplier
      build?.dealDamage?.(enemy, amount, {
        sourcePoint: { x: center.x, y: center.y },
        source: 'scorching_field',
      })

      if (this.mode === 'field') {
        applyBurn(enemy, this.burnDuration)
        if (this.slow > 0) setSlow(enemy, this._slowSource, this.slow)
      }
    }
  }

  /** The field is over: it may leave the leftover ground behind. */
  _expire() {
    const ember = this.emberDuration > 0
      ? {
        x: this.x,
        y: this.y,
        mode: 'ember',
        radius: this.radius,
        duration: this.emberDuration,
        tick: this.emberTick,
        damage: this.emberDamage,
        burnDuration: 0,
        follows: false,
        slow: 0,
        pull: false,
        system: this.config.system,
        pool: this.config.pool,
        build: this.config.build,
        player: this.config.player,
      }
      : null
    this.deactivate()
    if (ember) this.config.pool?.acquire?.('entities/scorch_field.node.json', 'zone', ember)
  }

  /** Drag a monster towards the centre of the fire pillar. */
  _pull(enemy, center) {
    const obj = enemy.getPhysicsObject?.()
    if (!obj) return
    const dx = center.x - obj.x
    const dy = center.y - obj.y
    const distance = Math.hypot(dx, dy)
    if (distance < 1) return
    const ux = dx / distance
    const uy = dy / distance
    const arena = this.sceneTree?.nodes?.get('arena_builder')
    const radius = enemy.colliderRadius ?? 12
    const steps = 4
    const step = this.pullPerTick / steps
    let x = obj.x
    let y = obj.y
    for (let i = 0; i < steps; i++) {
      const nx = x + ux * step
      const ny = y + uy * step
      if (arena?.isBlockedAt?.(nx, ny, radius)) break
      x = nx
      y = ny
    }
    enemy.body?.reset?.(x, y)
  }

  _distance(enemy, center) {
    const obj = enemy.getPhysicsObject?.()
    if (!obj) return Infinity
    return Math.hypot(obj.x - center.x, obj.y - center.y)
  }

  /** Drop the slow this field applied to the monsters. */
  _clearSlows() {
    if (!this.slow) return
    const enemies = this.config.system?.livingEnemies?.() || []
    for (const enemy of enemies) clearSlow(enemy, this._slowSource)
  }

  /** Draw the burning ground. */
  _draw() {
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    const alpha = this.mode === 'ember' ? 0.16 : 0.24
    graphics.fillStyle(FIELD_COLOR, alpha)
    graphics.fillCircle(this.x, this.y, this.radius)
    graphics.lineStyle(glowWidth(this, 2), FIELD_EDGE, 0.7)
    graphics.strokeCircle(this.x, this.y, this.radius)
    if (this.pull) {
      graphics.fillStyle(PILLAR_COLOR, 0.18)
      graphics.fillCircle(this.x, this.y, this.pillarRadius)
      graphics.lineStyle(glowWidth(this, 3), PILLAR_COLOR, 0.85)
      graphics.strokeCircle(this.x, this.y, this.pillarRadius)
    }
  }
}
