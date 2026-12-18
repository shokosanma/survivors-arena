import GameOverlayModule from '../modules/GameOverlayModule.js'
import { DIFFICULTY_TIERS, STARTER_SKILL_IDS, STARTER_SKILL_LABELS } from './difficulty.js'
import { loadJson } from './ConfigStore.js'
import { SKILL_DEFS, PASSIVE_DEFS } from './BuildState.js'
import {
  FALLBACK_COMMENT,
  deathCauseLabel,
  formatClock,
  qualityLabel,
  victoryComment,
} from './resultText.js'

// The notices are DOM overlays of the same module, but they never freeze the
// world: the player has to know the rules while the fight goes on (prd 3 / 4 / 5).
const NOTICE_IDS = ['bossIntro', 'phaseNotice', 'portraitNotice']

const QUALITY_TIERS = [
  { id: 'auto', label: '自动' },
  { id: 'high', label: '高' },
  { id: 'medium', label: '中' },
  { id: 'low', label: '低' },
]

// Phaser scene status constants (Phaser.Scenes.CONST).
const SCENE_STATUS = {
  CREATING: 4,
  RUNNING: 5,
  PAUSED: 6,
}

export default class OverlayMenus extends GameOverlayModule {
  async ready() {
    super.ready()
    // The title screen shows how long a run lasts; the number comes from the
    // configuration, never from a constant in the code (prd 7 / Edge 14).
    this.directorCfg = await loadJson('config/director.json')
    this._menus = new Map()
    this._qualityPanels = new Map()
    this._qualityButtons = new Map()
    this._difficultyPanels = new Map()
    this._difficultyButtons = new Map()
    this._starterPanels = new Map()
    this._starterButtons = new Map()
    this._muteButtons = new Map()
    this._deviceButtons = new Map()
    this._resultStats = null
    this._orientationLock = 'landscape'
    this._pauseInfoBox = null
    // The notice layer: one text element per notice, its own timer and its
    // own counter (the counter is reset with every run).
    this._noticeTexts = new Map()
    this._noticeTimers = new Map()
    this._noticeCounts = new Map()
    this._noticeMeta = new Map()

    for (const [id, entry] of this._menuDivs) {
      this._menus.set(id, entry.config)
    }
    this._prepareMenus()
    this._refreshDeviceButtons()
    this._refreshQualityLabels()
    this._refreshDifficultyLabels()
    this._refreshStarterSkillLabels()
    this._refreshPauseInfo()
    this._refreshMuteLabels()
    this._applyOverlayScale()

    this._onEscape = (event) => this._handleEscape(event)
    window.addEventListener('keydown', this._onEscape)
    this._onResize = () => this._applyOverlayScale()
    window.addEventListener('resize', this._onResize)
  }

  // === public API ===

  /** Toggle the pause menu; used by the HUD pause button and the ESC key. */
  togglePause() {
    const manager = this.sceneTree.nodes.get('game_manager')
    if (!manager) return
    const state = manager.getSceneState()
    if (state === 'combat') manager.pauseRun()
    else if (state === 'paused') manager.resumeRun()
  }

  /** Update the settlement panel fields. */
  updateResultFields(stats) {
    this._resultStats = stats
    const box = this._resultStatsBox
    if (!box) return
    box.innerHTML = ''
    const result = String(stats.result || '')
    const rows = [
      ['result', '结果', stats.resultLabel || '结算'],
      ['elapsed', '存活时长', formatClock(stats.elapsedSeconds)],
      ['kills', '击杀数', String(stats.kills ?? 0)],
      ['level', '达到等级', String(stats.level ?? 1)],
    ]
    if (stats.xp !== undefined) rows.push(['xp', '经验', `${stats.xp} / ${stats.xpToNext ?? 0}`])
    if (stats.maxHp !== undefined) rows.push(['hp', '剩余血量', `${Math.max(0, Math.round(stats.hp ?? 0))} / ${Math.round(stats.maxHp ?? 0)}`])
    if (stats.pickups !== undefined) rows.push(['pickups', '拾取数', String(stats.pickups)])
    // The berserk count is always shown: a 0 tells the player that the boss
    // never showed up (prd 6.2 (a)).
    rows.push(['berserk', '狂暴次数', String(stats.berserkCount ?? 0)])
    // The boss duration only exists when the boss was there (prd 6.2 (b) / Edge 8).
    if (Number(stats.bossElapsedSeconds) > 0) {
      rows.push(['bossTime', 'Boss 战时长', formatClock(stats.bossElapsedSeconds)])
    }
    if (stats.qualityTier) {
      rows.push(['quality', '画质档位', qualityLabel(stats.qualityTier, stats.qualityEffectiveTier)])
    }
    if (stats.difficultyLabel) rows.push(['difficulty', '难度档位', String(stats.difficultyLabel)])
    if (stats.starterSkillLabel) rows.push(['starterSkill', '初始技能', String(stats.starterSkillLabel)])
    if (stats.modeLabel) rows.push(['mode', '模式', stats.modeLabel])
    // The last line depends on the way the run ended: the cause of the death,
    // the retreat or the comment of the run (prd 6.2 (d) / Edge 9 / Edge 10).
    if (result === 'victory') {
      rows.push(['comment', '评语', String(stats.comment || victoryComment(stats) || FALLBACK_COMMENT)])
    } else if (result === 'retreat') {
      rows.push(['retreat', '结束方式', '主动撤退'])
    } else {
      rows.push(['deathCause', '死因', deathCauseLabel(stats.deathCause)])
    }
    for (const [key, label, value] of rows) {
      const row = document.createElement('div')
      row.className = 'vg-stat-row'
      row.dataset.stat = key
      const k = document.createElement('span')
      k.className = 'vg-stat-key'
      k.textContent = label
      const v = document.createElement('span')
      v.className = 'vg-stat-value'
      v.textContent = value
      row.appendChild(k)
      row.appendChild(v)
      box.appendChild(row)
    }
    this._appendBuildRows(box, stats)
  }

