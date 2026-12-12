import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { random } from './random.js'
import * as marks from './skillMarks.js'

const DEG = Math.PI / 180
const EPS = 1e-3

// The new attack of every phase (prd 4.2): the phase demonstrates it once.
const DEMO_ATTACKS = { 2: 'sandWall', 3: 'slam' }

/**
 * 深渊监工 (Abyss Overseer) — the three phase boss.
 *
 * Phase 1 「监工」 approaches and alternates a sweeping arm and a volley of
 * rocks. Phase 2 「沙暴」 keeps its distance and pushes a sand wall, calling
 * in circlers. Phase 3 「深渊」 teleports between anchors, slams at the
 * predicted position and finally raises a full screen sand storm.
 *
 * Fairness rules (plan 4.4 / 4.6):
 *   - every attack has a windup and a ground telegraph;
 *   - the berserk multiplier only divides the cooldowns, never the windups,
 *     the ranges or the telegraphs;
 *   - a phase switch is really invulnerable: the damage does not settle at
 *     all, so the health bar cannot go backwards;
 *   - phase 2 and 3 ignore knockback (super armor) but still take status
 *     marks.
 *
 * Every number comes from config/director.json:boss.
 */
export default class BossEnemy extends Node {
  async ready() {
    this.cfg = await loadJson('config/enemies.json')
    this.directorCfg = await loadJson('config/director.json')
    this.playerCfg = await loadJson('config/player.json')
    this.arenaCfg = await loadJson('config/arena.json')

    const proto = this.cfg.enemies?.boss || {}
    const boss = this.directorCfg.boss || {}

    // The difficulty scales the health of the boss (1875 / 2500 / 3250).
    const hpScale = Number(this.config?.hpScale)
    const hpFactor = Number.isFinite(hpScale) && hpScale > 0 ? hpScale : 1
    this.maxHp = (proto.hp ?? boss.hp ?? 2500) * hpFactor
    this.hp = this.maxHp
    this.baseDamage = proto.damage ?? boss.contactDamage ?? 16
    this.damage = this.baseDamage
    this.speed = proto.speed ?? 45
    this.contactRadius = proto.contactRadius ?? 32
    this.playerRadius = this.playerCfg.colliderRadius ?? 16
    this.contactReach = this.contactRadius + this.playerRadius
    this.damageSource = proto.damageSource || '深渊监工的碾压'
    this.phaseThresholds = proto.phases || [
      { id: 1, fromRatio: 1, toRatio: 0.66 },
      { id: 2, fromRatio: 0.66, toRatio: 0.33 },
      { id: 3, fromRatio: 0.33, toRatio: 0 },
    ]
    this.phaseNames = boss.phaseNames || { 1: '监工', 2: '沙暴', 3: '深渊' }

    this.type = 'boss'
    this.state = 'arrival'
    this.stateTimer = boss.arrivalSeconds ?? 1.5
    this.phase = 1
    this.dead = false
    this._destroyed = false
    // The boss is invulnerable while it arrives and while the phase shifts.
    this.invulnerable = true
    this.invulnRemaining = this.stateTimer
    this.stormUsed = false
    this.statuses = {}
    this.statusCracks = 0
    this.lastDamageSource = ''
    this.facing = { x: 0, y: -1 }
    this.safeZone = null
    this.lastAttack = ''
    this.berserkStacks = 0
    this.berserkCount = 0
    this.bossElapsedSeconds = 0

    this._cooldowns = {}
    this._volleyShot = 0
    this._volleyTimer = 0
    this._stormTimer = 0
    this._sweepFacing = { x: 0, y: -1 }
    this._sandWallDir = { x: 0, y: 1 }
    this._teleportTarget = null
    this._slamTarget = null
    this._summonPoints = []
    this._fx = null
    this._entered = false
    // The demonstration of the new attack of the phase (prd 4.2): the phase
    // releases it once, with its ordinary parameters.
    this._demoPending = null
    this._demoAttack = ''
    this._demoShown = { sandWall: false, slam: false }

    const intervals = this.directorCfg.berserk?.intervals || [45]
    this._berserkIntervals = intervals
    // The difficulty only changes the first interval of the time track
    // (60 / 45 / 30 seconds); the phase track never changes.
    const firstInterval = Number(this.config?.berserkIntervalSeconds)
    this._berserkFirstInterval = Number.isFinite(firstInterval) && firstInterval > 0
      ? firstInterval
      : (intervals[0] ?? 45)
    this._nextBerserkAt = this._berserkFirstInterval
    this.berserkPhaseFloor = this._phaseFloor(this.phase)
    this.summonRefusedCount = 0
    // The budget of the summoned minions (the director owns it).
    this.summonQuota = Number(this.config?.minionCap) || 0

    this.body = this.getPhysicsObject()?.body || null
    this.body?.setAllowGravity?.(false)
    this.body?.setCollideWorldBounds?.(true)

    const visual = this.getVisualObject()
    visual?.setDepth?.(26)
    this._fx = this.scene?.add?.graphics?.() || null
    this._fx?.setDepth?.(3)

    const arenaBuilder = this.sceneTree.nodes.get('arena_builder')
    const layer = arenaBuilder?.collisionLayer
    if (layer && this.getPhysicsObject()) {
      this.scene.physics.add.collider(this.getPhysicsObject(), layer)
    }

    this._anchors = this._buildAnchors()
    this._updatePhase()
    this._applyPhaseVisual()
    this._applyBerserkVisual()
    this._ready = true
  }

  // === public API ===

  /** Seconds until the next berserk pulse. */
  get nextBerserkIn() {
    return Math.max(0, this._nextBerserkAt - this.bossElapsedSeconds)
  }

  /**
   * Feed the boss battle clock. The berserk timeline is driven by the battle
   * elapsed time, never by the scene phase, so a phase switch cannot reset it
   * (Edge 17).
   * @param {number} elapsedSeconds
   */
  syncBossClock(elapsedSeconds) {
    const value = Number(elapsedSeconds)
    if (!Number.isFinite(value) || value < 0) return
    this.bossElapsedSeconds = value
    let guard = 0
    while (this.bossElapsedSeconds >= this._nextBerserkAt && guard < 16) {
      guard += 1
      this.berserkCount += 1
      this._addBerserkStack()
      this._nextBerserkAt += this._nextBerserkInterval()
    }
    this._applyBerserkVisual()
    this._updateDamage()
  }

