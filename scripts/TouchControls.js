import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'

const STYLE_ID = 'vg-touch-style'

const CSS = `
#touch-root { position:absolute; inset:0; pointer-events:none; }
#touch-zone-left {
  position:absolute; left:0; top:0; bottom:0; width:50%;
  pointer-events:auto; touch-action:none;
}
#touch-joystick-base {
  position:absolute; width:120px; height:120px; margin:-60px 0 0 -60px;
  border-radius:50%; border:2px solid rgba(239,224,189,0.55);
  background-color:rgba(42,31,22,0.22); background-repeat:no-repeat;
  opacity:0; transition:opacity 120ms ease-out;
}
#touch-joystick-base.active { opacity:0.5; }
#touch-joystick-knob {
  position:absolute; left:50%; top:50%; width:48px; height:48px; margin:-24px 0 0 -24px;
  border-radius:50%; background:rgba(239,224,189,0.75); border:2px solid rgba(42,31,22,0.6);
}
#touch-dash {
  position:absolute; right:calc(var(--safe-right, 0px) + 18px); bottom:calc(var(--safe-bottom, 0px) + 18px);
  /* The drawn size never changes (the player knows this button). */
  width:64px; height:64px;
  border-radius:50%; pointer-events:auto; touch-action:none;
  border:2px solid rgba(42,31,22,0.65); background-color:rgba(184,69,47,0.55);
  background-repeat:no-repeat; color:#efe0bd;
  font-family:"Press Start 2P", ui-monospace, monospace; font-size:9px; cursor:pointer;
  text-shadow:0 1px 0 rgba(30,20,12,0.9);
}
#touch-dash.cooling { background:rgba(60,48,36,0.55); }
#touch-dash.disabled { opacity:0.35; }
/* The remaining cooldown of the dash button: a wedge that shrinks while the
   button is cooling down (GDD: 冷却中变暗并显示剩余时间扇形). */
#touch-dash-fan {
  position:absolute; inset:0; border-radius:50%; pointer-events:none;
  background:conic-gradient(rgba(239,224,189,0.45) var(--dash-fan-deg, 0deg), rgba(0,0,0,0) 0deg);
  opacity:0; transition:opacity 120ms linear;
}
#touch-dash.cooling #touch-dash-fan { opacity:1; }
.touch-dash-label { position:relative; z-index:1; }
/* The invisible hit area of the dash button: the drawn button keeps its
   size, the finger gets >= 56 screen px (GDD 移动端方案). The base class
   lives in index.html (it is shared with the menu buttons). */
#touch-dash .vg-hit-area {
  width:var(--hit-dash, 64px); height:var(--hit-dash, 64px);
  border-radius:50%;
  /* The target hangs off the inner corner: the button owns the screen
     corner, so a centred hit area reaches past the edge of the screen on
     a phone and half of the finger target is nowhere to be touched. */
  left:auto; top:auto; right:0; bottom:0; transform:none;
}
/* The dash button keeps the "no gesture" rule: a finger that lands on it
   must never scroll the page. The shared .vg-hit-area class allows a
   vertical pan (that is what makes the option panels scrollable), so the
   button states its own rule again. */
#touch-dash .vg-hit-area { touch-action:none; }
`

function ensureStyle() {
  if (document.getElementById(STYLE_ID)) return
  const style = document.createElement('style')
  style.id = STYLE_ID
  style.textContent = CSS
  document.head.appendChild(style)
}