  /**
   * The final build: six active slots and six passive slots, every one of
   * them with its icon. A slot that is not unlocked is a grey empty slot
   * (prd 6.2 (c)). The order is the order of the configuration files.
   */
  _appendBuildRows(box, stats) {
    const skills = stats.skills || {}
    const passives = stats.passives || {}

    const section = document.createElement('div')
    section.className = 'vg-stat-box'
    const title = document.createElement('div')
    title.className = 'vg-stat-key'
    title.textContent = '最终构筑'
    section.appendChild(title)

    const addRow = (kind, defs, levels) => {
      const row = document.createElement('div')
      row.className = 'vg-build-slots'
      row.dataset.kind = kind
      row.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 2px;'
      for (const def of defs) {
        const level = Number(levels?.[def.id]) || 0
        const locked = level <= 0
        const slot = document.createElement('div')
        slot.className = locked ? 'vg-build-slot is-locked' : 'vg-build-slot'
        slot.dataset.slotId = def.id
        slot.title = def.label
        slot.style.cssText = [
          'position:relative', 'width:34px', 'height:34px',
          'border:1px solid rgba(42,31,22,0.65)',
          'background:rgba(24,18,12,0.35)',
          'display:flex', 'align-items:center', 'justify-content:center',
        ].join(';')
        const img = document.createElement('img')
        img.alt = ''
        img.dataset.iconKey = `ui_icon_${def.id}`
        img.style.cssText = [
          'width:28px', 'height:28px', 'image-rendering:pixelated',
          locked ? 'filter:grayscale(1) brightness(0.75);opacity:0.55;' : '',
        ].join(';')
        try {
          this.sceneTree.ui.setImage(img, `ui_icon_${def.id}`)
        } catch {
          // A missing icon must not break the panel: the slot stays empty.
        }
        const badge = document.createElement('span')
        badge.className = 'vg-build-level'
        badge.textContent = locked ? '' : String(level)
        badge.style.cssText = [
          'position:absolute', 'right:1px', 'bottom:0px', 'font-size:7px',
          'line-height:1', 'color:#efe0bd', 'text-shadow:0 1px 0 rgba(0,0,0,0.9)',
        ].join(';')
        slot.appendChild(img)
        slot.appendChild(badge)
        row.appendChild(slot)
      }
      section.appendChild(row)
    }

    addRow('active', SKILL_DEFS, skills)
    addRow('passive', PASSIVE_DEFS, passives)
    box.appendChild(section)
  }

  // === the notice layer ===

  /**
   * Show a notice.
   *
   * The notice is a DOM overlay of the same module, but it never freezes the
   * world: the player has to read the rules while the fight goes on. The
   * notice sits in the upper left corner, away from the arena and from the
   * combat read outs of the HUD.
   * @param {string} id the id of the notice menu
   * @param {string} text the message
   * @param {number} duration how long the notice stays readable (seconds)
   * @param {object} [meta] extra values for the runtime state
   */
  showNotice(id, text, duration = 3.5, meta = {}) {
    const entry = this._menuDivs.get(id)
    const label = this._noticeTexts.get(id)
    if (!entry || !label) return false
    label.textContent = String(text || '')
    entry.div.style.display = 'flex'
    this._noticeTimers.set(id, Math.max(0.1, Number(duration) || 0))
    this._noticeCounts.set(id, (this._noticeCounts.get(id) || 0) + 1)
    this._noticeMeta.set(id, meta || {})
    return true
  }

  /** The counters of the notices belong to one run (prd Terminal State 1). */
  resetNoticeCounters() {
    for (const id of NOTICE_IDS) {
      this._noticeCounts.set(id, 0)
      this._noticeTimers.set(id, 0)
      this._noticeMeta.set(id, {})
      const entry = this._menuDivs.get(id)
      if (entry) entry.div.style.display = 'none'
    }
  }

  /** The state of one notice. */
  _noticeState(id) {
    const entry = this._menuDivs.get(id)
    const label = this._noticeTexts.get(id)
    const meta = this._noticeMeta.get(id) || {}
    return {
      visible: !!entry && entry.div.style.display !== 'none',
      text: label?.textContent || '',
      showCount: this._noticeCounts.get(id) || 0,
      remaining: this._noticeTimers.get(id) || 0,
      ...meta,
    }
  }

  /** The notice timers run on the game clock, not on a wall clock. */
  update(dt = 0) {
    if (!this._noticeTimers.size) return
    const step = Number(dt) || 0
    for (const [id, remaining] of this._noticeTimers) {
      if (remaining <= 0) continue
      const left = remaining - step
      if (left <= 0) {
        this._noticeTimers.set(id, 0)
        const entry = this._menuDivs.get(id)
        if (entry) entry.div.style.display = 'none'
      } else {
        this._noticeTimers.set(id, left)
      }
    }
  }

  // === internals ===

