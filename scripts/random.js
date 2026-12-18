/**
 * Shared seeded PRNG (mulberry32).
 *
 * Every piece of combat randomness — crits, card draws, spawn jitter, the
 * scavenging-intuition drop roll — draws from this one stream, so a run is
 * reproducible for a fixed seed (plan D21).
 */

export function mulberry32(seed) {
  let t = seed >>> 0
  return function next() {
    t = (t + 0x6d2b79f5) >>> 0
    let r = Math.imul(t ^ (t >>> 15), 1 | t)
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296
  }
}

let stream = mulberry32(1)

// A second, independent stream.
//
// The health drop roll has its own stream on purpose: the shared one is
// reproducible for a fixed seed (plan D21) and the card pool draws from it.
// A new roll in the middle of a fight would shift every card that follows,
// so a feature that only decides "does a green orb appear" must not touch
// the stream that decides the build.
let sideStream = mulberry32(2)

/** Reseed the shared stream (called once when a run starts). */
export function seedRandom(seed) {
  stream = mulberry32(Number(seed) || 1)
  return stream
}

/** Reseed the side stream (called once when a run starts). */
export function seedSideRandom(seed) {
  sideStream = mulberry32((Number(seed) || 1) ^ 0x9e3779b9)
  return sideStream
}

/** Draw the next value in [0, 1) from the shared stream. */
export function random() {
  return stream()
}

/** Draw the next value in [0, 1) from the side stream. */
export function sideRandom() {
  return sideStream()
}
