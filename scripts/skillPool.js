/**
 * The skill effect pool and the on-screen caps (Lead D3 / Q13).
 *
 * Every skill effect is a pooled node: it is never removed from the tree, it
 * is deactivated (`enabled = false`, so it neither updates nor shows up in a
 * tag query) and reactivated with a new configuration later.
 *
 * The caps are per category and independent of the skill level: Lv5 only
 * reaches them sooner, it never breaks them. When the cap is reached the
 * *oldest* active instance is dropped and reused, so the instance count
 * never grows without bound (Edge 7).
 *
 * The caps stay below the GDD budget (150 moving / 300 desktop effects).
 */

const DEFAULT_LIMITS = { projectile: 120, zone: 60, total: 180 }

export class SkillPool {
  /**
   * @param {object} owner the node that instantiates the effects (SkillSystem)
   * @param {object} [limits] `{projectile, zone, total}`
   */
  constructor(owner, limits) {
    this.owner = owner
    this.limits = { ...DEFAULT_LIMITS }
    this.instances = []
    this._seq = 0
    this._pending = 0
    this.setLimits(limits)
  }

  /** Replace the caps (the debug hook uses this to squeeze the pool). */
  setLimits(limits) {
    const value = limits || {}
    for (const key of ['projectile', 'zone', 'total']) {
      const number = Number(value[key])
      if (Number.isFinite(number) && number >= 0) this.limits[key] = Math.floor(number)
    }
    return { ...this.limits }
  }

  /** The active instance counts per category. */
  counts() {
    let projectile = 0
    let zone = 0
    let total = 0
    for (const node of this.instances) {
      if (!node.active) continue
      total += 1
      if (node.skillCategory === 'projectile') projectile += 1
      else zone += 1
    }
    return { projectile, zone, total }
  }

  /** The number of instances the pool holds (active plus idle). */
  get size() {
    return this.instances.length
  }

  /**
   * Take an effect instance.
   *
   * An idle instance of the same template is reused first. Otherwise a new
   * one is instantiated, after making room: when the category or the total
   * cap is reached the oldest active instance is dropped first.
   *
   * @param {string} template the .node.json path
   * @param {'projectile'|'zone'} category
   * @param {object} config the effect configuration
   * @returns {Promise<object|null>}
   */
  async acquire(template, category, config) {
    if (!this.owner) return null
    const payload = { ...(config || {}), skillCategory: category, templateKey: template }

    const idle = this.instances.find((node) => !node.active && node.templateKey === template)
    if (idle) {
      idle.activate(payload)
      return idle
    }

    // The cap is reached: the oldest active instance of the same template is
    // dropped and reused, so the pool does not grow with every cast
    // (plan 7.1).
    const reused = this._makeRoom(category, template)
    if (reused) {
      reused.activate(payload)
      return reused
    }

    // The node references never enter the node configuration: the effect
    // keeps them as hidden (non enumerable) properties, so a runtime
    // snapshot can serialise the configuration of the node.
    const plain = { ...payload }
    for (const key of ['build', 'system', 'pool']) delete plain[key]

    this._pending += 1
    let node = null
    try {
      node = await this.owner.instantiate(template, plain)
    } catch (err) {
      console.error('SkillPool: instantiation failed', template, err)
      return null
    } finally {
      this._pending -= 1
    }
    if (!node) return null

    node.skillCategory = category
    node.templateKey = template
    node.poolSeq = ++this._seq
    node.active = false
    this.instances.push(node)
    // instantiateNode() does not register the node, so a tag query (and the
    // pool bookkeeping) would never see it (plan D6).
    this.owner.sceneTree?.register?.(node)
    node.activate(payload)
    return node
  }

  /** Drop every active effect (the run ended, Edge 19). */
  clearAll() {
    for (const node of this.instances) {
      if (node.active) node.deactivate()
    }
    return this.counts()
  }

  // === internals ===

  /**
   * Make room for one more instance of the category: the oldest active
   * instance is dropped when a cap is reached.
   *
   * The dropped instance of the same template is returned, so the caller can
   * reuse it instead of building a new node.
   * @private
   * @returns {object|null} the instance that may be reused
   */
  _makeRoom(category, template) {
    const counts = this.counts()
    const total = counts.total + this._pending
    const inCategory = counts[category] + (category === 'projectile' ? this._pending : 0)
    const categoryFull = inCategory >= this.limits[category]
    const totalFull = total >= this.limits.total
    if (!categoryFull && !totalFull) return null

    const active = this.instances.filter((node) => node.active)
    if (active.length === 0) return null
    active.sort((a, b) => (a.poolSeq ?? 0) - (b.poolSeq ?? 0))

    if (categoryFull) {
      // The room of this category is taken: the oldest instance of the
      // category makes room. Only an instance of the same template can be
      // reused, the other ones keep their own script.
      const same = active.find((node) => node.templateKey === template)
      const victim = same || active.find((node) => node.skillCategory === category)
      if (!victim) return null
      victim.deactivate()
      return same ? victim : null
    }

    // Only the total cap is reached: the oldest instance of the pool makes
    // room for the new one.
    active[0].deactivate()
    return null
  }
}
