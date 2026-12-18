import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { seedRandom, seedSideRandom, random } from './random.js'
import {
  DIFFICULTY_TIERS,
  resolveScaling,
  resolveStarterSkill,
  starterSkillLabel,
  tierLabel,
} from './difficulty.js'
import { victoryComment } from './resultText.js'

export default class GameManager extends Node {
  async ready() {
    this.playerCfg = await loadJson('config/player.json')
    this.arenaCfg = await loadJson('config/arena.json')
    this.elements = await loadJson('config/elements.json')
    this.settings = await loadJson('config/settings.json')
    this.progressionCfg = await loadJson('config/progression.json')
    this.directorCfg = await loadJson('config/director.json')

    this.arena = this.getChild('Arena')
    this.arenaBuilder = this.getChild('ArenaBuilder')
    this.touch = this.getChild('TouchControls')
    this.player = this.getChild('Player')
    this.hud = this.getChild('HUD')
    this.overlay = this.getChild('Overlay')
    this.quality = this.getChild('QualityManager')
    this.audio = this.getChild('AudioManager')
    this.rig = this.getChild('CameraRig')
    this.director = this.getChild('WaveDirector')
    this.progression = this.getChild('Progression')
    this.build = this.getChild('BuildState')
    this.skillSystem = this.getChild('SkillSystem')
    this.upgradeChoice = this.getChild('UpgradeChoice')

    this._state = 'title'
    this._orientationMode = 'landscape'
    this._pausedByBlur = false
    this._countdownTimer = null
    // A test can pin the seed of the next run (see debugSetRunSeed).
    this._pinnedSeed = null
    // Where the portrait mask should return to when the player rotates back.
    this._maskReturnState = 'title'

    this.run = {
      totalSeconds: this.playerCfg.runDurationSeconds,
      remainingSeconds: this.playerCfg.runDurationSeconds,
      elapsedSeconds: 0,
      kills: 0,
      level: 1,
      xp: 0,
      xpToNext: 0,
      pickups: 0,
      phase: 'campaign',
      bossElapsedSeconds: 0,
      result: '',
      seed: 0,
      // The quality tier this run really used (the setting may be 'auto',
      // the tier that was applied is what the settlement shows).
      qualityTier: 'auto',
      qualityEffectiveTier: 'high',
    }

    // Arena generation and physics wiring.
    const built = this.arenaBuilder.build(this.arena)
    this.scene.physics.world.setBounds(0, 0, this.arenaCfg.width, this.arenaCfg.height)
    if (built.collisionLayer) {
      this.scene.physics.add.collider(this.player.getPhysicsObject(), built.collisionLayer)
    }
    this.rig.attach(this.player, this.arenaCfg)
    this.player.resetTo(this.arenaCfg.spawn.x, this.arenaCfg.spawn.y)

    this._buildCountdown()
    this._installWindowListeners()

    // Player death bubbles up from the player node; settle the run.
    this.on('player_dead', () => this.endRun('death'))

    // The boss arrival tells the rules of the fight (prd 3). The notice does
    // not freeze the world: the player has to read it while the fight runs.
    this.on('boss_spawned', () => {
      this.overlay?.showNotice?.(
        'bossIntro',
        '深渊监工 登场 · Boss 战开始了 · 没有时间限制 · 但它会随阶段与时间变强',
        4,
      )
    })

    // The phase switch is the anchor of the berserk track: the player has to
    // read the new number of stacks at the moment it goes up (prd 4).
    this.on('boss_phase_changed', (data) => {
      const stacks = Number(data?.berserkStacks) || 0
      const phaseName = data?.phaseName || ''
      this.overlay?.showNotice?.(
        'phaseNotice',
        `狂暴 ×${stacks} · 深渊监工进入「${phaseName}」阶段`,
        3.5,
        { stacks },
      )
    })

    // Enemy deaths bubble up from the enemy node through the wave director.
    this.on('enemy_died', (data) => {
      this.run.kills += 1
      // The kill driven synergies (a scythe kill refunds the swarm) need the
      // death event, so the skill system gets it too (plan 3.6).
      this.skillSystem?.onEnemyDeath?.(data?.enemy, data)
    })
    // The director hands the corpse over; the progression turns it into orbs.
    if (this.director) {
      this.director.onEnemyDeath = (enemy) => {
        this.progression?.dropFromEnemy?.(enemy)
        if (enemy?.tags?.includes('boss')) this.endRun('victory')
      }
    }

    this.hud.setVisible(false)
    this.touch.setEnabled(false)
    this._ready = true

    // The menus read the difficulty and the starter skill from here, and the
    // overlay is built before this node is ready, so the labels are refreshed
    // once the settings are loaded.
    this.overlay?._refreshDifficultyLabels?.()
    this.overlay?._refreshStarterSkillLabels?.()
    this.overlay?._refreshPauseInfo?.()

    // The title track is queued here; the audio layer waits for the first
    // user gesture before it can actually play (mobile autoplay policy).
    this.audio?.playMusic?.('title')

    if (this._isPortrait()) {
      // GDD: a phone held upright never enters combat; show the mask first.
      this._showPortraitMask('title')
    } else {
      this.overlay.showMenu('title')
    }
  }

