/**
 * A monotonic frame counter for the skill system.
 *
 * Two skill hits may not settle twice on the same enemy in the same frame
 * (Edge 9: the returning blade's outgoing and returning segments). The
 * counter is the only place that decides "is this the same frame", so the
 * rule lives in exactly one file.
 */

let frame = 0

/** Advance the counter (called once per frame by SkillSystem). */
export function tickClock() {
  frame += 1
  return frame
}

/** The current frame number. */
export function currentFrame() {
  return frame
}

/** Reset the counter (a new run starts from zero). */
export function resetClock() {
  frame = 0
}
