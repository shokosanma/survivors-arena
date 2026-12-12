import { Node } from '../engine/Node.js'

/**
 * The base class of every pooled skill effect.
 *
 * A pooled effect is never removed from the tree. When it expires it is
 * *deactivated*: `enabled = false` means the engine neither updates it nor
 * returns it from a tag query, and the visual is hidden. Reactivating it
 * rebuilds the state from a fresh configuration.
 *
 * `enabled = false` is the engine level switch (SceneTree.propagateUpdate
 * and SceneTree.findByTag both honour it), which is why the pool can keep
 * the instances around without them ever costing a frame.
 */
/** The configuration keys that hold a node reference. */
const NODE_REFERENCE_KEYS = ['build', 'system', 'pool']

export default class SkillEffect extends Node {
  ready() {
    this.active = false
    this.skillCategory = this.config.skillCategory || 'zone'
    this.templateKey = this.config.templateKey || ''
    this.poolSeq = 0
    this.enabled = false
    this.getVisualObject()?.setVisible?.(false)
    this.resetState()
    this._ready = true
  }

  // === pool protocol ===

  /**
   * Take the instance into use.
   * @param {object} config the effect configuration
   */
  activate(config) {
    const payload = { ...(config || {}) }
    // The node references (the build, the skill system, the pool) stay
    // reachable as this.config.build & co, but they are not enumerable: a
    // runtime snapshot has to be able to serialise the configuration, and a
    // node reference would make it circular.
    const refs = {}
    for (const key of NODE_REFERENCE_KEYS) {
      if (key in payload) {
        refs[key] = payload[key]
        delete payload[key]
      }
    }
    this.config = { ...this.config, ...payload }
    for (const [key, value] of Object.entries(refs)) {
      Object.defineProperty(this.config, key, {
        value,
        enumerable: false,
        configurable: true,
        writable: true,
      })
    }
    this.active = true
    this.enabled = true
    this.skillCategory = this.config.skillCategory || this.skillCategory
    this.templateKey = this.config.templateKey || this.templateKey
    this.getVisualObject()?.setVisible?.(true)
    this.resetState()
    this.onActivate?.()
  }

  /** Put the instance back into the pool. */
  deactivate() {
    this.active = false
    this.enabled = false
    this.getVisualObject()?.setVisible?.(false)
    this.resetState()
    this.onDeactivate?.()
  }

  /** Clear the per-use state (overridden by the concrete effects). */
  resetState() {}

  // === lifecycle ===

  update(dt) {
    if (!this._ready || !this.active) return
    this.updateEffect(dt)
  }

  /** The per-frame behaviour of the concrete effect. */
  updateEffect(dt) {}

  runtimeState() {
    return {
      id: this.id,
      active: this.active,
      category: this.skillCategory,
      template: this.templateKey,
    }
  }
}
