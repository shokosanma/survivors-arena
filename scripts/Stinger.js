import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'
import { random } from './random.js'

/**
 * Stinger (追猎蜂群) — the tracking bee.
 *
 * A bee leaves the player, homes on its target and bursts on contact. The
 * burst is pure presentation: the PRD gives the damage of the bee itself and
 * no damage for the blast (Lead Q5).
 *
 * Lv3 fans the bees out so they no longer share one lane, and gives them a
 * hit cooldown on the same monster so a round of bees cannot settle several
 * hits on one target in the same moment.
 *
 * Lv5 splits a bee on contact. Every bee carries its own generation, so the
 * split depth is bounded and the number of bees converges (Edge 10).
 */

const BEE_COLOR = 0xffd66b
const TRAIL_POINTS = 8

export default class Stinger extends SkillEffect {
  ready() {
    super.ready()
    this._gfx = this.scene?.add?.graphics?.() || null
    this._gfx?.setDepth?.(28)
    this._gfx?.setVisible?.(false)
    this.getVisualObject()?.setDepth?.(28)
  }

  // === pool protocol ===

  resetState() {
    const c = this.config || {}
    this.x = Number(c.x ?? 0)
    this.y = Number(c.y ?? 0)
    this.targetId = c.targetId ?? null
    this.damage = Number(c.damage ?? 0)
    this.speed = Number(c.speed ?? 0)
    this.generation = Number(c.generation ?? 0)
    this.splitCount = Number(c.splitCount ?? 0)
    this.splitDepth = Number(c.splitDepth ?? 0)
    this.splitDamage = Number(c.splitDamage ?? 0)
    this.splitSpeedMultiplier = Number(c.splitSpeedMultiplier ?? 1)
    this.blastRadius = Number(c.blastRadius ?? 0)
    this.blastDamageRatio = Number(c.blastDamageRatio ?? 0)
    this.hitCooldown = Number(c.hitCooldown ?? 0)
    this.beeRadius = Number(c.beeRadius ?? 8)
    this.laneOffset = Number(c.laneOffset ?? 0)
    this.hitLedger = c.hitLedger || new Map()
    this.build = c.build || null
    this.system = c.system || null
    this.pool = c.pool || null
    this.source = c.source || 'stinger_swarm'
    this.age = 0
    this.maxAge = Number(c.maxAge ?? 4)
    this.heading = { x: 1, y: 0 }
    this._trail = []
    this._place()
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
    if (this.age > this.maxAge) {
      this.deactivate()
      return
    }

    const target = this._target()
    if (!target) {
      this.deactivate()
      return
    }

    const here = this._position()
    const there = this._positionOf(target)
    const dx = there.x - here.x
    const dy = there.y - here.y
    const distance = Math.hypot(dx, dy) || 1

    // The lane offset fades as the bee closes in, so the bees fan out on the
    // way and still converge on the target.
    const closeness = Math.min(1, distance / 200)
    const angle = Math.atan2(dy, dx) + this.laneOffset * closeness
    this.heading = { x: Math.cos(angle), y: Math.sin(angle) }

    this.x += this.heading.x * this.speed * dt
    this.y += this.heading.y * this.speed * dt
    this._place()
    this._recordTrail()

    const reach = this.beeRadius + (target.contactRadius ?? 12)
    if (distance <= reach) {
      this._hit(target)
    }
  }

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      generation: this.generation,
      x: this.x,
      y: this.y,
      targetId: this.targetId,
      damage: this.damage,
      heading: { ...this.heading },
      laneOffset: this.laneOffset,
      age: this.age,
    }
  }

  // === internals ===

  /** The monster the bee is after (it re-targets when its target dies). */
  _target() {
    const enemies = this.system?.livingEnemies?.() || []
    for (const enemy of enemies) {
      if (enemy.id === this.targetId && !enemy.dead) return enemy
    }
    if (!enemies.length) return null
    // The target died: the bee goes for the closest one instead.
    let best = null
    let bestDistance = Infinity
    const here = { x: this.x, y: this.y }
    for (const enemy of enemies) {
      const position = this._positionOf(enemy)
      const distance = Math.hypot(position.x - here.x, position.y - here.y)
      if (distance < bestDistance) {
        bestDistance = distance
        best = enemy
      }
    }
    if (best) this.targetId = best.id
    return best
  }

  _positionOf(enemy) {
    const obj = enemy?.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0, enemy }
  }

  _position() {
    const obj = this.getPhysicsObject()
    return { x: obj?.x ?? this.x, y: obj?.y ?? this.y }
  }

  _place() {
    const obj = this.getPhysicsObject()
    obj?.setPosition?.(this.x, this.y)
  }

  /** The bee burst: the damage of the bee, plus a spark. */
  _hit(target) {
    const enemy = target
    if (enemy) {
      const now = this.system?.elapsed ?? 0
      const last = this.hitLedger.get(enemy.id)
      const allowed = !(this.hitCooldown > 0 && last !== undefined && now - last < this.hitCooldown)
      if (allowed) {
        this.hitLedger.set(enemy.id, now)
        this.build?.dealDamage?.(enemy, this.damage, {
          sourcePoint: { x: this.x, y: this.y },
          source: this.source,
        })
      }
    }

    this._burst(this.x, this.y)
    this._split(target)
    this.deactivate()
  }

  /** The spark of the burst (pure presentation). */
  _burst(x, y) {
    const scene = this.scene
    if (!scene?.add?.circle) return
    const radius = this.blastRadius > 0 ? this.blastRadius : this.beeRadius
    const spark = scene.add.circle(x, y, radius, BEE_COLOR, 0.35)
    spark.setStrokeStyle(2, 0xfff0c0, 0.9)
    spark.setDepth(28)
    scene.tweens?.add?.({
      targets: spark,
      alpha: 0,
      scale: 1.3,
      duration: 220,
      onComplete: () => spark.destroy(),
    })
  }

  /**
   * Lv5: the bee splits. The generation bounds the depth, so the number of
   * bees converges (Edge 10).
   */
  _split(target) {
    if (this.splitCount <= 0) return
    if (this.generation + 1 > this.splitDepth) return
    const pool = this.pool
    if (!pool) return
    for (let i = 0; i < this.splitCount; i++) {
      const angle = random() * Math.PI * 2
      pool.acquire('entities/stinger.node.json', 'projectile', {
        x: this.x + Math.cos(angle) * this.beeRadius,
        y: this.y + Math.sin(angle) * this.beeRadius,
        targetId: target?.id ?? this.targetId,
        damage: this.splitDamage,
        speed: this.speed * this.splitSpeedMultiplier,
        generation: this.generation + 1,
        splitCount: this.splitCount,
        splitDepth: this.splitDepth,
        splitDamage: this.splitDamage,
        splitSpeedMultiplier: this.splitSpeedMultiplier,
        blastRadius: this.blastRadius,
        blastDamageRatio: this.blastDamageRatio,
        hitCooldown: this.hitCooldown,
        beeRadius: this.beeRadius,
        laneOffset: 0,
        hitLedger: this.hitLedger,
        build: this.build,
        system: this.system,
        pool: this.pool,
        source: this.source,
      })
    }
  }

  /** The visible flight line of the bee. */
  _recordTrail() {
    this._trail.push({ x: this.x, y: this.y })
    if (this._trail.length > TRAIL_POINTS) this._trail.shift()
    const graphics = this._gfx
    if (!graphics) return
    graphics.clear()
    if (this._trail.length < 2) return
    graphics.lineStyle(glowWidth(this, 2), BEE_COLOR, 0.55)
    graphics.beginPath()
    graphics.moveTo(this._trail[0].x, this._trail[0].y)
    for (const point of this._trail) graphics.lineTo(point.x, point.y)
    graphics.strokePath()
  }
}
