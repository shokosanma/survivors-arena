/**
 * Enemy AI behaviours.
 *
 * Ordinary JavaScript helpers (not Nodes): every behaviour is a pure function
 * that drives one enemy node through the shared state machine
 * (state / stateTimer / facing / _flags).
 *
 * The charger keeps the state machine it already had; the seven monsters of
 * this task each own their own state names (plan 3.1 - 3.7). All of them
 * share the steering base in scripts/enemySteering.js, so the obstacle
 * whiskers, the stuck detector and the separation force exist exactly once.
 */
import {
  enemyPosition,
  playerPosition,
  stopEnemy,
  steerToward,
  steerAway,
  isBlockedAhead,
  inFan,
} from './enemySteering.js'
import { random } from './random.js'

const DEG = Math.PI / 180
const EPS = 1e-3

/** Behaviour registry keyed by `behavior` in config/enemies.json. */
const BEHAVIORS = {
  charger: chargerBehavior,
  circler: circlerBehavior,
  slinger: slingerBehavior,
  bladder: bladderBehavior,
  splitter: splitterBehavior,
  sneak: sneakBehavior,
  summoner: summonerBehavior,
  shieldbearer: shieldbearerBehavior,
  approach: approachBehavior,
}

export function getBehavior(name) {
  return BEHAVIORS[name] || approachBehavior
}

// === shared helpers ===

function stop(enemy) {
  stopEnemy(enemy)
}

/** Switch the state and arm its timer. */
function go(enemy, state, timer = 0) {
  enemy.setState(state, timer)
}

/** Run the entry work of a state exactly once. */
function onEnter(enemy, fn) {
  if (enemy._flags.entered) return false
  enemy._flags.entered = true
  fn()
  return true
}

/** Break a deadlock: drop the monster back into its initial state. */
function resetTo(enemy, state = 'approach') {
  enemy.state = state
  enemy.stateTimer = 0
  enemy._flags.entered = false
}

/**
 * Make sure the monster is in one of the states of its own machine. The base
 * class starts every monster in "approach", so a behaviour with a different
 * initial state moves it on the first tick.
 */
function normalizeState(enemy, states, initial) {
  if (states.includes(enemy.state)) return
  go(enemy, initial)
}

/** The angle of the enemy around the player (the orbit angle). */
function orbitAngle(enemy, here, target) {
  if (typeof enemy._orbitAngle !== 'number') {
    enemy._orbitAngle = Math.atan2(here.y - target.y, here.x - target.x)
  }
  return enemy._orbitAngle
}

/** The arena bounds, used to clamp a predicted landing point. */
function arenaBounds(enemy) {
  const cfg = enemy.sceneTree?.nodes?.get('game_manager')?.arenaCfg
  if (!cfg) return null
  return { width: cfg.width, height: cfg.height }
}

// === behaviours ===

/**
 * Charger (冲刺兽) — straight approach, then a locked dash and a stun.
 * approach -> windup (0.7s, direction locked) -> dash (320px) -> stun (1.2s)
 * on wall impact or on hitting the player.
 */