export default class TouchControls extends Node {
  async ready() {
    ensureStyle()
    const cfg = await loadJson('config/elements.json')
    this.cfg = cfg.touch
    this._ready = true

    this.root = document.createElement('div')
    this.root.id = 'touch-root'
    this.sceneTree.ui.mount(this.root)

    this._zone = document.createElement('div')
    this._zone.id = 'touch-zone-left'
    this.root.appendChild(this._zone)

    this._base = document.createElement('div')
    this._base.id = 'touch-joystick-base'
    this._knob = document.createElement('div')
    this._knob.id = 'touch-joystick-knob'
    this._base.appendChild(this._knob)
    this.root.appendChild(this._base)

    this._dash = document.createElement('button')
    this._dash.id = 'touch-dash'
    this._dash.type = 'button'
    this._dash.setAttribute('data-action', 'touchDash')
    // The label sits above the cooldown wedge: the button itself carries the
    // button art as an inline background image, so the wedge needs its own
    // element.
    this._dashLabel = document.createElement('span')
    this._dashLabel.className = 'touch-dash-label'
    this._dashLabel.textContent = '闪避'
    this._dash.appendChild(this._dashLabel)
    // The invisible hit area: it grows with the UI scale so that a finger
    // always hits 56 screen px, while the drawn button stays 64x64.
    this._dashHit = document.createElement('div')
    this._dashHit.className = 'vg-hit-area'
    this._dash.appendChild(this._dashHit)
    this._dashFan = document.createElement('div')
    this._dashFan.id = 'touch-dash-fan'
    this._dash.appendChild(this._dashFan)
    this.root.appendChild(this._dash)

    // The real icons replace the flat CSS shapes (assets/ui).
    this._base.style.backgroundImage = `url(${JSON.stringify(this.sceneTree.ui.assetUrl('joystick_base'))})`
    this._base.style.backgroundSize = 'cover'
    this._base.style.backgroundPosition = 'center'
    this._dash.style.backgroundImage = `url(${JSON.stringify(this.sceneTree.ui.assetUrl('dash_button'))})`
    this._dash.style.backgroundSize = 'cover'
    this._dash.style.backgroundPosition = 'center'

    this._joystickPointerId = null
    this._dashPointerId = null
    // A tap can start and end between two frames; the pending flag keeps the
    // one-shot alive until the player actually consumes it.
    this._dashPending = false
    this._registerTouchActions()
    this._origin = { x: 0, y: 0 }
    this._current = { x: 0, y: 0 }
    this._vector = { x: 0, y: 0 }
    this._magnitude = 0
    this._basePos = { x: 480, y: 270 }

    this._onDown = (e) => this._handleDown(e)
    this._onMove = (e) => this._handleMove(e)
    this._onUp = (e) => this._handleUp(e)
    this._zone.addEventListener('pointerdown', this._onDown, { passive: false })
    this._zone.addEventListener('pointermove', this._onMove, { passive: false })
    this._zone.addEventListener('pointerup', this._onUp, { passive: false })
    this._zone.addEventListener('pointercancel', this._onUp, { passive: false })
    this._onDashDown = (e) => this._handleDashDown(e)
    this._onDashUp = (e) => this._handleDashUp(e)
    this._dash.addEventListener('pointerdown', this._onDashDown, { passive: false })
    this._dash.addEventListener('pointerup', this._onDashUp, { passive: false })
    this._dash.addEventListener('pointercancel', this._onDashUp, { passive: false })
  }

  // === public API ===

  /** Movement state consumed by InputResolver. */
  getInputState() {
    return {
      active: this._joystickPointerId !== null,
      vector: { x: this._vector.x, y: this._vector.y },
      origin: { x: this._origin.x, y: this._origin.y },
      current: { x: this._current.x, y: this._current.y },
      pointerId: this._joystickPointerId,
    }
  }

  setEnabled(enabled) {
    this._dash.classList.toggle('disabled', !enabled)
    if (!enabled) this._releaseJoystick()
  }

  // === lifecycle ===

  update() {
    if (!this._ready) return
    const inputMap = this.sceneTree.inputMap
    const active = this._joystickPointerId !== null
    const v = this._vector

    inputMap.inject('touch_move_right', { held: active && v.x > 0 })
    inputMap.inject('touch_move_down', { held: active && v.y > 0 })
    inputMap.inject('touch_move_left', { held: active && v.x < 0 })
    inputMap.inject('touch_move_up', { held: active && v.y < 0 })

    // update() is the single writer of the touch dash state, so a tap that
    // starts and ends inside one frame still reaches the player.
    inputMap.inject('touch_dash', {
      pressed: this._dashPending,
      held: this._dashPointerId !== null,
    })
    this._dashPending = false

    this._updateDashCooldown()
    this._updateBasePosition()
  }