  /**
   * A notice is a slim banner in the upper left corner: it must not cover
   * the arena or the combat read outs of the HUD.
   */
  _prepareNotice(id, outer, panel) {
    outer.style.background = 'transparent'
    outer.style.backdropFilter = 'none'
    outer.style.justifyContent = 'flex-start'
    outer.style.alignItems = 'flex-start'
    panel.style.cssText = [
      'position:absolute', 'left:8px', 'top:100px', 'width:340px',
      'height:auto', 'min-height:0', 'max-height:none', 'padding:6px 10px',
      'background:rgba(16,11,7,0.80)', 'border:1px solid rgba(138,108,70,0.9)',
      'border-radius:4px', 'box-shadow:none', 'display:flex',
      'flex-direction:column', 'align-items:flex-start', 'justify-content:flex-start',
      'gap:0', 'box-sizing:border-box', 'overflow:visible',
    ].join(';')
    // The module puts a title and a subtitle into the panel; a notice uses
    // one single text element, so a reader finds the whole message in one
    // place.
    panel.querySelector('h2')?.remove()
    panel.querySelector('p')?.remove()
    const label = document.createElement('div')
    label.className = 'vg-notice-text'
    label.style.cssText = [
      'font-size:9px', 'line-height:1.6', 'color:#efe0bd', 'letter-spacing:1px',
      'text-shadow:0 1px 0 rgba(0,0,0,0.85)', 'white-space:normal',
      'text-align:left', 'width:100%',
    ].join(';')
    panel.appendChild(label)
    this._noticeTexts.set(id, label)
  }

  /** The title screen tells how long a run lasts and that landscape fits. */
  _buildTitleInfo(panel) {
    const box = document.createElement('div')
    box.id = 'vg-title-info'
    box.style.cssText = 'width:100%;margin-top:8px;text-align:center;font-size:9px;line-height:1.8;color:#c9b58c;'
    const campaign = formatClock(this.directorCfg?.boss?.startSeconds ?? 0)
    const duration = document.createElement('div')
    duration.id = 'vg-title-duration'
    duration.textContent = `单局时长：战役 ${campaign} + Boss 战追加（典型一局 5–6 分钟）`
    const orientation = document.createElement('div')
    orientation.id = 'vg-title-orientation'
    orientation.textContent = '适配提示：横屏推荐（竖屏会进入降级模式：视野更大、敌人更少）'
    box.appendChild(duration)
    box.appendChild(orientation)
    panel.appendChild(box)
  }

  /**
   * Only one menu may be visible at a time. The base module's showMenu()
   * leaves other menus on screen, so two panels would stack up and the
   * pause menu would linger behind the portrait mask.
   */
  showMenu(id) {
    for (const [otherId, entry] of this._menuDivs) {
      if (otherId === id) continue
      entry.div.style.display = 'none'
    }
    super.showMenu(id)
    this._syncPauseState()
    if (id === 'pause') this._refreshPauseInfo()
  }

  /**
   * Hide one menu (or all). The base implementation resumes the game
   * unconditionally; here the game only resumes once no menu is left open.
   */
  hideMenu(id) {
    if (id === undefined) {
      for (const [, entry] of this._menuDivs) entry.div.style.display = 'none'
    } else {
      const entry = this._menuDivs.get(id)
      if (!entry) return
      entry.div.style.display = 'none'
    }
    this._syncPauseState()
  }

  /** Freeze the game while a pausesGame menu is open, resume it otherwise. */
  _syncPauseState() {
    const visible = []
    for (const entry of this._menuDivs.values()) {
      if (entry.div.style.display !== 'none') visible.push(entry.config)
    }
    const shouldPause = visible.length > 0 && visible.every((cfg) => cfg.pausesGame)
    if (shouldPause) {
      this._pauseGame()
    } else {
      this._resumeGame()
    }
  }

  /**
   * Freeze the Phaser scene.
   *
   * The base module calls `scene.scene.pause()`, but `scene.scene` is the
   * ScenePlugin and its pause/resume are *queued* operations: they only run
   * on the next SceneManager update. Under runtime control the game loop is
   * stepped by the test harness, so a queued pause could stay pending
   * forever and the world would keep running behind the menu. The Systems
   * API (`scene.sys.pause()` / `scene.sys.resume()`) applies immediately.
   */
  _pauseGame() {
    this.sceneTree.running = false
    const sys = this.scene?.sys
    if (!sys) return
    const status = sys.settings.status
    if (status === SCENE_STATUS.PAUSED) return
    if (status === SCENE_STATUS.CREATING) {
      // Phaser overwrites the status with RUNNING right after create()
      // returns, so the pause has to wait for that moment. The state is
      // recomputed then: the menu may have been closed again in between.
      this.scene.events.once('create', () => this._syncPauseState())
      return
    }
    this._pauseSceneNow()
  }

  /** Unfreeze the Phaser scene. */
  _resumeGame() {
    this.sceneTree.running = true
    const sys = this.scene?.sys
    if (!sys) return
    if (sys.settings.status === SCENE_STATUS.RUNNING) return
    sys.resume()
  }

  _pauseSceneNow() {
    // engine/boot.js flips sceneTree.running back to true after the scene
    // finished loading, so the flag has to be re-asserted here.
    this.sceneTree.running = false
    const sys = this.scene?.sys
    if (!sys) return
    const status = sys.settings.status
    if (status !== SCENE_STATUS.RUNNING && status !== SCENE_STATUS.CREATING) return
    sys.pause()
  }

  _prepareMenus() {
    for (const [id, config] of this._menus) {
      const outer = this._menuDivs.get(id).div
      const panel = outer.firstElementChild
      if (NOTICE_IDS.includes(id)) {
        this._prepareNotice(id, outer, panel)
        continue
      }
      this._skin(id, outer, panel)
      this._bindDelegatedActions(id, outer)

      const buttons = Array.from(panel.querySelectorAll('button'))
      if (buttons.length) {
        const list = document.createElement('div')
        list.className = 'vg-menu-list'
        buttons.forEach((button) => list.appendChild(button))
        panel.appendChild(list)
        this._buttonsFor(id, buttons)
      }

      if (id === 'title') this._buildDriftLayer(outer, panel)
      if (id === 'title') this._buildTitleInfo(panel)
      if (id === 'result') this._buildResultStats(panel)
      if (id === 'portrait') this._buildPortraitHint(panel)
      if (config.buttons?.some((b) => b.action === 'openQuality')) this._buildQualityPanel(id, panel)
      if (config.buttons?.some((b) => b.action === 'openDifficulty')) this._buildDifficultyPanel(id, panel)
      if (config.buttons?.some((b) => b.action === 'openStarterSkill')) this._buildStarterSkillPanel(id, panel)
      if (id === 'pause') this._buildPauseInfo(panel)
      this._decorateDeviceButtons(id, panel)
    }
  }

