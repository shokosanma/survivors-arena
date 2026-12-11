import UpgradeChoiceModule from '../modules/UpgradeChoiceModule.js'
import { random } from './random.js'

/**
 * Upgrade choice — the three-card level-up overlay.
 *
 * The card structure, the 1/2/3 keyboard shortcuts and the DOM teardown all
 * come from UpgradeChoiceModule; this subclass only owns the wiring:
 *
 *   - the card pool is rolled by Progression (seeded PRNG, plan D21), so the
 *     offered set is deterministic even though the module shuffles the cards
 *     for display;
 *   - the world is frozen while the overlay is open and thawed when it closes.
 *
 * Freezing uses `scene.sys.pause()` / `scene.sys.resume()` (the Systems API).
 * `scene.scene.pause()` is a *queued* ScenePlugin operation: under runtime
 * control the game loop is stepped by the harness, so a queued pause could
 * stay pending forever and the world would keep running behind the cards.
 */

const SCENE_STATUS = {
  CREATING: 4,
  RUNNING: 5,
  PAUSED: 6,
}

export default class UpgradeChoice extends UpgradeChoiceModule {
  ready() {
    // The base module validates its config on ready(): it wants a non-empty
    // card pool and a select callback. In this project both are owned by the
    // subclass — the pool is rolled per level-up by Progression — so hand the
    // module stand-ins before delegating.
    const c = this.config || (this.config = {})
    if (!Array.isArray(c.buffPool) || c.buffPool.length === 0) {
      c.buffPool = [{ id: 'pending', label: '…', desc: '', category: 'skill', icon: '' }]
    }
    if (typeof c.onSelect !== 'function') c.onSelect = () => {}

    super.ready()

    this._buffPool = this._buffPool || []
    this._onSelect = (option) => this._apply(option)
    this._onClose = () => this._resume()
    this._frozen = false
    this._ready = true
  }

  // === public API ===

  /** Show the overlay with a freshly rolled card set. */
  show() {
    const progression = this.sceneTree.nodes.get('progression')
    if (!progression) return

    const options = progression.rollOptions()
    if (!options || options.length === 0) return

    // The module shuffles the pool it is given; handing it exactly the rolled
    // set keeps the choice deterministic even though the display order is not.
    this._buffPool = options

    const parent = document.querySelector(this._mountSelector)
    if (!parent) {
      console.warn(`[UpgradeChoice] No element matches "${this._mountSelector}"`)
      return
    }

    this._freeze()
    // The base module shuffles the cards with Math.random(); the project uses
    // one seeded PRNG for every piece of combat randomness (plan D21), so the
    // display order is drawn from that stream instead.
    const nativeRandom = Math.random
    Math.random = random
    try {
      super.show()
    } finally {
      Math.random = nativeRandom
    }
    // The base module aborts silently when it cannot mount; never stay frozen.
    if (!this.isVisible()) this._resume()
  }

  /** Close the overlay and thaw the world. */
  hide() {
    super.hide()
    this._resume()
  }

  // === internals ===

  _apply(option) {
    const progression = this.sceneTree.nodes.get('progression')
    progression?.applyOption?.(option)
    const skillSystem = this.sceneTree.nodes.get('skill_system')
    // Only the upgraded skill becomes ready again. Resetting every cooldown
    // would hand the player a free "all skills ready" on every level up and
    // quietly bypass the cooldown rule (Lead Q4).
    if (option?.kind === 'skill') skillSystem?.resetSlot?.(option.id)
    else skillSystem?.onSkillLevelChanged?.(option?.id)
    const hud = this.sceneTree.nodes.get('hud')
    hud?.refresh?.()
  }

  _freeze() {
    if (this._frozen) return
    this._frozen = true
    this.sceneTree.running = false
    const sys = this.scene?.sys
    if (!sys) return
    const status = sys.settings.status
    if (status === SCENE_STATUS.PAUSED) return
    if (status === SCENE_STATUS.CREATING) {
      this.scene.events.once('create', () => {
        if (this._frozen) this._pauseSceneNow()
      })
      return
    }
    this._pauseSceneNow()
  }

  _pauseSceneNow() {
    const sys = this.scene?.sys
    if (!sys) return
    if (sys.settings.status === SCENE_STATUS.RUNNING) sys.pause()
  }

  _resume() {
    if (!this._frozen) return
    this._frozen = false
    this.sceneTree.running = true
    const sys = this.scene?.sys
    if (!sys) return
    if (sys.settings.status === SCENE_STATUS.PAUSED) sys.resume()
  }
}