  /**
   * One berserk pulse.
   *
   * The pulse always happens, is always counted and always sends the four
   * signals; only the bonus stops growing when the stack limit is reached.
   */
  _addBerserkStack() {
    const maxStacks = this.directorCfg.berserk?.maxStacks ?? 3
    this.berserkStacks = Math.min(this.berserkStacks + 1, maxStacks)
    // The berserk pulse is one of the four signals the player has to
    // read before the boss hits (GDD: body glow, screen glow, sound,
    // counter). The audio layer plays the low rumble.
    this.emit('boss_berserk', { stacks: this.berserkStacks })
    return this.berserkStacks
  }

  /** The seconds until the next pulse of the time track. */
  _nextBerserkInterval() {
    const maxStacks = this.directorCfg.berserk?.maxStacks ?? 3
    if (this.berserkStacks >= maxStacks) {
      return this.directorCfg.berserk?.intervalAfterMax ?? 30
    }
    if (this.berserkCount <= 0) return this._berserkFirstInterval
    const seq = this._berserkIntervals
    const idx = Math.min(this.berserkCount, seq.length - 1)
    return seq[idx] ?? seq[seq.length - 1]
  }

  /** The berserk floor of a phase (the phase track never changes). */
  _phaseFloor(phase) {
    const track = this.directorCfg.berserk?.phaseTrack || []
    return Number(track[Math.max(0, (phase || 1) - 1)]) || 0
  }

  /**
   * Apply damage. Returns true when the hit landed.
   *
   * While the boss is invulnerable (arrival / phase switch) the damage does
   * not settle at all: the HP does not move, so the health bar cannot go
   * backwards (Edge 11).
   * @param {number} amount
   */
  takeDamage(amount, meta = {}) {
    if (this.dead || this._destroyed) return false
    const dmg = Number(amount)
    if (!Number.isFinite(dmg) || dmg <= 0) return false
    if (meta.source) this.lastDamageSource = String(meta.source)
    if (this.invulnerable) return false
    this.hp = Math.max(0, this.hp - dmg)
    this._updatePhase()
    if (this.hp <= 0) this._die()
    return true
  }

  /**
   * Push the boss. Phase 2 and 3 ignore knockback completely (super armor),
   * phase 1 can be pushed but never into an obstacle (Edge 12 / 23).
   */
  applyKnockback(dx, dy, force = 0) {
    if (this.dead || this._destroyed) return false
    // The freeze wins over the knockback (Lead D1). The check sits before
    // the super armor, because a frozen boss must show the crack too.
    if (marks.isFrozen(this)) {
      marks.crackIce(this)
      return false
    }
    if (this._hasSuperArmor()) return false
    const length = Math.hypot(dx, dy)
    const distance = Number(force)
    if (!(length > EPS) || !(distance > 0)) return false
    const ux = dx / length
    const uy = dy / length
    const arena = this.sceneTree?.nodes?.get('arena_builder')
    const obj = this.getPhysicsObject()
    if (!obj) return false

    const step = 8
    let x = obj.x
    let y = obj.y
    let travelled = 0
    while (travelled < distance) {
      const stepLen = Math.min(step, distance - travelled)
      const nx = x + ux * stepLen
      const ny = y + uy * stepLen
      if (arena?.isBlockedAt?.(nx, ny, this.contactRadius)) break
      x = nx
      y = ny
      travelled += stepLen
    }
    if (travelled <= EPS) return false
    this.body?.reset?.(x, y)
    return true
  }

  /**
   * Register a status mark. Marks work in every phase, even under super
   * armor (Edge 12).
   */
  applyStatus(id, duration) {
    const key = String(id || '')
    const value = Number(duration)
    if (!key || !Number.isFinite(value) || value <= 0) return false
    this.statuses[key] = Math.max(this.statuses[key] ?? 0, value)
    return true
  }

  /** Three-segment health bar data for the HUD. */
  healthSegments() {
    const ratio = this.maxHp > 0 ? this.hp / this.maxHp : 0
    return this.phaseThresholds.map((seg) => ({
      id: seg.id,
      fromRatio: seg.fromRatio,
      toRatio: seg.toRatio,
      active: ratio <= seg.fromRatio && ratio > seg.toRatio,
    }))
  }

  runtimeState() {
    const obj = this.getPhysicsObject()
    return {
      id: this.id,
      type: 'boss',
      label: '深渊监工',
      hp: this.hp,
      maxHp: this.maxHp,
      state: this.state,
      stateTimer: this.stateTimer,
      dead: this.dead,
      phase: this.phase,
      phaseName: this.phaseNames?.[String(this.phase)] || '',
      x: obj?.x ?? 0,
      y: obj?.y ?? 0,
      facing: { x: this.facing.x, y: this.facing.y },
      contactRadius: this.contactRadius,
      damage: this.damage,
      invulnerable: this.invulnerable,
      invulnRemaining: this.invulnRemaining,
      stormUsed: this.stormUsed,
      safeZone: this.safeZone ? { ...this.safeZone } : null,
      statuses: { ...this.statuses },
      frozen: marks.isFrozen(this),
      burning: marks.isBurning(this),
      speedFactor: marks.speedFactor(this),
      statusCracks: this.statusCracks ?? 0,
      statusVisual: marks.statusVisual(this),
      lastDamageSource: this.lastDamageSource || '',
      lastAttack: this.lastAttack,
      berserkStacks: this.berserkStacks,
      berserkCount: this.berserkCount,
      berserkPhaseFloor: this.berserkPhaseFloor,
      nextBerserkIn: this.nextBerserkIn,
      demoAttack: this._demoAttack,
      demoShown: { ...this._demoShown },
      telegraph: this._telegraphState(),
      summonRefusedCount: this.summonRefusedCount,
      summonQuota: this.summonQuota,
      bossElapsedSeconds: this.bossElapsedSeconds,
      healthSegments: this.healthSegments(),
    }
  }

