import { Node } from '../engine/Node.js'
import { assetUrl } from '../engine/url.js'
import { loadJson } from './ConfigStore.js'

/**
 * The audio layer.
 *
 * Two layers live here:
 *
 *  1. sound effects are synthesised with the Web Audio API — a few kilobytes
 *     of code, which keeps the mobile download small and the first paint
 *     fast;
 *  2. the background music is streamed from small MP3 files (see
 *     `config/settings.json` -> `audio.bgm`), because a full arrangement
 *     cannot be expressed as a handful of oscillators.
 *
 * Three rules keep the audio cheap on a phone:
 *
 *  1. the AudioContext is only created after the first user gesture. The
 *     mobile browsers refuse to start it before that, and a refused context
 *     never recovers on its own;
 *  2. a frame starts only a limited number of sounds. A pack of twenty
 *     monsters must not turn into twenty oscillators at once;
 *  3. every sound is short and stops itself, so the voice count stays
 *     bounded even when the frame rate drops.
 *
 * The sounds are presentation only: nothing here ever reaches a damage, a
 * cooldown or a hit radius.
 */

const DEFAULT_SETTINGS = {
  storageKey: 'survivors:muted',
  defaultMuted: false,
  maxVoices: 12,
  soundsPerFrame: 3,
  masterGain: 0.8,
  musicGain: 0.5,
  bgm: {},
}

/** How long a track takes to fade in when it starts, or fade out when it leaves. */
const MUSIC_FADE = 0.9

/**
 * The sound table.
 *
 * `wave` is the oscillator shape, `from`/`to` the frequency sweep in Hz,
 * `dur` the length in seconds, `gain` the peak gain and `filter` an
 * optional biquad filter (`bandpass` for the metallic cuts, `lowpass` for
 * the heavy ones). `noise` mixes a noise burst on top, `notes` plays a
 * short arpeggio instead of a single sweep.
 */
const SOUNDS = {
  blade: { wave: 'sawtooth', from: 1500, to: 520, dur: 0.16, gain: 0.10, filter: 'bandpass', q: 4 },
  chain: { wave: 'square', from: 1250, to: 180, dur: 0.20, gain: 0.08, noise: 0.05 },
  field: { wave: 'sawtooth', from: 190, to: 55, dur: 0.45, gain: 0.06, filter: 'lowpass', q: 1 },
  bee: { wave: 'sawtooth', from: 430, to: 300, dur: 0.11, gain: 0.07, filter: 'bandpass', q: 6 },
  nova: { wave: 'sine', from: 1450, to: 2600, dur: 0.35, gain: 0.10 },
  scythe: { wave: 'sawtooth', from: 720, to: 140, dur: 0.26, gain: 0.10, filter: 'lowpass', q: 2 },
  hit: { wave: 'square', from: 900, to: 380, dur: 0.05, gain: 0.04 },
  kill: { wave: 'noise', dur: 0.15, gain: 0.10, filter: 'lowpass', from: 1700, to: 280 },
  hurt: { wave: 'sine', from: 190, to: 52, dur: 0.28, gain: 0.18 },
  levelUp: { wave: 'triangle', notes: [520, 780, 1170], dur: 0.12, gain: 0.12 },
  berserk: { wave: 'sawtooth', from: 72, to: 40, dur: 0.9, gain: 0.15, filter: 'lowpass', q: 3 },
  storm: { wave: 'noise', dur: 1.2, gain: 0.09, filter: 'lowpass', from: 720, to: 180 },
  ui: { wave: 'square', from: 1100, to: 1100, dur: 0.035, gain: 0.05 },
  death: { wave: 'sine', from: 440, to: 55, dur: 0.9, gain: 0.16 },
}

/** The sound of every skill, keyed by the skill id. */
const SKILL_SOUNDS = {
  returning_blades: 'blade',
  chain_lightning: 'chain',
  scorching_field: 'field',
  stinger_swarm: 'bee',
  frost_nova: 'nova',
  blood_scythe: 'scythe',
}

export default class AudioManager extends Node {
  async ready() {
    const loaded = await loadJson('config/settings.json').catch(() => ({}))
    this.settings = { ...DEFAULT_SETTINGS, ...((loaded && loaded.audio) || {}) }
    this._ctx = null
    this._master = null
    this._noiseBuffer = null
    this._muted = this._readMuted()
    this._voices = 0
    this._played = 0
    this._attempts = 0
    this._voiceEnds = []
    this._frameBudget = 0
    this._bound = false
    this._ready = true
    // Music: one decoded buffer per track, one playing source at a time.
    this._musicBus = null
    this._musicSource = null
    this._musicGain = null
    this._musicBuffers = new Map()
    this._musicLoading = new Set()
    this._musicName = ''
    this._musicPending = ''

    this._bindUnlock()
    this._bindVisibility()

    // A track that was asked for before this node was ready.
    if (this._earlyMusic) {
      const wanted = this._earlyMusic
      this._earlyMusic = ''
      this.playMusic(wanted)
    }
  }

