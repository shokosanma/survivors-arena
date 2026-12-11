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
    this.config = { ...this.config, ...(config || {}) }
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