  destroy() {
    this._destroyed = true
    this._ready = false
    marks.clearVisuals(this)
    this._fx?.destroy?.()
    this._fx = null
  }

  // === debug hooks (tests only, never called by the gameplay path) ===

  /** Set the health to a ratio of the maximum. */
  debugSetHp(ratio) {
    const value = Number(ratio)
    if (!Number.isFinite(value)) return false
    this.hp = Math.max(0, Math.min(this.maxHp, this.maxHp * value))
    this._updatePhase()
    return this.hp
  }

  /** Force a phase and run its switch (with the invulnerable window). */
  debugSetPhase(phase) {
    const value = Number(phase)
    if (!Number.isFinite(value)) return false
    this.phase = Math.max(1, Math.min(3, Math.round(value)))
    this._enterPhaseShift()
    return this.phase
  }

  /** Run the phase switch without changing the phase. */
  debugForcePhaseShift() {
    this._enterPhaseShift()
    return this.state
  }

  /**
   * Force the full screen sand storm. It refuses once the storm has been
   * spent: the one shot rule (Edge 15) is a rule of the boss, not of the
   * debug hook.
   */
  debugTriggerStorm() {
    const storm = this._stormConfig()
    if (!storm) return false
    if (this.stormUsed) return false
    this.hp = Math.min(this.hp, this.maxHp * (storm.thresholdRatio - 0.01))
    // The storm drops the boss below the phase line, so the phase track tops
    // the berserk stacks up before the warning starts.
    this._updatePhase()
    this._beginAttack('stormWarn', storm.warningSeconds)
    return true
  }

  /** Kill the boss outright. */
  debugKill() {
    if (this.dead || this._destroyed) return false
    this.hp = 0
    this._die()
    return true
  }

  /** Force the facing vector (the safe zone follows the boss' back). */
  debugSetFacing(x, y) {
    const length = Math.hypot(x, y)
    if (!(length > EPS)) return false
    this.facing = { x: x / length, y: y / length }
    return this.facing
  }

  /** Apply the freeze mark (the boss only loses its movement). */
  debugFreeze(seconds) {
    return marks.applyFreeze(this, Number(seconds))
  }

  /** Apply the burn mark. */
  debugBurn(seconds) {
    return marks.applyBurn(this, Number(seconds))
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready || this.dead || this._destroyed) return

    this._tickCooldowns(dt)
    this._tickStatuses(dt)
    marks.tickMarks(this, dt)
    if (this.invulnRemaining > 0) {
      this.invulnRemaining = Math.max(0, this.invulnRemaining - dt)
      if (this.invulnRemaining <= 0) this.invulnerable = false
    }

    const player = this.sceneTree.nodes.get('player')
    this.stateTimer -= dt

    switch (this.state) {
      case 'arrival': this._updateArrival(dt, player); break
      case 'phaseShift': this._updatePhaseShift(dt, player); break
      case 'phaseIdle': this._updatePhaseIdle(dt, player); break
      case 'sweepWindup': this._updateSweepWindup(dt, player); break
      case 'sweep': this._updateSweep(dt, player); break
      case 'volleyWindup': this._updateVolleyWindup(dt, player); break
      case 'volley': this._updateVolley(dt, player); break
      case 'sandWallWindup': this._updateSandWallWindup(dt, player); break
      case 'sandWall': this._updateSandWall(dt, player); break
      case 'summonWindup': this._updateSummonWindup(dt, player); break
      case 'summon': this._updateSummon(dt, player); break
      case 'teleportWindup': this._updateTeleportWindup(dt, player); break
      case 'teleport': this._updateTeleport(dt, player); break
      case 'slamWindup': this._updateSlamWindup(dt, player); break
      case 'slam': this._updateSlam(dt, player); break
      case 'stormWarn': this._updateStormWarn(dt, player); break
      case 'storm': this._updateStorm(dt, player); break
      default: this._setState('phaseIdle')
    }

