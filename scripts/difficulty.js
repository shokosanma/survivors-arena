/**
 * Difficulty and starter-skill resolution — pure helpers.
 *
 * The scaling of a run is calculated **once**, when the run starts, and then
 * injected into the director, the progression, the player and the boss. Nothing
 * in the gameplay path multiplies a number again and again, so the on-screen
 * caps never drift through floating point accumulation.
 *
 * The rules live in config/settings.json (the difficulty tiers and the starter
 * skill list) and in config/director.json (the fodder share per tier).
 */

/** The three difficulty tiers, in menu order. */
export const DIFFICULTY_TIERS = ['easy', 'normal', 'hard']

/** The world name of every tier (the card text uses these). */
export const TIER_LABELS = {
  easy: '行沙',
  normal: '拾荒',
  hard: '监工',
}

/** The six active skills a player may start with (the ids match config/skills.json). */
export const STARTER_SKILL_IDS = [
  'returning_blades',
  'chain_lightning',
  'scorching_field',
  'stinger_swarm',
  'frost_nova',
  'blood_scythe',
]

/** The Chinese name of every active skill (the settlement screen shows it). */
export const STARTER_SKILL_LABELS = {
  returning_blades: '回旋刃',
  chain_lightning: '链式闪电',
  scorching_field: '灼热领域',
  stinger_swarm: '追猎蜂群',
  frost_nova: '冰封新星',
  blood_scythe: '血镰',
}

/**
 * The four low threat fillers. They never announce themselves and never
 * occupy a slot in the "new enemy" learning beat.
 */
export const FODDER_TYPES = ['dust_wisp', 'shard', 'empty_jar', 'sand_husk']

/**
 * The enemy kinds the difficulty never touches: the boss and the children of
 * a splitter. Everything else (including the charger whelps) is an ordinary
 * monster and is scaled.
 */
export const UNSCALED_ENEMY_TYPES = new Set(['boss', 'splitter_child'])

function num(value, fallback) {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}

function capTable(value) {
  const table = value || {}
  return Object.freeze({
    mobile: num(table.mobile, 0),
    desktop: num(table.desktop, 0),
    portraitDegraded: num(table.portraitDegraded, 0),
  })
}

/**
 * The frozen scaling of one run.
 *
 * @param {object} settings config/settings.json
 * @param {object} directorCfg config/director.json
 * @param {string} tierId 'easy' | 'normal' | 'hard'
 * @returns {object} the scaling, frozen (the gameplay path never writes to it)
 */
export function resolveScaling(settings, directorCfg, tierId) {
  const block = settings?.difficulty || {}
  const tiers = block.tiers || {}
  const tier = tiers[tierId] ? tierId : (block.default || 'normal')
  const def = tiers[tier] || {}
  return Object.freeze({
    tier,
    label: def.label || TIER_LABELS[tier] || tier,
    desc: def.desc || '',
    enemyHpScale: num(def.enemyHpScale, 1),
    enemyDamageScale: num(def.enemyDamageScale, 1),
    playerDamageScale: num(def.playerDamageScale, 1),
    spawnRateScale: num(def.spawnRateScale, 1),
    enemyCap: capTable(def.enemyCap),
    bossOrdinaryCap: capTable(def.bossOrdinaryCap),
    bossMinionCap: capTable(def.bossMinionCap),
    bossHpScale: num(def.bossHpScale, 1),
    berserkIntervalSeconds: num(def.berserkIntervalSeconds, 45),
    xpScale: num(def.xpScale, 1),
    // The fodder share is the only difficulty value that lives in the
    // director config (the wave director owns the spawn mix).
    fodderShare: num(directorCfg?.fodderShare?.[tier], 0),
  })
}

/**
 * The starter skill of this run.
 *
 * A player who picked a skill gets exactly that one; the "random" option
 * draws from the six active skills with the **run seed** PRNG, so the same
 * seed always replays the same opener.
 *
 * @param {object} settings config/settings.json
 * @param {string} selection the player's choice ('random' or a skill id)
 * @param {function} rng the seeded PRNG (a function returning [0, 1))
 * @returns {string} the skill id of this run
 */
export function resolveStarterSkill(settings, selection, rng) {
  const block = settings?.starterSkill || {}
  const options = Array.isArray(block.options) ? block.options : ['random', ...STARTER_SKILL_IDS]
  const chosen = String(selection || block.default || 'random')
  if (chosen !== 'random' && options.includes(chosen)) return chosen
  const pool = options.filter((id) => id !== 'random' && STARTER_SKILL_IDS.includes(id))
  const list = pool.length ? pool : STARTER_SKILL_IDS
  const roll = typeof rng === 'function' ? Number(rng()) : 0
  const index = Math.floor(roll * list.length)
  return list[Math.max(0, Math.min(list.length - 1, index))]
}

/** The Chinese name of a difficulty tier. */
export function tierLabel(tierId) {
  return TIER_LABELS[tierId] || String(tierId || '')
}

/** The Chinese name of a starter skill. */
export function starterSkillLabel(skillId) {
  return STARTER_SKILL_LABELS[skillId] || String(skillId || '')
}