  // === public API ===

  getSceneState() {
    return this._state
  }

  getRunState() {
    return { ...this.run }
  }

  getQualityTier() {
    return this.quality?.tier || 'auto'
  }

  /** Orientation mode: landscape / portraitDegraded. */
  get orientationMode() {
    return this._orientationMode
  }

  setQualityTier(tier) {
    this.quality?.setTier(tier)
    this.overlay?._refreshQualityLabels?.()
  }

  /** The difficulty tier of the next run ('easy' / 'normal' / 'hard'). */
  getDifficultyTier() {
    const block = this.settings?.difficulty || {}
    const key = block.storageKey || 'survivors:difficulty'
    const fallback = block.default || 'normal'
    try {
      const raw = window.localStorage.getItem(key)
      if (raw && DIFFICULTY_TIERS.includes(raw)) return raw
    } catch {
      // Private mode / blocked storage: the default tier is used.
    }
    return fallback
  }

  /** Choose the difficulty tier (the choice is kept across runs). */
  setDifficultyTier(tierId) {
    const block = this.settings?.difficulty || {}
    const key = block.storageKey || 'survivors:difficulty'
    const tiers = block.tiers || {}
    const value = tiers[tierId] ? tierId : (block.default || 'normal')
    try {
      window.localStorage.setItem(key, value)
    } catch {
      // Storage blocked: the choice only lasts this session.
    }
    this.overlay?._refreshDifficultyLabels?.()
    return value
  }

  /** The name and the card text of a difficulty tier. */
  getDifficultyTierInfo(tierId = null) {
    const id = tierId || this.getDifficultyTier()
    const def = this.settings?.difficulty?.tiers?.[id] || {}
    return { id, label: def.label || tierLabel(id), desc: def.desc || '' }
  }

  /** The starter skill the player picked ('random' or a skill id). */
  getStarterSkillSelection() {
    const block = this.settings?.starterSkill || {}
    const key = block.storageKey || 'survivors:starterSkill'
    const options = Array.isArray(block.options) ? block.options : ['random']
    const fallback = block.default || 'random'
    try {
      const raw = window.localStorage.getItem(key)
      if (raw && options.includes(raw)) return raw
    } catch {
      // Private mode / blocked storage: the default is used.
    }
    return fallback
  }

  /** The choice of the starter skill and its name. */
  getStarterSkillInfo() {
    const selection = this.getStarterSkillSelection()
    const label = selection === 'random' ? '随机' : starterSkillLabel(selection)
    return { selection, label }
  }