export function chargerBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const body = enemy.body
  if (!body) return

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy)

  switch (enemy.state) {
    case 'windup': {
      stop(enemy)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) {
        enemy._dashStart = { x: here.x, y: here.y }
        enemy._dashSpeed = proto.dashDistance / Math.max(0.01, proto.dashDuration || 0.4)
        go(enemy, 'dash')
      }
      return
    }

    case 'dash': {
      const dir = enemy._dashDir || { x: 0, y: 1 }
      // The body points where it is going: the dash reads its direction off
      // the sprite, not off an idle facing vector.
      enemy.setFacing(dir.x, dir.y)
      // Look ahead before moving: a dash covers 13px per frame, so the body
      // would already be inside a pillar when Phaser reports `blocked`
      // (Edge 21: the dash must never end up inside an obstacle).
      const lookahead = enemy._dashSpeed * ctx.dt + (enemy.colliderRadius ?? 12)
      if (isBlockedAhead(enemy, dir.x, dir.y, lookahead)) {
        stop(enemy)
        go(enemy, 'stun')
        enemy.stateTimer = proto.stunSeconds ?? 1.2
        return
      }
      body.setVelocity(dir.x * enemy._dashSpeed, dir.y * enemy._dashSpeed)

      const now = enemyPosition(enemy)
      const travelled = Math.hypot(now.x - enemy._dashStart.x, now.y - enemy._dashStart.y)
      const blocked = body.blocked || {}
      const hitWall = blocked.left || blocked.right || blocked.up || blocked.down
      const hitPlayer = dist <= enemy.contactReach

      if (hitPlayer || hitWall || travelled >= proto.dashDistance) {
        stop(enemy)
        go(enemy, 'stun')
        enemy.stateTimer = proto.stunSeconds ?? 1.2
      }
      return
    }

    case 'stun': {
      onEnter(enemy, () => {
        // The stunned charger is the free window of the fight: it must not
        // touch the player while it cannot move (Edge 21).
        enemy.contactDamageEnabled = false
      })
      stop(enemy)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'approach')
      return
    }

    case 'approach':
    default: {
      onEnter(enemy, () => {
        enemy.contactDamageEnabled = true
      })
      const trigger = proto.triggerDistance ?? 220
      if (dist <= trigger) {
        const len = dist || 1
        const dir = { x: dx / len, y: dy / len }
        // The dash needs a clear line. A charger that charges into the
        // altar only stuns itself, and a player who stands behind the altar
        // would never be reached: the dash hits the stone before the
        // monster arrives. When the line is blocked the charger keeps
        // walking (the steering walks it around the obstacle) and charges
        // as soon as the path is free.
        const dashReach = Math.min(proto.dashDistance ?? 320, dist)
        if (!isBlockedAhead(enemy, dir.x, dir.y, dashReach)) {
          enemy._dashDir = dir
          // The wind-up locks the direction. The sand line has to be a
          // readable promise ("step out of its line"), so the facing stops
          // following the player from here on.
          enemy.setFacing(dir.x, dir.y)
          stop(enemy)
          go(enemy, 'windup')
          enemy.stateTimer = proto.windupSeconds ?? 0.7
          return
        }
      }
      // The shared steering base, not a straight line: the arena has an
      // altar and six pillars around the spawn point, and a charger that
      // only walks straight presses into them forever and never reaches
      // the player (the whiskers walk it around, the stuck detector frees
      // it when even that fails).
      steerToward(enemy, target.x, target.y, {
        speed: proto.speed ?? 0,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'approach'),
      })
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      return
    }
  }
}

/**
 * Circler (环游者) — orbits the player on a radius and cuts with a tangent
 * slash. approach -> orbit -> slashWindup (0.5s) -> slash -> recover.
 *
 * The player cutting radially inward pushes the circler into `reacquire`: it
 * only corrects the radius back and cannot attack while it does (Q10).
 */