  /**
   * The portrait mask needs a recognizable "rotate your device" pictogram,
   * not just a line of text (PRD 3.2.1).
   */
  _buildPortraitHint(panel) {
    const icon = document.createElement('img')
    icon.className = 'vg-portrait-hint'
    icon.alt = ''
    icon.src = this.sceneTree.ui.assetUrl('rotate_hint')
    icon.style.width = '72px'
    icon.style.height = '72px'
    icon.style.display = 'block'
    icon.style.margin = '0 auto 6px'
    icon.style.imageRendering = 'pixelated'
    const subtitle = panel.querySelector('p')
    if (subtitle) subtitle.parentElement.insertBefore(icon, subtitle.nextSibling)
    else panel.insertBefore(icon, panel.firstChild)
  }

  /** Title / pause buttons for rotation and fullscreen carry their own icon. */
  _decorateDeviceButtons(menuId, panel) {
    const icons = { rotateScreen: 'rotate_button', toggleFullscreen: 'fullscreen_button' }
    for (const button of panel.querySelectorAll('button[data-action]')) {
      const key = icons[button.dataset.action]
      if (!key) continue
      const img = document.createElement('img')
      img.alt = ''
      img.src = this.sceneTree.ui.assetUrl(key)
      img.style.width = '20px'
      img.style.height = '20px'
      img.style.imageRendering = 'pixelated'
      img.style.marginRight = '8px'
      img.style.verticalAlign = 'middle'
      button.insertBefore(img, button.firstChild)
    }
  }

  _buttonsFor(menuId, buttons) {
    const map = {}
    for (const button of buttons) {
      const action = button.dataset.action
      if (!action) continue
      map[action] = button
      if (action === 'openQuality') this._qualityButtons.set(menuId, button)
      if (action === 'toggleMute') this._muteButtons.set(menuId, button)
      if (action === 'rotateScreen' || action === 'toggleFullscreen') {
        this._deviceButtons.set(`${menuId}:${action}`, button)
      }
    }
  }

  _skin(menuId, outer, panel) {
    outer.style.background = 'rgba(16,11,7,0.80)'
    outer.style.backdropFilter = 'blur(1px)'
    panel.style.background = 'linear-gradient(180deg, #3d2c1e 0%, #241a12 100%)'
    panel.style.border = '2px solid #8a6c46'
    panel.style.borderRadius = '6px'
    panel.style.color = '#efe0bd'
    panel.style.boxShadow = '0 10px 30px rgba(0,0,0,0.55)'
    panel.style.height = 'auto'
    panel.style.minHeight = '260px'
    panel.style.maxHeight = '92%'
    panel.style.overflowY = 'auto'
    // The panel is the scroll container of the option screens (the starter
    // skill panel alone is taller than a phone screen). `overscroll-behavior`
    // keeps the gesture inside the panel, and `pan-y` tells the browser that
    // a vertical drag over a button scrolls the panel instead of being
    // swallowed by the button.
    panel.style.overscrollBehavior = 'contain'
    panel.style.webkitOverflowScrolling = 'touch'
    panel.style.touchAction = 'pan-y'
    // The engine skin centres the panel content with `justify-content:
    // center`. When the content is taller than the panel, that pushes the
    // top of the content above the scroll origin: the first button ends up
    // clipped and cannot be scrolled to - on a phone the option screens are
    // exactly that tall, so 「开始狩猎」 and the sub panel buttons were
    // unreachable. `safe center` falls back to the start alignment as soon
    // as the content overflows; the fallback keeps old browsers usable.
    panel.style.justifyContent = 'safe center'
    if (getComputedStyle(panel).justifyContent === 'center') {
      panel.style.justifyContent = 'flex-start'
    }

    const title = panel.querySelector('h2')
    if (title) {
      title.style.color = '#efe0bd'
      title.style.fontSize = '20px'
      title.style.letterSpacing = '4px'
      title.style.textShadow = '0 2px 0 rgba(0,0,0,0.6)'
    }
    const subtitle = panel.querySelector('p')
    if (subtitle) {
      subtitle.style.color = '#c9b58c'
      subtitle.style.fontSize = '10px'
      subtitle.style.lineHeight = '1.8'
      subtitle.style.textAlign = 'center'
    }
    for (const button of panel.querySelectorAll('button')) this._styleButton(button)
  }

  /**
   * Every button in an overlay gets the same thumb sized box: the quality
   * sub-panel is built after _skin() runs, so it has to style its own
   * buttons (PRD 3.2.9: every overlay button is at least 44px tall).
   */
  _styleButton(button) {
    button.style.width = '240px'
    button.style.height = '46px'
    // The drawn size never changes (the player knows this interface). The
    // invisible hit area below grows with the UI scale instead.
    button.style.minHeight = '46px'
    button.style.position = 'relative'
    button.style.background = '#4a3826'
    button.style.border = '1px solid #8a6c46'
    button.style.borderRadius = '4px'
    button.style.color = '#efe0bd'
    button.style.fontSize = '11px'
    button.style.fontFamily = '"Press Start 2P", ui-monospace, monospace'
    button.style.letterSpacing = '1px'
    button.style.cursor = 'pointer'
    button.style.display = 'block'
    button.style.marginBottom = '6px'
    this._addHitArea(button)
  }