  /** Choose the starter skill (the choice is kept across runs). */
  setStarterSkillSelection(value) {
    const block = this.settings?.starterSkill || {}
    const key = block.storageKey || 'survivors:starterSkill'
    const options = Array.isArray(block.options) ? block.options : ['random']
    const chosen = options.includes(value) ? value : (block.default || 'random')
    try {
      window.localStorage.setItem(key, chosen)
    } catch {
      // Storage blocked: the choice only lasts this session.
    }
    this.overlay?._refreshStarterSkillLabels?.()
    return chosen
  }

  /** Title -> combat. */
  startRun() {
    if (this._state !== 'title') return
    if (this._isPortrait() && this._orientationMode !== 'portraitDegraded') {
      this._showPortraitMask('title')
      return
    }
    this._resetRun()
    this.overlay.hideMenu('title')
    this._state = 'combat'
    this.hud.setVisible(true)
    this.touch.setEnabled(true)
    this.audio?.playMusic?.('combat')
  }

  /** Combat -> paused. */
  pauseRun() {
    if (this._state !== 'combat') return
    this.overlay.showMenu('pause')
    this._state = 'paused'
    this.touch.setEnabled(false)
  }

  /** Paused -> combat. */
  resumeRun() {
    if (this._state !== 'paused') return
    this.overlay.hideMenu('pause')
    this._state = 'combat'
    this.hud.setVisible(true)
    this.touch.setEnabled(true)
  }

  /** Restart the current run in place: no title, no settlement screen. */
  restartRun() {
    this.overlay.hideMenu()
    this._resetRun()
    this._state = 'combat'
    this.hud.setVisible(true)
    this.touch.setEnabled(true)
    this.audio?.playMusic?.('combat')
  }

  /** End the run and show the settlement screen. */
  endRun(reason = 'retreat') {
    if (this._state === 'result') return
    this.overlay.hideMenu('pause')
    this.director?.stop?.()
    // Every ending (victory / death / retreat / defeat) drops the skill
    // effects: after the settlement screen no blade, bee, arc or field may
    // keep moving or keep hurting (Edge 19 / Lead L2).
    this.skillSystem?.clearAll?.()
    this.run.result = reason === 'victory' ? 'victory'
      : reason === 'death' ? 'defeat'
        : 'retreat'
    this._state = 'result'
    this.touch.setEnabled(false)
    this.hud.setVisible(false)
    this.overlay.updateResultFields({
      result: this.run.result,
      resultLabel: reason === 'retreat' ? '撤退' : reason === 'death' ? '阵亡' : reason === 'victory' ? '深渊已平' : '结算',
      elapsedSeconds: this.run.elapsedSeconds,
      kills: this.run.kills,
      level: this.run.level,
      xp: this.run.xp,
      xpToNext: this.run.xpToNext,
      pickups: this.run.pickups,
      hp: this.player?.hp ?? 0,
      maxHp: this.player?.maxHp ?? 0,
      deathCause: this.player?.lastDamageSource || '',
      berserkCount: this.director?.bossState?.()?.berserkCount ?? 0,
      // The boss duration only exists when the boss was there (Edge 8).
      bossElapsedSeconds: this.run.bossElapsedSeconds,
      qualityTier: this.run.qualityTier,
      qualityEffectiveTier: this.run.qualityEffectiveTier,
      difficultyLabel: this.scaling?.label || tierLabel(this.getDifficultyTier()),
      starterSkillLabel: starterSkillLabel(this.starterSkillResolved),
      modeLabel: this._orientationMode === 'portraitDegraded' ? '竖屏降级模式' : '',
      // The comment of a won run (prd 6.2 (d)).
      comment: this.run.result === 'victory'
        ? victoryComment({ skills: this.build?.skills || {} })
        : '',
      skills: this.build?.skills || {},
      passives: this.build?.passives || {},
    })
    this.overlay.showMenu('result')
    this.audio?.playMusic?.('result')
  }