export function circlerBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const orbitRadius = proto.orbitRadius ?? 140
  const angularSpeed = proto.orbitAngularSpeed ?? 0.9
  const tolerance = proto.radiusTolerance ?? 30
  const arcPerSlash = proto.arcPerSlashDeg ?? 100
  const slashRange = proto.slashRange ?? 160
  const halfAngle = (proto.slashHalfAngleDeg ?? 70) * DEG
  const slashDamage = proto.slashDamage ?? 6
  const windup = proto.slashWindupSeconds ?? 0.5
  const recover = proto.slashRecoverSeconds ?? 0.4
  const aggroRange = proto.aggroRange ?? 400
  const reacquireSeconds = proto.reacquireSeconds ?? 0.4
  const speed = proto.speed ?? 90

  normalizeState(enemy, ['approach', 'orbit', 'reacquire', 'slashWindup', 'slash', 'recover'], 'approach')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'orbit': {
      const angle = orbitAngle(enemy, here, target)
      enemy._orbitAngle = angle + angularSpeed * ctx.dt
      const point = {
        x: target.x + Math.cos(enemy._orbitAngle) * orbitRadius,
        y: target.y + Math.sin(enemy._orbitAngle) * orbitRadius,
      }
      steerToward(enemy, point.x, point.y, { speed, dt: ctx.dt, onUnstick: (e) => resetTo(e, 'approach') })
      enemy.turnFacingToward(point.x, point.y, ctx.dt)

      // Radial error: the player cutting inward buys an output window.
      // While the radius is off, the cut charge is dropped: a circler that
      // already built up its arc must not be allowed to cut the player who
      // just broke the orbit (Q10). The cut has to be rebuilt from scratch.
      if (Math.abs(dist - orbitRadius) > tolerance) {
        enemy._radialTimer = (enemy._radialTimer ?? 0) + ctx.dt
        enemy._arcAccum = 0
        if (enemy._radialTimer >= reacquireSeconds) {
          enemy._radialTimer = 0
          go(enemy, 'reacquire')
          return
        }
      } else {
        enemy._radialTimer = 0
      }

      enemy._arcAccum = (enemy._arcAccum ?? 0) + (angularSpeed * ctx.dt * 180) / Math.PI
      if (enemy._arcAccum >= arcPerSlash && dist <= slashRange + 60) {
        enemy._arcAccum = 0
        go(enemy, 'slashWindup', windup)
      }
      return
    }

    case 'reacquire': {
      const angle = orbitAngle(enemy, here, target)
      const point = {
        x: target.x + Math.cos(angle) * orbitRadius,
        y: target.y + Math.sin(angle) * orbitRadius,
      }
      steerToward(enemy, point.x, point.y, { speed, dt: ctx.dt, onUnstick: (e) => resetTo(e, 'approach') })
      enemy.turnFacingToward(point.x, point.y, ctx.dt)
      if (Math.abs(dist - orbitRadius) <= tolerance) go(enemy, 'orbit')
      return
    }

    case 'slashWindup': {
      onEnter(enemy, () => {
        const angle = enemy._orbitAngle ?? 0
        // The slash follows the tangent of the orbit.
        enemy._slashFacing = { x: -Math.sin(angle), y: Math.cos(angle) }
      })
      stop(enemy)
      const facing = enemy._slashFacing || enemy.facing
      enemy.setFacing(facing.x, facing.y)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'slash')
      return
    }

    case 'slash': {
      onEnter(enemy, () => {
        enemy._flags.slashCount = (enemy._flags.slashCount ?? 0) + 1
        const facing = enemy._slashFacing || enemy.facing
        const playerObj = ctx.player?.getPhysicsObject?.()
        if (!playerObj) return
        if (!inFan(here.x, here.y, facing.x, facing.y, playerObj.x, playerObj.y, slashRange, halfAngle)) return
        playerObj && ctx.player.takeDamage?.(
          slashDamage,
          playerObj.x - here.x,
          playerObj.y - here.y,
          '环游者的斩击',
          { x: here.x, y: here.y },
        )
      })
      go(enemy, 'recover', recover)
      return
    }

    case 'recover': {
      const angle = orbitAngle(enemy, here, target)
      const point = {
        x: target.x + Math.cos(angle) * (orbitRadius + 30),
        y: target.y + Math.sin(angle) * (orbitRadius + 30),
      }
      steerToward(enemy, point.x, point.y, {
        speed: speed * 0.6,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'approach'),
      })
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'approach')
      return
    }

    case 'approach':
    default: {
      const angle = orbitAngle(enemy, here, target)
      const point = {
        x: target.x + Math.cos(angle) * orbitRadius,
        y: target.y + Math.sin(angle) * orbitRadius,
      }
      steerToward(enemy, point.x, point.y, { speed, dt: ctx.dt, onUnstick: (e) => resetTo(e, 'approach') })
      enemy.turnFacingToward(point.x, point.y, ctx.dt)
      if (dist <= aggroRange) go(enemy, 'orbit')
      return
    }
  }
}

/**
 * Slinger (投石手) — keeps its distance and lobs a rock on a parabola.
 * keepRange -> turn (0.4s) -> aim (0.6s, the rock leaves and the warning
 * circle appears together) -> recover.
 */
