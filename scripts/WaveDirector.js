import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { detectPlatform } from './platform.js'
import { FODDER_TYPES } from './difficulty.js'

/** The four low threat fillers (they never announce themselves). */
const FODDER_TYPE_SET = new Set(FODDER_TYPES)

/** Deterministic PRNG (mulberry32): the same seed always replays the same run. */
function mulberry32(seed) {
  let t = seed >>> 0
  return function next() {
    t = (t + 0x6d2b79f5) >>> 0
    let r = Math.imul(t ^ (t >>> 15), 1 | t)
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296
  }
}

/**
 * Wave director.
 *
 * Advances the PRD timeline, throttles spawning, enforces the on-screen cap and
 * samples fair spawn points (outside the viewport, never in front of the
 * player, never inside an obstacle). All numbers come from
 * config/director.json; no difficulty value is hardcoded here.
 */
export default class WaveDirector extends Node {
  async ready() {
    this.cfg = await loadJson('config/director.json')
    this.enemiesCfg = await loadJson('config/enemies.json')
    this.arenaCfg = await loadJson('config/arena.json')
    this.arenaBuilder = this.sceneTree.nodes.get('arena_builder')

    this.timeline = this.cfg.timeline || []
    this.fairness = this.cfg.fairness || {}

    this.active = false
    this.elapsed = 0
    this.phaseIndex = -1
    this.phase = 'campaign'
    this.spawnAccumulator = 0
    this.spawnedTotal = 0
    this.spawnFallbackCount = 0
    this.announcedTypes = []
    this.lastSpawns = []
    this.enemies = []
    this.projectiles = []
    this.hazards = []
    this.splitCount = 0
    this.summonCount = 0
    this.lastDespawn = null
    this.bossNode = null
    this.bossElapsed = 0
    this._pendingBoss = false
    this._pending = []
    this._random = mulberry32(this.cfg.seed ?? 1)

    // === difficulty ===
    // The scaling of the run is computed once (by the game manager) and
    // injected here; the gameplay path never multiplies a number again.
    this.scaling = null
    this.difficultyTier = 'normal'
    this.fodderShare = 0
    this.difficultyCap = 0
    this.minionCap = 0
    this.bossOrdinaryCap = 0
    // During the boss phase nothing drops any experience any more. The
    // clearing at the boss' arrival happens before this flag is raised, so
    // the cleared monsters still settle their experience.
    this.bossDropsBlocked = false
    // The summoned minions of the boss: they have their own budget and do
    // not occupy a slot in the ordinary on-screen cap.
    this._summoned = []
    this._suppressSplit = false
    this._orbHomingFrames = 0

    // Extension point: the upgrade/loot round assigns a drop handler here.
    this.onEnemyDeath = null

    // Enemy death bubbles up from the enemy node to its parent (this director).
    this.on('enemy_died', (data) => this._onEnemyDied(data))
    // A monster that leaves the field without dying (an exploded bladder)
    // still has to leave the roster.
    this.on('enemy_despawned', (data) => {
      const enemy = data?.enemy || data?.source
      if (!enemy) return
      this.enemies = this.enemies.filter((e) => e !== enemy)
      this._summoned = this._summoned.filter((e) => e !== enemy)
      // Keep the last despawn for diagnostics (an exploded bladder leaves the
      // field without dying, so its flags are only readable here).
      this.lastDespawn = {
        type: enemy.type || '',
        flags: { ...(enemy._flags || {}) },
      }
    })
    // The boss announces its own death; route it through the same pipeline so
    // the kill count, the drop hook and the victory condition all fire.
    this.on('boss_dead', (data) => {
      const boss = data?.boss || data?.enemy
      if (!boss) return
      this.bossNode = null
      // The skill that killed the boss and the mark state travel with the
      // event, exactly like for a normal monster.
      this.emit('enemy_died', {
        enemy: boss,
        type: 'boss',
        lastDamageSource: data?.lastDamageSource || boss.lastDamageSource || '',
        statuses: data?.statuses || null,
        position: data?.position || null,
      })
    })

    this._refreshPlatform()
    this._ready = true
  }

  // === public API ===

  /**
   * Take the scaling of this run.
   *
   * The game manager computes it once, when the run starts; the director only
   * reads the numbers it needs (the spawn rate, the caps, the fodder share).
   */
  setScaling(scaling) {
    this.scaling = scaling || null
    this.difficultyTier = scaling?.tier || 'normal'
    this.fodderShare = Number(scaling?.fodderShare) || 0
    this._refreshCaps()
    return this.scaling
  }

