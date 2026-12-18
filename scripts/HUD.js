import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'

const STYLE_ID = 'vg-hud-style'
const LOGICAL_HEIGHT = 540
const LOGICAL_WIDTH = 960
const FLOAT_LIFE = 0.7

const CSS = `
#hud-root {
  position:absolute; inset:0; pointer-events:none;
  font-family:"Press Start 2P", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
#hud-root[hidden] { display:none; }
#hud-timer {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + 8px);
  width:72px; height:72px; display:flex; align-items:center; justify-content:center;
}
#hud-timer svg { position:absolute; inset:0; width:72px; height:72px; }
#hud-timer .ring-track { fill:none; stroke:rgba(30,22,14,0.55); stroke-width:5; }
#hud-timer .ring-fill {
  fill:none; stroke:#b8452f; stroke-width:5; stroke-linecap:round;
  transition:stroke-dashoffset 120ms linear;
}
#hud-timer-digits {
  position:relative; font-size:15px; letter-spacing:1px; color:#2a1f16;
  text-shadow:0 1px 0 rgba(255,240,200,0.55);
}
#hud-timer-label {
  position:absolute; top:74px; left:50%; transform:translateX(-50%);
  font-size:7px; color:#efe0bd; text-shadow:0 1px 2px rgba(0,0,0,0.8);
  white-space:nowrap;
}
#hud-active-slots, #hud-passive-slots { position:absolute; display:flex; gap:6px; }
/* Active row sits in the bottom-left corner; the passive row is lifted above
   the touch dash button, which owns the bottom-right corner. The offset is
   derived from the dash button size, so the row follows it when the button
   grows on a phone (the touch target must stay >= 56 screen px). */
#hud-active-slots { left:calc(var(--safe-left, 0px) + 16px); bottom:calc(var(--safe-bottom, 0px) + 16px); }
#hud-passive-slots {
  right:calc(var(--safe-right, 0px) + 16px);
  bottom:calc(var(--safe-bottom, 0px) + var(--hit-dash, 64px) + 24px);
}
.hud-slot {
  width:34px; height:34px; border:1px solid rgba(42,31,22,0.65);
  background:rgba(24,18,12,0.35); display:flex; align-items:center; justify-content:center;
}
.hud-slot img { width:28px; height:28px; image-rendering:pixelated; filter:grayscale(1) brightness(0.75); opacity:0.55; }
.hud-slot { position:relative; }
.hud-slot .hud-slot-level {
  position:absolute; right:1px; bottom:0px; font-size:7px; line-height:1;
  color:#efe0bd; text-shadow:0 1px 0 rgba(0,0,0,0.9);
}
.hud-slot.is-locked { opacity:0.4; }
.hud-slot.is-cooling { border-color:rgba(120,140,170,0.8); }
.hud-slot.is-ready { border-color:rgba(239,224,189,0.9); }
.hud-slot.is-no-target { border-color:rgba(184,69,47,0.75); }
/* The upgrade pulse: the player must see that the build changed, not only
   that a number went up (PRD: 技能升级必须有独立的视觉标识). */
.hud-slot.is-upgraded {
  border-color:#ffd66b;
  animation:vg-slot-upgrade 600ms ease-out;
}
@keyframes vg-slot-upgrade {
  0%   { transform:scale(1);    box-shadow:0 0 0 rgba(255,214,107,0); }
  30%  { transform:scale(1.35); box-shadow:0 0 14px rgba(255,214,107,0.95); }
  100% { transform:scale(1);    box-shadow:0 0 0 rgba(255,214,107,0); }
}
#hud-level, #hud-kills {
  position:absolute; font-size:9px; line-height:1.4; color:#efe0bd;
  text-shadow:0 1px 0 rgba(0,0,0,0.85); letter-spacing:1px;
}
#hud-level { left:calc(var(--safe-left, 0px) + var(--hud-level-x, 8px)); top:calc(var(--safe-top, 0px) + var(--hud-level-y, 62px)); }
#hud-kills { left:calc(var(--safe-left, 0px) + var(--hud-kills-x, 8px)); top:calc(var(--safe-top, 0px) + var(--hud-kills-y, 78px)); }
#hud-boss-bar {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + var(--hud-bossbar-y, 84px));
  width:var(--hud-bossbar-width, 360px); height:var(--hud-bossbar-height, 12px);
  display:none; border:1px solid rgba(42,31,22,0.8); background:rgba(24,18,12,0.55);
}
#hud-boss-bar.is-visible { display:block; }
#hud-boss-bar .hud-boss-seg { position:absolute; top:1px; height:8px; background:#b8452f; }
#hud-boss-bar .hud-boss-seg.is-empty { background:rgba(120,80,50,0.35); }
#hud-boss-berserk {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + var(--hud-bossberserk-y, 98px)); font-size:8px; color:#e0a870; display:none;
  align-items:center; white-space:nowrap;
}
#hud-boss-berserk.is-visible { display:flex; }
/* The boss phase name (监工 / 沙暴 / 深渊) sits right above the health bar. */
#hud-boss-phase {
  position:absolute; left:var(--hud-bossphase-x, 270px); transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + var(--hud-bossphase-y, 90px));
  font-size:9px; letter-spacing:3px; color:#e0a870; display:none;
  text-shadow:0 1px 0 rgba(0,0,0,0.9); white-space:nowrap;
}
#hud-boss-phase.is-visible { display:block; }
/* The sand storm safe zone: the player has to know where it is (Edge 14). */
#hud-safezone {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + var(--hud-safezone-y, 140px));
  padding:4px 12px; font-size:9px; letter-spacing:1px; color:#9fd8e8;
  background:rgba(16,34,40,0.78); border:1px solid rgba(159,216,232,0.9);
  display:none; white-space:nowrap;
}
#hud-safezone.is-visible { display:block; }
#hud-enemy-hint {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + var(--hud-hint-y, 120px)); padding:4px 10px; font-size:9px;
  color:#efe0bd; background:rgba(24,18,12,0.72); border:1px solid rgba(138,108,70,0.9);
  opacity:0; transition:opacity 180ms linear; pointer-events:none; white-space:nowrap;
}
#hud-enemy-hint.is-visible { opacity:1; }
#hud-banner {
  position:absolute; left:50%; top:var(--hud-banner-y, 38%); transform:translate(-50%,-50%);
  font-size:16px; letter-spacing:3px; color:#efe0bd; opacity:0;
  text-shadow:0 2px 0 rgba(0,0,0,0.9); pointer-events:none; white-space:nowrap;
}
#hud-banner.is-visible { opacity:1; }
#hud-boss-dim {
  position:absolute; inset:0; pointer-events:none; opacity:0;
  box-shadow:inset 0 0 90px rgba(90,20,10,0.85), inset 0 0 18px rgba(184,69,47,0.5);
  transition:opacity 400ms linear;
}
#hud-boss-dim.is-visible { opacity:1; }
/* Floating pickup numbers (PRD 2.5: 拾取时数值上升 + 一个飘出的数字).
   The element is positioned in HUD coordinates; the rise and the fade are
   driven from the game clock, so a frozen world freezes the number too. */
.hud-float {
  position:absolute; transform:translate(-50%,-50%);
  font-size:11px; letter-spacing:1px; color:#9fd6ff;
  text-shadow:0 1px 0 rgba(0,0,0,0.9);
  pointer-events:none; white-space:nowrap; opacity:0;
}
.hud-float.is-crit { color:#ffd66b; }
/* The health pickup shows its number in the same green as the health bar,
   so the player reads it as "life" and not as "experience". */
.hud-float.is-heal { color:#7dff4d; }
#hud-pause {
  position:absolute; right:calc(var(--safe-right, 0px) + 12px); top:calc(var(--safe-top, 0px) + 12px);
  /* The drawn size never changes; the invisible hit area below grows. */
  width:44px; height:44px; pointer-events:auto; cursor:pointer;
  border:1px solid rgba(42,31,22,0.7); background:rgba(24,18,12,0.45); color:#efe0bd;
  font-size:14px; line-height:1; display:flex; align-items:center; justify-content:center;
}
#hud-pause .vg-hit-area {
  width:var(--hit-pause, 44px); height:var(--hit-pause, 44px);
  /* The pause button sits in the top right corner: the hit area grows
     inwards (left / down) so that it never reaches over the top edge of
     the screen, where a finger cannot reach it. */
  left:auto; top:0; right:0; bottom:auto; transform:none;
}
#hud-pause:hover { background:rgba(70,52,32,0.7); }
/* Portrait: the build rows become two vertical columns on the right edge,
   clear of the dash button in the bottom-right corner. */
#hud-root.portrait #hud-active-slots,
#hud-root.portrait #hud-passive-slots {
  flex-direction:column; bottom:auto; top:calc(var(--safe-top, 0px) + 84px); left:auto;
}
#hud-root.portrait #hud-passive-slots { right:calc(var(--safe-right, 0px) + 12px); }
#hud-root.portrait #hud-active-slots { right:calc(var(--safe-right, 0px) + 54px); }
#hud-root.portrait #hud-timer { top:calc(var(--safe-top, 0px) + 4px); }
`