export function slingerBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const keepMin = proto.keepDistanceMin ?? 260
  const keepMax = proto.keepDistanceMax ?? 340
  const throwInterval = proto.throwIntervalSeconds ?? 2.5
  const turnDelay = proto.turnDelaySeconds ?? 0.4
  const warning = proto.warningSeconds ?? 0.6
  const flight = proto.rockFlightSeconds ?? 0.6
  const damage = proto.rockDamage ?? 10
  const impactRadius = proto.rockImpactRadius ?? 28
  const apex = proto.rockApexHeight ?? 90
  const strafe = proto.strafeFactor ?? 0.6
  const speed = proto.speed ?? 80

  normalizeState(enemy, ['keepRange', 'turn', 'aim', 'recover'], 'keepRange')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'turn': {
      stop(enemy)
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'aim', warning)
      return
    }

    case 'aim': {
      onEnter(enemy, () => {
        launchRock(enemy, ctx, { flight, damage, impactRadius, apex })
      })
      stop(enemy)
      enemy.turnFacingToward(enemy._rockTarget?.x ?? target.x, enemy._rockTarget?.y ?? target.y, ctx.dt)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'recover', 0.3)
      return
    }

    case 'recover': {
      stop(enemy)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'keepRange')
      return
    }

    case 'keepRange':
    default: {
      onEnter(enemy, () => {
        enemy._throwTimer = throwInterval
        enemy._strafeSign = random() < 0.5 ? 1 : -1
      })
      let point = null
      let moveSpeed = speed
      if (dist > keepMax) {
        point = target
      } else if (dist < keepMin) {
        point = { x: here.x + (here.x - target.x), y: here.y + (here.y - target.y) }
      } else {
        const sign = enemy._strafeSign ?? 1
        point = { x: here.x + (-dy / dist) * 120 * sign, y: here.y + (dx / dist) * 120 * sign }
        moveSpeed = speed * strafe
      }
      steerToward(enemy, point.x, point.y, {
        speed: moveSpeed,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'keepRange'),
      })
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      enemy._throwTimer = (enemy._throwTimer ?? throwInterval) - ctx.dt
      if (enemy._throwTimer <= 0) go(enemy, 'turn', turnDelay)
      return
    }
  }
}

/** Throw a rock at the predicted player position (Q13). */
function launchRock(enemy, ctx, opts) {
  const player = ctx.player
  const playerObj = player?.getPhysicsObject?.()
  const here = enemyPosition(enemy)
  const velocity = playerObj?.body?.velocity
  let targetX = (playerObj?.x ?? here.x) + (velocity?.x ?? 0) * opts.flight
  let targetY = (playerObj?.y ?? here.y) + (velocity?.y ?? 0) * opts.flight
  const bounds = arenaBounds(enemy)
  if (bounds) {
    targetX = Math.max(0, Math.min(bounds.width, targetX))
    targetY = Math.max(0, Math.min(bounds.height, targetY))
  }
  enemy._rockTarget = { x: targetX, y: targetY }
  const director = enemy.sceneTree?.nodes?.get('wave_director')
  director?.spawnProjectile?.({
    x: here.x,
    y: here.y,
    startX: here.x,
    startY: here.y,
    targetX,
    targetY,
    flightSeconds: opts.flight,
    damage: opts.damage,
    impactRadius: opts.impactRadius,
    apexHeight: opts.apex,
    damageSource: '投石手的石弹',
  })
}

/**
 * Bladder (爆囊) — walks in, lights the fuse and explodes.
 * approach -> fuse (0.35s) -> explode.
 *
 * A bladder killed from a distance never explodes: the death flag stops the
 * behaviour before the fuse can finish (Edge 6).
 */
export function bladderBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const fuseRadius = proto.fuseRadius ?? 60
  const explodeRadius = proto.explodeRadius ?? 90
  const explodeDamage = proto.explodeDamage ?? 14
  const fuseSeconds = proto.fuseSeconds ?? 0.35
  const speed = proto.speed ?? 70

  normalizeState(enemy, ['approach', 'fuse', 'explode'], 'approach')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'fuse': {
      onEnter(enemy, () => {
        enemy._flags.fuseLit = true
      })
      stop(enemy)
      const progress = 1 - Math.max(0, enemy.stateTimer) / Math.max(0.01, fuseSeconds)
      enemy.setVisualScale(1 + 0.6 * progress)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'explode')
      return
    }

    case 'explode': {
      onEnter(enemy, () => {
        enemy._flags.exploded = true
        const player = ctx.player
        const playerObj = player?.getPhysicsObject?.()
        if (playerObj) {
          const pdx = playerObj.x - here.x
          const pdy = playerObj.y - here.y
          if (Math.hypot(pdx, pdy) <= explodeRadius) {
            player.takeDamage?.(explodeDamage, pdx, pdy, '爆囊的自爆', { x: here.x, y: here.y })
          }
        }
        enemy._despawn()
      })
      return
    }

    case 'approach':
    default: {
      steerToward(enemy, target.x, target.y, {
        speed,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'approach'),
      })
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      if (dist <= fuseRadius) go(enemy, 'fuse', fuseSeconds)
      return
    }
  }
}