  /** End the run and return to the title screen (no settlement screen). */
  backToTitle() {
    this.overlay.hideMenu()
    this.director?.stop?.()
    this._state = 'title'
    // The frozen scaling belongs to the run that just ended. On the title
    // screen the manager has to report the tier the player is about to
    // pick - the same one the overlay shows - not the tier of the last run.
    this.scaling = null
    this.hud.setVisible(false)
    this.touch.setEnabled(false)
    this.overlay.showMenu('title')
    this.audio?.playMusic?.('title')
  }

  /** Player chose to keep playing in portrait: 4:3 letterbox + wider view. */
  enterPortraitDegraded() {
    this._orientationMode = 'portraitDegraded'
    this.rig.setOrientationMode(this._orientationMode)
    this.hud.setPortraitLayout(true)
    window.__vibegameSetPortraitMode?.(true)
    // The mask remembers the state it interrupted; when the mode is entered
    // without the mask (the portrait notice, a test), the current state is
    // the one that has to survive. Falling back to "title" would throw a
    // running fight back to the title screen.
    const interrupted = this._state === 'portraitMask' ? this._maskReturnState : this._state
    this._dismissPortraitMask(interrupted === 'combat' ? 'combat' : 'title')
    // The notice comes after the mask closed, otherwise the mask would hide
    // it (prd 5 / Edge 13). It tells the player that the rules changed.
    this.overlay?.showNotice?.(
      'portraitNotice',
      '竖屏降级模式 · 视野已放大以保证预警可见 · 敌人密度已下调',
      4.5,
    )
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return
    if (this._state !== 'combat') return
    if (this.director?.active) {
      // The wave director owns the campaign clock and the run phase.
      this.run.elapsedSeconds = this.director.elapsed
      this.run.phase = this.director.phase
      this.run.bossElapsedSeconds = this.director.bossElapsed
    } else {
      this.run.elapsedSeconds += dt
    }
    this.run.remainingSeconds = Math.max(0, this.run.totalSeconds - this.run.elapsedSeconds)

    // The settlement shows the quality tier this run really used, so the
    // tier is remembered while the fight runs (prd 6.2 (f) / Edge 15).
    const quality = this.quality?.runtimeState?.()
    if (quality) {
      this.run.qualityTier = quality.tier || 'auto'
      this.run.qualityEffectiveTier = quality.effectiveTier || 'high'
    }

    // The progression owns the economy; the run view mirrors it.
    if (this.progression) {
      this.run.xp = this.progression.xp
      this.run.xpToNext = this.progression.xpToNext
      this.run.level = this.progression.level
      this.run.pickups = this.progression.pickups
    }

    // A pending upgrade opens the three-card overlay, which freezes the world
    // until the player picks one.
    if (this.progression?.pendingUpgrades > 0 && !this.upgradeChoice?.isVisible?.()) {
      this.upgradeChoice?.show?.()
    }
  }

