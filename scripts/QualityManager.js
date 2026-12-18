import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'

const TIERS = ['auto', 'high', 'medium', 'low']
const EFFECTIVE = ['high', 'medium', 'low']
const STYLE_ID = 'vg-quality-style'

const CSS = `
#vg-quality-banner {
  position:absolute; left:50%; transform:translateX(-50%);
  top:calc(var(--safe-top, 0px) + 92px);
  padding:6px 12px; background:rgba(30,22,14,0.82); color:#efe0bd;
  border:1px solid rgba(239,224,189,0.35);
  font-family:"Press Start 2P", ui-monospace, monospace; font-size:8px; line-height:1.6;
  white-space:nowrap; pointer-events:none; display:none;
}
`

function ensureStyle() {
  if (document.getElementById(STYLE_ID)) return
  const style = document.createElement('style')
  style.id = STYLE_ID
  style.textContent = CSS
  document.head.appendChild(style)
}

export default class QualityManager extends Node {
  async ready() {
    ensureStyle()
    this.settings = await loadJson('config/settings.json')
    this.tiers = await loadJson('config/quality.json')
    this._ready = true

    this.tier = this._readStoredTier()
    this.effectiveTier = this.tier === 'auto' ? 'high' : this.tier
    this._autoDowngrades = 0
    this._lowSeconds = 0
    this._sampleTime = 0
    this._sampleFrames = 0
    this._renderScaleApplied = false

    this._banner = document.createElement('div')
    this._banner.id = 'vg-quality-banner'
    this.sceneTree.ui.mount(this._banner)

    this._applyPresentation()
  }

  // === public API ===

  get params() {
    if (!this.tiers) {
      // The tiers load asynchronously; the fallback keeps a caller that
      // asks too early from reading undefined numbers.
      return { particleScale: 1, glowScale: 1, shadowEnabled: true, shakeScale: 1, renderScale: 1 }
    }
    return this.tiers[this.effectiveTier] || this.tiers.high
  }

  get locked() {
    return this.tier !== 'auto'
  }

  /** Set the tier. 'auto' re-enables automatic sampling. */
  setTier(tier) {
    if (!TIERS.includes(tier)) tier = this.settings.quality.default
    this.tier = tier
    this._writeStoredTier(tier)
    if (tier !== 'auto') {
      this.effectiveTier = tier
      this._autoDowngrades = 0
      this._lowSeconds = 0
    } else {
      this.effectiveTier = 'high'
    }
    this._applyPresentation()
    return this.tier
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return
    if (this.tier !== 'auto') return
    const manager = this.sceneTree.nodes.get('game_manager')
    if (manager?.getSceneState?.() !== 'combat') return

    this._sampleTime += dt
    this._sampleFrames += 1
    if (this._sampleTime < 1) return

    // The measured frame rate; a test can force a value to drive the
    // downgrade (the headless browser never drops below 60fps).
    const fps = this._forcedFps ?? (this._sampleFrames / this._sampleTime)
    this._lastFps = fps
    this._sampleTime = 0
    this._sampleFrames = 0

    const auto = this.settings.quality.auto
    if (fps < auto.fpsThreshold) {
      this._lowSeconds += 1
    } else {
      this._lowSeconds = 0
      return
    }
    if (this._lowSeconds < auto.sampleSeconds) return
    this._lowSeconds = 0
    if (this._autoDowngrades >= auto.maxDowngrades) return

    const index = EFFECTIVE.indexOf(this.effectiveTier)
    if (index < 0 || index >= EFFECTIVE.length - 1) return
    this.effectiveTier = EFFECTIVE[index + 1]
    this._autoDowngrades += 1
    this._applyPresentation()
    this._showBanner(`画质已降至 ${labelOf(this.effectiveTier)} · 可在暂停菜单锁定档位`)
  }

  /**
   * Force the frame rate the automatic sampler sees (tests only).
   *
   * `null` restores the real measurement.
   */
  debugForceFps(fps) {
    if (fps === null || fps === undefined) {
      this._forcedFps = null
      return null
    }
    const value = Number(fps)
    this._forcedFps = Number.isFinite(value) ? value : null
    return this._forcedFps
  }

  runtimeState() {
    const auto = this.settings?.quality?.auto || {}
    return {
      tier: this.tier,
      effectiveTier: this.effectiveTier,
      locked: this.locked,
      params: { ...this.params },
      renderScaleApplied: this._renderScaleApplied,
      autoDowngrades: this._autoDowngrades,
      // The automatic sampling: the thresholds and the counter of the
      // consecutive low seconds.
      fpsThreshold: auto.fpsThreshold ?? 24,
      sampleSeconds: auto.sampleSeconds ?? 3,
      lowSeconds: this._lowSeconds,
      forcedFps: this._forcedFps ?? null,
      lastFps: this._lastFps ?? null,
      bannerText: this._banner?.textContent || '',
      bannerVisible: this._banner?.style.display === 'block',
    }
  }

  destroy() {
    this._banner?.remove()
    this._banner = null
  }

  // === internals ===

  _applyPresentation() {
    const rig = this.sceneTree.nodes.get('camera_rig')
    const scale = this.params.renderScale
    this._renderScaleApplied = false
    if (rig?.setRenderScale) {
      this._renderScaleApplied = rig.setRenderScale(scale)
    }
  }

  _readStoredTier() {
    const key = this.settings.quality.storageKey
    try {
      const raw = window.localStorage.getItem(key)
      if (raw && TIERS.includes(raw)) return raw
    } catch {
      // Private mode / blocked storage: fall back to the default tier.
    }
    return this.settings.quality.default
  }

  _writeStoredTier(tier) {
    const key = this.settings.quality.storageKey
    try {
      window.localStorage.setItem(key, tier)
    } catch {
      // Storage unavailable: the tier still applies for this session.
    }
  }

  _showBanner(text) {
    if (!this._banner) return
    this._banner.textContent = text
    this._banner.style.display = 'block'
    // The banner timer is a plain window timer, so it is cleared with
    // clearTimeout (a Phaser timer event would need .remove()).
    if (this._bannerTimer) {
      clearTimeout(this._bannerTimer)
      this._bannerTimer = null
    }
    this._bannerTimer = setTimeout(() => {
      if (this._banner) this._banner.style.display = 'none'
    }, 2600)
  }
}

function labelOf(tier) {
  return { high: '高', medium: '中', low: '低' }[tier] || tier
}