function ensureStyle() {
  if (document.getElementById(STYLE_ID)) return
  const style = document.createElement('style')
  style.id = STYLE_ID
  style.textContent = CSS
  document.head.appendChild(style)
}

function makeEl(tag, className, text) {
  const el = document.createElement(tag)
  if (className) el.className = className
  if (text !== undefined) el.textContent = text
  return el
}

export default class HUD extends Node {
  async ready() {
    ensureStyle()
    this.elements = (await loadJson('config/elements.json')).hud
    this._ready = true

    this.root = makeEl('div')
    this.root.id = 'hud-root'
    this.root.hidden = true
    this.sceneTree.ui.mount(this.root)

    this._buildTimer()
    this._buildSlots()
    this._buildPauseButton()
    this._buildCombatHud()
    this._applyCombatLayout()

    this.hpBar = this.getChild('HpBar')
    this.xpBar = this.getChild('XpBar')
    this._buildBarPlates()

    this._safeProbe = document.createElement('div')
    // A stable id: the probe is found by its id, not by the text of its
    // style attribute (a test injects a padding into it, which replaces the
    // env() shorthand and would make the probe unfindable).
    this._safeProbe.id = 'vg-safe-probe'
    this._safeProbe.style.cssText = [
      'position:absolute', 'top:0', 'left:0', 'width:0', 'height:0',
      'visibility:hidden', 'pointer-events:none',
      'padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)',
    ].join(';')
    document.body.appendChild(this._safeProbe)
    this._onResize = () => this._applySafeArea()
    window.addEventListener('resize', this._onResize)
    window.addEventListener('orientationchange', this._onResize)
    this._applySafeArea()
    this._publishUiScale()

    this._hpRate = 1
    this._xpRate = 0
    this._timerText = '4:20'
    this._timerRatio = 1
    this._timerMode = 'countdown'
    this._level = 1
    this._kills = 0
    this._bossBarRatio = 0
    this._banner = ''
    this._announcedTypes = []
    this._hintTimer = 0
    this._hintText = ''
    this._floats = []
    this._skillLevels = {}
    this._upgradePulse = {}
  }