  runtimeState() {
    const player = this.player?.runtimeState?.() || {}
    const hud = this.hud?.runtimeState?.() || {}
    const overlay = this.overlay?.runtimeState?.() || {}
    const quality = this.quality?.runtimeState?.() || {}
    const camera = this.rig?.runtimeState?.() || {}
    const touch = this.touch?.runtimeState?.() || {}
    const director = this.director?.runtimeState?.() || {}
    const enemies = this.director?.enemySummaries?.() || []

    return {
      sceneState: this._state,
      pausedByBlur: !!this._pausedByBlur,
      forcedOrientation: this._forcedOrientation || null,
      portraitMaskVisible: !!overlay.visible?.portrait,
      orientationMode: this._orientationMode,
      deviceOrientationSupported: !!overlay.orientationSupported,
      fullscreenSupported: !!overlay.fullscreenSupported,

      difficulty: {
        tier: this.scaling?.tier || this.getDifficultyTier(),
        label: this.scaling?.label || tierLabel(this.getDifficultyTier()),
        scaling: this.scaling || null,
      },
      starterSkill: {
        selection: this.starterSkillSelection || this.getStarterSkillSelection(),
        resolved: this.starterSkillResolved || '',
        label: starterSkillLabel(this.starterSkillResolved),
      },

      qualityTier: quality.tier,
      qualityEffectiveTier: quality.effectiveTier,
      qualityLocked: quality.locked,
      qualityParams: quality.params || {},
      quality: {
        renderScaleApplied: !!quality.renderScaleApplied,
        autoDowngrades: quality.autoDowngrades ?? 0,
        // The automatic sampling: the same numbers the quality manager
        // node reports (24fps threshold, 3s window, the low second counter,
        // the injected frame rate and the banner text).
        fpsThreshold: quality.fpsThreshold ?? 24,
        sampleSeconds: quality.sampleSeconds ?? 3,
        lowSeconds: quality.lowSeconds ?? 0,
        forcedFps: quality.forcedFps ?? null,
        bannerText: quality.bannerText ?? '',
      },

      audio: this.audio?.runtimeState?.() || {
        ready: false, muted: false, contextState: 'none',
        voices: 0, played: 0, attempts: 0, maxVoices: 0, soundsPerFrame: 0,
      },

      player: {
        x: player.x ?? 0,
        y: player.y ?? 0,
        hp: player.hp ?? 0,
        maxHp: player.maxHp ?? 0,
        state: player.state ?? 'IDLE',
        isDashing: !!player.isDashing,
        invulnerable: !!player.invulnerable,
        dashCooldownRemaining: player.dashCooldownRemaining ?? 0,
        moveSpeed: player.moveSpeed ?? 0,
        inHollow: !!player.inHollow,
        pickupRadius: player.pickupRadius ?? 0,
        lastDamageSource: player.lastDamageSource ?? '',
      },

      camera: { x: camera.x ?? 0, y: camera.y ?? 0, zoom: camera.zoom ?? 1, renderScale: camera.renderScale ?? 1 },

      arena: {
        width: this.arenaCfg?.width ?? 0,
        height: this.arenaCfg?.height ?? 0,
        bounds: { x: 0, y: 0, width: this.arenaCfg?.width ?? 0, height: this.arenaCfg?.height ?? 0 },
      },

      run: {
        remainingSeconds: this.run.remainingSeconds,
        totalSeconds: this.run.totalSeconds,
        elapsedSeconds: this.run.elapsedSeconds,
        kills: this.run.kills,
        level: this.run.level,
        xp: this.run.xp,
        xpToNext: this.run.xpToNext,
        pickups: this.run.pickups,
        phase: this.run.phase,
        bossElapsedSeconds: this.run.bossElapsedSeconds,
        result: this.run.result,
        qualityTier: this.run.qualityTier,
        qualityEffectiveTier: this.run.qualityEffectiveTier,
      },

      build: this.build?.runtimeState?.() || {},
      skills: this.skillSystem?.runtimeState?.() || {},
      skillFx: this.skillSystem?.effectState?.() || { counts: {}, limits: {}, platform: '' },
      synergies: this.skillSystem?.synergyState?.() || { active: [], inactive: [] },
      upgrade: this.progression?.runtimeState?.()?.upgrade || { visible: false, pending: 0, options: [] },
      // The experience economy: the orb count and the cap that is in effect.
      progression: {
        orbCount: this.progression?.runtimeState?.()?.orbCount ?? 0,
        orbCap: this.progression?.runtimeState?.()?.orbCap ?? 0,
      },
      xp_orbs: (this.sceneTree.findByTag('xp_orb') || []).map((o) => o.runtimeState?.() || {}),

      director: {
        phaseIndex: director.phaseIndex ?? 0,
        phaseName: director.phaseName ?? '',
        phase: director.phase ?? 'campaign',
        spawnRate: director.spawnRate ?? 0,
        effectiveSpawnRate: director.effectiveSpawnRate ?? 0,
        spawnRateScale: director.spawnRateScale ?? 1,
        cap: director.cap ?? 0,
        phaseCap: director.phaseCap ?? 0,
        enemyCount: director.enemyCount ?? 0,
        minionCount: director.minionCount ?? 0,
        ordinaryCount: director.ordinaryCount ?? 0,
        summonedCount: director.summonedCount ?? 0,
        minionCap: director.minionCap ?? 0,
        bossOrdinaryCap: director.bossOrdinaryCap ?? 0,
        difficultyCap: director.difficultyCap ?? 0,
        difficultyTier: director.difficultyTier ?? 'normal',
        fodderShare: director.fodderShare ?? 0,
        bossDropsBlocked: !!director.bossDropsBlocked,
        spawnedTotal: director.spawnedTotal ?? 0,
        spawnFallbackCount: director.spawnFallbackCount ?? 0,
        enemyTypes: director.enemyTypes ?? [],
        announcedTypes: director.announcedTypes ?? [],
        lastSpawns: director.lastSpawns ?? [],
        boss: director.boss ?? {
          alive: false,
          hp: 0,
          maxHp: 0,
          phase: 0,
          phaseName: '',
          state: '',
          invulnerable: false,
          invulnRemaining: 0,
          stormUsed: false,
          safeZone: null,
          bossElapsedSeconds: 0,
          berserkStacks: 0,
          berserkCount: 0,
          nextBerserkIn: 0,
        },
        platform: director.platform ?? 'desktop',
        platformCap: director.platformCap ?? 0,
        elapsedSeconds: director.elapsedSeconds ?? 0,
      },

      enemies,
      enemy: enemies.length ? enemies[0] : null,
      projectiles: director.projectiles ?? [],
      hazards: director.hazards ?? [],

      hud: {
        visible: !!hud.visible,
        hpRate: hud.hpRate ?? 0,
        xpRate: hud.xpRate ?? 0,
        timerText: hud.timerText ?? '',
        timerRatio: hud.timerRatio ?? 0,
        timerMode: hud.timerMode ?? 'countdown',
        level: hud.level ?? 1,
        kills: hud.kills ?? 0,
        bossBarRatio: hud.bossBarRatio ?? 0,
        banner: hud.banner ?? '',
        activeSlots: hud.activeSlots ?? 0,
        passiveSlots: hud.passiveSlots ?? 0,
        slotCount: hud.slotCount ?? 0,
        floats: hud.floats ?? 0,
        // The safe area insets (logical px) and the UI scale.
        safeArea: hud.safeArea || { top: 0, right: 0, bottom: 0, left: 0 },
        uiScale: hud.uiScale ?? 1,
      },

      menu: { visible: overlay.visible || {} },
      // The touch controls: the joystick debug block plus the dash state.
      // (The node itself - sceneTree.nodes.get('touch_controls') - is the
      // primary source for the touch assertions.)
      touch: {
        ...(touch.touchDebug || {}),
        dash_ready: touch.dashReady ?? false,
        dash_cooldown_ratio: touch.dashCooldownRatio ?? 0,
        dash_cooldown_remaining: touch.dashCooldownRemaining ?? 0,
      },
    }
  }

