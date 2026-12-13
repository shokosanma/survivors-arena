/**
 * The texts of the settlement panel.
 *
 * Pure functions, no node state: the panel asks them for the strings it
 * shows, the tests ask the same strings.
 */

/** Seconds as `m:ss` (prd 6.2 (e)). */
export function formatClock(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0))
  const minutes = Math.floor(total / 60)
  const rest = total % 60
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

/**
 * The quality tier of the run.
 *
 * The player must see the tier that was really used; the 「自动」 setting is
 * named next to it (prd 6.2 (f)).
 * @param {string} tier the setting of the run ('auto' / 'high' / ...)
 * @param {string} effectiveTier the tier that was really used
 */
export function qualityLabel(tier, effectiveTier) {
  const labels = { high: '高', medium: '中', low: '低' }
  const used = effectiveTier || tier || ''
  // The quality manager resolves "auto" to "high" (QualityManager.js), so the
  // fallback is the same tier: a known Chinese label, never an english id.
  const label = labels[used] || labels.high
  return tier === 'auto' ? `${label}（自动）` : label
}

// The comment of a won run: it follows the strongest skill of the build.
const VICTORY_COMMENTS = {
  returning_blades: '你把回旋的刀留在了身后',
  chain_lightning: '你把雷藏进了骨头里',
  scorching_field: '你把自己变成了火',
  stinger_swarm: '你让整片沙漠追着你跑',
  frost_nova: '你把风暴留在了身后',
  blood_scythe: '你用一把血镰收割了黄昏',
}

// The fallback is a comment too, never a placeholder (prd 6.2 (d)).
export const FALLBACK_COMMENT = '你用最朴素的方式活到了最后'

/**
 * The comment of a won run (prd 6.2 (d)): always a sentence, never empty.
 * @param {{skills?: object}} stats the result statistics
 */
export function victoryComment(stats) {
  const skills = stats?.skills || {}
  let best = null
  let bestLevel = 0
  for (const [id, level] of Object.entries(skills)) {
    const value = Number(level) || 0
    if (value > bestLevel) {
      bestLevel = value
      best = id
    }
  }
  return VICTORY_COMMENTS[best] || FALLBACK_COMMENT
}

/** The cause of a death: the source the player was hit by (prd 6.2 (d)). */
export function deathCauseLabel(source) {
  const text = String(source || '').trim()
  return `死于 ${text || '未知来源'}`
}
