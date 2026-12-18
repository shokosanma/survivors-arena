import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { resolveMoveVector, resolveDash } from './InputResolver.js'

const DEAD = 'DEAD'

export default class Player extends Node {
  async ready() {
    this.cfg = await loadJson('config/player.json')
    this.arena = await loadJson('config/arena.json')
    this.body = this.getPhysicsObject().body
    this.visual = this.getVisualObject()

    this.hp = this.cfg.maxHp
    this.state = 'IDLE'
    this._invuln = 0
    this._dashTimer = 0
    this._dashCooldown = 0
    this._dashDir = { x: 0, y: 1 }
    this._facing = { x: 0, y: 1 }
    this._knockTimer = 0
    this._knockDir = { x: 0, y: 0 }
    this._inHollow = false
    this._moveSpeed = this.cfg.moveSpeed
    this.lastDamageSource = ''
    this._regenTimer = 0
    // The difficulty scales the damage the player takes, never the damage the
    // player deals (the build's damage pipeline is untouched).
    this.damageScale = 1

    this.visual.setDepth(30)
    // The animator owns the animation state; "alive" tells it that a new
    // run may leave the terminal "dead" state again (see _resetAnimator).
    this.animator?.setBool('alive', true)
    this._ready = true
  }

  // === public API ===

  get maxHp() {
    const build = this.sceneTree?.nodes?.get('build_state')
    return build?.maxHp ?? this.cfg.maxHp
  }

  /** Effective pickup radius (the build's passives widen it). */
  get pickupRadius() {
    const build = this.sceneTree?.nodes?.get('build_state')
    return build?.pickupRadius ?? this.cfg.pickupRadius
  }

  get isDashing() {
    return this._dashTimer > 0
  }

  get invulnerable() {
    return this._invuln > 0
  }

  get dashCooldownRemaining() {
    return Math.max(0, this._dashCooldown)
  }

  get inHollow() {
    return this._inHollow
  }

  get moveSpeed() {
    return this._moveSpeed
  }

  /**
   * Take the scaling of this run.
   *
   * Only the damage that lands on the player is scaled; the player's own
   * output (skill damage, passive bonuses, pickup radius) never changes.
   * @param {object} scaling the frozen scaling of the run
   */
  setScaling(scaling) {
    const value = Number(scaling?.playerDamageScale)
    this.damageScale = Number.isFinite(value) && value > 0 ? value : 1
    return this.damageScale
  }

  /**
   * Apply damage. Returns true when the hit landed.
   * @param {number} amount
   * @param {number} [dirX] knockback direction (world vector)
  * @param {number} [dirY]
   * @param {string} [source] what caused the hit (Edge 13)
  * @param {{x:number,y:number}} [sourcePoint] the world position of the
  *   source. The read outs (the damage direction indicator) use it, so the
  *   arrow can point at the source even when the knockback vector uses the
  *   opposite convention. The knockback itself is unchanged.
  */
  takeDamage(amount, dirX = 0, dirY = 0, source = '', sourcePoint = null) {
    if (!this._ready) return false
    if (this.state === DEAD) return false
    if (this.invulnerable) return false

    // Only the damage that lands on the player is scaled by the difficulty.
    const dmg = Number(amount) * (this.damageScale || 1)
    if (!Number.isFinite(dmg) || dmg <= 0) return false
    if (source) this.lastDamageSource = String(source)
    this.hp = Math.max(0, this.hp - dmg)
    this._invuln = this.cfg.hurtInvuln
    this._knockTimer = this.cfg.knockbackDuration
    const len = Math.hypot(dirX, dirY)
    this._knockDir = len > 0 ? { x: dirX / len, y: dirY / len } : { x: 0, y: 0 }
    this.animator?.setTrigger('hurt')

    const overlay = this.sceneTree.nodes.get('overlay')
    overlay?.flashHurt?.()
    const rig = this.sceneTree.nodes.get('camera_rig')
    rig?.shake?.(0.18, 0.006)
    this.emit('player_hurt', { amount: dmg, source })

    // The player has to know where the hit came from (prd 2). The indicator
    // is a read out: it never changes a judgement.
    const indicator = this.sceneTree?.nodes?.get('damage_indicator')
    indicator?.showDirection?.(sourcePoint, dirX, dirY)

    if (this.hp <= 0) this._die()
    return true
  }

  /** Reset the player to a spawn point and clear all combat state. */
  resetTo(x, y) {
    this.hp = this.maxHp
    this._invuln = 0
    this._dashTimer = 0
    this._dashCooldown = 0
    this._knockTimer = 0
    this._regenTimer = 0
    this.lastDamageSource = ''
    this._facing = { x: 0, y: 1 }
    this.body.reset(x, y)
    this.body.setVelocity(0, 0)
    this._resetAnimator()
    this.state = 'IDLE'
  }

  /**
   * Restore health.
   *
   * The health never goes above `maxHp`, and the amount that was really
   * restored is returned: the pickup shows that number, so a full health
   * bar never claims a heal it did not give.
   * @param {number} amount
   * @returns {number} the restored amount
   */
  heal(amount) {
    if (!this._ready) return 0
    if (this.state === DEAD) return 0
    const value = Number(amount)
    if (!Number.isFinite(value) || value <= 0) return 0
    const before = this.hp
    this.hp = Math.min(this.maxHp, before + value)
    const healed = this.hp - before
    if (healed > 0) this.emit('player_heal', { amount: healed })
    return healed
  }

  // === debug hooks (tests only, never called by the gameplay path) ===

