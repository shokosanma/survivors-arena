import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { getBehavior } from './enemyBehaviors.js'
import { UNSCALED_ENEMY_TYPES } from './difficulty.js'
import * as marks from './skillMarks.js'

const DEG = Math.PI / 180
const EPS = 1e-3

/**
 * Real sprite per monster kind (assets/manifest.json).
 *
 * The template ships one placeholder texture; every spawned enemy swaps the
 * visual and its animation clips to the sprite of its own kind.  The young
 * kinds reuse the parent sprite and rely on `visualScale`.
 */
const ENEMY_TEXTURES = {
  charger: 'enemy_charger',
  charger_whelp: 'enemy_charger',
  circler: 'enemy_circler',
  slinger: 'enemy_slinger',
  bladder: 'enemy_bladder',
  splitter: 'enemy_splitter',
  splitter_child: 'enemy_splitter',
  sneak: 'enemy_sneak',
  summoner: 'enemy_summoner',
  shieldbearer: 'enemy_shieldbearer',
  // The four low threat fillers reuse existing sprites and tell themselves
  // apart by their tint and their size.
  dust_wisp: 'enemy_splitter',
  shard: 'enemy_splitter',
  empty_jar: 'enemy_bladder',
  sand_husk: 'enemy_splitter',
}

// The sneak is a glass wraith: it is permanently translucent, the stealth
// fade on top of that is the extra layer.
const TRANSLUCENT_TYPES = { sneak: 0.62 }

/**
 * Enemy base class.
 *
 * Owns HP, damage intake, contact damage against the player, the death hook and
 * the AI dispatch. `config.type` selects the behaviour from
 * scripts/enemyBehaviors.js; the type is also appended to the runtime tags so
 * tag queries can group by monster kind.
 *
 * The class also owns the shared state machine base every monster reuses
 * (plan 3.0): the state name and its timer, the facing vector with a turn
 * rate, the cross-state flag bag, the damage-source direction judgement
 * (the shieldbearer's front immunity) and the knockback sweep.
 */
export default class Enemy extends Node {
  async ready() {
    this.cfg = await loadJson('config/enemies.json')
    this.playerCfg = await loadJson('config/player.json')

    this.type = this.config.type || 'charger'
    const baseProto = this.cfg.enemies?.[this.type] || null
    if (!baseProto) {
      console.error(`Enemy: unknown enemy type "${this.type}"`)
    }
    // The difficulty scales the ordinary monsters. The boss and the children
    // of a splitter keep the numbers of their own prototype.
    this.proto = this._scaledProto(baseProto)
    const proto = this.proto || {}

    this.maxHp = proto.hp ?? 1
    this.hp = this.maxHp
    this.damage = proto.damage ?? 0
    this.speed = proto.speed ?? 0
    this.contactRadius = proto.contactRadius ?? this.cfg.contactRadius ?? 12
    this.playerRadius = this.playerCfg.colliderRadius ?? 16
    this.contactReach = this.contactRadius + this.playerRadius
    this.damageSource = proto.damageSource || proto.label || this.type
    this.xpValue = proto.xpValue ?? 0
    this.behavior = getBehavior(proto.behavior || this.type)

    // === shared state machine base ===
    this.state = 'approach'
    this.stateTimer = 0
    this.facing = { x: 0, y: 1 }
    this.turnRateDegPerSecond = proto.turnRateDegPerSecond ?? 360
    // Front immunity is a configuration value, never a type branch: any enemy
    // with a frontImmuneArcDeg gets the shield rule.
    this.frontImmuneArcDeg = proto.frontImmuneArcDeg ?? 0
    this.blockedHits = 0
    this.lastBlockReason = ''
    this.contactDamageEnabled = true
    this.hidden = false
    this.statuses = {}
    this.statusCracks = 0
    this.lastDamageSource = ''
    this._flags = {}
    this._stuck = { x: 0, y: 0, timer: 0, unstick: 0, unstickElapsed: 0, dirX: 0, dirY: 0 }
    this._outline = null

    // Body and visual size come from the prototype, so a child prototype can
    // reuse the same template with a smaller footprint.
    this.colliderRadius = proto.colliderRadius ?? this.contactRadius
    this.visualScale = proto.visualScale ?? 1
    this.tint = proto.tint || ''

    this.dead = false
    this._destroyed = false
    this._dashDir = { x: 0, y: 1 }
    this._dashStart = { x: 0, y: 0 }
    this._dashSpeed = 0

    // Runtime type tag (the template only carries the generic "enemy" tag).
    if (this.type && !this.tags.includes(this.type)) this.tags.push(this.type)

    this.body = this.getPhysicsObject()?.body || null
    this.body?.setAllowGravity?.(false)
    this.body?.setCollideWorldBounds?.(true)

    this._applyColliderRadius(this.colliderRadius)
    this._applyTypeTexture()
    this._baseScale = this._readVisualScale()
    this.setVisualScale(1)

    // Above the arena's decorative top layer, below the player.
    this.getVisualObject()?.setDepth?.(25)

    // Enemies collide with the arena so a charger really stops at a wall.
    const arenaBuilder = this.sceneTree.nodes.get('arena_builder')
    const layer = arenaBuilder?.collisionLayer
    if (layer && this.getPhysicsObject()) {
      this.scene.physics.add.collider(this.getPhysicsObject(), layer)
    }

    this._ready = true
  }