  /** Re-read the build and the run state (called after an upgrade). */
  refresh() {
    this.update(0)
  }

  /**
   * Push the combat HUD coordinates from config/elements.json into the CSS
   * custom properties, so the layout can be retuned without touching the
   * stylesheet. The logical frame is a fixed 960x540.
   */
  _applyCombatLayout() {
    const c = this.elements?.combat
    if (!c || !this.root) return
    const set = (name, value) => {
      if (value === undefined || value === null) return
      this.root.style.setProperty(name, `${value}px`)
    }
    set('--hud-level-x', c.level?.x)
    set('--hud-level-y', c.level?.y)
    set('--hud-kills-x', c.kills?.x)
    set('--hud-kills-y', c.kills?.y)
    set('--hud-bossbar-y', c.bossBar?.y)
    set('--hud-bossbar-width', c.bossBar?.width)
    set('--hud-bossbar-height', c.bossBar?.height)
    set('--hud-bossberserk-y', c.bossBerserk?.y)
    set('--hud-bossphase-x', c.bossPhase?.x)
    set('--hud-bossphase-y', c.bossPhase?.y)
    set('--hud-safezone-y', c.safeZone?.y)
    set('--hud-hint-y', c.hint?.y)
    // The banner is anchored to the vertical middle of the frame.
    if (c.banner?.y !== undefined) {
      this.root.style.setProperty('--hud-banner-y', `${(c.banner.y / LOGICAL_HEIGHT) * 100}%`)
    }
  }

  // === public API ===

  setVisible(visible) {
    if (this.root) this.root.hidden = !visible
    // The status bars are Phaser objects, so they need their own visibility.
    this.hpBar?.container?.setVisible?.(visible)
    this.xpBar?.container?.setVisible?.(visible)
    this._barPlates?.forEach((plate) => plate.setVisible(visible))
  }

  setPortraitLayout(portrait) {
    if (this.root) this.root.classList.toggle('portrait', !!portrait)
    // The letterbox changes the size of the canvas box, so the UI scale has
    // to be published again (the scene may be paused here: update() is not
    // running).
    this._publishUiScale()
  }

  /**
   * Show a floating number over a world position (PRD 2.5).
   * The world point is projected into HUD coordinates through the main
   * camera, so the number sits exactly where the pickup happened.
   */
  spawnFloat(text, worldX, worldY, tone = 'xp') {
    const pos = this.worldToHud(worldX, worldY)
    if (!pos || !this.root) return null
    const toneClass = tone === 'crit' ? ' is-crit' : (tone === 'heal' ? ' is-heal' : '')
    const el = makeEl('div', `hud-float${toneClass}`, text)
    el.style.left = `${pos.x}px`
    el.style.top = `${pos.y}px`
    this.root.appendChild(el)
    this._floats.push({ el, age: 0, life: FLOAT_LIFE })
    return el
  }

