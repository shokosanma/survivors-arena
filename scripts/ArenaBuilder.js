import { Node } from '../engine/Node.js'
import { loadJson } from './ConfigStore.js'

/** Deterministic PRNG so procedural geometry is stable across runs. */
function mulberry32(seed) {
  let t = seed >>> 0
  return function next() {
    t = (t + 0x6d2b79f5) >>> 0
    let r = Math.imul(t ^ (t >>> 15), 1 | t)
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296
  }
}

export default class ArenaBuilder extends Node {
  async ready() {
    this.arena = await loadJson('config/arena.json')
    this._ready = true
  }

  /**
   * Generate the arena into a TileMap node.
   * @param {Node} tilemapNode node with script TileMap
   * @returns {{collisionLayer: object|null, hollow: object}}
   */
  build(tilemapNode) {
    const cfg = this.arena
    const ts = cfg.tileSize
    const cols = cfg.grid.cols
    const rows = cfg.grid.rows

    // Keep the map handle so walkability and spawn anchors can query the
    // collision layer later (the wave director spawns long after build).
    this.tilemap = tilemapNode

    tilemapNode.init(cols, rows, {
      layers: [
        { name: 'ground', z: 0, collision: false },
        { name: 'obstacleFace', z: 10, collision: true },
        { name: 'obstacleTop', z: 20, collision: false },
      ],
    })

    const cellOf = (x, y) => [Math.floor(x / ts), Math.floor(y / ts)]

    this._fillGround(tilemapNode)
    this._buildGroundBackdrop(cols, rows, ts)

    const faces = []
    const pushRect = (rect) => faces.push(rect)

    const zones = cfg.zones

    // Central altar (3x3 cells).
    pushRect({ cells: zones.altar.cells, tile: 'altar_face', top: 'altar_top' })

    // Six broken pillars ringing the plaza.
    for (const p of this._ringPoints(zones.plazaPillars)) {
      const [cx, cy] = cellOf(p.x, p.y)
      faces.push({ cells: { x: cx, y: cy, w: 1, h: 1 }, tile: 'pillar_face', top: 'pillar_top' })
    }

    // Northern colonnade: regular pillar grid.
    const col = zones.colonnade
    for (let r = 0; r < col.rows; r++) {
      for (let c = 0; c < col.columns; c++) {
        const x = col.origin.x + c * col.spacing
        const y = col.origin.y + r * col.spacing
        const [cx, cy] = cellOf(x, y)
        faces.push({ cells: { x: cx, y: cy, w: 1, h: 1 }, tile: 'pillar_face', top: 'pillar_top' })
      }
    }

    // Collapsed tower base (north-east).
    for (const block of zones.tower.blocks) {
      pushRect({ rect: block, tile: 'tower_face', top: 'tower_top' })
    }

    // Eastern rubble field.
    for (const cell of this._rubbleCells(zones.rubble)) {
      faces.push({ cells: { x: cell[0], y: cell[1], w: 1, h: 1 }, tile: 'rubble_face', top: 'rubble_top' })
    }

    // Southern dry well: an 8 cell rim around a hollow centre.
    const rim = zones.well.rim
    for (let dy = 0; dy < rim.h; dy++) {
      for (let dx = 0; dx < rim.w; dx++) {
        if (dx === 1 && dy === 1) continue
        faces.push({
          cells: { x: rim.x + dx, y: rim.y + dy, w: 1, h: 1 },
          tile: 'well_face',
          top: 'well_top',
        })
      }
    }

    // South-western altar cluster.
    for (const p of this._ringPoints(zones.altars)) {
      const [cx, cy] = cellOf(p.x, p.y)
      faces.push({ cells: { x: cx, y: cy, w: 1, h: 1 }, tile: 'altar_face', top: 'altar_top' })
    }

    // North-western eroded maze walls.
    for (const wall of zones.maze.walls) {
      pushRect({ rect: wall, tile: 'wall_face', top: 'wall_top' })
    }

    // Immovable boundary ring.
    const bt = cfg.boundaryThickness
    pushRect({ cells: { x: 0, y: 0, w: cols, h: bt }, tile: 'bound_face', top: 'bound_top' })
    pushRect({ cells: { x: 0, y: rows - bt, w: cols, h: bt }, tile: 'bound_face', top: 'bound_top' })
    pushRect({ cells: { x: 0, y: 0, w: bt, h: rows }, tile: 'bound_face', top: 'bound_top' })
    pushRect({ cells: { x: cols - bt, y: 0, w: bt, h: rows }, tile: 'bound_face', top: 'bound_top' })

    this._writeObstacles(tilemapNode, faces)

    this.hollow = cfg.hollow
    this.collisionLayer = tilemapNode.getCollisionLayer('obstacleFace')
    return { collisionLayer: this.collisionLayer, hollow: this.hollow }
  }