  /**
   * Is there room for `count` more summoned minions?
   *
   * The boss asks before it plays the ground crack telegraph, so the warning
   * and the actual summon can never disagree.
   */
  canSummon(count = 1) {
    const need = Number(count) || 1
    return this.summonedCount + need <= this.minionCap
  }

  /** Begin a run: reset the clock, the counters and the field. */
  start() {
    this._clearEnemies()
    this.elapsed = 0
    this.phaseIndex = -1
    this.phase = 'campaign'
    this.spawnAccumulator = 0
    this.spawnedTotal = 0
    this.spawnFallbackCount = 0
    this.announcedTypes = []
    this.lastSpawns = []
    this.enemies = []
    this.projectiles = []
    this.hazards = []
    this.splitCount = 0
    this.summonCount = 0
    this.lastDespawn = null
    this.bossNode = null
    this.bossElapsed = 0
    this._pendingBoss = false
    this._pending = []
    this._random = mulberry32(this.cfg.seed ?? 1)
    this.bossDropsBlocked = false
    this._summoned = []
    this._suppressSplit = false
    this._orbHomingFrames = 0
    // The platform is read again when the fight starts: the title screen
    // pauses the world, so the per-frame refresh in update() never runs
    // while the menu is open. A device that reports its touch points late
    // (or a browser profile that changes) must still get the phone budget
    // for the fight it is about to play.
    this._refreshPlatform()
    this.active = true
    this._applyPhase()
  }

  /** Stop the director (run ended / returned to title). */
  stop() {
    this.active = false
    this.lastDespawn = null
    this._clearEnemies()
  }

  /**
   * Effective on-screen cap.
   *
   * Three budgets meet here: the cap of the phase, the platform budget and
   * the difficulty budget. The boss phase has its own (lower) difficulty
   * budget for the ordinary monsters.
   */
  get effectiveCap() {
    const row = this.timeline[this.phaseIndex]
    const phaseCap = this._platformValue(row?.cap)
    const difficultyCap = row?.boss
      ? (this.scaling?.bossOrdinaryCap?.[this.platform] ?? 0)
      : (this.scaling?.enemyCap?.[this.platform] ?? 0)
    const values = [phaseCap, this.platformCap]
    if (difficultyCap > 0) values.push(difficultyCap)
    return Math.max(0, Math.min(...values))
  }

  /** Live minions (the boss is counted separately). */
  get minionCount() {
    return this.enemies.length
  }

  /**
   * The ordinary monsters on the field. The summoned minions of the boss have
   * their own budget, so they never occupy a slot here.
   */
  get ordinaryCount() {
    return Math.max(0, this.enemies.length - this._summoned.length)
  }

  /** The live summoned minions of the boss. */
  get summonedCount() {
    return this._summoned.length
  }

  /** Every live enemy-tagged node, the boss included. */
  get enemyCount() {
    const boss = this.bossNode && !this.bossNode.dead ? 1 : 0
    return this.enemies.length + boss
  }

  /**
   * Spawn a minion: a split child or a summoned whelp.
   *
   * The director is the only authority on the roster, so every gate lives
   * here: the run must be live, the player must be alive and the on-screen
   * cap must not be exceeded (Edge 4 / 10 / 13).
   * @param {string} type prototype id
   * @param {number} x world x
   * @param {number} y world y
   * @param {'split'|'summon'|'whelp'} [kind] which budget the spawn uses
   * @returns {Promise|null} null when the spawn is refused
   */
  spawnMinion(type, x, y, kind = 'summon') {
    if (!this.active) return null
    const manager = this.sceneTree?.nodes?.get('game_manager')
    if (manager && manager.getSceneState?.() !== 'combat') return null
    const player = this.sceneTree?.nodes?.get('player')
    if (!player || player.state === 'DEAD') return null
    // Two budgets: the summoned minions of the boss have their own cap and do
    // not occupy a slot in the ordinary on-screen cap. A refused spawn is
    // never queued.
    if (kind === 'summon') {
      if (this.summonedCount >= this.minionCap) return null
    } else if (this.ordinaryCount >= this.effectiveCap) {
      return null
    }
    const tx = Number(x)
    const ty = Number(y)
    if (!Number.isFinite(tx) || !Number.isFinite(ty)) return null

    const promise = this._instantiateEnemy(type, tx, ty)
    this._pending.push(promise)
    promise.then((node) => {
      if (!node) return
      if (kind === 'split') this.splitCount += 1
      else if (kind === 'summon') {
        this.summonCount += 1
        this._summoned.push(node)
      }
    })
    return promise
  }