    if (this.dead || this._destroyed) return
    this._applySpeedFactor()
    if (this.state !== 'arrival' && this.state !== 'phaseShift') {
      this._applyContactDamage(player)
    }
    marks.syncVisual(this)
    this._updateVisuals()
  }

  /**
   * A frozen boss only loses its movement, never its attack timers
   * (Lead Q8): freezing the state machine would turn every freeze into the
   * strongest damage window in the fight. The slow factor multiplies the
   * velocity vector once the state machine has run (Lead Q9).
   */
  _applySpeedFactor() {
    const frozen = marks.isFrozen(this)
    const factor = frozen ? 0 : marks.speedFactor(this)
    const body = this.body
    if (frozen) {
      body?.setVelocity?.(0, 0)
      return
    }
    if (factor >= 1) return
    const velocity = body?.velocity
    if (!velocity) return
    body.setVelocity?.(velocity.x * factor, velocity.y * factor)
  }

  // === internals: state machine ===

  _updateArrival(dt, player) {
    this._stop()
    if (this.stateTimer <= 0) {
      this.invulnerable = false
      this.invulnRemaining = 0
      this._setState('phaseIdle')
    }
  }

  _updatePhaseShift(dt, player) {
    this._stop()
    if (this.stateTimer <= 0) {
      this.invulnerable = false
      this.invulnRemaining = 0
      this._setState('phaseIdle')
    }
  }

  _updatePhaseIdle(dt, player) {
    // The new attack of the phase shows its windup once, before the phase
    // uses anything else (prd 4.2). Every parameter is the ordinary one;
    // only the moment of the first release changes.
    if (this._demoPending) {
      const kind = this._demoPending
      this._demoPending = null
      if (this._runDemoAttack(kind)) return
    }
    const here = this._pos()
    const target = this._playerPos(player)
    const dist = this._distance(here, target)

    if (this.phase === 1) {
      const p1 = this._phaseConfig('p1')
      this._moveToward(here, target, p1.approachSpeed ?? this.speed)
      const sweep = p1.sweep || {}
      const volley = p1.volley || {}
      if (this._attackReady('sweep') && dist <= (sweep.triggerDistance ?? 180)) {
        this._startCooldown('sweep', sweep.cooldownSeconds)
        this._beginAttack('sweepWindup', sweep.windupSeconds)
        return
      }
      if (this._attackReady('volley') && dist >= (volley.triggerDistance ?? 300)) {
        this._startCooldown('volley', volley.cooldownSeconds)
        this._beginAttack('volleyWindup', volley.windupSeconds)
        return
      }
      return
    }

    if (this.phase === 2) {
      const p2 = this._phaseConfig('p2')
      const keep = p2.rangeKeep || {}
      this._rangeKeep(here, target, dist, keep)
      const sandWall = p2.sandWall || {}
      const summon = p2.summon || {}
      if (this._attackReady('sandWall')) {
        this._startCooldown('sandWall', sandWall.cooldownSeconds)
        this._beginAttack('sandWallWindup', sandWall.telegraphSeconds)
        return
      }
      if (this._attackReady('summon')) {
        const count = summon.count ?? 3
        // The quota is checked before the telegraph: when there is no room
        // the whole summon is refused - no warning circle, no queued summon.
        if (!this._director()?.canSummon?.(count)) {
          this.summonRefusedCount += 1
          this._startCooldown('summon', summon.cooldownSeconds)
          return
        }
        this._startCooldown('summon', summon.cooldownSeconds)
        this._beginAttack('summonWindup', summon.telegraphSeconds)
        return
      }
      return
    }

    // Phase 3: the storm is the last resort, then the slam, then the teleport.
    const p3 = this._phaseConfig('p3')
    const storm = p3.storm || {}
    const slam = p3.slam || {}
    const teleport = p3.teleport || {}
    const ratio = this.maxHp > 0 ? this.hp / this.maxHp : 0
    if (!this.stormUsed && ratio < (storm.thresholdRatio ?? 0.15)) {
      this._beginAttack('stormWarn', storm.warningSeconds)
      return
    }
    if (this._attackReady('slam')) {
      this._startCooldown('slam', slam.cooldownSeconds)
      this._beginAttack('slamWindup', slam.telegraphSeconds)
      return
    }
    if (this._attackReady('teleport')) {
      this._startCooldown('teleport', teleport.cooldownSeconds)
      this._beginAttack('teleportWindup', teleport.telegraphSeconds)
      return
    }
  }

  /**
   * The demonstration of the new attack of the phase (prd 4.2).
   *
   * The attack is released with its ordinary parameters - the windup, the
   * damage, the range and the cooldown are the ones of the configuration.
   * Only the moment of the first release changes, and it happens once.
   * @param {string} kind 'sandWall' (phase 2) or 'slam' (phase 3)
   * @returns {boolean} true when the demonstration was released
   */
  _runDemoAttack(kind) {
    if (kind === 'sandWall' && this.phase === 2) {
      const sandWall = this._phaseConfig('p2').sandWall || {}
      this._startCooldown('sandWall', sandWall.cooldownSeconds)
      this._beginAttack('sandWallWindup', sandWall.telegraphSeconds)
      this._demoAttack = 'sandWall'
      this._demoShown.sandWall = true
      return true
    }
    if (kind === 'slam' && this.phase === 3) {
      const slam = this._phaseConfig('p3').slam || {}
      this._startCooldown('slam', slam.cooldownSeconds)
      this._beginAttack('slamWindup', slam.telegraphSeconds)
      this._demoAttack = 'slam'
      this._demoShown.slam = true
      return true
    }
    return false
  }

  _updateSweepWindup(dt, player) {
    this._stop()
    this._faceTarget(player)
    if (this.stateTimer <= 0) {
      this._sweepFacing = { x: this.facing.x, y: this.facing.y }
      this._setState('sweep')
    }
  }

  _updateSweep(dt, player) {
    const sweep = this._phaseConfig('p1').sweep || {}
    const here = this._pos()
    const target = this._playerPos(player)
    const facing = this._sweepFacing || this.facing
    if (this._inFan(here, facing, target, sweep.range ?? 220, (sweep.halfAngleDeg ?? 90) * DEG)) {
      player?.takeDamage?.(
        (sweep.damage ?? 16) * this.damageMultiplier(),
        target.x - here.x,
        target.y - here.y,
        '深渊监工的挥击',
        { x: here.x, y: here.y },
      )
    }
    this._setState('phaseIdle')
  }

  _updateVolleyWindup(dt, player) {
    this._stop()
    this._faceTarget(player)
    if (this.stateTimer <= 0) {
      this._volleyShot = 0
      this._volleyTimer = 0
      this._setState('volley')
    }
  }

  _updateVolley(dt, player) {
    const volley = this._phaseConfig('p1').volley || {}
    const count = volley.count ?? 3
    this._volleyTimer -= dt
    if (this._volleyShot < count && this._volleyTimer <= 0) {
      this._fireRock(player, volley)
      this._volleyShot += 1
      this._volleyTimer = volley.intervalSeconds ?? 0.35
    }
    if (this._volleyShot >= count) this._setState('phaseIdle')
  }

  _updateSandWallWindup(dt, player) {
    this._stop()
    if (this._onEnter()) {
      const sandWall = this._phaseConfig('p2').sandWall || {}
      const here = this._pos()
      const target = this._playerPos(player)
      const dir = this._unit(target.x - here.x, target.y - here.y)
      this._sandWallDir = dir
      this._director()?.spawnHazard?.({
        shape: 'band',
        x: here.x,
        y: here.y,
        originX: here.x,
        originY: here.y,
        axisX: dir.x,
        axisY: dir.y,
        width: sandWall.width ?? 60,
        length: sandWall.length ?? 800,
        damage: (sandWall.damage ?? 14) * this.damageMultiplier(),
        telegraphSeconds: sandWall.telegraphSeconds ?? 1,
        activeSeconds: sandWall.activeSeconds ?? 3,
        pushSpeed: sandWall.pushSpeed ?? 120,
        damageSource: '深渊监工的沙墙',
      })
    }
    if (this.stateTimer <= 0) {
      const sandWall = this._phaseConfig('p2').sandWall || {}
      this._setState('sandWall', sandWall.activeSeconds ?? 3)
    }
  }

  _updateSandWall(dt, player) {
    this._stop()
    if (this.stateTimer <= 0) this._setState('phaseIdle')
  }

  _updateSummonWindup(dt, player) {
    this._stop()
    if (this._onEnter()) {
      const summon = this._phaseConfig('p2').summon || {}
      const count = summon.count ?? 3
      // The quota is checked before the telegraph: when there is no room the
      // whole summon is refused - no warning circle, no queued summon.
      if (!this._director()?.canSummon?.(count)) {
        this.summonRefusedCount += 1
        this._setState('phaseIdle')
        return
      }
      this._summonPoints = this._summonPointsFor(count, summon.spawnRadius ?? 90)
    }
    if (this.stateTimer <= 0) this._setState('summon')
  }

  _updateSummon(dt, player) {
    this._stop()
    if (this._onEnter()) {
      const summon = this._phaseConfig('p2').summon || {}
      // The director owns the roster: the summoned circlers count towards the
      // on-screen cap (Edge 13).
      for (const point of this._summonPoints) {
        this._director()?.spawnMinion?.(summon.type || 'circler', point.x, point.y, 'summon')
      }
    }
    this._setState('phaseIdle')
  }

  _updateTeleportWindup(dt, player) {
    this._stop()
    if (this._onEnter()) {
      const teleport = this._phaseConfig('p3').teleport || {}
      this._teleportTarget = this._pickAnchor(player)
    }
    if (this.stateTimer <= 0) this._setState('teleport')
  }

  _updateTeleport(dt, player) {
    this._stop()
    if (this._onEnter() && this._teleportTarget) {
      this.body?.reset?.(this._teleportTarget.x, this._teleportTarget.y)
    }
    this._setState('phaseIdle')
  }

  _updateSlamWindup(dt, player) {
    this._stop()
    if (this._onEnter()) {
      const slam = this._phaseConfig('p3').slam || {}
      this._slamTarget = this._predictPlayerPosition(player, slam.telegraphSeconds ?? 0.9)
    }
    if (this.stateTimer <= 0) this._setState('slam')
  }

  _updateSlam(dt, player) {
    this._stop()
    if (this._onEnter() && this._slamTarget) {
      const slam = this._phaseConfig('p3').slam || {}
      // The boss lands on the marked spot and the shockwave is live at once.
      this.body?.reset?.(this._slamTarget.x, this._slamTarget.y)
      this._director()?.spawnHazard?.({
        shape: 'circle',
        x: this._slamTarget.x,
        y: this._slamTarget.y,
        radius: slam.radius ?? 200,
        damage: (slam.damage ?? 20) * this.damageMultiplier(),
        telegraphSeconds: 0,
        activeSeconds: slam.activeSeconds ?? 1,
        pushSpeed: 0,
        damageSource: '深渊监工的坠击',
      })
    }
    this._setState('phaseIdle')
  }

  _updateStormWarn(dt, player) {
    this._stop()
    this._updateSafeZone(player)
    if (this.stateTimer <= 0) {
      const storm = this._stormConfig()
      this._stormTimer = 0
      this._setState('storm', storm?.durationSeconds ?? 4)
    }
  }

  _updateStorm(dt, player) {
    this._stop()
    const storm = this._stormConfig()
    if (!storm) {
      this._setState('phaseIdle')
      return
    }
    this._updateSafeZone(player)

    this._stormTimer += dt
    const interval = storm.tickInterval ?? 0.5
    if (this._stormTimer >= interval) {
      this._stormTimer -= interval
      this._applyStormDamage(player, storm)
    }
    if (this.stateTimer <= 0) {
      this.stormUsed = true
      this.safeZone = null
      this._setState('phaseIdle')
    }
  }

  // === internals: helpers ===

  _setState(state, timer = 0) {
    this.state = state
    this.stateTimer = timer
    this._entered = false
  }

  /** Run the entry work of a state exactly once. */
  _onEnter() {
    if (this._entered) return false
    this._entered = true
    return true
  }

  _beginAttack(state, timer) {
    this.lastAttack = state
    this._setState(state, timer)
  }

  _pos() {
    const obj = this.getPhysicsObject()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  _playerPos(player) {
    const obj = player?.getPhysicsObject?.()
    return { x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  _distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y)
  }

  _unit(x, y) {
    const length = Math.hypot(x, y)
    if (!(length > EPS)) return { x: 0, y: 1 }
    return { x: x / length, y: y / length }
  }

  _stop() {
    this.body?.setVelocity?.(0, 0)
  }

  _moveToward(here, target, speed) {
    const dx = target.x - here.x
    const dy = target.y - here.y
    const dist = Math.hypot(dx, dy) || EPS
    this.body?.setVelocity?.((dx / dist) * speed, (dy / dist) * speed)
    this.facing = { x: dx / dist, y: dy / dist }
  }

  /** Phase 2: keep the distance inside the band. */
  _rangeKeep(here, target, dist, keep) {
    const min = keep.min ?? 200
    const max = keep.max ?? 320
    const speed = keep.speed ?? this.speed
    if (dist < min) {
      const dir = this._unit(here.x - target.x, here.y - target.y)
      this.body?.setVelocity?.(dir.x * speed, dir.y * speed)
      this.facing = dir
      return
    }
    if (dist > max) {
      this._moveToward(here, target, speed)
      return
    }
    this._stop()
  }

  /** Face the player (the boss turns decisively, there is no turn rate). */
  _faceTarget(player) {
    const here = this._pos()
    const target = this._playerPos(player)
    const dir = this._unit(target.x - here.x, target.y - here.y)
    this.facing = dir
  }

  _inFan(from, facing, target, range, halfAngle) {
    const dx = target.x - from.x
    const dy = target.y - from.y
    const distance = Math.hypot(dx, dy)
    if (distance > range) return false
    if (distance < EPS) return true
    const dot = (dx / distance) * facing.x + (dy / distance) * facing.y
    return dot >= Math.cos(halfAngle)
  }

  _phaseConfig(key) {
    return this.directorCfg?.boss?.[key] || {}
  }

  _stormConfig() {
    return this._phaseConfig('p3').storm || null
  }

  _hasSuperArmor() {
    const phases = this.directorCfg?.boss?.superArmorPhases || []
    return phases.includes(this.phase)
  }

  /** The berserk damage multiplier (it scales damage, never the geometry). */
  damageMultiplier() {
    const perStack = this.directorCfg.berserk?.damagePerStack ?? 0.2
    return 1 + perStack * this.berserkStacks
  }

  /**
   * The berserk attack speed multiplier. It only divides the cooldowns, so
   * the windups, the ranges and the telegraphs stay exactly the same
   * (plan 4.6).
   */
  attackCooldown(baseSeconds) {
    const perStack = this.directorCfg.berserk?.attackSpeedPerStack ?? 0.3
    const base = Number(baseSeconds)
    if (!Number.isFinite(base) || base <= 0) return 0
    return base / (1 + perStack * this.berserkStacks)
  }

  _tickCooldowns(dt) {
    for (const key of Object.keys(this._cooldowns)) {
      this._cooldowns[key] = Math.max(0, this._cooldowns[key] - dt)
    }
  }

  /** Is the attack off cooldown? (the engine's `_ready` flag owns the name) */
  _attackReady(key) {
    return (this._cooldowns[key] ?? 0) <= 0
  }

  _startCooldown(key, baseSeconds) {
    this._cooldowns[key] = this.attackCooldown(baseSeconds)
  }

  _tickStatuses(dt) {
    if (!this.statuses) return
    for (const key of Object.keys(this.statuses)) {
      const left = (this.statuses[key] ?? 0) - dt
      if (left <= 0) delete this.statuses[key]
      else this.statuses[key] = left
    }
  }

  /** Contact damage against the player (deduplicated by the player frames). */
  _applyContactDamage(player) {
    if (!player || this.damage <= 0) return
    const p = player.getPhysicsObject?.()
    const e = this.getPhysicsObject?.()
    if (!p || !e) return
    const dx = e.x - p.x
    const dy = e.y - p.y
    if (Math.hypot(dx, dy) > this.contactReach) return
    player.takeDamage?.(this.damage, dx, dy, this.damageSource, { x: e.x, y: e.y })
  }

  // === internals: phase and death ===

  _updatePhase() {
    const ratio = this.maxHp > 0 ? this.hp / this.maxHp : 0
    let phase = 1
    for (const seg of this.phaseThresholds) {
      if (ratio <= seg.fromRatio) phase = seg.id
    }
    if (phase === this.phase) return
    const previousPhase = this.phase
    // A big hit can cross two thresholds: the boss jumps straight to the
    // target phase and only eats one invulnerable window (Q14). The phase
    // track is walked segment by segment, so every crossed segment brings
    // its own berserk layer - a fast kill still produces two pulses.
    for (let crossed = this.phase + 1; crossed <= phase; crossed++) {
      this._applyPhaseFloor(crossed)
    }
    this.phase = phase
    this.berserkPhaseFloor = this._phaseFloor(phase)
    this._applyPhaseVisual()
    // The phase switch is the anchor of the berserk track: the player has to
    // read "the stacks went up to N" at the very moment it happens (prd 4.2).
    // The notice is emitted once, with the final number of a crossed jump.
    this._demoPending = DEMO_ATTACKS[phase] || null
    this.emit('boss_phase_changed', {
      phase,
      phaseName: this.phaseNames?.[String(phase)] || '',
      berserkStacks: this.berserkStacks,
      berserkCount: this.berserkCount,
      crossed: phase - previousPhase,
    })
    this._enterPhaseShift()
  }

  /**
   * The phase track: entering a phase guarantees a minimum number of
   * berserk layers. Every layer that is added counts as one berserk pulse
   * and sends the four signals; when the floor is already reached nothing
   * is counted and nothing is sent.
   */
  _applyPhaseFloor(phase) {
    const floor = this._phaseFloor(phase)
    let delta = floor - this.berserkStacks
    while (delta > 0) {
      this.berserkCount += 1
      this._addBerserkStack()
      delta -= 1
    }
    this._applyBerserkVisual()
    this._updateDamage()
    return this.berserkStacks
  }

  /**
   * The three drawn states: intact stone / flaking shell / abyss cracks.
   * The visual is one atlas, the phase only swaps the frame.
   */
  _applyPhaseVisual() {
    const visual = this.getVisualObject()
    if (!visual) return
    const frame = `phase_${Math.min(3, Math.max(1, this.phase || 1))}`
    if (typeof visual.setFrame === 'function') visual.setFrame(frame)
    else visual.setTexture?.('boss', frame)
  }

  /**
   * Berserk glow: the stacked pulses paint the boss red.  The tint is a pure
   * visual layer - it never touches damage, geometry or the phase (Edge 5).
   */
  _applyBerserkVisual() {
    const visual = this.getVisualObject()
    if (!visual) return
    const stacks = Number(this.berserkStacks) || 0
    if (stacks > 0) {
      const amount = Math.min(1, 0.25 + stacks * 0.22)
      const r = 255
      const g = Math.round(255 * (1 - amount * 0.62))
      const b = Math.round(255 * (1 - amount * 0.78))
      visual.setTint?.((r << 16) | (g << 8) | b)
    } else {
      visual.clearTint?.()
    }
  }

  /** The roar: 1.5 seconds where the damage really does not settle. */
  _enterPhaseShift() {
    const invuln = this.directorCfg?.boss?.phaseShiftInvulnSeconds ?? 1.5
    this.invulnerable = true
    this.invulnRemaining = invuln
    this._setState('phaseShift', invuln)
  }

  _updateDamage() {
    const perStack = this.directorCfg.berserk?.damagePerStack ?? 0.2
    this.damage = this.baseDamage * (1 + perStack * this.berserkStacks)
  }

  _die() {
    this.dead = true
    this.state = 'dead'
    this.invulnerable = false
    this.safeZone = null
    this.body?.setVelocity?.(0, 0)
    // The mark state is read before the marks are cleared (Edge 3).
    const statuses = marks.snapshot(this)
    marks.clearAll(this)
    this.emit('boss_dead', { boss: this, statuses })
  }

  // === internals: attacks ===

  /** One rock of the volley; the landing point is the predicted position. */
  _fireRock(player, volley) {
    const here = this._pos()
    const jitter = 1 + (random() * 2 - 1) * (volley.jitterRatio ?? 0.2)
    const flight = (volley.flightSeconds ?? 0.9) * jitter
    const target = this._predictPlayerPosition(player, flight)
    this._director()?.spawnProjectile?.({
      x: here.x,
      y: here.y,
      startX: here.x,
      startY: here.y,
      targetX: target.x,
      targetY: target.y,
      flightSeconds: flight,
      damage: (volley.damage ?? 12) * this.damageMultiplier(),
      impactRadius: volley.impactRadius ?? 30,
      damageSource: '深渊监工的石弹',
    })
  }

  /** Where the player will be after `seconds` (clamped inside the arena). */
  _predictPlayerPosition(player, seconds) {
    const obj = player?.getPhysicsObject?.()
    const here = this._pos()
    const velocity = obj?.body?.velocity
    let x = (obj?.x ?? here.x) + (velocity?.x ?? 0) * seconds
    let y = (obj?.y ?? here.y) + (velocity?.y ?? 0) * seconds
    x = Math.max(0, Math.min(this.arenaCfg?.width ?? x, x))
    y = Math.max(0, Math.min(this.arenaCfg?.height ?? y, y))
    return { x, y }
  }

  /** The summoning spots around the boss. */
  _summonPointsFor(count, radius) {
    const here = this._pos()
    const arena = this.sceneTree?.nodes?.get('arena_builder')
    const points = []
    for (let i = 0; i < count; i++) {
      const base = (Math.PI * 2 * i) / Math.max(1, count)
      let picked = null
      for (let step = 0; step < 12 && !picked; step++) {
        const angle = base + (step * Math.PI * 2) / 12
        const x = here.x + Math.cos(angle) * radius
        const y = here.y + Math.sin(angle) * radius
        if (!arena?.isBlockedAt?.(x, y, this.contactRadius)) picked = { x, y }
      }
      points.push(picked || { x: here.x, y: here.y })
    }
    return points
  }

  /** Four fixed anchors around the spawn point. */
  _buildAnchors() {
    const spawn = this.arenaCfg?.spawn || { x: 0, y: 0 }
    const teleport = this._phaseConfig('p3').teleport || {}
    const offset = teleport.anchorOffset ?? 300
    const count = Math.max(1, teleport.anchorCount ?? 4)
    const candidates = [
      { x: spawn.x - offset, y: spawn.y },
      { x: spawn.x + offset, y: spawn.y },
      { x: spawn.x, y: spawn.y - offset },
      { x: spawn.x, y: spawn.y + offset },
    ]
    const arena = this.sceneTree?.nodes?.get('arena_builder')
    const anchors = []
    for (const point of candidates) {
      if (anchors.length >= count) break
      if (arena?.isBlockedAt?.(point.x, point.y, this.contactRadius)) continue
      anchors.push(point)
    }
    return anchors.length ? anchors : [{ x: spawn.x, y: spawn.y }]
  }

  /** The anchor closest to the player (the boss stays relevant). */
  _pickAnchor(player) {
    const target = this._playerPos(player)
    let best = this._anchors?.[0] || null
    let bestDist = Infinity
    for (const anchor of this._anchors || []) {
      const dist = this._distance(anchor, target)
      if (dist < bestDist) {
        bestDist = dist
        best = anchor
      }
    }
    return best
  }

  // === internals: the sand storm ===

  /**
   * The safe zone: a half disc behind the boss. The player stands there and
   * the storm cannot touch him (Edge 14).
   *
   * The axis is the boss' own back (the opposite of its frozen facing), not
   * the direction to the player: a zone that followed the player would never
   * contain him, because crossing the boss would flip the zone.
   */
  _updateSafeZone(player) {
    const storm = this._stormConfig()
    if (!storm) {
      this.safeZone = null
      return
    }
    const here = this._pos()
    const back = { x: -this.facing.x, y: -this.facing.y }
    this.safeZone = {
      x: here.x,
      y: here.y,
      r: storm.safeRadius ?? 120,
      angle: Math.atan2(back.y, back.x),
    }
  }

  /** True when the player stands inside the safe zone. */
  isInSafeZone(player) {
    if (!this.safeZone) return false
    const obj = player?.getPhysicsObject?.()
    if (!obj) return false
    const dx = obj.x - this.safeZone.x
    const dy = obj.y - this.safeZone.y
    if (Math.hypot(dx, dy) > this.safeZone.r) return false
    // The safe half disc points away from the player: the direction from the
    // player to the boss is the axis of the disc.
    const back = { x: Math.cos(this.safeZone.angle), y: Math.sin(this.safeZone.angle) }
    const length = Math.hypot(dx, dy)
    if (length < EPS) return true
    return (dx / length) * back.x + (dy / length) * back.y > 0
  }

  /** The sand margin: the storm advances from the four edges inwards. */
  _stormMargin(storm) {
    const duration = storm.durationSeconds ?? 4
    const elapsed = Math.max(0, duration - Math.max(0, this.stateTimer))
    const ratio = duration > 0 ? Math.min(1, elapsed / duration) : 1
    return (storm.maxMargin ?? 1200) * ratio
  }

  /** Is the player inside the advancing sand? */
  isInStorm(player) {
    const storm = this._stormConfig()
    if (!storm) return false
    const obj = player?.getPhysicsObject?.()
    if (!obj) return false
    const width = this.arenaCfg?.width ?? 0
    const height = this.arenaCfg?.height ?? 0
    const edge = Math.min(obj.x, obj.y, width - obj.x, height - obj.y)
    return edge <= this._stormMargin(storm)
  }

  _applyStormDamage(player, storm) {
    if (!player) return
    if (!this.isInStorm(player)) return
    if (this.isInSafeZone(player)) return
    const obj = player.getPhysicsObject?.()
    if (!obj) return
    const here = this._pos()
    player.takeDamage?.(
      (storm.damage ?? 18) * this.damageMultiplier(),
      obj.x - here.x,
      obj.y - here.y,
      '深渊监工的沙暴',
      { x: here.x, y: here.y },
    )
  }

  /**
   * The ground telegraph the boss draws right now (a read out, prd 4.2).
   * The player has to see the windup of a new attack before it hits.
   */
  _telegraphState() {
    if (this.state === 'slamWindup' && this._slamTarget) {
      const slam = this._phaseConfig('p3').slam || {}
      return {
        type: 'slam',
        active: true,
        x: this._slamTarget.x,
        y: this._slamTarget.y,
        radius: slam.radius ?? 200,
      }
    }
    if (this.state === 'teleportWindup' && this._teleportTarget) {
      return {
        type: 'teleport',
        active: true,
        x: this._teleportTarget.x,
        y: this._teleportTarget.y,
        radius: 48,
      }
    }
    if (this.state === 'summonWindup' || this.state === 'summon') {
      return { type: 'summon', active: true, x: 0, y: 0, radius: 34 }
    }
    if (this.state === 'stormWarn' || this.state === 'storm') {
      return { type: 'storm', active: this.state === 'storm', x: 0, y: 0, radius: 0 }
    }
    return { type: '', active: false, x: 0, y: 0, radius: 0 }
  }

  // === internals: visuals ===

  _updateVisuals() {
    const graphics = this._fx
    if (!graphics) return
    graphics.clear()
    const width = this.arenaCfg?.width ?? 2400
    const height = this.arenaCfg?.height ?? 1800

    if (this.state === 'arrival') {
      // The sand lines close in from the four edges.
      const total = this.directorCfg?.boss?.arrivalSeconds ?? 1.5
      const progress = 1 - Math.max(0, Math.min(1, this.stateTimer / total))
      const inset = (1 - progress) * 240
      graphics.fillStyle(0xc9a26b, 0.35)
      graphics.fillRect(0, 0, width, inset)
      graphics.fillRect(0, height - inset, width, inset)
      graphics.fillRect(0, 0, inset, height)
      graphics.fillRect(width - inset, 0, inset, height)
      graphics.lineStyle(3, 0xefe0bd, 0.8)
      graphics.strokeRect(inset, inset, width - inset * 2, height - inset * 2)
      return
    }

    if (this.state === 'phaseShift') {
      // The roar: a sand burst around the boss.
      const here = this._pos()
      const total = this.directorCfg?.boss?.phaseShiftInvulnSeconds ?? 1.5
      const progress = 1 - Math.max(0, Math.min(1, this.stateTimer / total))
      graphics.fillStyle(0xd8b57e, 0.3 * (1 - progress))
      graphics.fillCircle(here.x, here.y, 40 + progress * 260)
      graphics.lineStyle(3, 0xefe0bd, 0.9 * (1 - progress))
      graphics.strokeCircle(here.x, here.y, 40 + progress * 260)
      return
    }

    if (this.state === 'summonWindup' || this.state === 'summon') {
      for (const point of this._summonPoints) {
        graphics.fillStyle(0x6fd8e8, 0.2)
        graphics.fillCircle(point.x, point.y, 34)
        graphics.lineStyle(2, 0x9fd8e8, 0.9)
        graphics.strokeCircle(point.x, point.y, 34)
      }
      return
    }

    if (this.state === 'teleportWindup' && this._teleportTarget) {
      graphics.fillStyle(0xd8b57e, 0.22)
      graphics.fillCircle(this._teleportTarget.x, this._teleportTarget.y, 48)
      graphics.lineStyle(2, 0xefe0bd, 0.85)
      graphics.strokeCircle(this._teleportTarget.x, this._teleportTarget.y, 48)
      return
    }

    if (this.state === 'slamWindup' && this._slamTarget) {
      const slam = this._phaseConfig('p3').slam || {}
      graphics.fillStyle(0x1a0f08, 0.35)
      graphics.fillCircle(this._slamTarget.x, this._slamTarget.y, slam.radius ?? 200)
      graphics.lineStyle(3, 0xe0a870, 0.9)
      graphics.strokeCircle(this._slamTarget.x, this._slamTarget.y, slam.radius ?? 200)
      return
    }

    if (this.state === 'stormWarn' || this.state === 'storm') {
      const storm = this._stormConfig()
      if (!storm) return
      const margin = this.state === 'storm'
        ? this._stormMargin(storm)
        : (storm.maxMargin ?? 1200) * 0.08
      graphics.fillStyle(0xc9a26b, this.state === 'storm' ? 0.34 : 0.2)
      graphics.fillRect(0, 0, width, margin)
      graphics.fillRect(0, height - margin, width, margin)
      graphics.fillRect(0, 0, margin, height)
      graphics.fillRect(width - margin, 0, margin, height)
      // The sand line on the screen edge: the cue that the storm is up, even
      // when the player stands far away from the arena border (plan 4.2).
      const view = this.scene?.cameras?.main?.worldView
      if (view) {
        graphics.lineStyle(8, 0xe0a870, this.state === 'storm' ? 0.9 : 0.45)
        graphics.strokeRect(view.x, view.y, view.width, view.height)
      }
      this._drawSafeZone(graphics)
    }
  }

  /** The safe zone is drawn as a filled half disc, so it reads at a glance. */
  _drawSafeZone(graphics) {
    if (!this.safeZone) return
    const { x, y, r, angle } = this.safeZone
    const points = [{ x, y }]
    const segments = 16
    for (let i = 0; i <= segments; i++) {
      const a = angle - Math.PI / 2 + (Math.PI * i) / segments
      points.push({ x: x + Math.cos(a) * r, y: y + Math.sin(a) * r })
    }
    graphics.fillStyle(0x9fd8e8, 0.22)
    graphics.fillPoints(points, true)
    graphics.lineStyle(2, 0x9fd8e8, 0.9)
    graphics.strokePoints(points, true)
  }

  _director() {
    return this.sceneTree?.nodes?.get('wave_director')
  }
}
