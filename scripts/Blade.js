import SkillEffect from './SkillEffect.js'
import { glowWidth } from './skillFx.js'
import { currentFrame } from './skillClock.js'
import { isFrozen } from './skillMarks.js'

/**
 * Returning blade (回旋刃).
 *
 * The blade runs through three states:
 *
 *   orbit -> fly -> home
 *
 * `orbit` is the wind-up around the player. At Lv3 the blade never leaves:
 * it orbits until it hit enough different monsters or until it timed out.
 * At Lv4 it flies out along the tangent and then returns to the player, and
 * the return leg is a second hit segment with its own damage.
 *
 * The outgoing and the returning leg may not settle twice on the same
 * monster in the same frame (Edge 9). The rule lives here, in the only object
 * that owns both segments, and it uses the skill clock's frame number.
 *
 * The damage always goes through BuildState.dealDamage so the sharpening
 * bonus, the crit roll and the crit splash stay in one place. The source
 * point is the blade position, not the player: an orbiting blade that reaches
 * a shield from behind must land (Edge 2 of task 004).
 */

const ARC_FADE = 0.25
const TRAIL_FADE = 0.5
const MAX_AGE = 8
const HOME_REACH = 18

export default class Blade extends SkillEffect {
  ready() {
    super.ready()
    this.getVisualObject()?.setDepth?.(28)
  }

  // === pool protocol ===

  resetState() {
    const config = this.config || {}
    this.state = 'orbit'
    this.hitCount = 0
    this.distinctHits = 0
    this.age = 0
    this.orbitAge = 0
    this.flyAge = 0
    this.angle = Number(config.angle ?? 0)
    this.flyDir = { x: 1, y: 0 }
    this._orbitHits = new Set()
    this._flyHits = new Set()
    this._homeHits = new Set()
    this._distinctIds = new Set()
    this._frameHits = new Map()
    this._trailTimer = 0
    this._damage = Number(config.damage ?? 6)
    this._returnDamage = Number(config.returnDamage ?? 0)
    this._hitRadius = Number(config.hitRadius ?? 22)
    this._orbitRadius = Number(config.orbitRadius ?? 90)
    this._orbitTurns = Number(config.orbitTurns ?? 1.2)
    this._orbitSecondsPerTurn = Number(config.orbitSecondsPerTurn ?? 0.5)
    this._orbitDuration = Number(config.orbitDuration ?? 0.6)
    this._mode = config.mode ?? 'fly'
    this._maxHits = Number(config.maxHitsPerBlade ?? 3)
    // The travel budget (`maxHitsPerBlade`) only counts the two travelling
    // legs; the orbit has its own rules (a target count and the lifetime).
    this._travelHits = 0
    this._bladeSpeed = Number(config.bladeSpeed ?? 520)
    this._flySeconds = Number(config.flySeconds ?? 0.8)
    this._targetHits = Number(config.targetHits ?? 0)
    this._trailDamage = Number(config.trailDamage ?? 0)
    this._trailTick = Number(config.trailTick ?? 0)
    this._trailRadius = Number(config.trailRadius ?? 24)
    this._trailMaxPoints = Number(config.trailMaxPoints ?? 240)
    // The frozen blade synergy: the blades cut a frozen monster harder.
    this._frozenMultiplier = Number(config.frozenMultiplier ?? 1)
    this._trailPoints = []
    this._placeAtStart()
  }

  // === lifecycle ===

  updateEffect(dt) {
    this.age += dt

    if (this.state === 'orbit') this._updateOrbit(dt)
    // The state switches are not exclusive: a blade that leaves the orbit
    // this frame already flies this frame, and a blade that comes home this
    // frame already hits this frame. That is exactly the case Edge 9 is
    // about, so the frame guard has to be real.
    if (this.state === 'fly') this._updateFly(dt)
    if (this.state === 'home') this._updateHome(dt)
    if (this.state === 'orbit') this._updateTrailDamage(dt)

    if (this.age > MAX_AGE) this.deactivate()
  }

  runtimeState() {
    const obj = this.getPhysicsObject()
    return {
      id: this.id,
      active: this.active,
      state: this.state,
      mode: this._mode,
      hitCount: this.hitCount,
      // The hits of the two travelling legs. This is the budget the
      // `maxHitsPerBlade` rule governs ("飞行中每把刀最多命中 3 次"); the
      // orbit hits are counted separately.
      travelHits: this._travelHits,
      distinctHits: this.distinctHits,
      bladeIndex: this.config?.bladeIndex ?? 0,
      x: obj?.x ?? 0,
      y: obj?.y ?? 0,
    }
  }