  /**
   * Set the label of a button without losing its hit area.
   *
   * `textContent` wipes every child of the button - including the invisible
   * hit area, which is why the refreshed entries would lose their finger
   * sized target.
   */
  _setButtonLabel(button, text) {
    button.textContent = text
    this._addHitArea(button)
  }

  /**
   * The invisible hit area of a menu button.
   *
   * The drawn button keeps its size (240x46), the hit area grows with the UI
   * scale so that a finger always hits >= 44 screen px (GDD 移动端方案: the
   * touch area is a physical size). It is a real element inside the button,
   * so a click on it bubbles into the button's own listener.
   */
  _addHitArea(button) {
    if (button.querySelector('.vg-hit-area')) return
    const hit = document.createElement('div')
    hit.className = 'vg-hit-area'
    hit.setAttribute('aria-hidden', 'true')
    button.appendChild(hit)
  }

  /** Title background: a real sideways drifting silhouette band (CSS keyframes). */
  _buildDriftLayer(outer, panel) {
    const drift = document.createElement('div')
    drift.className = 'vg-drift'
    const strip = document.createElement('div')
    strip.className = 'vg-drift-strip'
    drift.appendChild(strip)
    outer.insertBefore(drift, panel)
    panel.style.position = 'relative'
    panel.style.zIndex = '1'
  }

  _buildResultStats(panel) {
    const box = document.createElement('div')
    box.className = 'vg-stat-box'
    panel.appendChild(box)
    this._resultStatsBox = box
  }

  _buildQualityPanel(menuId, panel) {
    const box = document.createElement('div')
    box.className = 'vg-quality-panel'
    box.style.display = 'none'

    const head = document.createElement('div')
    head.className = 'vg-quality-head'
    const icon = document.createElement('img')
    icon.alt = ''
    icon.src = this.sceneTree.ui.assetUrl('quality_icon')
    icon.style.width = '28px'
    icon.style.height = '28px'
    icon.style.imageRendering = 'pixelated'
    const label = document.createElement('span')
    label.textContent = '画质档位'
    label.style.fontSize = '10px'
    label.style.color = '#c9b58c'
    head.appendChild(icon)
    head.appendChild(label)
    head.style.display = 'flex'
    head.style.alignItems = 'center'
    head.style.justifyContent = 'center'
    head.style.gap = '8px'
    head.style.marginBottom = '8px'
    box.appendChild(head)

    for (const tier of QUALITY_TIERS) {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = `画质 · ${tier.label}`
      button.dataset.action = `quality:${tier.id}`
      button.dataset.qualityTier = tier.id
      this._styleButton(button)
      box.appendChild(button)
    }
    const back = document.createElement('button')
    back.type = 'button'
    back.textContent = '返回'
    back.dataset.action = 'closeQuality'
    this._styleButton(back)
    box.appendChild(back)

    panel.appendChild(box)
    this._qualityPanels.set(menuId, box)
  }

  /**
   * The difficulty panel of the title screen.
   *
   * The three tiers are the buttons themselves (the same interaction as the
   * quality panel); the card text of the selected tier sits under them.
   */
  _buildDifficultyPanel(menuId, panel) {
    const box = document.createElement('div')
    box.className = 'vg-difficulty-panel'
    box.style.display = 'none'

    const head = document.createElement('div')
    head.className = 'vg-quality-head'
    const label = document.createElement('span')
    label.textContent = '难度档位'
    label.style.fontSize = '10px'
    label.style.color = '#c9b58c'
    head.appendChild(label)
    head.style.display = 'flex'
    head.style.alignItems = 'center'
    head.style.justifyContent = 'center'
    head.style.gap = '8px'
    head.style.marginBottom = '8px'
    box.appendChild(head)

    const manager = this.sceneTree?.nodes?.get('game_manager')
    for (const tier of DIFFICULTY_TIERS) {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = manager?.getDifficultyTierInfo?.(tier)?.label || tier
      button.dataset.action = `difficulty:${tier}`
      button.dataset.difficultyTier = tier
      this._styleButton(button)
      this._difficultyButtons.set(`${menuId}:${tier}`, button)
      box.appendChild(button)
    }

    const desc = document.createElement('div')
    desc.className = 'vg-sub-desc'
    desc.style.cssText = 'font-size:9px;line-height:1.8;color:#c9b58c;text-align:center;margin-bottom:8px;'
    box.appendChild(desc)

    const back = document.createElement('button')
    back.type = 'button'
    back.textContent = '返回'
    back.dataset.action = 'closeDifficulty'
    this._styleButton(back)
    box.appendChild(back)

    panel.appendChild(box)
    this._difficultyPanels.set(menuId, box)
  }

  /**
   * The starter skill panel of the title screen.
   *
   * The six active skills plus the "random" option; every option carries
   * its pixel icon when the asset is there.
   */
  _buildStarterSkillPanel(menuId, panel) {
    const box = document.createElement('div')
    box.className = 'vg-starter-panel'
    box.style.display = 'none'

    const head = document.createElement('div')
    head.className = 'vg-quality-head'
    const label = document.createElement('span')
    label.textContent = '初始技能'
    label.style.fontSize = '10px'
    label.style.color = '#c9b58c'
    head.appendChild(label)
    head.style.display = 'flex'
    head.style.alignItems = 'center'
    head.style.justifyContent = 'center'
    head.style.gap = '8px'
    head.style.marginBottom = '8px'
    box.appendChild(head)

    const options = ['random', ...STARTER_SKILL_IDS]
    for (const id of options) {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = id === 'random' ? '随机' : (STARTER_SKILL_LABELS[id] || id)
      button.dataset.action = `starterSkill:${id}`
      button.dataset.starterSkill = id
      if (id !== 'random') this._appendIcon(button, `ui_icon_${id}`)
      this._styleButton(button)
      this._starterButtons.set(`${menuId}:${id}`, button)
      box.appendChild(button)
    }

    const back = document.createElement('button')
    back.type = 'button'
    back.textContent = '返回'
    back.dataset.action = 'closeStarterSkill'
    this._styleButton(back)
    box.appendChild(back)

    panel.appendChild(box)
    this._starterPanels.set(menuId, box)
  }

