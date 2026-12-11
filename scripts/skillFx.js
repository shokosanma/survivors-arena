/**
 * The skill side presentation channel.
 *
 * This is the ONLY file in the project that may read the quality tier. Every
 * value it returns is a *presentation* value (particle counts, trail length,
 * glow width); none of them ever reaches a damage, cooldown, hit radius,
 * duration or mark calculation. The judgement layer must stay identical on
 * every tier (Edge 17 / Lead D4).
 *
 * Static boundary: `grep -rnE "quality|QualityManager|qualityTier" scripts/`
 * must only hit this file.
 */

/** The presentation params of the current tier (never a judgement value). */
export function fxParams(node) {
  const manager = node?.sceneTree?.nodes?.get('quality_manager')
  const params = manager?.params || null
  return {
    particleScale: params?.particleScale ?? 1,
    glowScale: params?.glowScale ?? 1,
  }
}

/** Scale a particle count for the current tier (at least one particle). */
export function particleCount(node, base) {
  const count = Math.round((Number(base) || 0) * fxParams(node).particleScale)
  return Math.max(1, count)
}

/** Scale a glow / line width for the current tier. */
export function glowWidth(node, base) {
  const width = (Number(base) || 0) * fxParams(node).glowScale
  return Math.max(1, width)
}

/** Scale a trail length (in world px) for the current tier. */
export function trailLength(node, base) {
  const length = (Number(base) || 0) * fxParams(node).glowScale
  return Math.max(0, length)
}