/**
 * Splitter (分裂体) — a slow straight push. The split itself happens in the
 * wave director when the monster dies (the director owns the roster and the
 * on-screen cap).
 */
export function splitterBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const speed = proto.speed ?? 60

  normalizeState(enemy, ['approach'], 'approach')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)

  steerToward(enemy, target.x, target.y, {
    speed,
    dt: ctx.dt,
    onUnstick: (e) => resetTo(e, 'approach'),
  })
  enemy.turnFacingToward(target.x, target.y, ctx.dt)
  if (enemy.state !== 'approach') go(enemy, 'approach')
}

/**
 * Sneak (隐匿者) — drifts at range, turns invisible and closes in, then blinks
 * next to the player.
 * wander -> stalk -> blink -> cooldown (1s, no contact damage).
 */
export function sneakBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const aggroRange = proto.aggroRange ?? 300
  const wanderMin = proto.wanderMin ?? 240
  const wanderMax = proto.wanderMax ?? 320
  const stalkSpeed = proto.stalkSpeed ?? 190
  const blinkRange = proto.blinkRange ?? 40
  const blinkDamage = proto.blinkDamage ?? 12
  const cooldown = proto.blinkCooldownSeconds ?? 1.0
  const alphaNormal = proto.alphaNormal ?? 0.55
  const alphaHidden = proto.alphaHidden ?? 0.18
  const outlineAlpha = proto.outlineAlpha ?? 0.4
  const outlineRadius = proto.outlineRadius ?? 14
  const speed = proto.speed ?? 140

  normalizeState(enemy, ['wander', 'stalk', 'blink', 'cooldown'], 'wander')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'stalk': {
      onEnter(enemy, () => {
        enemy.setStealth(true, { alpha: alphaHidden, outlineRadius, outlineAlpha })
      })
      steerToward(enemy, target.x, target.y, {
        speed: stalkSpeed,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'wander'),
      })
      if (dist <= blinkRange) {
        go(enemy, 'blink')
        return
      }
      if (dist > 400) go(enemy, 'wander')
      return
    }

    case 'blink': {
      onEnter(enemy, () => {
        const player = ctx.player
        const playerObj = player?.getPhysicsObject?.()
        if (playerObj) {
          const bdx = here.x - playerObj.x
          const bdy = here.y - playerObj.y
          const length = Math.hypot(bdx, bdy) || 1
          enemy.body?.reset?.(
            playerObj.x + (bdx / length) * 22,
            playerObj.y + (bdy / length) * 22,
          )
          player.takeDamage?.(blinkDamage, bdx, bdy, '隐匿者的闪现', { x: here.x, y: here.y })
        }
        enemy._flags.blinkCount = (enemy._flags.blinkCount ?? 0) + 1
      })
      go(enemy, 'cooldown', cooldown)
      return
    }

    case 'cooldown': {
      onEnter(enemy, () => {
        enemy.contactDamageEnabled = false
      })
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'wander')
      return
    }

    case 'wander':
    default: {
      onEnter(enemy, () => {
        enemy.contactDamageEnabled = true
        enemy.setStealth(false, { alpha: alphaNormal })
        enemy._wanderAngle = random() * Math.PI * 2
        enemy._wanderTimer = 1.2
      })
      if (dist <= aggroRange) {
        go(enemy, 'stalk')
        return
      }
      enemy._wanderTimer = (enemy._wanderTimer ?? 1.2) - ctx.dt
      if (enemy._wanderTimer <= 0) {
        enemy._wanderTimer = 1.2
        enemy._wanderAngle = (enemy._wanderAngle ?? 0) + (random() - 0.5) * Math.PI
      }
      let point = null
      let moveSpeed = speed
      if (dist > wanderMax) {
        point = target
      } else if (dist < wanderMin) {
        point = { x: here.x + (here.x - target.x), y: here.y + (here.y - target.y) }
      } else {
        const angle = enemy._wanderAngle ?? 0
        point = { x: here.x + Math.cos(angle) * 120, y: here.y + Math.sin(angle) * 120 }
        moveSpeed = speed * 0.6
      }
      steerToward(enemy, point.x, point.y, {
        speed: moveSpeed,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'wander'),
      })
      return
    }
  }
}