  destroy() {
    window.removeEventListener('blur', this._onBlur)
    window.removeEventListener('focus', this._onFocus)
    document.removeEventListener('visibilitychange', this._onVisibility)
    window.removeEventListener('orientationchange', this._onOrientation)
    window.removeEventListener('resize', this._onOrientation)
    if (typeof window !== 'undefined' && window.__vibegameForceOrientation) {
      delete window.__vibegameForceOrientation
    }
    this._countdownEl?.remove()
    if (this._countdownTimer) clearInterval(this._countdownTimer)
  }

  // === internals ===

  _resetRun() {
    // The shared PRNG is reseeded on every run (plan D21): a run with a fixed
    // seed replays exactly, and two runs in a row are never the same fight.
    this.run.seed = this._seedForRun()
    seedRandom(this.run.seed)
    // The health drop roll has its own stream: it must not shift the card
    // pool of the run (plan D21).
    seedSideRandom(this.run.seed)
    // The scaling of this run is calculated once, right here, and handed to
    // the nodes that need it. The gameplay path never multiplies a number
    // again, so the on-screen caps cannot drift.
    this.scaling = resolveScaling(this.settings, this.directorCfg, this.getDifficultyTier())
    this.starterSkillSelection = this.getStarterSkillSelection()
    // The "random" starter skill is drawn from the run seed, so the same
    // seed always opens with the same skill.
    this.starterSkillResolved = resolveStarterSkill(this.settings, this.starterSkillSelection, random)
    this.run.elapsedSeconds = 0
    this.run.remainingSeconds = this.run.totalSeconds
    this.run.kills = 0
    this.run.level = 1
    this.run.xp = 0
    this.run.xpToNext = 0
    this.run.pickups = 0
    this.run.phase = 'campaign'
    this.run.bossElapsedSeconds = 0
    this.run.result = ''
    // The counters of the notices belong to one run.
    this.overlay?.resetNoticeCounters?.()
    this.build?.reset?.(this.starterSkillResolved)
    this.progression?.reset?.()
    this.progression?.setScaling?.(this.scaling)
    this.player?.setScaling?.(this.scaling)
    this.director?.setScaling?.(this.scaling)
    this.skillSystem?.reset?.()
    const spawn = this.arenaCfg.spawn
    this.player.resetTo(spawn.x, spawn.y)
    this.rig.setOrientationMode(this._orientationMode)
    // The wave director owns the campaign clock and the field contents.
    this.director?.start?.()
  }

