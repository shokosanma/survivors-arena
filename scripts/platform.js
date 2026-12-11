/**
 * Shared platform detection (plan Q15).
 *
 * The platform only scales *how much* is on screen (the enemy cap, the skill
 * effect caps). It never enters a damage, cooldown or hit judgement, so the
 * single implementation lives here and every consumer reads the same answer.
 *
 * Three buckets:
 *   - `portraitDegraded`: the player chose the letterboxed 4:3 mode;
 *   - `mobile`: a coarse pointer or a touch screen;
 *   - `desktop`: everything else.
 */

/** The pointer query is cached: the answer cannot change within a session. */
let _coarseQuery = null
function coarsePointer() {
  if (_coarseQuery === null) {
    _coarseQuery = (typeof window !== 'undefined' && typeof window.matchMedia === 'function')
      ? window.matchMedia('(pointer: coarse)')
      : false
  }
  return !!_coarseQuery?.matches
}

/**
 * @param {object} [sceneTree] the scene tree (used for the orientation mode)
 * @returns {'mobile'|'desktop'|'portraitDegraded'}
 */
export function detectPlatform(sceneTree) {
  const touchPoints = typeof navigator !== 'undefined' ? navigator.maxTouchPoints || 0 : 0
  const mobile = coarsePointer() || touchPoints > 0
  const degraded = sceneTree?.nodes?.get('game_manager')?.orientationMode === 'portraitDegraded'
  return degraded ? 'portraitDegraded' : mobile ? 'mobile' : 'desktop'
}

/**
 * Read a per-platform table (for example the skill effect caps).
 * @param {object} table `{mobile: {...}, desktop: {...}, portraitDegraded: {...}}`
 * @param {string} platform
 * @param {object} fallback used when the platform bucket is missing
 */
export function platformValue(table, platform, fallback) {
  if (!table) return fallback
  const bucket = table[platform] ?? table.desktop
  if (!bucket) return fallback
  return bucket
}