  // === public API ===

  /**
   * Walkability test used by the wave director's fair-spawn sampler.
   * A point counts as blocked when any probe around it lands on a solid tile
   * or outside the map.
   * @param {number} x world x
   * @param {number} y world y
   * @param {number} [radius] probe radius in world px
   * @returns {boolean}
   */
  isBlockedAt(x, y, radius = 12) {
    const map = this.tilemap
    if (!map) return false
    const ts = this.arena.tileSize
    // The eight compass points around the centre. Four probes (the cross)
    // miss the corners of an obstacle: a monster that walks into the corner
    // of the altar is told the way is free, drives into the stone and
    // stops there for good.
    const diagonal = radius * 0.7071
    const probes = [
      [0, 0],
      [-radius, 0], [radius, 0], [0, -radius], [0, radius],
      [-diagonal, -diagonal], [diagonal, -diagonal],
      [-diagonal, diagonal], [diagonal, diagonal],
    ]
    for (const [dx, dy] of probes) {
      const cx = Math.floor((x + dx) / ts)
      const cy = Math.floor((y + dy) / ts)
      if (!map.isPassable(cx, cy)) return true
    }
    return false
  }

  /**
   * Spawn anchors around the seven functional zones. The zone the player
   * currently occupies comes first so spawns feel like they close in from the
   * surrounding area rather than appearing at random.
   * @param {number} [playerX]
   * @param {number} [playerY]
   * @returns {{x:number,y:number,zone:string}[]}
   */
  getSpawnAnchors(playerX = null, playerY = null) {
    const anchors = this._spawnAnchors()
    if (playerX === null || playerY === null) return anchors.slice()
    const zone = this.zoneAt(playerX, playerY)
    const preferred = []
    const rest = []
    for (const a of anchors) {
      if (a.zone === zone) preferred.push(a)
      else rest.push(a)
    }
    return preferred.concat(rest)
  }

  /**
   * Which functional zone a world position belongs to. Falls back to the
   * nearest zone so a position outside every zone still resolves.
   * @param {number} x world x
   * @param {number} y world y
   * @returns {string} zone id
   */
  zoneAt(x, y) {
    let nearest = 'plaza'
    let nearestDist = Infinity
    for (const zone of this._zoneDefs()) {
      const dist = zone.kind === 'circle'
        ? Math.hypot(x - zone.cx, y - zone.cy) - zone.r
        : this._distanceToBox(x, y, zone)
      if (dist <= 0) return zone.id
      if (dist < nearestDist) {
        nearestDist = dist
        nearest = zone.id
      }
    }
    return nearest
  }

  // === internals ===

  /** The seven functional zones, derived from config/arena.json. */
  _zoneDefs() {
    if (this._zoneCache) return this._zoneCache
    const z = this.arena.zones
    const col = z.colonnade
    const tower = z.tower.blocks.reduce(
      (acc, b) => ({
        minX: Math.min(acc.minX, b.x),
        minY: Math.min(acc.minY, b.y),
        maxX: Math.max(acc.maxX, b.x + b.w),
        maxY: Math.max(acc.maxY, b.y + b.h),
      }),
      { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity }
    )

    this._zoneCache = [
      { id: 'plaza', kind: 'circle', cx: z.plaza.center.x, cy: z.plaza.center.y, r: z.plaza.radius },
      {
        id: 'colonnade',
        kind: 'box',
        x: col.origin.x,
        y: col.origin.y,
        w: (col.columns - 1) * col.spacing,
        h: (col.rows - 1) * col.spacing,
      },
      {
        id: 'tower',
        kind: 'box',
        x: tower.minX,
        y: tower.minY,
        w: tower.maxX - tower.minX,
        h: tower.maxY - tower.minY,
      },
      { id: 'rubble', kind: 'box', x: z.rubble.region.x, y: z.rubble.region.y, w: z.rubble.region.w, h: z.rubble.region.h },
      { id: 'well', kind: 'circle', cx: z.well.center.x, cy: z.well.center.y, r: 80 },
      { id: 'altars', kind: 'circle', cx: z.altars.center.x, cy: z.altars.center.y, r: z.altars.radius },
      { id: 'maze', kind: 'box', x: z.maze.region.x, y: z.maze.region.y, w: z.maze.region.w, h: z.maze.region.h },
    ]
    return this._zoneCache
  }