  /**
   * The dash button shows its cooldown: it dims (`.cooling`) and a wedge
   * shows the remaining time. The state is written every frame, not in a
   * getter: a snapshot must never be the only thing that changes the DOM.
   */
  _updateDashCooldown() {
    const player = this.sceneTree.nodes.get('player')
    const remaining = Math.max(0, Number(player?.dashCooldownRemaining) || 0)
    const total = Math.max(0.001, Number(player?.cfg?.dashCooldown) || 2.2)
    const ratio = remaining > 0 ? Math.min(1, remaining / total) : 0
    this._dash.classList.toggle('cooling', remaining > 0)
    this._dash.style.setProperty('--dash-fan-deg', `${Math.round(ratio * 360)}deg`)
    this._dashCooldownRatio = ratio
    this._dashCooldownRemaining = remaining
  }

  runtimeState() {
    const player = this.sceneTree.nodes.get('player')
    const dashReady = !player || player.dashCooldownRemaining <= 0
    return {
      touchDebug: {
        active: this._joystickPointerId !== null,
        pointerId: this._joystickPointerId,
        origin: { ...this._origin },
        current: { ...this._current },
        vector: { ...this._vector },
        magnitude: this._magnitude,
        maxRadius: this.cfg.joystickRadius,
        base: { ...this._basePos },
        dashPointerId: this._dashPointerId,
      },
      dashReady,
      // The remaining cooldown of the dash button (0..1) and its seconds.
      dashCooldownRatio: this._dashCooldownRatio ?? 0,
      dashCooldownRemaining: this._dashCooldownRemaining ?? 0,
      joystickEnabled: this._joystickPointerId !== null,
    }
  }

  destroy() {
    this._zone?.removeEventListener('pointerdown', this._onDown)
    this._zone?.removeEventListener('pointermove', this._onMove)
    this._zone?.removeEventListener('pointerup', this._onUp)
    this._zone?.removeEventListener('pointercancel', this._onUp)
    this._dash?.removeEventListener('pointerdown', this._onDashDown)
    this._dash?.removeEventListener('pointerup', this._onDashUp)
    this._dash?.removeEventListener('pointercancel', this._onDashUp)
    const inputMap = this.sceneTree.inputMap
    for (const action of ['touch_move_up', 'touch_move_down', 'touch_move_left', 'touch_move_right', 'touch_dash']) {
      inputMap?.clearInjection(action)
    }
    this._dashPending = false
    this.root?.remove()
    this.root = null
  }

  // === internals ===

  /**
   * The touch actions live in their own namespace with empty key bindings.
   * The input-map schema forbids empty key lists, so the namespace is declared
   * here instead of in config/input-map.json: the keyboard fallback is always
   * false and only injected touch state can drive them.
   */
  _registerTouchActions() {
    const inputMap = this.sceneTree.inputMap
    if (!inputMap) return
    for (const action of ['touch_move_up', 'touch_move_down', 'touch_move_left', 'touch_move_right', 'touch_dash']) {
      if (!inputMap.keys[action]) inputMap.keys[action] = []
    }
  }

  _canControl() {
    const manager = this.sceneTree.nodes.get('game_manager')
    if (!manager) return false
    return manager.getSceneState() === 'combat'
  }

  _clientToLogical(clientX, clientY) {
    const root = this.sceneTree.ui?.root
    if (!root) return { x: clientX, y: clientY }
    const rect = root.getBoundingClientRect()
    const logicalW = Number(this.scene?.game?.config?.width) || 960
    const logicalH = Number(this.scene?.game?.config?.height) || 540
    const sx = rect.width / logicalW || 1
    const sy = rect.height / logicalH || 1
    return { x: (clientX - rect.left) / sx, y: (clientY - rect.top) / sy }
  }

  _handleDown(event) {
    if (!this._canControl()) return
    if (this._joystickPointerId !== null) return
    event.preventDefault()
    event.stopPropagation()
    this._joystickPointerId = event.pointerId
    try {
      this._zone.setPointerCapture(event.pointerId)
    } catch { /* capture is best effort */ }
    const p = this._clientToLogical(event.clientX, event.clientY)
    this._origin = { x: p.x, y: p.y }
    this._current = { x: p.x, y: p.y }
    this._vector = { x: 0, y: 0 }
    this._base.classList.add('active')
  }