  // === public API ===

  get muted() {
    return this._muted
  }

  /** Toggle the mute and remember the choice. */
  setMuted(muted) {
    const value = !!muted
    this._muted = value
    this._writeMuted(value)
    if (this._master) {
      const now = this._ctx?.currentTime ?? 0
      this._master.gain.setTargetAtTime(value ? 0 : this.settings.masterGain, now, 0.02)
    }
    return this._muted
  }

  toggleMuted() {
    return this.setMuted(!this._muted)
  }

  /**
   * Create (or resume) the audio context.
   *
   * A browser only lets the context start inside a user gesture, so the
   * layer also listens for the first pointer or key event on its own.
   * This method is the explicit way in (the test runtime swallows the
   * synthetic input events).
   */
  unlock() {
    this._unlock()
    return this._ctx?.state || 'none'
  }

  /** Play a named sound. Unknown names are ignored. */
  play(name) {
    if (!this._ready || this._muted) return false
    const spec = SOUNDS[name]
    if (!spec) return false
    // The counter tells a test that the event wiring works, even on a
    // browser that refuses to start the audio (the autoplay policy).
    this._attempts += 1
    if (this._frameBudget <= 0) return false
    this._pruneVoices()
    if (this._voices >= this.settings.maxVoices) return false
    const ctx = this._ctx
    if (!ctx || ctx.state !== 'running') return false

    this._frameBudget -= 1
    this._played += 1
    if (spec.notes) this._playArpeggio(ctx, spec)
    else this._playVoice(ctx, spec, 0)
    return true
  }

  /** The sound of a skill cast. */
  playSkill(id) {
    return this.play(SKILL_SOUNDS[id] || 'ui')
  }

  /** The number of sounds that were actually played (a test counter). */
  get playedCount() {
    return this._played
  }

  /**
   * Switch the background music to a track.
   *
   * The name is a key of `settings.bgm`. The file is fetched and decoded on
   * the first request and cached afterwards; the actual playback waits for
   * the audio context (a browser only lets it start inside a user gesture).
   * Switching tracks cross-fades, so the two never play on top of each other.
   */
  playMusic(name) {
    if (!name) return false
    if (!this._ready) {
      // The game manager may ask for a track before this node is ready.
      this._earlyMusic = name
      return true
    }
    const table = this.settings.bgm || {}
    if (!table[name]) return false
    if (this._musicName === name && this._musicSource) return true
    this._musicName = name
    this._musicPending = name
    this._unlock()
    this._flushMusic()
    return true
  }

  /** Stop the background music (with the same fade). */
  stopMusic() {
    const now = this._ctx?.currentTime ?? 0
    const source = this._musicSource
    const gain = this._musicGain
    if (gain) {
      gain.gain.cancelScheduledValues(now)
      gain.gain.setValueAtTime(Math.max(0.0001, gain.gain.value), now)
      gain.gain.linearRampToValueAtTime(0.0001, now + MUSIC_FADE)
    }
    if (source) {
      try { source.stop(now + MUSIC_FADE + 0.05) } catch { /* already stopped */ }
    }
    this._musicSource = null
    this._musicGain = null
    this._musicName = ''
    this._musicPending = ''
    return true
  }

  /** The name of the track that is playing (or queued). */
  get musicName() {
    return this._musicName
  }

  runtimeState() {
    return {
      ready: !!this._ready,
      muted: this._muted,
      contextState: this._ctx?.state || 'none',
      voices: this._voices,
      played: this._played,
      attempts: this._attempts,
      maxVoices: this.settings.maxVoices,
      soundsPerFrame: this.settings.soundsPerFrame,
      musicName: this._musicName,
      musicPlaying: !!this._musicSource,
    }
  }