  _distanceToBox(x, y, box) {
    const dx = Math.max(box.x - x, 0, x - (box.x + box.w))
    const dy = Math.max(box.y - y, 0, y - (box.y + box.h))
    return Math.hypot(dx, dy)
  }

  /**
   * Build the anchor ring set: every zone contributes a tight edge ring and an
   * outer ring, so a player standing in the middle of a zone still has anchors
   * that are outside the viewport.
   */
  _spawnAnchors() {
    if (this._anchorCache) return this._anchorCache
    if (!this.tilemap) return []
    const ts = this.arena.tileSize
    const w = this.arena.width
    const h = this.arena.height
    const rings = [40, 440]
    const candidates = []

    for (const zone of this._zoneDefs()) {
      for (const margin of rings) {
        if (zone.kind === 'circle') {
          const count = 12
          for (let i = 0; i < count; i++) {
            const angle = (Math.PI * 2 * i) / count
            candidates.push({
              x: zone.cx + Math.cos(angle) * (zone.r + margin),
              y: zone.cy + Math.sin(angle) * (zone.r + margin),
              zone: zone.id,
            })
          }
        } else {
          const step = 80
          const x0 = zone.x - margin
          const y0 = zone.y - margin
          const x1 = zone.x + zone.w + margin
          const y1 = zone.y + zone.h + margin
          for (let x = x0; x <= x1; x += step) {
            candidates.push({ x, y: y0, zone: zone.id })
            candidates.push({ x, y: y1, zone: zone.id })
          }
          for (let y = y0 + step; y < y1; y += step) {
            candidates.push({ x: x0, y, zone: zone.id })
            candidates.push({ x: x1, y, zone: zone.id })
          }
        }
      }
    }

    const anchors = []
    for (const p of candidates) {
      if (p.x < ts || p.y < ts || p.x > w - ts || p.y > h - ts) continue
      if (this.isBlockedAt(p.x, p.y, 16)) continue
      anchors.push(p)
    }
    this._anchorCache = anchors
    return anchors
  }

  /**
   * The seamless desert sheet is the arena floor.
   *
   * It sits under the tile layers (z = -10) so the sand reads as real ground
   * instead of a grid of flat cells - that grid was the "seam" the ground
   * sheet has to cure (PRD 2.3 rule 5 / Edge 4).  The backdrop is pure
   * decoration: it never touches a collision cell.
   */
  _buildGroundBackdrop(cols, rows, ts) {
    const scene = this.scene
    if (!scene?.add?.tileSprite) return null
    // The mosaic is four mirrored copies of the seamless sheet: it keeps the
    // floor from reading as wallpaper.  The plain sheet is the fallback.
    const key = scene.textures?.exists?.('ground_desert_mosaic') ? 'ground_desert_mosaic' : 'ground_desert'
    if (!scene.textures?.exists?.(key)) return null
    const sprite = scene.add.tileSprite(0, 0, cols * ts, rows * ts, key)
    sprite.setOrigin(0, 0)
    sprite.setDepth(-10)
    this._groundBackdrop = sprite
    return sprite
  }