  /** Put the pixel icon of an asset in front of a button (when it exists). */
  _appendIcon(button, key) {
    let url = null
    try {
      url = this.sceneTree.ui.assetUrl(key)
    } catch {
      url = null
    }
    if (!url) return
    const img = document.createElement('img')
    img.alt = ''
    img.src = url
    img.style.width = '20px'
    img.style.height = '20px'
    img.style.imageRendering = 'pixelated'
    img.style.marginRight = '8px'
    img.style.verticalAlign = 'middle'
    button.insertBefore(img, button.firstChild)
  }

  /**
   * The read-only information of the pause menu.
   *
   * The difficulty and the starter skill may only be changed on the title
   * screen, so the pause menu only tells the player what this run uses.
   */
  _buildPauseInfo(panel) {
    const box = document.createElement('div')
    box.className = 'vg-pause-info'
    box.style.cssText = 'width:100%;margin-top:6px;text-align:center;font-size:10px;line-height:1.8;color:#c9b58c;'
    panel.appendChild(box)
    this._pauseInfoBox = box
  }

  _refreshPauseInfo() {
    const box = this._pauseInfoBox
    if (!box) return
    const manager = this.sceneTree?.nodes?.get('game_manager')
    const difficulty = manager?.scaling?.label
      || manager?.getDifficultyTierInfo?.()?.label
      || '拾荒'
    const starter = manager?.starterSkillResolved
      ? STARTER_SKILL_LABELS[manager.starterSkillResolved] || manager.starterSkillResolved
      : (manager?.getStarterSkillInfo?.()?.label || '随机')
    box.innerHTML = ''
    const row = (key, value) => {
      const line = document.createElement('div')
      line.className = 'vg-stat-row'
      const k = document.createElement('span')
      k.className = 'vg-stat-key'
      k.textContent = key
      const v = document.createElement('span')
      v.className = 'vg-stat-value'
      v.textContent = value
      line.appendChild(k)
      line.appendChild(v)
      box.appendChild(line)
    }
    row('本局难度', difficulty)
    row('初始技能', starter)
  }

  _setQualityPanelOpen(menuId, open) {
    const box = this._qualityPanels.get(menuId)
    if (!box) return
    const list = box.parentElement?.querySelector('.vg-menu-list')
    box.style.display = open ? 'flex' : 'none'
    if (list) list.style.display = open ? 'none' : 'flex'
    if (open) box.style.flexDirection = 'column'
  }

  _refreshQualityLabels() {
    const manager = this.sceneTree.nodes.get('game_manager')
    const tier = manager?.getQualityTier?.() || 'auto'
    const label = QUALITY_TIERS.find((t) => t.id === tier)?.label || tier
    for (const button of this._qualityButtons.values()) {
      this._setButtonLabel(button, `画质档位 · ${label}`)
    }
    for (const box of this._qualityPanels.values()) {
      for (const button of box.querySelectorAll('button[data-quality-tier]')) {
        button.style.background = button.dataset.qualityTier === tier ? '#6b5334' : '#4a3826'
        button.style.borderColor = button.dataset.qualityTier === tier ? '#efe0bd' : '#8a6c46'
      }
    }
  }

  /** Open or close the difficulty panel of a menu. */
  _setDifficultyPanelOpen(menuId, open) {
    this._setSubPanelOpen(menuId, 'difficulty', open)
  }

  /** Open or close the starter skill panel of a menu. */
  _setStarterSkillPanelOpen(menuId, open) {
    this._setSubPanelOpen(menuId, 'starter', open)
  }

  /**
   * Only one sub panel is open at a time: opening one closes the others and
   * hides the button list of the menu behind it.
   */
  _setSubPanelOpen(menuId, kind, open) {
    const box = kind === 'difficulty'
      ? this._difficultyPanels.get(menuId)
      : this._starterPanels.get(menuId)
    if (!box) return
    const list = box.parentElement?.querySelector('.vg-menu-list')
    if (open) {
      for (const [otherKey, other] of this._difficultyPanels) {
        if (otherKey !== menuId) other.style.display = 'none'
      }
      for (const [otherKey, other] of this._starterPanels) {
        if (otherKey !== menuId) other.style.display = 'none'
      }
    }
    box.style.display = open ? 'flex' : 'none'
    if (list) list.style.display = open ? 'none' : 'flex'
    if (open) box.style.flexDirection = 'column'
  }

  /** The difficulty button shows the tier of the next run. */
  _refreshDifficultyLabels() {
    const manager = this.sceneTree?.nodes?.get('game_manager')
    const info = manager?.getDifficultyTierInfo?.() || { id: 'normal', label: '拾荒', desc: '' }
    for (const box of this._difficultyPanels.values()) {
      const entry = box.parentElement?.querySelector('button[data-action="openDifficulty"]')
      if (entry) this._setButtonLabel(entry, `难度档位 · ${info.label}`)
      for (const button of box.querySelectorAll('button[data-difficulty-tier]')) {
        const active = button.dataset.difficultyTier === info.id
        button.style.background = active ? '#6b5334' : '#4a3826'
        button.style.borderColor = active ? '#efe0bd' : '#8a6c46'
        const tier = button.dataset.difficultyTier
        this._setButtonLabel(button, manager?.getDifficultyTierInfo?.(tier)?.label || tier)
      }
      const desc = box.querySelector('.vg-sub-desc')
      if (desc) desc.textContent = info.desc || ''
    }
  }

