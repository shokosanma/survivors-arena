import MagnetOrbModule from '../modules/MagnetOrbModule.js'
import { loadJson } from './ConfigStore.js'

/**
 * Health orb — the green pickup that restores health.
 *
 * The magnetism is inherited from MagnetOrbModule; this subclass owns the
 * pickup rule and the life time. It is the twin of the experience orb:
 * same magnet, same contact check, different reward.
 *
 * The orb never over-heals: the player is clamped to `maxHp` and only the
 * amount that was really restored is shown in the floating number. A full
 * health bar that eats a green orb is a waste, so the drop itself is only
 * rolled while the player is actually hurt (config/progression.json ->
 * healthDrop.onlyWhenHurt).
 */

const ORB_RADIUS = 8
const PLAYER_RADIUS = 16
const CONTACT_DISTANCE = PLAYER_RADIUS + ORB_RADIUS + 4

export default class HealthOrb extends MagnetOrbModule {
  // Class fields, not ready(): the node is registered the moment it is
  // built, so the field can already be full when the cap is checked.
  age = 0
  state = 'idle'
  _collected = false
  _expired = false

  async ready() {
    this.cfg = await loadJson('config/progression.json')
    await super.ready()
    this._lifetime = Number(this.cfg?.healthDrop?.lifetimeSeconds) || 20
  }

  // === public API ===

  /** The orb is picked up: heal the player and remove the node. */
  collect() {
    if (this._collected) return false
    this._collected = true
    const here = this.gameObject
    const player = this.findByTag(this._targetTag || 'player')[0]
    const healed = Math.round(player?.heal?.(this.value) || 0)
    if (healed > 0) {
      this.sceneTree.nodes.get('hud')?.spawnFloat?.(`+${healed}`, here?.x ?? 0, here?.y ?? 0, 'heal')
    }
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

    this.age += dt

    // An old orb flies to the player instead of lying on the sand forever:
    // it is worthless when the player is back at full health, and the field
    // should not fill up with green dots. The flag keeps the magnet wide
    // open - the magnet range is rewritten every frame, so a one frame
    // override would be gone on the next frame.
    if (!this._expired && this.age >= this._lifetime) this._expired = true

    // The magnet range follows the player's effective pickup radius.
    this._magnetRange = this._expired
      ? Number.MAX_SAFE_INTEGER
      : (player.pickupRadius ?? this._magnetRange)
    if (this._expired) this.state = 'homing'

    super.update(dt)

    // The contact check runs in every state: the magnet only moves the orb,
    // the pickup is decided here.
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