  /** Project a world point into HUD coordinates. */
  worldToHud(worldX, worldY) {
    const cam = this.sceneTree.nodes.get('camera_rig')?.cam
    const view = cam?.worldView
    if (!view || !view.width || !view.height) return null
    const width = this.root?.clientWidth || LOGICAL_WIDTH
    const height = this.root?.clientHeight || LOGICAL_HEIGHT
    return {
      x: (worldX - view.x) * (width / view.width),
      y: (worldY - view.y) * (height / view.height),
    }
  }

  // === lifecycle ===

  update(dt = 0) {
    if (!this._ready) return
    // The canvas box can change without a window resize event (the letterbox
    // of the portrait mode, a scale mode change); the scale is republished
    // only when it really changed.
    this._publishUiScale()
    // The quality tier can change while the game runs (the automatic
    // downgrade, the pause menu): the screen-fixed Phaser objects have to
    // follow the new render scale.
    this._syncRenderScale()
    const player = this.sceneTree.nodes.get('player')
    if (player && this.hpBar) {
      this._hpRate = this.hpBar.setLeftRate(player.hp / Math.max(1, player.maxHp))
    }

    const progression = this.sceneTree.nodes.get('progression')
    if (progression) {
      const rate = progression.xpRate ?? 0
      this._xpRate = this.xpBar ? this.xpBar.setLeftRate(rate) : 0
      this._level = progression.level ?? 1
    }

    const run = this.sceneTree.nodes.get('game_manager')?.getRunState?.()
    if (run) {
      const bossPhase = run.phase === 'boss'
      this._timerMode = bossPhase ? 'elapsed' : 'countdown'
      if (bossPhase) {
        // The boss fight counts up instead of down.
        this._timerRatio = 1
        this._timerText = formatClock(run.bossElapsedSeconds ?? 0)
        this._timerLabel.textContent = '深渊监战时'
      } else {
        const total = Math.max(1, run.totalSeconds)
        this._timerRatio = Math.max(0, Math.min(1, run.remainingSeconds / total))
        this._timerText = formatClock(run.remainingSeconds)
        this._timerLabel.textContent = '距深渊监工登场'
      }
      this._digits.textContent = this._timerText
      const c = 2 * Math.PI * this.elements.timer.ringRadius
      this._ringFill.style.strokeDasharray = `${c}`
      this._ringFill.style.strokeDashoffset = `${c * (1 - this._timerRatio)}`
      this._kills = run.kills ?? 0
    }

    this._levelEl.textContent = `Lv ${this._level}`
    this._killsEl.textContent = `击杀 ${this._kills}`

    this._updateSlots(dt)
    this._updateBossBar()
    this._updateHint(dt)
    this._updateBanner(run)
    this._updateFloats(dt)
  }

  /** Advance the floating numbers on the game clock and retire the old ones. */
  _updateFloats(dt) {
    if (!this._floats.length) return
    for (let i = this._floats.length - 1; i >= 0; i--) {
      const f = this._floats[i]
      f.age += dt
      const t = Math.min(1, f.age / f.life)
      const rise = t * 28
      const scale = 1 + 0.15 * (1 - t)
      f.el.style.transform = `translate(-50%, calc(-50% - ${rise}px)) scale(${scale})`
      f.el.style.opacity = String(t < 0.12 ? t / 0.12 : 1 - (t - 0.12) / 0.88)
      if (f.age >= f.life) {
        f.el.remove()
        this._floats.splice(i, 1)
      }
    }
  }

  runtimeState() {
    return {
      visible: this.root ? !this.root.hidden : false,
      hpRate: this._hpRate,
      xpRate: this._xpRate,
      timerText: this._timerText,
      timerRatio: this._timerRatio,
      timerMode: this._timerMode,
      level: this._level,
      kills: this._kills,
      bossBarRatio: this._bossBarRatio,
      banner: this._banner,
      activeSlots: this._activeSlots?.childElementCount ?? 0,
      passiveSlots: this._passiveSlots?.childElementCount ?? 0,
      slotCount: this.elements.activeSlots.count,
      floats: this._floats.length,
      hasTimer: !!this._digits,
      hasPauseButton: !!this._pauseButton,
      // The safe area insets in logical pixels (the tests read them here).
      safeArea: { ...(this._safeArea || { top: 0, right: 0, bottom: 0, left: 0 }) },
      // The scale of the whole DOM layer (the touch targets use it).
      uiScale: this._uiScale ?? 1,
    }
  }