  /** The starter skill button shows the choice of the next run. */
  _refreshStarterSkillLabels() {
    const manager = this.sceneTree?.nodes?.get('game_manager')
    const info = manager?.getStarterSkillInfo?.() || { selection: 'random', label: '随机' }
    for (const box of this._starterPanels.values()) {
      const entry = box.parentElement?.querySelector('button[data-action="openStarterSkill"]')
      if (entry) this._setButtonLabel(entry, `初始技能 · ${info.label}`)
      for (const button of box.querySelectorAll('button[data-starter-skill]')) {
        const active = button.dataset.starterSkill === info.selection
        button.style.background = active ? '#6b5334' : '#4a3826'
        button.style.borderColor = active ? '#efe0bd' : '#8a6c46'
      }
    }
  }

  /** The mute button shows the current state of the audio layer. */
  _refreshMuteLabels() {
    const audio = this.sceneTree?.nodes?.get('audio_manager')
    const muted = !!audio?.muted
    for (const button of this._muteButtons.values()) {
      this._setButtonLabel(button, muted ? '音效 · 关' : '音效 · 开')
      button.dataset.muted = muted ? '1' : '0'
    }
  }

  // === device capabilities ===

  _orientationSupported() {
    return !!(window.screen?.orientation && typeof window.screen.orientation.lock === 'function')
  }

  _fullscreenSupported() {
    return typeof document.documentElement?.requestFullscreen === 'function'
  }

  _refreshDeviceButtons() {
    for (const [key, button] of this._deviceButtons) {
      const action = key.split(':')[1]
      const supported = action === 'rotateScreen' ? this._orientationSupported() : this._fullscreenSupported()
      button.disabled = !supported
      button.style.opacity = supported ? '1' : '0.45'
      button.style.cursor = supported ? 'pointer' : 'not-allowed'
      const reason = action === 'rotateScreen'
        ? '此浏览器不支持方向锁定，请手动旋转设备'
        : '此浏览器不支持网页全屏'
      this._setReason(button, supported ? '' : reason)
    }
  }

  _setReason(button, text) {
    let reason = button.nextElementSibling
    if (!reason || !reason.classList.contains('vg-button-reason')) {
      reason = document.createElement('div')
      reason.className = 'vg-button-reason'
      button.parentElement?.insertBefore(reason, button.nextSibling)
    }
    reason.textContent = text
    reason.style.display = text ? 'block' : 'none'
  }

  async _toggleOrientationLock() {
    if (!this._orientationSupported()) {
      this._setReason(this._deviceButtons.get('title:rotateScreen') || this._deviceButtons.get('pause:rotateScreen'), '此浏览器不支持方向锁定，请手动旋转设备')
      return
    }
    const target = this._orientationLock === 'landscape' ? 'portrait' : 'landscape'
    try {
      await window.screen.orientation.lock(target)
      this._orientationLock = target
    } catch {
      for (const button of this._deviceButtons.values()) {
        if (button.dataset.action === 'rotateScreen') {
          this._setReason(button, '无法锁定方向，请手动旋转设备')
        }
      }
    }
  }