  // === public API ===

  /** Switch the AI state. The timer is owned by the behaviour. */
  setState(state, timer = 0) {
    if (this.state === state) return
    this.state = state
    this.stateTimer = timer
    this._flags.entered = false
  }

  /**
   * Apply damage. Returns true when the hit landed.
   *
   * `meta.sourceX / meta.sourceY` is the world position the damage came from
   * (the blade position, the skill origin, ...). The front immunity is judged
   * per target from that direction, so one area hit can be blocked by a shield
   * in front and still land on a shield behind (Edge 1 / 2).
   * @param {number} amount
   * @param {{sourceX?:number, sourceY?:number, source?:string}} [meta]
   */
  takeDamage(amount, meta = {}) {
    if (this.dead || this._destroyed) return false
    const dmg = Number(amount)
    if (!Number.isFinite(dmg) || dmg <= 0) return false
    if (meta.source) this.lastDamageSource = String(meta.source)
    if (this.isFrontImmune(meta)) {
      this.blockedHits += 1
      this.lastBlockReason = 'shield'
      return false
    }
    this.lastBlockReason = ''
    this.hp = Math.max(0, this.hp - dmg)
    if (this.hp <= 0) this._die()
    return true
  }

  /**
   * True when the damage source sits inside the protected front arc.
   * The judgement is "the direction of the incoming source relative to this
   * enemy's own facing", never "which side of the enemy the player is on".
   */
  isFrontImmune(meta = {}) {
    const arc = this.frontImmuneArcDeg
    if (!arc || arc <= 0) return false
    const here = this.getPhysicsObject()
    if (!here) return false
    const source = this._sourcePoint(meta)
    if (!source) return false
    const ix = source.x - here.x
    const iy = source.y - here.y
    if (Math.hypot(ix, iy) < EPS) return false
    const incoming = Math.atan2(iy, ix)
    const facing = Math.atan2(this.facing.y, this.facing.x)
    let diff = Math.abs(incoming - facing) % (Math.PI * 2)
    if (diff > Math.PI) diff = Math.PI * 2 - diff
    return diff <= (arc / 2) * DEG
  }