  destroy() {
    window.removeEventListener('resize', this._onResize)
    window.removeEventListener('orientationchange', this._onResize)
    this._safeProbe?.remove()
    this._safeProbe = null
    this._barPlates?.forEach((plate) => plate.destroy())
    this._barPlates = null
    this.root?.remove()
    this.root = null
  }

  // === internals ===

  _buildTimer() {
    const wrap = makeEl('div')
    wrap.id = 'hud-timer'
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    svg.setAttribute('viewBox', '0 0 64 64')
    const track = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    track.setAttribute('cx', '32')
    track.setAttribute('cy', '32')
    track.setAttribute('r', String(this.elements.timer.ringRadius))
    track.setAttribute('class', 'ring-track')
    const fill = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    fill.setAttribute('cx', '32')
    fill.setAttribute('cy', '32')
    fill.setAttribute('r', String(this.elements.timer.ringRadius))
    fill.setAttribute('class', 'ring-fill')
    fill.setAttribute('transform', 'rotate(-90 32 32)')
    svg.appendChild(track)
    svg.appendChild(fill)
    this._ringFill = fill

    this._digits = makeEl('div', null, '4:20')
    this._digits.id = 'hud-timer-digits'
    const label = makeEl('div', null, '距深渊监工登场')
    label.id = 'hud-timer-label'
    this._timerLabel = label

    wrap.appendChild(svg)
    wrap.appendChild(this._digits)
    wrap.appendChild(label)
    this.root.appendChild(wrap)
  }

  _buildSlots() {
    this._activeSlots = this._makeSlotRow('hud-active-slots', 'ui_slot_active', this.elements.activeSlots.count)
    this._passiveSlots = this._makeSlotRow('hud-passive-slots', 'ui_slot_passive', this.elements.passiveSlots.count)
    this.root.appendChild(this._activeSlots)
    this.root.appendChild(this._passiveSlots)
  }

  _makeSlotRow(id, assetKey, count) {
    const row = makeEl('div')
    row.id = id
    const slots = []
    for (let i = 0; i < count; i++) {
      const slot = makeEl('div', 'hud-slot')
      const img = document.createElement('img')
      img.alt = ''
      this.sceneTree.ui.setImage(img, assetKey)
      const badge = makeEl('div', 'hud-slot-level', '')
      slot.appendChild(img)
      slot.appendChild(badge)
      row.appendChild(slot)
      slots.push({ el: slot, badge })
    }
    row._slots = slots
    return row
  }

  /** Level / kills / boss bar / hints / banners. */
  _buildCombatHud() {
    this._levelEl = makeEl('div', null, 'Lv 1')
    this._levelEl.id = 'hud-level'
    this._killsEl = makeEl('div', null, '击杀 0')
    this._killsEl.id = 'hud-kills'
    this.root.appendChild(this._levelEl)
    this.root.appendChild(this._killsEl)

    this._bossBar = makeEl('div')
    this._bossBar.id = 'hud-boss-bar'
    this._bossSegs = []
    for (let i = 0; i < 3; i++) {
      const seg = makeEl('div', 'hud-boss-seg')
      seg.style.left = `${i * (100 / 3)}%`
      seg.style.width = `${100 / 3 - 0.6}%`
      this._bossBar.appendChild(seg)
      this._bossSegs.push(seg)
    }
    this.root.appendChild(this._bossBar)

    this._berserkEl = makeEl('div', null, '')
    this._berserkEl.id = 'hud-boss-berserk'
    // The berserk badge is a real icon: the stack count alone is easy to miss
    // in the middle of a sandstorm (GDD: the boss rage must be readable).
    const berserkBadge = document.createElement('img')
    berserkBadge.alt = ''
    berserkBadge.id = 'hud-boss-berserk-icon'
    berserkBadge.style.width = '16px'
    berserkBadge.style.height = '16px'
    berserkBadge.style.imageRendering = 'pixelated'
    berserkBadge.style.verticalAlign = 'middle'
    berserkBadge.style.marginRight = '4px'
    this.sceneTree.ui.setImage(berserkBadge, 'berserk_badge')
    const berserkText = makeEl('span', null, '')
    berserkText.id = 'hud-boss-berserk-text'
    this._berserkEl.appendChild(berserkBadge)
    this._berserkEl.appendChild(berserkText)
    this._berserkTextEl = berserkText
    this.root.appendChild(this._berserkEl)

    this._bossPhaseEl = makeEl('div', null, '')
    this._bossPhaseEl.id = 'hud-boss-phase'
    this.root.appendChild(this._bossPhaseEl)

    this._safeZoneEl = makeEl('div', null, '')
    this._safeZoneEl.id = 'hud-safezone'
    this.root.appendChild(this._safeZoneEl)

    this._hintEl = makeEl('div', null, '')
    this._hintEl.id = 'hud-enemy-hint'
    this.root.appendChild(this._hintEl)

    this._bannerEl = makeEl('div', null, '')
    this._bannerEl.id = 'hud-banner'
    this.root.appendChild(this._bannerEl)

    this._bossDim = makeEl('div')
    this._bossDim.id = 'hud-boss-dim'
    this.root.appendChild(this._bossDim)
  }