  // === internals ===

  _placeAtStart() {
    const obj = this.getPhysicsObject()
    if (!obj) return
    obj.setPosition?.(this.config?.x ?? 0, this.config?.y ?? 0)
  }

  _player() {
    return this.sceneTree?.nodes?.get('player') || this.findByTag('player')[0]
  }

  _playerPosition() {
    const obj = this._player()?.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  /** The wind-up: the blade circles the player. */
  _updateOrbit(dt) {
    const obj = this.getPhysicsObject()
    const player = this._playerPosition()
    if (!obj) return

    this.orbitAge += dt
    this.angle += (Math.PI * 2 * dt) / Math.max(0.05, this._orbitSecondsPerTurn)

    obj.setPosition(
      player.x + Math.cos(this.angle) * this._orbitRadius,
      player.y + Math.sin(this.angle) * this._orbitRadius,
    )
    // The tangent at the current angle: perpendicular to the radius.
    this.flyDir = { x: -Math.sin(this.angle), y: Math.cos(this.angle) }

    if (this._mode === 'orbit') {
      // Lv3 and Lv5: the blade never leaves. It stops when it hit enough
      // different monsters or when it timed out.
      if (this._targetHits > 0 && this.distinctHits >= this._targetHits) {
        this.deactivate()
        return
      }
      if (this.orbitAge >= this._orbitDuration) {
        this.deactivate()
        return
      }
      this._checkHits('orbit', this._damage)
      return
    }

    // The wind-up cuts too. The skill is "贴着我" (hugging me): the ring of
    // blades is the damage field, and the tangent flight is only its
    // extension. Without this the orbit was pure decoration at Lv1 / Lv2 /
    // Lv4 and the monsters next to the player were never touched.
    this._checkHits('orbit', this._damage)

    const turnsDone = this.orbitAge / Math.max(0.05, this._orbitSecondsPerTurn)
    if (turnsDone >= this._orbitTurns || this.orbitAge >= this._orbitDuration) {
      this.state = 'fly'
      this.flyAge = 0
      this._leaveTrail()
    }
  }

  /** The outgoing leg: the blade flies along the tangent. */
  _updateFly(dt) {
    const obj = this.getPhysicsObject()
    if (!obj) return
    this.flyAge += dt

    const arena = this.sceneTree?.nodes?.get('game_manager')?.arenaCfg
    if (arena) {
      const out = obj.x < -32 || obj.x > arena.width + 32
        || obj.y < -32 || obj.y > arena.height + 32
      if (out) {
        if (this._mode === 'return') {
          this.state = 'home'
          return
        }
        this.deactivate()
        return
      }
    }

    obj.setPosition(
      obj.x + this.flyDir.x * this._bladeSpeed * dt,
      obj.y + this.flyDir.y * this._bladeSpeed * dt,
    )

    this._checkHits('fly', this._damage)

    if (this._maxHits > 0 && this._travelHits >= this._maxHits) {
      if (this._mode === 'return') {
        this.state = 'home'
      } else {
        this.deactivate()
      }
      return
    }

    if (this.flyAge >= this._flySeconds) {
      if (this._mode === 'return') {
        this.state = 'home'
      } else {
        this.deactivate()
      }
    }
  }

  /** The returning leg (Lv4): the blade flies back to the player. */
  _updateHome(dt) {
    const obj = this.getPhysicsObject()
    if (!obj) return
    const player = this._playerPosition()
    const dx = player.x - obj.x
    const dy = player.y - obj.y
    const distance = Math.hypot(dx, dy) || 1
    if (distance < HOME_REACH) {
      this.deactivate()
      return
    }
    obj.setPosition(
      obj.x + (dx / distance) * this._bladeSpeed * dt,
      obj.y + (dy / distance) * this._bladeSpeed * dt,
    )
    this._checkHits('home', this._returnDamage)
  }

  /**
   * The distance based hit test against every live monster.
   * @param {'orbit'|'fly'|'home'} segment
   * @param {number} damage
   */
  _checkHits(segment, damage) {
    const obj = this.getPhysicsObject()
    if (!obj) return
    const build = this.sceneTree?.nodes?.get('build_state')
    for (const enemy of this.sceneTree.findByTag('enemy')) {
      if (!enemy || enemy.dead) continue
      const target = enemy.getPhysicsObject?.()
      if (!target) continue
      const reach = this._hitRadius + (enemy.contactRadius ?? 12)
      if (Math.hypot(target.x - obj.x, target.y - obj.y) > reach) continue
      if (!this._resolveHit(enemy, damage, segment)) continue
      this._showCutArc(target.x, target.y)
      this._leaveTrail()
    }
  }

  /**
   * Settle one hit.
   *
   * A monster is hit at most once per segment, and never twice in the same
   * frame across two segments (Edge 9).
   * @returns {boolean} true when the damage settled
   */
  _resolveHit(enemy, damage, segment) {
    const set = this._segmentSet(segment)
    if (set && set.has(enemy.id)) return false

    // Only the two travelling legs share the frame guard: the outgoing and
    // the returning leg may not settle twice on the same monster in the same
    // frame (Edge 9). The orbit hit and the trail tick are separate damage
    // sources and may land in the same frame.
    const guarded = segment === 'fly' || segment === 'home'
    const frame = currentFrame()
    if (guarded && this._frameHits.get(enemy.id) === frame) return false

    if (set) {
      set.add(enemy.id)
      this._distinctIds.add(enemy.id)
      this.distinctHits = this._distinctIds.size
      this.hitCount += 1
      // The travel budget (`maxHitsPerBlade`) only counts the two
      // travelling legs; the orbit has its own rules (the target count and
      // the lifetime).
      if (segment === 'fly' || segment === 'home') this._travelHits += 1
    }
    if (guarded) this._frameHits.set(enemy.id, frame)

    const build = this.sceneTree?.nodes?.get('build_state')
    const obj = this.getPhysicsObject()
    // A frozen monster takes the bonus of the frozen blade synergy.
    const amount = isFrozen(enemy) ? damage * this._frozenMultiplier : damage
    build?.dealDamage?.(enemy, amount, {
      sourcePoint: { x: obj?.x ?? 0, y: obj?.y ?? 0 },
      source: 'returning_blades',
    })
    return true
  }

  /** The hit set of a segment (the trail has none: it ticks on a timer). */
  _segmentSet(segment) {
    if (segment === 'orbit') return this._orbitHits
    if (segment === 'home') return this._homeHits
    if (segment === 'fly') return this._flyHits
    return null
  }

  /**
   * Lv5: the blade leaves a scar on the ground, and the monsters that stand
   * on the scar keep taking damage. The scar is the whole path the blade
   * flew, not the single spot it is at right now — otherwise the damage
   * would only land in the short moment the blade passes by.
   */
  _updateTrailDamage(dt) {
    if (!this._trailDamage || !this._trailTick) return
    const obj = this.getPhysicsObject()
    if (!obj) return

    this._trailPoints.push({ x: obj.x, y: obj.y })
    if (this._trailPoints.length > this._trailMaxPoints) this._trailPoints.shift()

    this._trailTimer -= dt
    if (this._trailTimer > 0) return
    this._trailTimer = this._trailTick

    for (const enemy of this.sceneTree.findByTag('enemy')) {
      if (!enemy || enemy.dead) continue
      const target = enemy.getPhysicsObject?.()
      if (!target) continue
      if (this._distanceToTrail(target.x, target.y) > this._trailRadius) continue
      this._resolveHit(enemy, this._trailDamage, 'trail')
    }
  }

  /** The distance of a point to the scar the blade leaves behind. */
  _distanceToTrail(x, y) {
    let best = Infinity
    for (const point of this._trailPoints) {
      const distance = Math.hypot(x - point.x, y - point.y)
      if (distance < best) best = distance
      if (best === 0) return 0
    }
    return best
  }

  /** A short bright arc on the victim. */
  _showCutArc(x, y) {
    const scene = this.scene
    if (!scene) return
    const arc = scene.add.circle(x, y, this._hitRadius, 0xffe9b0, 0)
    arc.setStrokeStyle(glowWidth(this, 3), 0xfff3cf, 0.95)
    arc.setDepth(29)
    scene.tweens.add({
      targets: arc,
      alpha: 0,
      scale: 1.4,
      duration: ARC_FADE * 1000,
      onComplete: () => arc.destroy(),
    })
  }

  /** A pale sand mark that fades out after half a second. */
  _leaveTrail() {
    const obj = this.getPhysicsObject()
    const scene = this.scene
    if (!scene || !obj) return
    const mark = scene.add.circle(obj.x, obj.y + 6, 5, 0xd9c49a, 0.55)
    mark.setDepth(2)
    scene.tweens.add({
      targets: mark,
      alpha: 0,
      duration: TRAIL_FADE * 1000,
      onComplete: () => mark.destroy(),
    })
  }
}
