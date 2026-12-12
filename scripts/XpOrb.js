import MagnetOrbModule from '../modules/MagnetOrbModule.js'
import { loadJson } from './ConfigStore.js'

/**
 * Experience orb.
 *
 * The magnetism itself is inherited from MagnetOrbModule — this subclass only
 * adds the pickup rule, the orb age and the 25-second auto-fly (plan D7).
 *
 * Age rules (plan D8): the age accumulates with dt, it does not advance during
 * the quiet phase, and it never resets. While the world is frozen (pause menu
 * or the upgrade overlay) the whole scene stops updating, so the age freezes
 * with everything else.
 */

const ORB_RADIUS = 6
const PLAYER_RADIUS = 16
const CONTACT_DISTANCE = PLAYER_RADIUS + ORB_RADIUS + 4

export default class XpOrb extends MagnetOrbModule {
  // The state lives in class fields, not in ready(): the node is registered
  // the moment it is built, so the field can already be full and the cap can
  // send the oldest orb to the player before ready() has run. ready() must
  // not wipe that decision.
  age = 0
  state = 'idle'
  _forcedHoming = false
  _collected = false
  // The experience of this orb was already granted (the boss arrival settles
  // the whole supply at once).
  _settled = false

  async ready() {
    this.cfg = await loadJson('config/progression.json')
    await super.ready()

    // The spawn order tells the progression which orb is the oldest one, the
    // one that flies to the player when the on-screen cap is reached.
    this.spawnOrder = this.config?.spawnOrder ?? 0
    this._lifetime = this.cfg.orbLifetimeSeconds ?? 25
  }

  // === public API ===

  /**
   * Grant the experience of this orb at once, without taking it off the
   * field.
   *
   * The boss arrival must not lose the last supply of the quiet phase
   * (prd.md 9.1): the experience is settled immediately, the orb still flies
   * to the player and leaves the field when it gets there.
   * @returns {boolean} true when the experience was granted
   */
  settleExperience() {
    if (this._collected || this._settled) return false
    // The node may still be building (its ready() is asynchronous), so the
    // value is read from the configuration as well. An orb without a value
    // is settled by the next sweep.
    const amount = Number(this.config?.value ?? this.value)
    if (!Number.isFinite(amount) || amount <= 0) return false
    this._settled = true
    const here = this.gameObject
    this.sceneTree.nodes.get('hud')?.spawnFloat?.(`+${amount}`, here?.x ?? 0, here?.y ?? 0)
    this.sceneTree.nodes.get('progression')?.collectOrb?.(amount, this)
    return true
  }

  /**
   * Send the orb to the player no matter how far away it is.
   *
   * With `immediate` the orb flies faster than the magnet would carry it:
   * the supply of the boss arrival has to be settled right away, not after
   * a slow flight across the arena (prd.md 9.1).
   * @param {boolean} [immediate] a fast flight
   */
  forceHoming(immediate = false) {
    this._forcedHoming = true
    this.state = 'homing'
    if (immediate) {
      // The supply of the boss arrival crosses the arena in a fraction of a
      // second: it has to be eaten, not watched.
      this._maxSpeed = 6000
      this._acceleration = 30000
    }
  }

  /** The orb is picked up: hand the value over and remove the node. */
  collect() {
    if (this._collected) return false
    this._collected = true
    const here = this.gameObject
    // PRD 2.5: the pickup shows a floating number next to the orb. An orb
    // whose experience was already granted (the boss arrival settles the
    // whole supply at once) showed its number then - it must not show it
    // twice.
    if (!this._settled) {
      this.sceneTree.nodes.get('hud')?.spawnFloat?.(`+${this.value}`, here?.x ?? 0, here?.y ?? 0)
    }
    const progression = this.sceneTree.nodes.get('progression')
    // An orb whose experience was already granted (the boss arrival) must
    // not pay twice.
    if (!this._settled) progression?.collectOrb?.(this.value, this)
    try {
      this.removeSelf()
    } catch {
      // The node may already be gone.
    }
    return true
  }

  // === lifecycle ===

  update(dt) {
    if (this._collected) return
    const player = this.findByTag(this._targetTag || 'player')[0]
    if (!player) return

    // The magnet range follows the player's effective pickup radius.
    const pickupRadius = player.pickupRadius ?? this._magnetRange
    if (this._forcedHoming) {
      this._magnetRange = Number.MAX_SAFE_INTEGER
      this.state = 'homing'
    } else {
      this._magnetRange = pickupRadius
    }

    // The age does not advance during the quiet phase (PRD 2.5).
    const phase = this.sceneTree.nodes.get('wave_director')?.phase
    if (phase !== 'quiet') this.age += dt

    if (!this._forcedHoming && this.age >= this._lifetime) this.forceHoming()

    super.update(dt)

    // The contact check runs in every state: the magnet only moves the orb,
    // the pickup is decided here. Gating it on `state !== 'homing'` meant an
    // orb that entered the magnet range flew onto the player and stayed
    // there forever, so the experience was never granted.
    const here = this.gameObject
    const target = player.getPhysicsObject?.()
    if (here && target) {
      const dist = Math.hypot(here.x - target.x, here.y - target.y)
      if (dist <= CONTACT_DISTANCE) {
        this.collect()
        return
      }
      if (dist < this._magnetRange) this.state = 'homing'
      else this.state = 'idle'
    }
  }

  runtimeState() {
    const obj = this.gameObject
    return {
      id: this.id,
      age: this.age,
      state: this.state,
      value: this.value,
      x: obj?.x ?? 0,
      y: obj?.y ?? 0,
    }
  }
}