  /** Slot levels and per-skill state (ready / cooling / no target). */
  _updateSlots(dt = 0) {
    const build = this.sceneTree.nodes.get('build_state')
    const skills = this.sceneTree.nodes.get('skill_system')?.runtimeState?.() || {}

    const active = this._activeSlots?._slots || []
    const skillIds = Object.keys(skills)
    const upgrades = []
    active.forEach((slot, index) => {
      const id = skillIds[index]
      const state = id ? skills[id] : null
      const level = state?.level ?? build?.skills?.[id] ?? 0
      slot.badge.textContent = level > 0 ? String(level) : ''
      slot.el.classList.toggle('is-locked', level <= 0)
      slot.el.classList.toggle('is-ready', level > 0 && state?.state === 'ready')
      slot.el.classList.toggle('is-cooling', level > 0 && state?.state === 'cooling')
      slot.el.classList.toggle('is-no-target', level > 0 && state?.state === 'noTarget')
      if (!id) return
      const previous = this._skillLevels[id]
      this._skillLevels[id] = level
      if (previous !== undefined && level > previous) upgrades.push(id)
    })

    // The pulse tells the player that the shape of the build changed.
    for (const id of upgrades) {
      const index = skillIds.indexOf(id)
      const slot = active[index]
      if (!slot) continue
      slot.el.classList.remove('is-upgraded')
      // Restart the animation.
      void slot.el.offsetWidth
      slot.el.classList.add('is-upgraded')
      this._upgradePulse[id] = 0.6
    }
    for (const [id, remaining] of Object.entries(this._upgradePulse)) {
      const left = remaining - dt
      if (left <= 0) {
        const index = skillIds.indexOf(id)
        active[index]?.el.classList.remove('is-upgraded')
        delete this._upgradePulse[id]
      } else {
        this._upgradePulse[id] = left
      }
    }

    const passive = this._passiveSlots?._slots || []
    const passiveIds = Object.keys(build?.passives || {})
    passive.forEach((slot, index) => {
      const id = passiveIds[index]
      const level = build?.passives?.[id] ?? 0
      slot.badge.textContent = level > 0 ? String(level) : ''
      slot.el.classList.toggle('is-locked', level <= 0)
      slot.el.classList.toggle('is-ready', level > 0)
    })
  }

  /** The boss has three health segments; the bar drains from the right. */
  _updateBossBar() {
    const boss = this.sceneTree.nodes.get('wave_director')?.bossState?.() || {}
    const alive = !!boss.alive
    this._bossBar.classList.toggle('is-visible', alive)
    this._bossDim.classList.toggle('is-visible', alive)
    if (!alive) {
      this._bossBarRatio = 0
      this._berserkEl.classList.remove('is-visible')
      this._bossPhaseEl.classList.remove('is-visible')
      this._safeZoneEl.classList.remove('is-visible')
      return
    }

    const ratio = boss.maxHp > 0 ? Math.max(0, Math.min(1, boss.hp / boss.maxHp)) : 0
    this._bossBarRatio = ratio
    const third = 1 / 3
    this._bossSegs.forEach((seg, index) => {
      const start = index * third
      const fill = Math.max(0, Math.min(1, (ratio - start) / third))
      seg.classList.toggle('is-empty', fill <= 0)
      seg.style.width = `${Math.max(0, fill * (100 / 3) - 0.6)}%`
    })

    const stacks = boss.berserkStacks ?? 0
    this._berserkEl.classList.toggle('is-visible', stacks > 0)
    this._berserkTextEl.textContent = stacks > 0 ? `狂暴 ×${stacks}` : ''

    // The phase name tells the player which phase the boss is in.
    const phaseName = boss.phaseName || ''
    this._bossPhaseEl.classList.toggle('is-visible', !!phaseName)
    this._bossPhaseEl.textContent = phaseName

    // The safe zone exists while the sand storm is up: the player must be
    // able to see where to stand (Edge 14).
    const safeZone = boss.safeZone
    this._safeZoneEl.classList.toggle('is-visible', !!safeZone)
    this._safeZoneEl.textContent = safeZone ? '静风区：站到监工身后' : ''
  }