  async _toggleFullscreen() {
    if (!this._fullscreenSupported()) return
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen()
      } else {
        await document.documentElement.requestFullscreen()
      }
    } catch {
      for (const button of this._deviceButtons.values()) {
        if (button.dataset.action === 'toggleFullscreen') {
          this._setReason(button, '全屏请求被拒绝，请手动全屏')
        }
      }
    }
  }

  // === input ===

  _handleEscape(event) {
    if (event.key !== 'Escape') return
    const manager = this.sceneTree.nodes.get('game_manager')
    if (!manager) return
    const state = manager.getSceneState()
    if (state === 'combat') {
      event.preventDefault()
      manager.pauseRun()
    } else if (state === 'paused') {
      event.preventDefault()
      manager.resumeRun()
    }
  }

  _handleAction(menuId, action) {
    if (typeof action === 'function') return action(this)
    // Every menu button makes a click noise.
    this.sceneTree?.nodes?.get('audio_manager')?.play?.('ui')
    const manager = this.sceneTree.nodes.get('game_manager')
    switch (action) {
      case 'startRun':
        return manager?.startRun?.()
      case 'resume':
        return manager?.resumeRun?.()
      case 'restartRun':
        return manager?.restartRun?.()
      case 'retreatResult':
        return manager?.endRun?.('retreat')
      case 'backToTitle':
        return manager?.backToTitle?.()
      case 'rotateScreen':
        return this._toggleOrientationLock()
      case 'toggleFullscreen':
        return this._toggleFullscreen()
      case 'openQuality':
        return this._setQualityPanelOpen(menuId, true)
      case 'closeQuality':
        return this._setQualityPanelOpen(menuId, false)
      case 'openDifficulty':
        return this._setDifficultyPanelOpen(menuId, true)
      case 'closeDifficulty':
        return this._setDifficultyPanelOpen(menuId, false)
      case 'openStarterSkill':
        return this._setStarterSkillPanelOpen(menuId, true)
      case 'closeStarterSkill':
        return this._setStarterSkillPanelOpen(menuId, false)
      case 'toggleMute': {
        const audio = this.sceneTree?.nodes?.get('audio_manager')
        audio?.toggleMuted?.()
        this._refreshMuteLabels()
        return
      }
      case 'enterPortraitDegraded':
        return manager?.enterPortraitDegraded?.()
      default:
        if (typeof action === 'string' && action.startsWith('quality:')) {
          const tier = action.slice('quality:'.length)
          manager?.setQualityTier?.(tier)
          this._refreshQualityLabels()
          return
        }
        if (typeof action === 'string' && action.startsWith('difficulty:')) {
          const tier = action.slice('difficulty:'.length)
          manager?.setDifficultyTier?.(tier)
          this._refreshDifficultyLabels()
          return
        }
        if (typeof action === 'string' && action.startsWith('starterSkill:')) {
          const id = action.slice('starterSkill:'.length)
          manager?.setStarterSkillSelection?.(id)
          this._refreshStarterSkillLabels()
          return
        }
        return super._handleAction(menuId, action)
    }
  }

  _makeButton(menuId, btn) {
    const button = super._makeButton(menuId, btn)
    if (typeof btn.action === 'string') {
      button.dataset.action = btn.action
    }
    // The base module binds its own click listener to this button, so the
    // delegated listener of the menu must not handle it a second time.
    button.dataset.vgBound = '1'
    if (btn.label) button.dataset.label = btn.label
    return button
  }

  /**
   * One delegated click listener per menu.
   *
   * The buttons of the sub panels (difficulty / starter skill / quality and
   * their "back" buttons) are built with `document.createElement`, so they
   * never went through `_makeButton()` and had no listener at all: on a
   * phone the player could not pick a difficulty (prd 8). The delegation
   * catches every button with a `data-action`, so a new sub panel cannot
   * forget its listener again (Edge 19).
   */
  _bindDelegatedActions(menuId, outer) {
    if (!outer || this._delegatedMenus?.has(menuId)) return
    const handler = (event) => {
      const button = event.target?.closest?.('button[data-action]')
      if (!button) return
      // The buttons of the menu config already have their own listener.
      if (button.dataset.vgBound === '1') return
      const action = button.dataset.action
      if (!action) return
      event.preventDefault()
      this._handleAction(menuId, action)
    }
    outer.addEventListener('click', handler)
    if (!this._delegatedMenus) this._delegatedMenus = new Map()
    this._delegatedMenus.set(menuId, handler)
  }

  runtimeState() {
    const base = super.runtimeState()
    return {
      ...base,
      qualityPanelOpen: [...this._qualityPanels.values()].some((box) => box.style.display !== 'none'),
      difficultyPanelOpen: [...this._difficultyPanels.values()].some((box) => box.style.display !== 'none'),
      starterSkillPanelOpen: [...this._starterPanels.values()].some((box) => box.style.display !== 'none'),
      difficultyTier: this.sceneTree?.nodes?.get('game_manager')?.getDifficultyTier?.() || 'normal',
      starterSkillSelection: this.sceneTree?.nodes?.get('game_manager')?.getStarterSkillSelection?.() || 'random',
      orientationLock: this._orientationLock,
      orientationSupported: this._orientationSupported(),
      fullscreenSupported: this._fullscreenSupported(),
      resultStats: this._resultStats,
      notices: {
        bossIntro: this._noticeState('bossIntro'),
        phaseNotice: this._noticeState('phaseNotice'),
        portraitNotice: this._noticeState('portraitNotice'),
      },
    }
  }

  destroy() {
    window.removeEventListener('keydown', this._onEscape)
    window.removeEventListener('resize', this._onResize)
    if (this._delegatedMenus) {
      for (const [menuId, handler] of this._delegatedMenus) {
        this._menuDivs.get(menuId)?.div?.removeEventListener('click', handler)
      }
      this._delegatedMenus.clear()
    }
    super.destroy()
  }

  /**
   * The overlay module lays its panels out in device pixels. Scale every menu
   * to the logical 960x540 surface so the menu matches the HUD metrics.
   */
  _applyOverlayScale() {
    const container = this._container
    if (!container) return
    const rect = container.getBoundingClientRect()
    const logicalW = Number(this.scene?.game?.config?.width) || 960
    const logicalH = Number(this.scene?.game?.config?.height) || 540
    if (rect.width <= 0 || rect.height <= 0) return
    const scale = Math.min(rect.width / logicalW, rect.height / logicalH)
    for (const entry of this._menuDivs.values()) {
      const outer = entry.div
      if (entry.config.id === 'portrait') {
        // The portrait mask is a full screen guidance layer (GDD 移动端方案):
        // it must not be squeezed into the letterboxed canvas box, otherwise
        // the player sees a 390x219 strip with unreadable 19px buttons.
        this._applyPortraitMaskLayout(outer)
        continue
      }
      outer.style.inset = 'auto'
      outer.style.left = '0px'
      outer.style.top = '0px'
      outer.style.width = `${logicalW}px`
      outer.style.height = `${logicalH}px`
      outer.style.transformOrigin = '0 0'
      outer.style.transform = `scale(${scale})`
    }
  }

  /**
   * The portrait mask fills the viewport.
   *
   * It is a device level layer, not a part of the 960x540 game surface, so
   * it is not scaled with the canvas: its buttons keep their physical size
   * (>= 44 screen px) on every device.
   */
  _applyPortraitMaskLayout(outer) {
    outer.style.position = 'fixed'
    outer.style.inset = '0px'
    outer.style.left = ''
    outer.style.top = ''
    outer.style.width = '100%'
    outer.style.height = '100%'
    outer.style.transform = 'none'
    outer.style.transformOrigin = '0 0'
    // The mask is opaque: the squeezed HUD behind it must not distract.
    outer.style.background = 'rgba(14,10,6,0.96)'
    outer.style.backdropFilter = 'none'
    const panel = outer.firstElementChild
    if (!panel) return
    panel.style.width = 'min(560px, 90vw)'
    panel.style.height = 'auto'
    panel.style.maxHeight = '92vh'
    panel.style.minHeight = '0'
    panel.style.padding = '20px 16px'
    // The mask can be taller than a short phone screen: it scrolls like the
    // other overlays (GDD《覆盖层必须能上下滚动》).
    panel.style.overflowY = 'auto'
    panel.style.overscrollBehavior = 'contain'
    panel.style.touchAction = 'pan-y'
    // The buttons keep the shared touch target formula (44 screen px), so
    // they stay finger sized even when the layer itself is scaled.
  }
}