  /**
   * Push the enemy along a direction. The movement is swept in small steps
   * and stops at the first blocked step, so a knocked back monster never ends
   * up inside an obstacle (Edge 23).
   * @returns {boolean} true when the enemy actually moved
   */
  applyKnockback(dx, dy, force = 0) {
    if (this.dead || this._destroyed) return false
    // The freeze wins over the knockback (Lead D1): the monster does not
    // move, the ice cracks instead. The knockback is expressed, never
    // silently swallowed.
    if (marks.isFrozen(this)) {
      marks.crackIce(this)
      return false
    }
    const length = Math.hypot(dx, dy)
    const distance = Number(force)
    if (!(length > EPS) || !(distance > 0)) return false
    const ux = dx / length
    const uy = dy / length
    const arena = this.sceneTree?.nodes?.get('arena_builder')
    const radius = this.colliderRadius
    const obj = this.getPhysicsObject()
    if (!obj) return false

    const step = 8
    let x = obj.x
    let y = obj.y
    let travelled = 0
    while (travelled < distance) {
      const stepLen = Math.min(step, distance - travelled)
      const nx = x + ux * stepLen
      const ny = y + uy * stepLen
      if (arena?.isBlockedAt?.(nx, ny, radius)) break
      x = nx
      y = ny
      travelled += stepLen
    }
    if (travelled <= EPS) return false
    this.body?.reset?.(x, y)
    return true
  }

  /** Register a status mark (burn, freeze, ...). Marks never block damage. */
  applyStatus(id, duration) {
    const key = String(id || '')
    const value = Number(duration)
    if (!key || !Number.isFinite(value) || value <= 0) return false
    this.statuses[key] = Math.max(this.statuses[key] ?? 0, value)
    return true
  }

  /**
   * The split plan of this monster, or null when it must not split.
   * A child prototype answers null, which terminates the chain (Edge 5).
   */
  splitPlan() {
    const proto = this.proto || {}
    if (proto.canSplit === false) return null
    const count = proto.splitCount ?? 0
    const type = proto.childType
    if (!(count > 0) || !type) return null
    return { type, count }
  }

  /** Rotate the facing vector toward a world point, honouring the turn rate. */
  turnFacingToward(x, y, dt) {
    const obj = this.getPhysicsObject()
    if (!obj) return this.facing
    const target = Math.atan2(y - obj.y, x - obj.x)
    const current = Math.atan2(this.facing.y, this.facing.x)
    let diff = target - current
    while (diff > Math.PI) diff -= Math.PI * 2
    while (diff < -Math.PI) diff += Math.PI * 2
    const maxRad = (this.turnRateDegPerSecond ?? 360) * DEG * Math.max(0, dt || 0)
    const step = Math.max(-maxRad, Math.min(maxRad, diff))
    const angle = current + step
    this.facing = { x: Math.cos(angle), y: Math.sin(angle) }
    return this.facing
  }

  /** Set the facing vector directly (normalised). */
  setFacing(x, y) {
    const length = Math.hypot(x, y)
    if (length < EPS) return this.facing
    this.facing = { x: x / length, y: y / length }
    return this.facing
  }

  /**
   * Swap the visual to the sprite of this monster kind.
   *
   * The animation player re-applies `clip.source` whenever a frame changes,
   * so the clips have to point at the same texture as the visual - otherwise
   * the next state change would put the placeholder back on screen.
   */
  _applyTypeTexture() {
    const key = ENEMY_TEXTURES[this.type]
    if (!key) return
    const clips = this._animationsDef?.clips || {}
    for (const clip of Object.values(clips)) {
      if (clip?.source?.type === 'image') clip.source.texture = key
    }
    const visual = this.getVisualObject()
    visual?.setTexture?.(key)
    const current = this.animationPlayer?.getCurrentClip?.()
    if (current) this.animationPlayer?.play?.(current)
    this._baseAlpha = TRANSLUCENT_TYPES[this.type] ?? 1
    if (this._baseAlpha < 1) visual?.setAlpha?.(this._baseAlpha)
    this._applyTint(visual)
  }