  _fillGround(tilemapNode) {
    tilemapNode.fill('ground', 'sand')
    const rand = mulberry32(101)
    const cfg = this.arena
    const cols = cfg.grid.cols
    const rows = cfg.grid.rows
    const plaza = cfg.zones.plaza
    const hollow = cfg.hollow
    for (let y = 0; y < rows; y++) {
      for (let x = 0; x < cols; x++) {
        const wx = x * cfg.tileSize + cfg.tileSize / 2
        const wy = y * cfg.tileSize + cfg.tileSize / 2
        const dPlaza = Math.hypot(wx - plaza.center.x, wy - plaza.center.y)
        const dHollow = Math.hypot(wx - hollow.center.x, wy - hollow.center.y)
        if (dHollow >= hollow.inner && dHollow <= hollow.outer) {
          tilemapNode.setTile('ground', x, y, 'hollow')
        } else if (dPlaza <= plaza.radius) {
          tilemapNode.setTile('ground', x, y, 'plaza')
        } else if (rand() < 0.12) {
          tilemapNode.setTile('ground', x, y, 'sand_alt')
        }
      }
    }
  }

  _ringPoints(zone) {
    const points = []
    const count = zone.count
    for (let i = 0; i < count; i++) {
      const angle = (Math.PI * 2 * i) / count - Math.PI / 2
      points.push({
        x: zone.center.x + Math.cos(angle) * zone.radius,
        y: zone.center.y + Math.sin(angle) * zone.radius,
      })
    }
    return points
  }

  _rubbleCells(zone) {
    const ts = this.arena.tileSize
    const rand = mulberry32(zone.seed || 1)
    const cols = Math.floor(zone.region.w / zone.spacing)
    const rows = Math.floor(zone.region.h / zone.spacing)
    const candidates = []
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        candidates.push([
          Math.floor((zone.region.x + c * zone.spacing + rand() * ts) / ts),
          Math.floor((zone.region.y + r * zone.spacing + rand() * ts) / ts),
        ])
      }
    }
    for (let i = candidates.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1))
      const tmp = candidates[i]
      candidates[i] = candidates[j]
      candidates[j] = tmp
    }
    return candidates.slice(0, Math.min(zone.count, candidates.length))
  }

  /**
   * Write every obstacle into the face layer, then place a visual cap tile in the
   * cell north of the topmost face cell of each obstacle column (top > face > ground).
   */
  _writeObstacles(tilemapNode, faces) {
    const ts = this.arena.tileSize
    const cols = this.arena.grid.cols
    const rows = this.arena.grid.rows

    for (const face of faces) {
      let box = face.cells
      if (!box && face.rect) {
        const x1 = Math.floor(face.rect.x / ts)
        const y1 = Math.floor(face.rect.y / ts)
        const x2 = Math.floor((face.rect.x + face.rect.w - 1) / ts)
        const y2 = Math.floor((face.rect.y + face.rect.h - 1) / ts)
        box = { x: x1, y: y1, w: x2 - x1 + 1, h: y2 - y1 + 1 }
      }
      if (!box) continue
      tilemapNode.fillRect(
        'obstacleFace',
        box.x,
        box.y,
        box.x + box.w - 1,
        box.y + box.h - 1,
        face.tile
      )
    }

    // Column-wise cap: find the northmost face cell of every column run.
    for (let x = 0; x < cols; x++) {
      let runTop = -1
      for (let y = 0; y <= rows; y++) {
        const solid = y < rows && !!tilemapNode.getTile('obstacleFace', x, y)
        if (solid && runTop < 0) runTop = y
        if (!solid && runTop >= 0) {
          const capY = runTop - 1
          if (capY >= 0 && !tilemapNode.getTile('obstacleFace', x, capY)) {
            const tile = this._capTileFor(tilemapNode, x, runTop)
            if (tile) tilemapNode.setTile('obstacleTop', x, capY, tile)
          }
          runTop = -1
        }
      }
    }
  }

  _capTileFor(tilemapNode, x, y) {
    const face = tilemapNode.getTile('obstacleFace', x, y)
    if (!face) return null
    const map = {
      pillar_face: 'pillar_top',
      altar_face: 'altar_top',
      tower_face: 'tower_top',
      rubble_face: 'rubble_top',
      wall_face: 'wall_top',
      well_face: 'well_top',
      bound_face: 'bound_top',
    }
    return map[face] || null
  }

  runtimeState() {
    return {
      built: !!this.collisionLayer,
      hollow: this.hollow || null,
    }
  }
}