/**
 * Summoner (召魂者) — keeps its distance and calls in two charger whelps
 * behind a one second light column (plan 3.6).
 * keepAway -> cast (1s) -> keepAway.
 */
export function summonerBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const keepDistance = proto.keepDistance ?? 400
  const retreatDistance = proto.retreatDistance ?? 460
  const summonInterval = proto.summonIntervalSeconds ?? 4
  const summonCount = proto.summonCount ?? 2
  const summonType = proto.summonType || 'charger_whelp'
  const castSeconds = proto.castSeconds ?? 1.0
  const summonRadius = proto.summonRadius ?? 70
  const speed = proto.speed ?? 70

  normalizeState(enemy, ['keepAway', 'cast'], 'keepAway')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'cast': {
      onEnter(enemy, () => {
        const points = summonPoints(enemy, summonRadius, summonCount)
        enemy._castPoints = points
        enemy._castMarks = points.map((point) => drawSummonMark(enemy, point))
      })
      stop(enemy)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) {
        const director = enemy.sceneTree?.nodes?.get('wave_director')
        for (const point of enemy._castPoints || []) {
          // The director owns the roster: a rejected summon (the run is over,
          // the cap is reached) simply produces nothing (Edge 10).
          // The whelps of the summoner are ordinary monsters: they count
          // against the on-screen cap of the field. The independent budget
          // belongs to the minions of the boss alone (PRD 4.2).
          director?.spawnMinion?.(summonType, point.x, point.y, 'whelp')
        }
        for (const mark of enemy._castMarks || []) mark?.destroy?.()
        enemy._castMarks = []
        enemy._flags.castCount = (enemy._flags.castCount ?? 0) + 1
        go(enemy, 'keepAway')
      }
      return
    }

    case 'keepAway':
    default: {
      onEnter(enemy, () => {
        enemy._summonTimer = summonInterval
      })
      if (dist < keepDistance) {
        steerAway(enemy, target.x, target.y, {
          speed,
          dt: ctx.dt,
          onUnstick: (e) => resetTo(e, 'keepAway'),
        })
      } else if (dist > retreatDistance) {
        steerToward(enemy, target.x, target.y, {
          speed,
          dt: ctx.dt,
          onUnstick: (e) => resetTo(e, 'keepAway'),
        })
      } else {
        const angle = (enemy._orbitAngle ??= random() * Math.PI * 2) + ctx.dt * 0.4
        enemy._orbitAngle = angle
        steerToward(enemy, here.x + Math.cos(angle) * 120, here.y + Math.sin(angle) * 120, {
          speed: speed * 0.5,
          dt: ctx.dt,
          onUnstick: (e) => resetTo(e, 'keepAway'),
        })
      }
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      enemy._summonTimer = (enemy._summonTimer ?? summonInterval) - ctx.dt
      if (enemy._summonTimer <= 0) go(enemy, 'cast', castSeconds)
      return
    }
  }
}

/** Pick walkable summoning points around the summoner. */
function summonPoints(enemy, radius, count) {
  const arena = enemy.sceneTree?.nodes?.get('arena_builder')
  const here = enemyPosition(enemy)
  const points = []
  for (let i = 0; i < count; i++) {
    const base = (Math.PI * 2 * i) / count
    let picked = null
    for (let step = 0; step < 12 && !picked; step++) {
      const angle = base + (step * Math.PI * 2) / 12
      const x = here.x + Math.cos(angle) * radius
      const y = here.y + Math.sin(angle) * radius
      if (!arena?.isBlockedAt?.(x, y, enemy.colliderRadius ?? 12)) picked = { x, y }
    }
    points.push(picked || { x: here.x, y: here.y })
  }
  return points
}

/** The light column that announces a summoning. */
function drawSummonMark(enemy, point) {
  const scene = enemy.scene
  if (!scene) return null
  const mark = scene.add.circle(point.x, point.y, 26, 0x6fd8e8, 0.18)
  mark.setStrokeStyle(2, 0x9fd8e8, 0.9)
  mark.setDepth(2)
  return mark
}