  /** A one-off hint when a new monster shows up for the first time. */
  _updateHint(dt) {
    const announced = this.sceneTree.nodes.get('wave_director')?.runtimeState?.()?.announcedTypes || []
    const fresh = announced.filter((t) => !this._announcedTypes.includes(t))
    if (fresh.length > 0) {
      this._announcedTypes = [...announced]
      const labels = this.sceneTree.nodes.get('wave_director')?.enemyLabels?.() || {}
      this._hintText = `新敌人：${fresh.map((t) => labels[t] || t).join('、')}`
      this._hintTimer = 2.5
      this._hintEl.textContent = this._hintText
      this._hintEl.classList.add('is-visible')
      return
    }
    if (this._hintTimer > 0) {
      this._hintTimer -= dt
      if (this._hintTimer <= 0) this._hintEl.classList.remove('is-visible')
    }
  }

  /** The quiet-phase banner and the boss banner. */
  _updateBanner(run) {
    let banner = ''
    if (run?.phase === 'quiet') banner = '最后的平静'
    else if (run?.phase === 'boss') banner = '深渊监工'
    this._banner = banner
    this._bannerEl.textContent = banner
    this._bannerEl.classList.toggle('is-visible', !!banner)
  }

  _buildPauseButton() {
    const btn = makeEl('button', null, '❚❚')
    btn.id = 'hud-pause'
    btn.type = 'button'
    btn.setAttribute('data-action', 'pauseToggle')
    // The invisible hit area: the drawn button stays 44x44, the finger gets
    // >= 44 screen px even when the whole UI is scaled down.
    const hit = makeEl('div', 'vg-hit-area')
    btn.appendChild(hit)
    btn.addEventListener('click', () => {
      this.sceneTree.nodes.get('overlay')?.togglePause?.()
    })
    this.root.appendChild(btn)
    this._pauseButton = btn
  }

  /**
   * The safe area insets and the UI scale are published on the common
   * ancestor of every DOM layer (#game-container), not only on the HUD root:
   * the touch controls, the menu overlays and the quality banner are siblings
   * of the HUD and have to avoid the notch as well (GDD 安全区适配).
   */
  _applySafeArea() {
    const canvas = this.scene?.game?.canvas
    if (!canvas || !this.root) return
    const rect = canvas.getBoundingClientRect()
    const logicalW = Number(this.scene.game.config.width) || 960
    const scale = rect.width / logicalW || 1
    const probe = getComputedStyle(this._safeProbe)
    const top = parseFloat(probe.paddingTop) || 0
    const right = parseFloat(probe.paddingRight) || 0
    const bottom = parseFloat(probe.paddingBottom) || 0
    const left = parseFloat(probe.paddingLeft) || 0
    const targets = this._cssTargets()
    for (const target of targets) {
      target.style.setProperty('--safe-top', `${top / scale}px`)
      target.style.setProperty('--safe-right', `${right / scale}px`)
      target.style.setProperty('--safe-bottom', `${bottom / scale}px`)
      target.style.setProperty('--safe-left', `${left / scale}px`)
    }
    this._safeArea = {
      top: top / scale,
      right: right / scale,
      bottom: bottom / scale,
      left: left / scale,
    }

    // The status bars are Phaser objects, so they take the safe inset directly.
    this._applyScreenFixedLayout(top / scale)
  }

  /** The elements that receive the CSS variables (the UI root and the page). */
  _cssTargets() {
    const targets = []
    const container = this._uiContainer()
    if (container) targets.push(container)
    if (document.documentElement && !targets.includes(document.documentElement)) {
      targets.push(document.documentElement)
    }
    return targets
  }

  /** The box that holds the canvas and every DOM layer (#game-container). */
  _uiContainer() {
    const canvas = this.scene?.game?.canvas
    return canvas?.parentElement || document.getElementById('game-container') || null
  }

  /**
   * Publish the UI scale (the factor the DOM layers are scaled by).
   *
   * The canvas box is always 16:9, so the scale of the canvas, of the UI root
   * and of the menu overlays is the same number:
   *   S = min(containerW / 960, containerH / 540)
   * The touch targets use it to keep their physical size on a phone
   * (56 screen px for the dash button, 44 screen px for the menu buttons).
   */
  _publishUiScale() {
    const container = this._uiContainer()
    if (!container) return 1
    const rect = container.getBoundingClientRect()
    const logicalW = Number(this.scene?.game?.config?.width) || LOGICAL_WIDTH
    const logicalH = Number(this.scene?.game?.config?.height) || LOGICAL_HEIGHT
    if (rect.width <= 0 || rect.height <= 0) return 1
    const scale = Math.min(rect.width / logicalW, rect.height / logicalH)
    if (!Number.isFinite(scale) || scale <= 0) return 1
    if (this._uiScale !== undefined && Math.abs(this._uiScale - scale) < 0.001) return scale
    this._uiScale = scale
    for (const target of this._cssTargets()) {
      target.style.setProperty('--ui-scale', String(scale))
    }
    return scale
  }