  /**
   * The seed of the run that starts now (plan D21).
   *
   * The base seed comes from config/progression.json; the run number makes
   * every run different and keeps the counter across sessions. A test pins
   * the seed with debugSetRunSeed() when it needs the same fight twice.
   */
  _seedForRun() {
    if (this._pinnedSeed !== null) return this._pinnedSeed
    const base = Number(this.progressionCfg?.seed) || 1
    return base + this._nextRunIndex()
  }

  /** The run counter, kept in the browser storage between sessions. */
  _nextRunIndex() {
    const key = this.settings?.run?.indexStorageKey || 'survivors:runIndex'
    let index = 0
    try {
      index = Number(window.localStorage.getItem(key)) || 0
    } catch {
      index = 0
    }
    index += 1
    try {
      window.localStorage.setItem(key, String(index))
    } catch {
      // Storage blocked: the session still gets a different run index.
    }
    return index
  }

  /** Pin the seed of the next run (tests only). null gives the seed back. */
  debugSetRunSeed(seed) {
    this._pinnedSeed = seed === null || seed === undefined ? null : Number(seed)
    return this._pinnedSeed
  }

  _buildCountdown() {
    this._countdownEl = document.createElement('div')
    this._countdownEl.id = 'vg-resume-countdown'
    this._countdownEl.style.cssText = [
      'position:absolute', 'left:50%', 'top:40%', 'transform:translate(-50%,-50%)',
      'padding:18px 26px', 'background:rgba(16,11,7,0.85)', 'color:#efe0bd',
      'border:2px solid #8a6c46', 'font-family:"Press Start 2P", ui-monospace, monospace',
      'font-size:16px', 'display:none', 'pointer-events:none', 'z-index:30',
    ].join(';')
    this.sceneTree.ui.mount(this._countdownEl)
  }

  _installWindowListeners() {
    this._onBlur = () => {
      if (this._state === 'combat') {
        this._pausedByBlur = true
        this.pauseRun()
      }
    }
    this._onFocus = () => {
      if (this._pausedByBlur) {
        this._pausedByBlur = false
        this._startResumeCountdown()
      }
    }
    // The phone signal: `window.blur` is unreliable on iOS Safari when the
    // app goes to the background, `visibilitychange` is the real one
    // (GDD 断线/切后台: the game pauses and counts down on return).
    this._onVisibility = () => {
      if (document.hidden) this._onBlur()
      else this._onFocus()
    }
    this._onOrientation = () => this._checkOrientation()
    window.addEventListener('blur', this._onBlur)
    window.addEventListener('focus', this._onFocus)
    document.addEventListener('visibilitychange', this._onVisibility)
    window.addEventListener('orientationchange', this._onOrientation)
    window.addEventListener('resize', this._onOrientation)
    this._installOrientationHook()
  }