/**
 * Shieldbearer (盾卫) — advances slowly, turns at 60 degrees per second and
 * sweeps a long pole.
 * advance -> sweepWindup (0.8s, the facing is locked) -> sweep ->
 * sweepRecover (0.9s).
 *
 * The front immunity lives in Enemy.takeDamage: it is judged from the damage
 * source direction, per target.
 */
export function shieldbearerBehavior(enemy, ctx) {
  const proto = enemy.proto || {}
  const sweepRange = proto.sweepRange ?? 200
  const halfAngle = (proto.sweepHalfAngleDeg ?? 90) * DEG
  const sweepDamage = proto.sweepDamage ?? 12
  const windup = proto.sweepWindupSeconds ?? 0.8
  const recover = proto.sweepRecoverSeconds ?? 0.9
  const trigger = proto.sweepTriggerDistance ?? 160
  const speed = proto.speed ?? 65

  normalizeState(enemy, ['advance', 'sweepWindup', 'sweep', 'sweepRecover'], 'advance')

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || EPS

  switch (enemy.state) {
    case 'sweepWindup': {
      onEnter(enemy, () => {
        // The facing is locked for the whole windup.
        enemy._sweepFacing = { x: enemy.facing.x, y: enemy.facing.y }
      })
      stop(enemy)
      const facing = enemy._sweepFacing || enemy.facing
      enemy.setFacing(facing.x, facing.y)
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'sweep')
      return
    }

    case 'sweep': {
      onEnter(enemy, () => {
        enemy._flags.sweepCount = (enemy._flags.sweepCount ?? 0) + 1
        const facing = enemy._sweepFacing || enemy.facing
        const playerObj = ctx.player?.getPhysicsObject?.()
        if (!playerObj) return
        if (!inFan(here.x, here.y, facing.x, facing.y, playerObj.x, playerObj.y, sweepRange, halfAngle)) return
        ctx.player.takeDamage?.(
          sweepDamage,
          playerObj.x - here.x,
          playerObj.y - here.y,
          '盾卫的横扫',
          { x: here.x, y: here.y },
        )
      })
      go(enemy, 'sweepRecover', recover)
      return
    }

    case 'sweepRecover': {
      const angle = Math.atan2(here.y - target.y, here.x - target.x)
      const point = {
        x: here.x + Math.cos(angle) * 24,
        y: here.y + Math.sin(angle) * 24,
      }
      steerToward(enemy, point.x, point.y, {
        speed: speed * 0.6,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'advance'),
      })
      enemy.stateTimer -= ctx.dt
      if (enemy.stateTimer <= 0) go(enemy, 'advance')
      return
    }

    case 'advance':
    default: {
      steerToward(enemy, target.x, target.y, {
        speed,
        dt: ctx.dt,
        onUnstick: (e) => resetTo(e, 'advance'),
      })
      // The facing follows the player slowly: that is what makes it possible
      // to circle around the shield (Q4).
      enemy.turnFacingToward(target.x, target.y, ctx.dt)
      if (dist <= trigger) go(enemy, 'sweepWindup', windup)
      return
    }
  }
}

/**
 * Placeholder AI shared by the enemies without a dedicated behaviour: a
 * straight approach plus a light avoidance nudge when the body is grinding
 * against an obstacle.
 */
export function approachBehavior(enemy, ctx) {
  const body = enemy.body
  if (!body) return

  const here = enemyPosition(enemy)
  const target = playerPosition(ctx)
  const dx = target.x - here.x
  const dy = target.y - here.y
  const dist = Math.hypot(dx, dy) || 1

  let vx = dx / dist
  let vy = dy / dist

  const blocked = body.blocked || {}
  if (blocked.left || blocked.right || blocked.up || blocked.down) {
    // Slide along the obstacle instead of grinding into it.
    const side = { x: -vy, y: vx }
    vx = vx * 0.4 + side.x * 0.9
    vy = vy * 0.4 + side.y * 0.9
  }

  const len = Math.hypot(vx, vy) || 1
  body.setVelocity((vx / len) * (enemy.speed ?? 0), (vy / len) * (enemy.speed ?? 0))
  if (enemy.state !== 'approach') go(enemy, 'approach')
}