  /**
   * Spawn a projectile node (the slinger's rock). The projectile is a child
   * of the director, so it survives the death of its thrower.
   */
  spawnProjectile(config = {}) {
    const promise = this.instantiate('entities/enemy_projectile.node.json', { ...config })
      .then((node) => {
        // instantiateNode() does not guarantee registration on every engine
        // build, so register explicitly.
        this.sceneTree.register(node)
        this.projectiles.push(node)
        return node
      })
      .catch((err) => {
        console.error('WaveDirector: projectile spawn failed', err)
        return null
      })
    this._pending.push(promise)
    return promise
  }

  /** Summaries of the live projectiles (for the runtime state). */
  projectileSummaries() {
    const out = []
    for (const projectile of this.projectiles) {
      if (!projectile || projectile._destroyed) continue
      out.push(projectile.runtimeState?.() || {})
    }
    return out
  }

  /**
   * Spawn an area hazard (the sand wall, the slam shockwave). The hazard is a
   * child of the director, so it survives the death of its caster.
   */
  spawnHazard(config = {}) {
    const promise = this.instantiate('entities/enemy_hazard.node.json', { ...config })
      .then((node) => {
        // instantiateNode() does not guarantee registration on every engine
        // build, so register explicitly.
        this.sceneTree.register(node)
        this.hazards.push(node)
        return node
      })
      .catch((err) => {
        console.error('WaveDirector: hazard spawn failed', err)
        return null
      })
    this._pending.push(promise)
    return promise
  }

  /** Summaries of the live hazards (for the runtime state). */
  hazardSummaries() {
    const out = []
    for (const hazard of this.hazards) {
      if (!hazard || hazard._destroyed) continue
      out.push(hazard.runtimeState?.() || {})
    }
    return out
  }

  // === lifecycle ===

  update(dt) {
    if (!this._ready || !this.active) return

    this.elapsed += dt
    this._refreshPlatform()
    this._applyPhase()
    this._updateSpawning(dt)
    this._updateBoss(dt)
    this._pending = []
  }

  runtimeState() {
    const row = this.timeline[this.phaseIndex]
    return {
      phaseIndex: this.phaseIndex,
      phaseName: row?.name || '',
      phase: this.phase,
      spawnRate: row?.spawnRate ?? 0,
      effectiveSpawnRate: (row?.spawnRate ?? 0) * (this.spawnRateScale ?? 1) * (this.scaling?.spawnRateScale ?? 1),
      cap: this.effectiveCap,
      phaseCap: this._platformValue(row?.cap),
      enemyCount: this.enemyCount,
      minionCount: this.minionCount,
      ordinaryCount: this.ordinaryCount,
      summonedCount: this.summonedCount,
      minionCap: this.minionCap,
      bossOrdinaryCap: this.bossOrdinaryCap,
      difficultyCap: this.difficultyCap,
      difficultyTier: this.difficultyTier,
      fodderShare: this.fodderShare,
      bossDropsBlocked: !!this.bossDropsBlocked,
      spawnedTotal: this.spawnedTotal,
      spawnFallbackCount: this.spawnFallbackCount,
      splitCount: this.splitCount,
      summonCount: this.summonCount,
      projectiles: this.projectileSummaries(),
      hazards: this.hazardSummaries(),
      enemyTypes: [...(row?.types || [])],
      announcedTypes: [...this.announcedTypes],
      lastSpawns: this.lastSpawns.map((s) => ({ ...s })),
      boss: this.bossState(),
      platform: this.platform,
      platformCap: this.platformCap,
      spawnRateScale: this.spawnRateScale ?? 1,
      difficultySpawnRateScale: this.scaling?.spawnRateScale ?? 1,
      elapsedSeconds: this.elapsed,
    }
  }

  /** Per-enemy summaries for the host runtime state. */
  enemySummaries() {
    const out = []
    for (const enemy of this.enemies) {
      const obj = enemy.getPhysicsObject?.()
      out.push({
        id: enemy.id,
        type: enemy.type,
        hp: enemy.hp,
        maxHp: enemy.maxHp,
        state: enemy.state,
        dead: !!enemy.dead,
        x: obj?.x ?? 0,
        y: obj?.y ?? 0,
        facing: { x: enemy.facing?.x ?? 0, y: enemy.facing?.y ?? 0 },
        hidden: !!enemy.hidden,
      })
    }
    const boss = this.bossNode
    if (boss && !boss.dead) {
      const obj = boss.getPhysicsObject?.()
      out.push({
        id: boss.id,
        type: 'boss',
        hp: boss.hp,
        maxHp: boss.maxHp,
        state: boss.state,
        dead: false,
        x: obj?.x ?? 0,
        y: obj?.y ?? 0,
        facing: { x: boss.facing?.x ?? 0, y: boss.facing?.y ?? 0 },
        hidden: !!boss.hidden,
      })
    }
    return out
  }