  /**
   * The tint of the prototype paints the sprite (the four low threat
   * fillers tell themselves apart by their colour). A tint is a visual
   * layer only: it never touches the collider or the damage.
   */
  _applyTint(visual) {
    const color = this._tintColor(this.proto?.tint)
    if (color === null) return
    visual?.setTint?.(color)
  }

  /** '#rrggbb' or '0xrrggbb' as a number; null when there is no tint. */
  _tintColor(value) {
    const text = String(value || '').trim()
    if (!text) return null
    const hex = text.startsWith('#') ? text.slice(1) : (text.startsWith('0x') || text.startsWith('0X') ? text.slice(2) : text)
    if (!/^[0-9a-fA-F]{6}$/.test(hex)) return null
    return parseInt(hex, 16)
  }

  /**
   * The prototype of this monster, scaled by the difficulty.
   *
   * Only ordinary monsters are scaled (the exclusion list is the boss and the
   * splitter children). The contact damage and the skill damage of a monster
   * are scaled together, so a harder difficulty really hurts more.
   */
  _scaledProto(base) {
    if (!base) return null
    if (UNSCALED_ENEMY_TYPES.has(this.type)) return base
    const hpScale = Number(this.config?.hpScale)
    const dmgScale = Number(this.config?.dmgScale)
    if (!Number.isFinite(hpScale) || !Number.isFinite(dmgScale)) return base
    if (hpScale === 1 && dmgScale === 1) return base
    const scaled = { ...base }
    scaled.hp = (base.hp ?? 1) * hpScale
    scaled.damage = (base.damage ?? 0) * dmgScale
    for (const key of ['rockDamage', 'explodeDamage', 'blinkDamage', 'slashDamage', 'sweepDamage']) {
      if (typeof base[key] === 'number') scaled[key] = base[key] * dmgScale
    }
    return scaled
  }

  /**
   * Stealth look: a translucent body plus an outline ring, so a hidden
   * monster stays readable (Edge 8).
   */
  setStealth(on, opts = {}) {
    this.hidden = !!on
    const visual = this.getVisualObject()
    const alpha = opts.alpha ?? (on ? 0.18 : (this._baseAlpha ?? 1))
    visual?.setAlpha?.(alpha)
    if (!on) {
      if (this._outline) {
        this._outline.destroy()
        this._outline = null
      }
      return
    }
    const radius = opts.outlineRadius ?? 14
    const outlineAlpha = opts.outlineAlpha ?? 0.4
    if (!this._outline) {
      const scene = this.scene
      if (!scene) return
      this._outline = scene.add.circle(0, 0, radius, 0x000000, 0)
      this._outline.setStrokeStyle(2, 0x9fd8e8, outlineAlpha)
      this._outline.setDepth(25)
    }
    this._outline.setRadius?.(radius)
    this._outline.setAlpha?.(outlineAlpha)
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready || this.dead || this._destroyed) return

    this._tickStatuses(dt)
    marks.tickMarks(this, dt)

    const player = this.sceneTree.nodes.get('player')
    if (marks.isFrozen(this)) {
      // A frozen monster neither moves nor acts (Lead Q8): the behaviour is
      // skipped entirely, so a blink or a dash cannot escape the ice. The
      // contact damage stays (being frozen is not being harmless).
      this.body?.setVelocity?.(0, 0)
    } else {
      this.behavior(this, { player, dt })
      if (this.dead || this._destroyed) return
      this._applySpeedFactor()
    }
    if (this.dead || this._destroyed) return

    this._applyContactDamage(player)
    if (this.dead || this._destroyed) return