  destroy() {
    this._unbindUnlock?.()
    this._unbindVisibility?.()
    this.stopMusic()
    try { this._ctx?.close?.() } catch { /* the context may already be gone */ }
    this._ctx = null
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready) return
    // The budget is refilled once per frame, so a busy frame cannot stack
    // an unbounded number of voices.
    this._frameBudget = this.settings.soundsPerFrame
    if (!this._bound) this._bindEvents()
    // The context can only start inside a user gesture, so a track that was
    // asked for before the first click waits here until it is allowed to play.
    if (this._musicPending) this._flushMusic()
  }

  // === internals ===

  /** Create (or resume) the AudioContext. Only a user gesture may do this. */
  _unlock() {
    if (this._ctx) {
      if (this._ctx.state === 'suspended') this._ctx.resume?.()
      return
    }
    const Ctor = window.AudioContext || window.webkitAudioContext
    if (!Ctor) return
    try {
      this._ctx = new Ctor()
    } catch {
      this._ctx = null
      return
    }
    this._master = this._ctx.createGain()
    this._master.gain.value = this._muted ? 0 : this.settings.masterGain
    this._master.connect(this._ctx.destination)
    this._musicBus = this._ctx.createGain()
    this._musicBus.gain.value = 1
    this._musicBus.connect(this._master)
    this._noiseBuffer = this._makeNoiseBuffer()
    if (this._ctx.state === 'suspended') this._ctx.resume?.()
  }

  _bindUnlock() {
    const unlock = () => {
      this._unlock()
      this._flushMusic()
    }
    const options = { capture: true, passive: true }
    window.addEventListener('pointerdown', unlock, options)
    window.addEventListener('keydown', unlock, options)
    this._unbindUnlock = () => {
      window.removeEventListener('pointerdown', unlock, options)
      window.removeEventListener('keydown', unlock, options)
    }
  }

  /** Suspend the context when the tab is hidden: no sound, no battery. */
  _bindVisibility() {
    const onVisibility = () => {
      if (!this._ctx) return
      if (document.hidden) this._ctx.suspend?.()
      else if (!this._muted) this._ctx.resume?.()
    }
    document.addEventListener('visibilitychange', onVisibility)
    this._unbindVisibility = () => document.removeEventListener('visibilitychange', onVisibility)
  }

  /** Subscribe to the game events that carry a sound. */
  _bindEvents() {
    const tree = this.sceneTree
    const skill = tree?.nodes?.get('skill_system')
    const build = tree?.nodes?.get('build_state')
    const player = tree?.nodes?.get('player')
    const progression = tree?.nodes?.get('progression')
    if (!skill && !build && !player) return
    this._bound = true

    skill?.on?.('skill_cast', (data) => this.playSkill(data?.id))
    build?.on?.('damage_dealt', () => this.play('hit'))
    player?.on?.('player_hurt', () => this.play('hurt'))
    player?.on?.('player_dead', () => this.play('death'))
    progression?.on?.('level_up', () => this.play('levelUp'))
    // The wave director re-emits the boss death as a normal kill and
    // carries the berserk pulse of the boss (the boss is spawned at
    // runtime, so it has no fixed node id).
    const director = tree?.nodes?.get('wave_director')
    director?.on?.('enemy_died', () => this.play('kill'))
    director?.on?.('boss_berserk', () => this.play('berserk'))
    // The boss brings its own track; the run music comes back when it dies.
    director?.on?.('boss_spawned', () => this.playMusic('boss'))
    director?.on?.('boss_dead', () => this.playMusic('combat'))
  }

  /**
   * Start the queued track once the context is running.
   *
   * The first request for a track fetches the file and decodes it; the
   * decoded buffer is cached, so a later switch back is instant.
   */
  _flushMusic() {
    const name = this._musicPending
    if (!name) return
    const ctx = this._ctx
    if (!ctx || ctx.state !== 'running') return
    const src = (this.settings.bgm || {})[name]
    if (!src) return
    const cached = this._musicBuffers.get(name)
    if (cached) {
      this._musicPending = ''
      this._startMusic(name, cached)
      return
    }
    if (this._musicLoading.has(name)) return
    this._musicLoading.add(name)
    fetch(assetUrl(src))
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.arrayBuffer()
      })
      .then((data) => ctx.decodeAudioData(data))
      .then((buffer) => {
        this._musicLoading.delete(name)
        this._musicBuffers.set(name, buffer)
        if (this._musicName === name) {
          this._musicPending = ''
          this._startMusic(name, buffer)
        }
      })
      .catch((err) => {
        this._musicLoading.delete(name)
        console.error(`AudioManager: background music "${name}" failed to load`, err)
      })
  }

  /** Start one decoded buffer, fading the previous track out. */
  _startMusic(name, buffer) {
    const ctx = this._ctx
    if (!ctx) return
    const now = ctx.currentTime
    const source = ctx.createBufferSource()
    source.buffer = buffer
    source.loop = true
    const gain = ctx.createGain()
    const target = this.settings.musicGain ?? 0.5
    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.linearRampToValueAtTime(target, now + MUSIC_FADE)
    source.connect(gain)
    gain.connect(this._musicBus || this._master)
    source.start(now)

    const oldSource = this._musicSource
    const oldGain = this._musicGain
    if (oldSource && oldGain) {
      oldGain.gain.cancelScheduledValues(now)
      oldGain.gain.setValueAtTime(Math.max(0.0001, oldGain.gain.value), now)
      oldGain.gain.linearRampToValueAtTime(0.0001, now + MUSIC_FADE)
      try { oldSource.stop(now + MUSIC_FADE + 0.05) } catch { /* already stopped */ }
    }
    this._musicSource = source
    this._musicGain = gain
  }

  /** One second of white noise, reused by every noise sound. */
  _makeNoiseBuffer() {
    const ctx = this._ctx
    if (!ctx) return null
    const length = Math.floor(ctx.sampleRate * 0.6)
    const buffer = ctx.createBuffer(1, length, ctx.sampleRate)
    const data = buffer.getChannelData(0)
    for (let i = 0; i < length; i++) data[i] = Math.random() * 2 - 1
    return buffer
  }

  /** Schedule one oscillator voice (plus its optional filter and noise). */
  _playVoice(ctx, spec, delay) {
    const now = ctx.currentTime + delay
    const dur = Math.max(0.02, spec.dur)
    const gain = ctx.createGain()
    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, spec.gain), now + 0.008)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + dur)

    let tail = gain
    if (spec.filter) {
      const filter = ctx.createBiquadFilter()
      filter.type = spec.filter
      filter.frequency.setValueAtTime(spec.from ?? 1000, now)
      if (spec.to) filter.frequency.exponentialRampToValueAtTime(Math.max(40, spec.to), now + dur)
      filter.Q.value = spec.q ?? 1
      filter.connect(gain)
      tail = filter
    }
    gain.connect(this._master)

    if (spec.wave === 'noise') {
      const source = ctx.createBufferSource()
      source.buffer = this._noiseBuffer
      source.playbackRate.value = 0.8 + Math.random() * 0.4
      source.connect(tail)
      source.start(now)
      source.stop(now + dur + 0.02)
      this._countVoice(now + dur)
      return
    }

    const osc = ctx.createOscillator()
    osc.type = spec.wave || 'sine'
    osc.frequency.setValueAtTime(spec.from ?? 440, now)
    if (spec.to) osc.frequency.exponentialRampToValueAtTime(Math.max(40, spec.to), now + dur)
    osc.connect(tail)
    osc.start(now)
    osc.stop(now + dur + 0.02)
    this._countVoice(now + dur)

    if (spec.noise) {
      const source = ctx.createBufferSource()
      source.buffer = this._noiseBuffer
      const noiseGain = ctx.createGain()
      noiseGain.gain.value = spec.noise
      source.connect(noiseGain)
      noiseGain.connect(tail)
      source.start(now)
      source.stop(now + dur + 0.02)
    }
  }

  /** A short arpeggio (the level-up chime). */
  _playArpeggio(ctx, spec) {
    const step = spec.dur || 0.12
    const notes = spec.notes || []
    for (let i = 0; i < notes.length; i++) {
      this._playVoice(ctx, {
        wave: spec.wave,
        from: notes[i],
        to: notes[i],
        dur: step * 1.6,
        gain: spec.gain,
      }, i * step)
    }
  }

  /** Track the running voice count so the pool stays bounded. */
  _countVoice(endTime) {
    this._voiceEnds.push(endTime)
    this._voices = this._voiceEnds.length
  }

  /**
   * Drop the voices that are over.
   *
   * The count follows the clock of the audio context instead of the
   * `ended` event of the source: a suspended context never fires that
   * event, and a stuck counter would silence the game for good.
   */
  _pruneVoices() {
    const now = this._ctx?.currentTime ?? 0
    while (this._voiceEnds.length && this._voiceEnds[0] <= now) this._voiceEnds.shift()
    this._voices = this._voiceEnds.length
  }

  _readMuted() {
    const key = this.settings.storageKey
    try {
      const raw = window.localStorage.getItem(key)
      if (raw === '1' || raw === 'true') return true
      if (raw === '0' || raw === 'false') return false
    } catch {
      // Private mode / blocked storage: fall back to the default.
    }
    return !!this.settings.defaultMuted
  }

  _writeMuted(muted) {
    try {
      window.localStorage.setItem(this.settings.storageKey, muted ? '1' : '0')
    } catch {
      // Storage unavailable: the choice still applies for this session.
    }
  }
}