  // === debug hooks (tests only, never called by the gameplay path) ===

  /** Jump the campaign clock to a given second. */
  debugSetElapsed(seconds) {
    const value = Number(seconds)
    if (!Number.isFinite(value) || value < 0) return
    this.elapsed = value
    this._applyPhase()
  }

  /** Force a run phase (campaign / quiet / boss). */
  debugSetPhase(phaseName) {
    if (phaseName === 'boss') this.elapsed = this.cfg.boss?.startSeconds ?? 260
    else if (phaseName === 'quiet') this.elapsed = this.cfg.quiet?.startSeconds ?? 240
    else this.elapsed = 0
    this._applyPhase()
  }

  /** Spawn one enemy at an explicit world position. */
  debugSpawn(type, x, y, opts = {}) {
    const tx = Number(x)
    const ty = Number(y)
    if (!Number.isFinite(tx) || !Number.isFinite(ty)) return null
    const promise = this._instantiateEnemy(type, tx, ty).then((node) => {
      if (!node) return null
      if (opts.hp !== undefined) {
        const hp = Number(opts.hp)
        if (Number.isFinite(hp)) {
          node.maxHp = hp
          node.hp = hp
        }
      }
      if (opts.facing) node.setFacing?.(opts.facing.x, opts.facing.y)
      if (opts.state) node.debugSetState?.(opts.state, opts.timer ?? 0)
      return node
    })
    this._pending.push(promise)
    return promise
  }

  /**
   * Empty the field without settling the run. The cumulative counters
   * (splitCount / summonCount) are kept, so a test can read the delta.
   */
  debugClearField() {
    this._clearEnemies()
    return true
  }

  /** Jump the boss battle clock (berserk timeline). */
  debugSetBossElapsed(seconds) {
    const value = Number(seconds)
    if (!Number.isFinite(value) || value < 0) return
    this.bossElapsed = value
    this.bossNode?.syncBossClock?.(this.bossElapsed)
  }

  /**
   * Put the boss at the start of a phase and run the phase switch.
   * @param {number} phase 1 / 2 / 3
   */
  debugForceBossPhase(phase) {
    const boss = this.bossNode
    if (!boss) return null
    const value = Number(phase)
    if (!Number.isFinite(value)) return null
    const target = Math.max(1, Math.min(3, Math.round(value)))
    const seg = (boss.phaseThresholds || []).find((s) => s.id === target)
    const ratio = seg ? seg.fromRatio : 1
    boss.debugSetHp?.(ratio)
    boss.debugForcePhaseShift?.()
    return boss.runtimeState?.() || null
  }

  // === internals ===

  /** Platform detection only scales the on-screen cap; it never touches damage. */
  _refreshPlatform() {
    // The platform detection lives in scripts/platform.js, so the enemy cap
    // and the skill effect caps always agree (Lead Q15). It only scales the
    // amount of stuff on screen; it never touches a judgement.
    this.platform = detectPlatform(this.sceneTree)
    const caps = this.cfg.platformCap || {}
    this.platformCap = caps[this.platform] ?? caps.desktop ?? 90
    this.spawnRateScale = this._spawnRateScaleFor(this.platform)
    this._refreshCaps()
  }

  /** A per-platform table (the boss caps are one, the phase caps are one). */
  _platformValue(value) {
    if (value && typeof value === 'object') {
      return Number(value[this.platform] ?? value.desktop ?? 0) || 0
    }
    return Number(value) || 0
  }

  /**
   * The difficulty budgets of this platform.
   *
   * The difficulty value and the platform budget meet here and the smaller
   * one wins; the boss phase keeps its own (lower) budget for the ordinary
   * monsters and its own budget for the summoned minions.
   */
  _refreshCaps() {
    const platform = this.platform || 'desktop'
    this.difficultyCap = Number(this.scaling?.enemyCap?.[platform]) || 0

    const configuredMinion = this._platformValue(this.cfg.boss?.minionCap)
    const difficultyMinion = Number(this.scaling?.bossMinionCap?.[platform]) || 0
    const minionValues = [configuredMinion]
    if (difficultyMinion > 0) minionValues.push(difficultyMinion)
    this.minionCap = Math.max(0, Math.min(...minionValues))

    const configuredOrdinary = this._platformValue(this.cfg.boss?.ordinaryCap)
    const difficultyOrdinary = Number(this.scaling?.bossOrdinaryCap?.[platform]) || 0
    const ordinaryValues = [configuredOrdinary, this.platformCap]
    if (difficultyOrdinary > 0) ordinaryValues.push(difficultyOrdinary)
    this.bossOrdinaryCap = Math.max(0, Math.min(...ordinaryValues))
  }