  /**
   * The dark plates behind the HP and XP bars.
   *
   * The bars are cropped textures drawn straight on the sand, so their border
   * was invisible (GDD 玩家可见: the HP drop has to be readable). The plates
   * are drawn with code, no new asset (prd 11).
   */
  _buildBarPlates() {
    this._barPlates = []
    const make = (cfg, depth) => {
      if (!cfg) return null
      const plate = this.scene.add.rectangle(
        cfg.x, cfg.y, cfg.width, cfg.height, 0x140e08, 0.82,
      )
      plate.setStrokeStyle(1, 0xefe0bd, 0.45)
      plate.setDepth(depth)
      plate.setScrollFactor(0)
      // The plates follow the HUD visibility (the HUD is hidden on the title
      // screen).
      plate.setVisible(false)
      this._barPlates.push(plate)
      return plate
    }
    this._hpPlate = make(this.elements.hpBar, 99)
    this._xpPlate = make(this.elements.xpBar, 99)
  }

  /** Keep the plates under the bars (and below the safe area inset). */
  _syncBarPlates(safeTop = 0) {
    if (this._hpPlate) this._hpPlate.y = this.elements.hpBar.y + safeTop
    if (this._xpPlate) this._xpPlate.y = this.elements.xpBar.y + safeTop
  }

  /**
   * The shift of the screen-fixed Phaser objects.
   *
   * The quality tiers shrink the drawing buffer and zoom the camera to
   * match (CameraRig.setRenderScale). Phaser maps a scroll-factor-0 object
   * with `buffer = (x - width / 2) * zoom + width / 2`, so with a zoom
   * below 1 the object no longer lands on its logical place: at
   * renderScale 0.8 the HP bar sat 96 screen px right of and 54 px below
   * where it belongs. The DOM HUD does not move (CSS positions it inside
   * the canvas box), so the Phaser bars are moved back by the same amount.
   */
  _renderScaleShift() {
    const rig = this.sceneTree?.nodes?.get('camera_rig')
    const scale = Number(rig?.renderScale ?? 1)
    if (!Number.isFinite(scale) || scale >= 1) return { dx: 0, dy: 0 }
    const logicalW = Number(this.scene?.game?.config?.width) || LOGICAL_WIDTH
    const logicalH = Number(this.scene?.game?.config?.height) || LOGICAL_HEIGHT
    return {
      dx: (logicalW / 2) * (scale - 1),
      dy: (logicalH / 2) * (scale - 1),
    }
  }

  /**
   * Put the screen-fixed Phaser objects (the HP / XP bars and their plates)
   * on their place: the logical position from elements.json, plus the safe
   * area inset, plus the shift the render scale adds.
   */
  _applyScreenFixedLayout(safeTop = this._safeArea?.top ?? 0) {
    const shift = this._renderScaleShift()
    this._appliedShift = shift
    const hp = this.elements?.hpBar
    const xp = this.elements?.xpBar
    if (this.hpBar?.container && hp) {
      this.hpBar.container.x = hp.x + shift.dx
      this.hpBar.container.y = hp.y + safeTop + shift.dy
    }
    if (this.xpBar?.container && xp) {
      this.xpBar.container.x = xp.x + shift.dx
      this.xpBar.container.y = xp.y + safeTop + shift.dy
    }
    if (this._hpPlate && hp) {
      this._hpPlate.x = hp.x + shift.dx
      this._hpPlate.y = hp.y + safeTop + shift.dy
    }
    if (this._xpPlate && xp) {
      this._xpPlate.x = xp.x + shift.dx
      this._xpPlate.y = xp.y + safeTop + shift.dy
    }
  }

  /** Move the screen-fixed objects when the render scale changed. */
  _syncRenderScale() {
    const shift = this._renderScaleShift()
    const applied = this._appliedShift
    if (applied
      && Math.abs(applied.dx - shift.dx) < 0.01
      && Math.abs(applied.dy - shift.dy) < 0.01) return
    this._applyScreenFixedLayout()
  }
}

function formatClock(seconds) {
  const s = Math.max(0, Math.ceil(seconds))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${String(r).padStart(2, '0')}`
}