    marks.syncVisual(this)
    this._syncOutline()
    this._syncAnimator()
  }

  /**
   * The slow factor multiplies the velocity vector of the body once the
   * behaviour has run (Lead Q9). The monster's own speed value is never
   * touched, so the next behaviour call still sees the original number.
   */
  _applySpeedFactor() {
    const factor = marks.speedFactor(this)
    if (factor >= 1) return
    const body = this.body
    const velocity = body?.velocity
    if (!velocity) return
    body.setVelocity?.(velocity.x * factor, velocity.y * factor)
  }

  runtimeState() {
    const obj = this.getPhysicsObject()
    return {
      id: this.id,
      type: this.type,
      label: this.proto?.label || '',
      hp: this.hp,
      maxHp: this.maxHp,
      state: this.state,
      stateTimer: this.stateTimer,
      dead: this.dead,
      x: obj?.x ?? 0,
      y: obj?.y ?? 0,
      contactRadius: this.contactRadius,
      damage: this.damage,
      facing: { x: this.facing.x, y: this.facing.y },
      hidden: this.hidden,
      contactDamageEnabled: this.contactDamageEnabled,
      blockedHits: this.blockedHits,
      lastBlockReason: this.lastBlockReason,
      flags: { ...this._flags },
      statuses: { ...this.statuses },
      colliderRadius: this.colliderRadius,
      visualScale: this.visualScale,
      tint: this.tint,
      frozen: marks.isFrozen(this),
      burning: marks.isBurning(this),
      speedFactor: marks.speedFactor(this),
      statusCracks: this.statusCracks ?? 0,
      statusVisual: marks.statusVisual(this),
      lastDamageSource: this.lastDamageSource || '',
    }
  }

  destroy() {
    this._destroyed = true
    this._ready = false
    marks.clearVisuals(this)
    if (this._outline) {
      this._outline.destroy()
      this._outline = null
    }
  }

  // === debug hooks (tests only, never called by the gameplay path) ===

  /** Force a state (and its timer) without waiting for the behaviour. */
  debugSetState(state, timer = 0) {
    this.state = state
    this.stateTimer = timer
    this._flags.entered = false
    return this.state
  }

  /** Force the facing vector. */
  debugSetFacing(x, y) {
    return this.setFacing(x, y)
  }

  /**
   * Kill the monster through the normal death pipeline.
   *
   * The wave director uses this when it clears the field at the boss'
   * arrival: the corpse leaves the roster, the experience is settled and the
   * node is removed, exactly like a monster the player killed.
   */
  defeat() {
    if (this.dead || this._destroyed) return false
    this.hp = 0
    this._die()
    return true
  }

  /** Kill the monster outright (no damage pipeline involved). */
  debugKill() {
    if (this.dead || this._destroyed) return false
    this.hp = 0
    this._die()
    return true
  }

  /** Trigger the knockback path. */
  debugApplyKnockback(dx, dy, force) {
    return this.applyKnockback(dx, dy, force)
  }

  /** Apply the freeze mark (the ice shell and the frozen state). */
  debugFreeze(seconds) {
    const ok = marks.applyFreeze(this, Number(seconds))
    return ok
  }

  /** Apply the burn mark. */
  debugBurn(seconds) {
    const ok = marks.applyBurn(this, Number(seconds))
    return ok
  }

  /** The world position of the monster. */
  debugPosition() {
    const obj = this.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  // === internals ===

  /**
   * Contact damage is applied by the enemy itself (distance check), never by a
   * physics overlap callback: the player's invulnerability window is the
   * deduplication mechanism.
   */
  _applyContactDamage(player) {
    if (!this.contactDamageEnabled) return
    if (!player || this.damage <= 0) return
    const p = player.getPhysicsObject?.()
    const e = this.getPhysicsObject?.()
    if (!p || !e) return
    const dx = e.x - p.x
    const dy = e.y - p.y
    if (Math.hypot(dx, dy) > this.contactReach) return
    player.takeDamage?.(this.damage, dx, dy, this.damageSource, { x: e.x, y: e.y })
  }

  _tickStatuses(dt) {
    if (!this.statuses) return
    for (const key of Object.keys(this.statuses)) {
      const left = (this.statuses[key] ?? 0) - (dt || 0)
      if (left <= 0) delete this.statuses[key]
      else this.statuses[key] = left
    }
  }

  /** The point the damage came from; falls back to the player position. */
  _sourcePoint(meta = {}) {
    const sx = Number(meta.sourceX)
    const sy = Number(meta.sourceY)
    if (Number.isFinite(sx) && Number.isFinite(sy)) return { x: sx, y: sy }
    const player = this.sceneTree?.nodes?.get('player')
    const obj = player?.getPhysicsObject?.()
    if (obj) return { x: obj.x, y: obj.y }
    return null
  }

  /** Resize the physics body to the configured collider radius. */
  _applyColliderRadius(radius) {
    const obj = this.getPhysicsObject()
    const body = obj?.body
    if (!body || !Number.isFinite(radius) || radius <= 0) return
    const displayW = obj.displayWidth || obj.width || 0
    const displayH = obj.displayHeight || obj.height || 0
    const originX = Number.isFinite(obj.originX) ? obj.originX : 0.5
    const originY = Number.isFinite(obj.originY) ? obj.originY : 0.5
    // Circle pivots default to [0.5, 0.5]: keep the circle centred on the
    // node anchor when the radius changes.
    const offsetX = displayW * originX - radius
    const offsetY = displayH * originY - radius
    body.setCircle?.(radius, offsetX, offsetY)
  }

  /** Scale the visual (the body stays a separate physics host). */
  setVisualScale(multiplier) {
    const visual = this.getVisualObject()
    if (!visual) return
    const base = this._baseScale || { x: 1, y: 1 }
    const value = (this.visualScale ?? 1) * (Number(multiplier) || 1)
    visual.setScale?.(base.x * value, base.y * value)
  }

  /** The visual scale before any monster specific multiplier. */
  _readVisualScale() {
    const visual = this.getVisualObject()
    if (!visual) return { x: 1, y: 1 }
    return { x: visual.scaleX || 1, y: visual.scaleY || 1 }
  }

  _syncOutline() {
    if (!this._outline) return
    const obj = this.getPhysicsObject()
    if (!obj) return
    this._outline.setPosition?.(obj.x, obj.y)
  }

  _syncAnimator() {
    const animator = this.animator
    if (!animator) return
    const charging = this.state === 'windup' || this.state === 'dash'
    const stunned = this.state === 'stun'
    if (charging) animator.setTrigger('charging')
    else animator.resetTrigger('charging')
    if (stunned) animator.setTrigger('stunned')
    else animator.resetTrigger('stunned')
    if (charging || stunned) animator.resetTrigger('recovered')
    else animator.setTrigger('recovered')
  }

  _die() {
    this.dead = true
    this.state = 'dead'
    this.body?.setVelocity?.(0, 0)
    // The mark state is read before the marks are cleared: the shatter
    // synergy needs to know that the corpse was frozen, but the monster
    // must not keep a frozen state or an ice shell (Edge 3).
    const statuses = marks.snapshot(this)
    // The place of the corpse travels with the event: the node is removed
    // right after the death, so its position is gone by then.
    const body = this.getPhysicsObject()
    const position = { x: body?.x ?? 0, y: body?.y ?? 0 }
    marks.clearAll(this)
    this.emit('enemy_died', {
      enemy: this,
      type: this.type,
      xpValue: this.xpValue,
      // `source` is reserved by the engine: it carries the node that emitted
      // the event while it bubbles. The skill that killed the monster travels
      // in `lastDamageSource` (a plain string).
      lastDamageSource: this.lastDamageSource || '',
      statuses,
      position,
    })
  }

  /**
   * Leave the field without dying (a bladder that exploded). The wave
   * director drops the node from its roster; no kill is counted and nothing
   * drops.
   */
  _despawn() {
    if (this.dead || this._destroyed) return
    this.dead = true
    this.state = 'dead'
    this.body?.setVelocity?.(0, 0)
    this.emit('enemy_despawned', { enemy: this, type: this.type })
    try {
      this.removeSelf()
    } catch {
      // The node may already be gone.
    }
  }
}