  /**
   * The debug hook of the orientation decision.
   *
   * The headless browser cannot be resized, so a test cannot make the window
   * portrait. The hook runs the very same branch as a real rotation: it only
   * replaces the answer of `_isPortrait()`, the mask and the degraded mode
   * are the real ones.
   *
   *   window.__vibegameForceOrientation('portrait' | 'landscape' | null)
   */
  _installOrientationHook() {
    if (typeof window === 'undefined') return
    this._forcedOrientation = null
    window.__vibegameForceOrientation = (mode) => {
      const value = mode === 'portrait' || mode === 'landscape' ? mode : null
      this._forcedOrientation = value
      this._checkOrientation()
      return value
    }
  }

  /** Three second countdown before the game resumes after a focus loss. */
  _startResumeCountdown() {
    if (!this._countdownEl) return
    let remaining = 3
    this._countdownEl.style.display = 'block'
    this._countdownEl.textContent = String(remaining)
    if (this._countdownTimer) clearInterval(this._countdownTimer)
    this._countdownTimer = setInterval(() => {
      remaining -= 1
      if (remaining <= 0) {
        clearInterval(this._countdownTimer)
        this._countdownTimer = null
        this._countdownEl.style.display = 'none'
        if (this._state === 'paused') this.resumeRun()
        return
      }
      this._countdownEl.textContent = String(remaining)
    }, 1000)
  }

  /**
   * Orientation state machine.
   *
   * The physical orientation drives the rule, the player's choice drives the
   * mode: an upright phone never enters combat (the mask guides the player to
   * rotate), but the player may opt into the degraded 4:3 mode instead.
   */
  _checkOrientation() {
    if (this._isPortrait()) {
      if (this._orientationMode === 'portraitDegraded') return
      if (this._state === 'combat' || this._state === 'title') {
        this._showPortraitMask(this._state)
      }
      return
    }

    // Physical landscape.
    if (this._state === 'portraitMask') {
      this._dismissPortraitMask()
      return
    }
    if (this._orientationMode === 'portraitDegraded') {
      this._exitPortraitDegraded()
    }
  }

  _isPortrait() {
    // The debug hook replaces the answer of the device, not the branch: the
    // mask and the degraded mode are the real ones.
    if (this._forcedOrientation === 'portrait') return true
    if (this._forcedOrientation === 'landscape') return false
    return window.innerHeight > window.innerWidth
  }

  /** Freeze the game behind the guidance mask. */
  _showPortraitMask(returnState) {
    this._maskReturnState = returnState
    this._state = 'portraitMask'
    this.touch.setEnabled(false)
    this.overlay.hideMenu()
    this.overlay.showMenu('portrait')
  }

  /** The mask is gone: restore the state it interrupted. */
  _dismissPortraitMask(returnState = null) {
    this.overlay.hideMenu('portrait')
    const target = returnState || (this._maskReturnState === 'combat' ? 'combat' : 'title')
    this._state = target
    if (target === 'title') {
      this.hud.setVisible(false)
      this.touch.setEnabled(false)
      this.overlay.showMenu('title')
    } else {
      this.hud.setVisible(true)
      this.touch.setEnabled(true)
    }
  }

  /** The player physically rotated the phone back to landscape. */
  _exitPortraitDegraded() {
    this._orientationMode = 'landscape'
    this.rig.setOrientationMode('landscape')
    this.hud.setPortraitLayout(false)
    window.__vibegameSetPortraitMode?.(false)
  }
}
