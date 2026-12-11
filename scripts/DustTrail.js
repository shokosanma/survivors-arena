import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'
import { random } from './random.js'

const MAX_PARTICLES = 24

/**
 * DustTrail — presentation only. Spawns a fading sand puff behind the player
 * while the player moves. Reads the quality tier for the particle budget; it
 * never touches gameplay values.
 */
export default class DustTrail extends Node {
  async ready() {
    this.cfg = await loadJson('config/player.json')
    this._particles = []
    this._timer = 0
    this._ready = true
  }

  update(dt) {
    if (!this._ready) return
    const player = this.sceneTree.nodes.get('player')
    if (!player) return

    const quality = this.sceneTree.nodes.get('quality_manager')
    const scale = quality?.params?.particleScale ?? 1

    this._timer -= dt
    if (player.state === 'MOVE' && this._timer <= 0) {
      this._timer = this.cfg.dustTrailInterval
      this._spawn(player.getPhysicsObject(), scale)
    }

    for (const particle of this._particles) {
      if (!particle.active) continue
      particle.life -= dt
      if (particle.life <= 0) {
        particle.active = false
        particle.image.setVisible(false)
        continue
      }
      const ratio = particle.life / particle.maxLife
      particle.image.setAlpha(ratio * 0.55)
      particle.image.setScale(particle.baseScale * (1.2 - ratio * 0.4))
    }
  }

  destroy() {
    for (const particle of this._particles) particle.image.destroy()
    this._particles = []
  }

  runtimeState() {
    return { active: this._particles.filter((p) => p.active).length }
  }

  _spawn(world, scale) {
    if (scale <= 0) return
    const particle = this._particles.find((p) => !p.active) || this._createParticle()
    particle.active = true
    particle.maxLife = this.cfg.dustTrailLife
    particle.life = particle.maxLife
    particle.baseScale = 0.25 * scale
    particle.image.setVisible(true)
    particle.image.setAlpha(0.55)
    // The dust jitter is cosmetic, but it still draws from the shared seeded
    // PRNG so a run stays reproducible end to end (plan D21).
    particle.image.setPosition(world.x + (random() - 0.5) * 12, world.y + 14)
    particle.image.setScale(particle.baseScale)
    particle.image.setTint(0xd8b57e)
  }

  _createParticle() {
    const image = this.scene.add.image(0, 0, 'dust_puff')
    image.setDepth(28)
    image.setVisible(false)
    const particle = { image, active: false, life: 0, maxLife: 1, baseScale: 0.25 }
    this._particles.push(particle)
    return particle
  }
}
