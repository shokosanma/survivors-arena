import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { detectPlatform } from './platform.js'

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
    this.active = true
    this._applyPhase()
  }

  /** Stop the director (run ended / returned to title). */
  stop() {
    this.active = false
    this.lastDespawn = null
    this._clearEnemies()
  }

  /** Effective on-screen cap: min(phase cap, platform cap). */
  get effectiveCap() {
    const row = this.timeline[this.phaseIndex]
    const phaseCap = row?.cap ?? 0
    return Math.max(0, Math.min(phaseCap, this.platformCap))
  }

  /** Live minions (the boss is counted separately). */
  get minionCount() {
    return this.enemies.length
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
   * @param {'split'|'summon'} [kind] which counter the spawn feeds
   * @returns {Promise|null} null when the spawn is refused
   */
  spawnMinion(type, x, y, kind = 'summon') {
    if (!this.active) return null
    const manager = this.sceneTree?.nodes?.get('game_manager')
    if (manager && manager.getSceneState?.() !== 'combat') return null
    const player = this.sceneTree?.nodes?.get('player')
    if (!player || player.state === 'DEAD') return null
    if (this.enemies.length >= this.effectiveCap) return null
    const tx = Number(x)
    const ty = Number(y)
    if (!Number.isFinite(tx) || !Number.isFinite(ty)) return null

    const promise = this._instantiateEnemy(type, tx, ty)
    this._pending.push(promise)
    promise.then((node) => {
      if (!node) return
      if (kind === 'split') this.splitCount += 1
      else this.summonCount += 1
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
      effectiveSpawnRate: (row?.spawnRate ?? 0) * (this.spawnRateScale ?? 1),
      cap: this.effectiveCap,
      phaseCap: row?.cap ?? 0,
      enemyCount: this.enemyCount,
      minionCount: this.minionCount,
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
      if (this.announcedTypes.includes(type)) continue
      this.announcedTypes.push(type)
      this.emit('new_enemy_announced', { type })
    }
  }

  _spawnInitial(row) {
    const count = row.initialCount || 0
    if (count <= 0) return
    const types = row.types && row.types.length ? row.types : ['charger']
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
    const rate = (row.spawnRate || 0) * this.spawnRateScale
    if (rate <= 0) {
      this.spawnAccumulator = 0
      return
    }
    const cap = this.effectiveCap
    if (this.minionCount >= cap) {
      // At the cap the director stops generating; it never queues a backlog.
      this.spawnAccumulator = 0
      return
    }
    this.spawnAccumulator += dt * rate
    let guard = 0
    while (this.spawnAccumulator >= 1 && this.minionCount < cap && guard < 8) {
      this.spawnAccumulator -= 1
      guard += 1
      const type = this._pickType(row.types || [])
      const point = this._pickSpawnPoint()
      if (!point) continue
      this._pending.push(this._instantiateEnemy(type, point.x, point.y))
      this._recordSpawn(point, type)
    }
    if (this.minionCount >= cap) this.spawnAccumulator = 0
  }

  _pickType(types) {
    if (!types || types.length === 0) return 'charger'
    const index = Math.floor(this._random() * types.length)
    return types[Math.min(index, types.length - 1)]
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
    const promise = this.instantiate('entities/enemy.node.json', { x, y, type })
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
    const promise = this.instantiate('entities/boss.node.json', { x: point.x, y: point.y })
      .then((node) => {
        this.sceneTree.register(node)
        this.bossNode = node
        // The audio layer switches to the boss track on this event.
        this.emit('boss_spawned', { boss: node })
        this._trimMinions(this.cfg.boss?.maxResidual ?? 10)
        return node
      })
      .catch((err) => {
        console.error('WaveDirector: boss spawn failed', err)
        return null
      })
    this._pending.push(promise)
  }

  /**
   * Remove excess minions without death drops (quiet phase and boss arrival).
   * @param {number} limit maximum number of minions to keep
   */
  _trimMinions(limit) {
    const max = Math.max(0, limit)
    if (this.enemies.length <= max) return
    const player = this._playerState()
    const distance = (enemy) => {
      const obj = enemy.getPhysicsObject?.()
      return Math.hypot((obj?.x ?? 0) - player.x, (obj?.y ?? 0) - player.y)
    }
    const sorted = [...this.enemies].sort((a, b) => distance(a) - distance(b))
    const removed = sorted.slice(max)
    for (const enemy of removed) {
      this.enemies = this.enemies.filter((e) => e !== enemy)
      try {
        enemy.removeSelf?.()
      } catch {
        // The node may already be gone; trimming is best effort.
      }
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
      nextBerserkIn: boss
        ? boss.nextBerserkIn
        : this.cfg.berserk?.intervals?.[0] ?? 60,
    }
  }

  _onEnemyDied(data) {
    const enemy = data?.enemy || data?.source
    if (!enemy) return
    this.enemies = this.enemies.filter((e) => e !== enemy)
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
    const plan = enemy.splitPlan?.()
    if (!plan || !(plan.count > 0)) return
    const room = this.effectiveCap - this.enemies.length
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