  /**
   * The degraded portrait mode thins the spawn rate as well (PRD 3.2.2).
   * Like the cap, this is an amount knob: it never touches a judgement.
   */
  _spawnRateScaleFor(platform) {
    const table = this.arenaCfg?.spawnRateScale || {}
    const key = platform === 'portraitDegraded' ? 'portraitDegraded' : 'normal'
    const value = Number(table[key])
    return Number.isFinite(value) && value > 0 ? value : 1
  }

  _phaseIndexFor(elapsed) {
    let index = 0
    for (let i = 0; i < this.timeline.length; i++) {
      if (elapsed >= this.timeline[i].startSeconds) index = i
    }
    return index
  }

  _applyPhase() {
    const index = this._phaseIndexFor(this.elapsed)
    const row = this.timeline[index]
    if (!row) return false
    const changed = index !== this.phaseIndex
    this.phaseIndex = index
    this.phase = row.phase || 'campaign'
    if (!changed) return false

    this._announceTypes(row)

    if (row.boss) {
      this._pendingBoss = true
    } else {
      if (row.phase === 'quiet') this._trimMinions(this.cfg.quiet?.maxResidual ?? row.cap ?? 5)
      this._spawnInitial(row)
    }
    return true
  }

  /** Announce every newly introduced monster kind exactly once. */
  _announceTypes(row) {
    for (const type of row.types || []) {
      // The fillers never announce themselves and never count into the
      // learning beat of a new monster.
      if (FODDER_TYPE_SET.has(type)) continue
      if (this.announcedTypes.includes(type)) continue
      this.announcedTypes.push(type)
      this.emit('new_enemy_announced', { type })
    }
  }

  _spawnInitial(row) {
    // The explicit first wave wins: the opening of a run is written down,
    // never rolled.
    const explicit = Array.isArray(row.initialSpawn) ? row.initialSpawn : null
    const types = explicit && explicit.length
      ? explicit
      : (row.types && row.types.length ? row.types : ['charger'])
    const count = explicit && explicit.length ? explicit.length : (row.initialCount || 0)
    if (count <= 0) return
    for (let i = 0; i < count; i++) {
      const type = types[i % types.length]
      const point = this._pickSpawnPoint()
      if (!point) continue
      this._pending.push(this._instantiateEnemy(type, point.x, point.y))
      this._recordSpawn(point, type)
    }
  }

  _updateSpawning(dt) {
    const row = this.timeline[this.phaseIndex]
    if (!row) return
    const rate = (row.spawnRate || 0) * this.spawnRateScale * (this.scaling?.spawnRateScale ?? 1)
    if (rate <= 0) {
      this.spawnAccumulator = 0
      return
    }
    const cap = this.effectiveCap
    if (this.ordinaryCount >= cap) {
      // At the cap the director stops generating; it never queues a backlog.
      this.spawnAccumulator = 0
      return
    }
    this.spawnAccumulator += dt * rate
    let guard = 0
    while (this.spawnAccumulator >= 1 && this.ordinaryCount < cap && guard < 8) {
      this.spawnAccumulator -= 1
      guard += 1
      const type = this._pickType(row.types || [])
      const point = this._pickSpawnPoint()
      if (!point) continue
      this._pending.push(this._instantiateEnemy(type, point.x, point.y))
      this._recordSpawn(point, type)
    }
    if (this.ordinaryCount >= cap) this.spawnAccumulator = 0
  }

  /**
   * Pick the kind of the next ordinary monster.
   *
   * The low threat fillers take a fixed share of the ordinary spawns (the
   * share depends on the difficulty); inside the fillers the kind follows
   * the weight table (the weaker ones appear more often).
   */
  _pickType(types) {
    if (!types || types.length === 0) return 'charger'
    const fodder = types.filter((type) => FODDER_TYPE_SET.has(type))
    const others = types.filter((type) => !FODDER_TYPE_SET.has(type))
    const bossPhase = !!this.timeline[this.phaseIndex]?.boss
    // The boss phase has its own share: the dust wisp and the shard take a
    // quarter of the ordinary monsters each (half in total).
    const quota = bossPhase ? 0.5 : this.fodderShare
    if (fodder.length > 0 && this._random() < quota) {
      return this._pickFodderType(fodder, bossPhase)
    }
    const source = others.length > 0 ? others : fodder
    const index = Math.floor(this._random() * source.length)
    return source[Math.min(index, source.length - 1)]
  }

