/**
 * The synergy matrix.
 *
 * A synergy only fires when *both* skills are unlocked and both reached the
 * level the synergy requires (Edge 14 / Edge 15). The check is lazy: it is
 * evaluated on every read, so an upgrade takes effect on the next hit without
 * a refresh hook.
 *
 * The table lives in config/skills.json:synergies; this file only decides
 * whether a row is live and hands out its value.
 */

export class SkillSynergy {
  /**
   * @param {Array<object>} defs the `synergies` block of config/skills.json
   */
  constructor(defs) {
    this.defs = Array.isArray(defs) ? defs : []
    this.build = null
  }

  /** The build node the levels are read from. */
  setBuild(build) {
    this.build = build
    return this
  }

  /** The level of a skill (0 when it is locked). */
  level(skillId) {
    return this.build?.skills?.[skillId] ?? 0
  }

  /** True when the synergy is live. */
  isActive(id) {
    const def = this.defs.find((row) => row.id === id)
    if (!def || def.enabled === false) return false
    return this.reasonFor(def) === null
  }

  /**
   * The value of a live synergy, or the fallback when it is not live.
   * @param {string} id
   * @param {number} [fallback]
   */
  bonus(id, fallback = 0) {
    const def = this.defs.find((row) => row.id === id)
    if (!def) return fallback
    if (!this.isActive(id)) return fallback
    return Number(def.value ?? fallback)
  }

  /** The ids of the live synergies, in configuration order. */
  active() {
    return this.defs.filter((row) => this.isActive(row.id)).map((row) => row.id)
  }

  /**
   * The synergies that are not live, with the reason: a skill is still
   * locked, or it is unlocked but below the required level.
   */
  inactive() {
    const out = []
    for (const row of this.defs) {
      const reason = this.reasonFor(row)
      if (reason) out.push({ id: row.id, reason })
    }
    return out
  }

  /**
   * Why a synergy does not fire, or null when it does.
   * @private
   */
  reasonFor(def) {
    if (!def || def.enabled === false) return 'disabled'
    for (const requirement of def.requires || []) {
      const level = this.level(requirement.skill)
      if (level <= 0) return 'locked'
      if (level < (requirement.level ?? 1)) return 'level'
    }
    return null
  }
}