  /**
   * Force the invulnerability window (plan 8.2). Used to check that a blast
   * can be dodged with the dash frames (Edge 7).
   */
  debugSetInvuln(seconds) {
    const value = Number(seconds)
    if (!Number.isFinite(value) || value < 0) return false
    this._invuln = value
    return true
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return

    this._invuln = Math.max(0, this._invuln - dt)
    this._dashCooldown = Math.max(0, this._dashCooldown - dt)
    this._knockTimer = Math.max(0, this._knockTimer - dt)

    this._applyRegen(dt)

    if (this.state === DEAD) {
      this.body.setVelocity(0, 0)
      return
    }

    const touch = this.sceneTree.nodes.get('touch_controls')?.getInputState?.() || null
    const move = resolveMoveVector(this.sceneTree.inputMap, touch)
    const speed = this._effectiveSpeed()

    if (this._dashTimer > 0) {
      this._dashTimer = Math.max(0, this._dashTimer - dt)
      const dashSpeed = this.cfg.dashDistance / this.cfg.dashDuration
      this.body.setVelocity(this._dashDir.x * dashSpeed, this._dashDir.y * dashSpeed)
    } else if (this._knockTimer > 0) {
      this.body.setVelocity(this._knockDir.x * this.cfg.knockbackSpeed, this._knockDir.y * this.cfg.knockbackSpeed)
    } else {
      if (resolveDash(this.sceneTree.inputMap) && this._dashCooldown <= 0 && this.state !== 'HURT') {
        this._startDash(move)
      }
      this.body.setVelocity(move.x * speed, move.y * speed)
    }

    if (move.x !== 0 || move.y !== 0) {
      this._facing = { x: move.x, y: move.y }
      this.visual.setFlipX(move.x < 0)
    }
    this.animator?.setBool('moving', (move.x !== 0 || move.y !== 0) && this._dashTimer <= 0)
    // The animator is the visual layer, not the source of life: a "dead"
    // animation state can be left over from the run that just ended, so
    // only this script declares the player dead (see _die). A live player
    // never inherits that state.
    const animState = (this.animator?.getState?.() || 'idle').toUpperCase()
    this.state = animState === DEAD ? 'IDLE' : animState
  }

  runtimeState() {
    const obj = this.getPhysicsObject()
    return {
      x: obj.x,
      y: obj.y,
      hp: this.hp,
      maxHp: this.cfg ? this.cfg.maxHp : 0,
      state: this.state,
      isDashing: this.isDashing,
      invulnerable: this.invulnerable,
      dashCooldownRemaining: this.dashCooldownRemaining,
      moveSpeed: this._moveSpeed,
      inHollow: this._inHollow,
      pickupRadius: this.pickupRadius,
      lastDamageSource: this.lastDamageSource,
    }
  }

  destroy() {
    this._ready = false
  }

  // === internals ===

  _effectiveSpeed() {
    const hollow = this.arena.hollow
    const obj = this.getPhysicsObject()
    const d = Math.hypot(obj.x - hollow.center.x, obj.y - hollow.center.y)
    this._inHollow = d >= hollow.inner && d <= hollow.outer
    const build = this.sceneTree?.nodes?.get('build_state')
    const base = build?.moveSpeed ?? this.cfg.moveSpeed
    // The hollow slowdown is a ratio on top of the build's move speed.
    const hollowScale = this.cfg.moveSpeed > 0 ? this.cfg.hollowSpeed / this.cfg.moveSpeed : 1
    this._moveSpeed = this._inHollow ? base * hollowScale : base
    return this._moveSpeed
  }

  /**
   * 血脉 (bloodline) Lv5 and up: heal 4 HP every 10 seconds (PRD 2.4).
   */
  _applyRegen(dt) {
    const build = this.sceneTree?.nodes?.get('build_state')
    const amount = build?.regenPerInterval ?? 0
    const interval = build?.regenInterval ?? 10
    if (!amount || !interval) return
    if (this.state === DEAD) return
    if (this.hp >= this.maxHp) {
      this._regenTimer = 0
      return
    }
    this._regenTimer += dt
    while (this._regenTimer >= interval) {
      this._regenTimer -= interval
      this.hp = Math.min(this.maxHp, this.hp + amount)
    }
  }

  _startDash(move) {
    const dir = move.x !== 0 || move.y !== 0 ? move : this._facing
    this._dashDir = { x: dir.x, y: dir.y }
    this._dashTimer = this.cfg.dashDuration
    this._dashCooldown = this.cfg.dashCooldown
    this._invuln = Math.max(this._invuln, this.cfg.dashInvuln)
    this.animator?.setTrigger('dashing')
  }

  _die() {
    this.state = DEAD
    this._dashTimer = 0
    this.body.setVelocity(0, 0)
    this.animator?.setBool('alive', false)
    this.animator?.setTrigger('dead')
    this.emit('player_dead', {})
  }

  /**
   * Put the animation state machine back into a fresh-run shape.
   *
   * A run that ended in death leaves two things behind: the animator may
   * still sit in its terminal "dead" state, and the "dead" / "hurt" /
   * "dashing" triggers may still be unconsumed (the settlement screen
   * pauses the world, so the frame that would have consumed them never
   * ran). Both leak into the next run, which then starts out dead and
   * cannot move.
   */
  _resetAnimator() {
    const animator = this.animator
    if (!animator) return
    animator.setBool('alive', true)
    animator.setBool('moving', false)
    animator.resetTrigger('dead')
    animator.resetTrigger('hurt')
    animator.resetTrigger('dashing')
  }
}