  /** One filler, drawn from the weight table (or evenly in the boss phase). */
  _pickFodderType(fodder, bossPhase) {
    if (bossPhase) {
      const pair = fodder.filter((type) => type === 'dust_wisp' || type === 'shard')
      const list = pair.length > 0 ? pair : fodder
      const index = Math.floor(this._random() * list.length)
      return list[Math.min(index, list.length - 1)]
    }
    const weights = this.cfg.fodderWeights || {}
    const total = fodder.reduce((sum, type) => sum + (weights[type] ?? 0), 0)
    if (!(total > 0)) return fodder[0]
    let roll = this._random() * total
    for (const type of fodder) {
      roll -= weights[type] ?? 0
      if (roll <= 0) return type
    }
    return fodder[fodder.length - 1]
  }

  /**
   * Fair spawn sampling: the first anchor that satisfies every rule wins,
   * otherwise the relaxed rule (not in front of the player, not overlapping) is
   * used and counted.
   */
  _pickSpawnPoint() {
    const player = this._playerState()
    const anchors = this.arenaBuilder?.getSpawnAnchors?.(player.x, player.y) || []
    const ordered = this._shuffleByZone(anchors)
    for (const anchor of ordered) {
      const point = this._evaluateAnchor(anchor, player)
      if (point.fair) return point
    }
    for (const anchor of ordered) {
      const point = this._evaluateAnchor(anchor, player)
      if (point.relaxed) {
        this.spawnFallbackCount += 1
        return point
      }
    }
    return null
  }

  _evaluateAnchor(anchor, player) {
    const dx = anchor.x - player.x
    const dy = anchor.y - player.y
    const dist = Math.hypot(dx, dy)
    const base = { x: anchor.x, y: anchor.y, zone: anchor.zone, dist }
    const inCone = this._insideFrontCone(dx, dy, dist)
    const blocked = !!this.arenaBuilder?.isBlockedAt?.(
      anchor.x,
      anchor.y,
      this.fairness.clearanceRadius ?? 16
    )
    const overlap = dist < (this.fairness.overlapRadius ?? 48)
    if (inCone || blocked || overlap) return { ...base, fair: false, relaxed: false }
    const fair = dist >= (this.fairness.minSpawnDistance ?? 600)
    return { ...base, fair, relaxed: true }
  }

  /** True when the point sits inside the cone in front of the player. */
  _insideFrontCone(dx, dy, dist) {
    const range = this.fairness.frontConeDistance ?? 200
    if (!(dist > 0) || dist > range) return false
    const facing = this._playerFacing()
    const cos = (dx * facing.x + dy * facing.y) / dist
    const halfAngle = ((this.fairness.frontConeHalfAngleDeg ?? 45) * Math.PI) / 180
    return cos >= Math.cos(halfAngle)
  }

  /**
   * The direction the player is looking at. Movement wins, then the player's
   * own facing vector (read-only peek), then a neutral default.
   */
  _playerFacing() {
    const { player } = this._playerState()
    const velocity = player?.getPhysicsObject?.()?.body?.velocity
    const vx = velocity?.x ?? 0
    const vy = velocity?.y ?? 0
    if (vx !== 0 || vy !== 0) {
      const len = Math.hypot(vx, vy)
      return { x: vx / len, y: vy / len }
    }
    const facing = player?._facing
    if (facing && (facing.x || facing.y)) return { x: facing.x, y: facing.y }
    return { x: 0, y: -1 }
  }

  _playerState() {
    const player = this.sceneTree.nodes.get('player')
    const obj = player?.getPhysicsObject?.()
    return { player, x: obj?.x ?? 0, y: obj?.y ?? 0 }
  }

  /** Shuffle inside each zone group, keeping the zone order intact. */
  _shuffleByZone(anchors) {
    const groups = new Map()
    for (const anchor of anchors) {
      if (!groups.has(anchor.zone)) groups.set(anchor.zone, [])
      groups.get(anchor.zone).push(anchor)
    }
    const out = []
    for (const list of groups.values()) {
      for (let i = list.length - 1; i > 0; i--) {
        const j = Math.floor(this._random() * (i + 1))
        const tmp = list[i]
        list[i] = list[j]
        list[j] = tmp
      }
      out.push(...list)
    }
    return out
  }

  _recordSpawn(point, type) {
    this.spawnedTotal += 1
    this.lastSpawns.push({
      x: point.x,
      y: point.y,
      dist: point.dist,
      zone: point.zone,
      type,
    })
    if (this.lastSpawns.length > 12) this.lastSpawns.shift()
  }