  _handleMove(event) {
    if (event.pointerId !== this._joystickPointerId) return
    event.preventDefault()
    event.stopPropagation()
    const p = this._clientToLogical(event.clientX, event.clientY)
    this._current = { x: p.x, y: p.y }
    const dx = p.x - this._origin.x
    const dy = p.y - this._origin.y
    const len = Math.hypot(dx, dy)
    const max = this.cfg.joystickRadius
    if (len < this.cfg.joystickDeadZone) {
      this._vector = { x: 0, y: 0 }
      this._magnitude = 0
      return
    }
    this._vector = { x: dx / len, y: dy / len }
    this._magnitude = Math.min(len, max)
  }

  _handleUp(event) {
    if (event.pointerId !== this._joystickPointerId) return
    event.preventDefault()
    event.stopPropagation()
    this._releaseJoystick()
  }

  _handleDashDown(event) {
    if (!this._canControl()) return
    event.preventDefault()
    event.stopPropagation()
    if (this._dashPointerId !== null) return
    this._dashPointerId = event.pointerId
    this._dashPending = true
    try {
      this._dash.setPointerCapture(event.pointerId)
    } catch { /* capture is best effort */ }
  }

  _handleDashUp(event) {
    if (event.pointerId !== this._dashPointerId) return
    event.preventDefault()
    event.stopPropagation()
    this._dashPointerId = null
  }

  _releaseJoystick() {
    this._joystickPointerId = null
    this._vector = { x: 0, y: 0 }
    this._magnitude = 0
    this._base.classList.remove('active')
    const inputMap = this.sceneTree.inputMap
    inputMap.inject('touch_move_up', { held: false })
    inputMap.inject('touch_move_down', { held: false })
    inputMap.inject('touch_move_left', { held: false })
    inputMap.inject('touch_move_right', { held: false })
  }

  /** Place the joystick base below the player, in logical UI pixels. */
  _updateBasePosition() {
    const player = this.sceneTree.nodes.get('player')
    const cam = this.scene.cameras?.main
    if (!player || !cam) return
    const world = player.getPhysicsObject()
    const view = cam.worldView
    const logicalW = Number(this.scene?.game?.config?.width) || 960
    const logicalH = Number(this.scene?.game?.config?.height) || 540
    const x = (world.x - view.x) * cam.zoom
    const y = (world.y - view.y) * cam.zoom + logicalH * this.cfg.joystickVerticalOffsetRatio
    // The base has to stay inside the safe area: it may never be covered by
    // the notch, the rounded corners or the home indicator (GDD 安全区适配).
    const clamped = this._clampToSafeArea(x, y, logicalW, logicalH)
    this._basePos = { x: clamped.x, y: clamped.y }
    this._base.style.left = `${clamped.x}px`
    this._base.style.top = `${clamped.y}px`
    const max = this.cfg.joystickRadius
    const len = Math.hypot(this._vector.x, this._vector.y)
    const offset = len > 0 ? this._magnitude : 0
    this._knob.style.transform = `translate(${this._vector.x * offset}px, ${this._vector.y * offset}px)`
  }

  /**
   * Keep the joystick base inside the safe area.
   *
   * The safe insets are published as CSS variables on the common ancestor of
   * the DOM layers (see HUD._applySafeArea); they are read here in logical
   * pixels.
   */
  _clampToSafeArea(x, y, logicalW, logicalH) {
    const root = this.sceneTree.ui?.root
    const style = root ? getComputedStyle(root) : null
    const read = (name) => {
      if (!style) return 0
      const value = parseFloat(style.getPropertyValue(name))
      return Number.isFinite(value) ? value : 0
    }
    const safeTop = read('--safe-top')
    const safeRight = read('--safe-right')
    const safeBottom = read('--safe-bottom')
    const safeLeft = read('--safe-left')
    const radius = this.cfg.joystickRadius
    const minX = safeLeft + radius
    const maxX = logicalW - safeRight - radius
    const minY = safeTop + radius
    const maxY = logicalH - safeBottom - radius
    return {
      x: Math.min(Math.max(x, minX), Math.max(minX, maxX)),
      y: Math.min(Math.max(y, minY), Math.max(minY, maxY)),
    }
  }
}
