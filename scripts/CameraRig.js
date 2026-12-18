import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'

export default class CameraRig extends Node {
  async ready() {
    this.elements = await loadJson('config/elements.json')
    this.cam = this.scene.cameras.main
    this._player = null
    this._orientationMode = 'landscape'
    this._renderScale = 1
    this._scaling = false
    this._ready = true

    // The scale manager resets the camera viewport on resize; re-apply afterwards.
    // While setRenderScale() is running the manager fires the same event, and
    // the guard keeps the two apart.
    this._onScaleResize = () => {
      if (this._scaling) return
      this._applyCamera()
    }
    this.scene.scale?.on?.('resize', this._onScaleResize)

    // The quality manager loads asynchronously and may have applied the
    // presentation scale before this node existed. Pick the tier up here so
    // the order of the two ready() calls does not decide the result.
    const quality = this.sceneTree.nodes.get('quality_manager')
    const scale = Number(quality?.params?.renderScale ?? 1)
    if (Number.isFinite(scale) && scale < 1) this.setRenderScale(scale)
  }

  /** Bind the camera to the player and clamp it to the arena. */
  attach(player, arena) {
    this._player = player
    const cam = this.cam
    const lerp = this.elements.camera.lerp
    cam.setBounds(0, 0, arena.width, arena.height)
    cam.startFollow(player.getPhysicsObject(), true, lerp, lerp)
    this._applyCamera()
  }

  /** Switch the zoom for the orientation mode without moving the player. */
  setOrientationMode(mode) {
    this._orientationMode = mode
    this._applyCamera()
  }

  /**
   * Change the render buffer density. The logical resolution and the visible
   * world area stay the same; only the drawing buffer shrinks.
   *
   * The Scale Manager owns the canvas backing store: the renderer only
   * changes the GL viewport, so `renderer.resize()` left the canvas at the
   * logical size and the low tier rendered exactly as many pixels as the
   * high one. The Scale Manager also keeps the CSS size, so the picture
   * still fills the same area on the screen.
   * @returns {boolean} true when the resolution actually changed
   */
  setRenderScale(scale) {
    const game = this.scene.game
    const logicalW = Number(game.config.width) || 960
    const logicalH = Number(game.config.height) || 540
    const s = Number(scale)
    const target = (!Number.isFinite(s) || s <= 0 || s >= 1) ? 1 : s
    const width = Math.round(logicalW * target)
    const height = Math.round(logicalH * target)

    // The Scale Manager emits a resize event while it works, and that event
    // calls back into this node. The guard keeps the two apart.
    this._scaling = true
    try {
      if (typeof game.scale?.resize !== 'function') {
        this._scaling = false
        return false
      }
      game.scale.resize(width, height)
      this._scaling = false
      if (game.canvas.width !== width || game.canvas.height !== height) {
        // The buffer did not shrink: keep the full resolution.
        game.scale.resize(logicalW, logicalH)
        this._renderScale = 1
        this._applyCamera()
        return false
      }
      this._renderScale = target
      this._applyCamera()
      return target !== 1
    } catch (err) {
      this._scaling = false
      console.warn('CameraRig: renderScale could not be applied', err)
      try {
        game.scale?.resize?.(logicalW, logicalH)
      } catch { /* restore is best effort */ }
      this._renderScale = 1
      this._applyCamera()
      return false
    }
  }

  /** Camera shake; intensity is scaled by the presentation-only quality tier. */
  shake(duration, intensity) {
    const scale = this.sceneTree.nodes.get('quality_manager')?.params?.shakeScale ?? 1
    this.cam.shake(duration, intensity * scale, true)
  }

  /**
   * The density of the drawing buffer (1 = full resolution).
   *
   * The HUD reads it: a camera with a zoom below 1 moves the screen-fixed
   * objects away from their logical place, so they have to be shifted back.
   */
  get renderScale() {
    return this._renderScale
  }

  runtimeState() {
    return {
      x: this.cam.midPoint.x,
      y: this.cam.midPoint.y,
      zoom: this._baseZoom(),
      renderScale: this._renderScale,
    }
  }

  destroy() {
    this.scene.scale?.off?.('resize', this._onScaleResize)
  }

  // === internals ===

  _baseZoom() {
    return this._orientationMode === 'portraitDegraded'
      ? this.elements.camera.zoomPortraitDegraded
      : this.elements.camera.zoomLandscape
  }

  _applyCamera() {
    if (!this._ready || !this.cam) return
    const game = this.scene.game
    const logicalW = Number(game.config.width) || 960
    const logicalH = Number(game.config.height) || 540
    const s = this._renderScale
    const cam = this.cam
    if (s === 1) {
      cam.setSize(logicalW, logicalH)
    } else {
      cam.setSize(Math.round(logicalW * s), Math.round(logicalH * s))
    }
    cam.setZoom(this._baseZoom() * s)
    if (this._player) {
      const obj = this._player.getPhysicsObject()
      cam.centerOn(obj.x, obj.y)
    }
  }
}