  _instantiateEnemy(type, x, y) {
    const promise = this.instantiate('entities/enemy.node.json', {
      x,
      y,
      type,
      hpScale: this.scaling?.enemyHpScale ?? 1,
      dmgScale: this.scaling?.enemyDamageScale ?? 1,
    })
      .then((node) => {
        // instantiateNode() does not guarantee registration on every engine
        // build, so register explicitly: findByTag('enemy') must see runtime
        // enemies.
        this.sceneTree.register(node)
        this.enemies.push(node)
        return node
      })
      .catch((err) => {
        console.error('WaveDirector: enemy spawn failed', type, err)
        return null
      })
    return promise
  }

  _updateBoss(dt) {
    if (this.phase !== 'boss') return
    this.bossElapsed += dt
    // The orbs of the boss arrival keep flying to the player for a moment:
    // the ones of the cleared monsters are created a tick later.
    if (this._orbHomingFrames > 0) {
      this._orbHomingFrames -= 1
      this._flyOrbsToPlayer()
    }
    if (this._pendingBoss && !this._isOverlayBlocking()) {
      this._pendingBoss = false
      this._spawnBoss()
    }
    if (this.bossNode && !this.bossNode.dead) {
      this.bossNode.syncBossClock?.(this.bossElapsed)
    }
  }

  /**
   * The boss appearance is an event: it waits until no overlay (for example the
   * upgrade card) is on screen, so the timing never breaks mid-freeze.
   */
  _isOverlayBlocking() {
    const progression = this.sceneTree.nodes.get('progression')
    return !!progression?.upgrade?.visible
  }

  _spawnBoss() {
    if (this.bossNode && !this.bossNode.dead) return
    const point = this._pickSpawnPoint()
    if (!point) {
      this._pendingBoss = true
      return
    }
    const promise = this.instantiate('entities/boss.node.json', {
      x: point.x,
      y: point.y,
      hpScale: this.scaling?.bossHpScale ?? 1,
      berserkIntervalSeconds: this.scaling?.berserkIntervalSeconds ?? null,
      minionCap: this.minionCap,
    })
      .then((node) => {
        this.sceneTree.register(node)
        this.bossNode = node
        // The audio layer switches to the boss track on this event.
        this.emit('boss_spawned', { boss: node })
        // The boss clears the field. The cleared monsters died in the
        // campaign phase, so they still settle their experience.
        this._trimMinions(this.cfg.boss?.maxResidual ?? 3, { settle: true })
        // From now on the boss phase runs: nothing drops any experience.
        this.bossDropsBlocked = true
        // The orbs that are still on the field fly to the player, so the
        // last supply of the quiet phase is never lost. The orbs of the
        // cleared monsters appear a moment later, so the call repeats for a
        // short while.
        if (this.cfg.boss?.orbFlyToPlayerOnArrival) {
          this._flyOrbsToPlayer()
          this._orbHomingFrames = 30
        }
        return node
      })
      .catch((err) => {
        console.error('WaveDirector: boss spawn failed', err)
        return null
      })
    this._pending.push(promise)
  }

  /**
   * Remove excess minions (quiet phase and boss arrival).
   *
   * With `settle` the removed monsters go through the normal death pipeline:
   * they leave the roster, their experience is settled and their children do
   * not spawn (the field has to end up with at most `limit` monsters).
   * @param {number} limit maximum number of minions to keep
   * @param {{settle?: boolean}} [opts]
   */
  _trimMinions(limit, opts = {}) {
    const max = Math.max(0, limit)
    if (this.enemies.length <= max) return 0
    const player = this._playerState()
    const distance = (enemy) => {
      const obj = enemy.getPhysicsObject?.()
      return Math.hypot((obj?.x ?? 0) - player.x, (obj?.y ?? 0) - player.y)
    }
    const sorted = [...this.enemies].sort((a, b) => distance(a) - distance(b))
    const removed = sorted.slice(max)
    const settle = !!opts.settle
    if (settle) this._suppressSplit = true
    try {
      for (const enemy of removed) {
        this.enemies = this.enemies.filter((e) => e !== enemy)
        this._summoned = this._summoned.filter((e) => e !== enemy)
        if (settle) {
          try {
            enemy.defeat?.()
          } catch {
            // The node may already be gone; trimming is best effort.
          }
          continue
        }
        try {
          enemy.removeSelf?.()
        } catch {
          // The node may already be gone; trimming is best effort.
        }
      }
    } finally {
      this._suppressSplit = false
    }
    return removed.length
  }

  /**
   * Every orb on the field flies to the player (the boss arrival).
   *
   * The experience is settled at once - the last supply of the quiet phase
   * must not be lost - and the orb still flies home and leaves the field
   * when it gets there (prd.md 9.1).
   */
  _flyOrbsToPlayer() {
    for (const orb of this.sceneTree?.findByTag?.('xp_orb') || []) {
      orb?.settleExperience?.()
      // The orbs of the last supply fly fast: they have to be settled right
      // away, not after a slow flight across the arena (prd.md 9.1).
      orb?.forceHoming?.(true)
    }
  }

  _clearEnemies() {
    for (const enemy of [...this.enemies]) {
      try {
        enemy.removeSelf?.()
      } catch {
        // best effort
      }
    }
    this.enemies = []
    this._summoned = []
    for (const projectile of [...this.projectiles]) {
      try {
        projectile.removeSelf?.()
      } catch {
        // best effort
      }
    }
    this.projectiles = []
    for (const hazard of [...this.hazards]) {
      try {
        hazard.removeSelf?.()
      } catch {
        // best effort
      }
    }
    this.hazards = []
    if (this.bossNode) {
      try {
        this.bossNode.removeSelf?.()
      } catch {
        // best effort
      }
      this.bossNode = null
    }
  }

  /** Display labels per enemy type (used by the "new enemy" hint). */
  enemyLabels() {
    const labels = {}
    for (const [type, proto] of Object.entries(this.enemiesCfg?.enemies || {})) {
      labels[type] = proto.label || type
    }
    return labels
  }

  bossState() {
    const cfg = this.cfg.boss || {}
    const boss = this.bossNode
    const alive = !!boss && !boss.dead
    return {
      alive,
      hp: boss ? boss.hp : 0,
      maxHp: boss ? boss.maxHp : cfg.hp ?? 0,
      phase: boss ? boss.phase : 0,
      phaseName: boss ? (boss.phaseNames?.[String(boss.phase)] || '') : '',
      state: boss ? boss.state : '',
      invulnerable: boss ? !!boss.invulnerable : false,
      invulnRemaining: boss ? boss.invulnRemaining : 0,
      stormUsed: boss ? !!boss.stormUsed : false,
      safeZone: boss?.safeZone ? { ...boss.safeZone } : null,
      lastAttack: boss ? boss.lastAttack : '',
      statuses: boss ? { ...(boss.statuses || {}) } : {},
      bossElapsedSeconds: this.bossElapsed,
      berserkStacks: boss ? boss.berserkStacks : 0,
      berserkCount: boss ? boss.berserkCount : 0,
      berserkPhaseFloor: boss ? boss.berserkPhaseFloor : 0,
      summonRefusedCount: boss ? boss.summonRefusedCount : 0,
      summonQuota: boss ? boss.summonQuota : this.minionCap,
      nextBerserkIn: boss
        ? boss.nextBerserkIn
        : this.cfg.berserk?.intervals?.[0] ?? 60,
    }
  }

  _onEnemyDied(data) {
    const enemy = data?.enemy || data?.source
    if (!enemy) return
    this.enemies = this.enemies.filter((e) => e !== enemy)
    this._summoned = this._summoned.filter((e) => e !== enemy)
    try {
      this.onEnemyDeath?.(enemy)
    } catch (err) {
      console.error('WaveDirector: enemy death hook failed', err)
    }
    // The split happens after the corpse left the roster, so the dead parent
    // frees its own slot (Edge 4 / 5).
    this._splitFrom(enemy)
    try {
      enemy.removeSelf?.()
    } catch {
      // best effort
    }
  }

  /**
   * Split a dead monster into its children. All or nothing: when the roster
   * has no room for the whole brood, no child appears at all (Edge 4).
   */
  _splitFrom(enemy) {
    // While the field is cleared at the boss' arrival no child may appear:
    // the field has to end up with at most the residual limit.
    if (this._suppressSplit) return
    const plan = enemy.splitPlan?.()
    if (!plan || !(plan.count > 0)) return
    const room = this.effectiveCap - this.ordinaryCount
    if (room < plan.count) return
    const obj = enemy.getPhysicsObject?.()
    const x = obj?.x ?? 0
    const y = obj?.y ?? 0
    const offset = plan.count > 1 ? 18 : 0
    for (let i = 0; i < plan.count; i++) {
      const angle = (Math.PI * 2 * i) / plan.count
      this.spawnMinion(
        plan.type,
        x + Math.cos(angle) * offset,
        y + Math.sin(angle) * offset,
        'split',
      )
    }
  }
}
