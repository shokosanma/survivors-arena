"""Build task-005 runtime assets from the generated source sheets.

Jobs (one source sheet each unless stated):

  player     4x5 sheet (20 frames)  -> assets/sprites/player_sheet.png (atlas)
  enemy      1 subject              -> assets/sprites/<name>.png
  boss       3 states in a row      -> assets/sprites/boss_overseer.png (atlas)
  tileset    2 sheets of 3x3 tiles  -> assets/sprites/tileset_arena.png
  ui         2 sheets of icons      -> assets/ui/<name>.png

Usage:
    python3 tools/build_art_assets.py <job> [...]

Every job prints a validation report and writes the frame bboxes to
assets/artifacts/work/<job>_frames.json
"""

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artpipe as ap  # noqa: E402

RAW = "assets/artifacts/raw/task005"
WORK = "assets/artifacts/work"
SPR = "assets/sprites"
UI = "assets/ui"
TILE = 40


# ------------------------------------------------------------------ helpers


def _report(name, data):
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, f"{name}_frames.json"), "w") as fh:
        json.dump(data, fh, indent=2)


def _pad_to_aspect(arr, aspect_w, aspect_h):
    """Grow the shorter side with transparent padding so the frame keeps the
    requested width:height ratio (no distortion when the engine scales it)."""
    h, w = arr.shape[:2]
    cur = w / h
    want = aspect_w / aspect_h
    if abs(cur - want) < 1e-3:
        return arr
    if cur > want:                      # too wide -> add height
        need = int(round(w / want))
        top = (need - h) // 2
        out = np.zeros((need, w, 4), dtype=np.uint8)
        out[top:top + h] = arr
        return out
    need = int(round(h * want))         # too tall -> add width
    left = (need - w) // 2
    out = np.zeros((h, need, 4), dtype=np.uint8)
    out[:, left:left + w] = arr
    return out


def _art_sheet(path):
    rgba, bg = ap.source_to_rgba(path)
    art, mask = ap.to_art_space(rgba, block=6)
    return art, mask, bg


def _grid_groups(art, cols, rows, min_area, merge_gap, row_tol=None):
    """Assign components to an ideal cols x rows grid, merging pieces that
    belong to the same subject.  Returns (groups, report)."""
    boxes = ap.components(art, min_area)
    h, w = art.shape[:2]
    cw, ch = w / cols, h / rows
    cells = [[[] for _ in range(cols)] for _ in range(rows)]
    for b in boxes:
        cx = min(cols - 1, max(0, int(b["cx"] // cw)))
        cy = min(rows - 1, max(0, int(b["cy"] // ch)))
        cells[cy][cx].append(b)

    groups, report = [], []
    for ry in range(rows):
        for rx in range(cols):
            items = ap.merge_row_items(cells[ry][rx], merge_gap)
            groups.append(items)
            report.append({
                "cell": [rx, ry],
                "raw_components": len(cells[ry][rx]),
                "groups": len(items),
                "bboxes": [i["bbox"] for i in items],
            })
    return groups, report


def _pick_group(items, expect=1):
    """Keep the largest group; absorb smaller nearby pieces (glow, dust)."""
    if not items:
        return None
    items = sorted(items, key=lambda b: b["area"], reverse=True)
    main = items[0]
    for extra in items[1:]:
        mb, eb = main["bbox"], extra["bbox"]
        gap_x = max(eb[0] - (mb[0] + mb[2]), mb[0] - (eb[0] + eb[2]))
        gap_y = max(eb[1] - (mb[1] + mb[3]), mb[1] - (eb[1] + eb[3]))
        if gap_x < 14 and gap_y < 14:
            nx = min(mb[0], eb[0])
            ny = min(mb[1], eb[1])
            nx2 = max(mb[0] + mb[2], eb[0] + eb[2])
            ny2 = max(mb[1] + mb[3], eb[1] + eb[3])
            main = {"bbox": [nx, ny, nx2 - nx, ny2 - ny], "area": main["area"] + extra["area"]}
    return main


SHADOW_RGB = (62, 84, 138)



def _hue_shift(arr, h_lo, h_hi, delta):
    """Rotate the hue of pixels inside a hue window (degrees), keeping value.

    Used to bring the green-teal robe of one generated sheet into the
    blue-teal palette of the rest of the character, so all clips of the same
    character read as one design.
    """
    import colorsys
    out = arr.copy()
    h, w = arr.shape[:2]
    for y in range(h):
        for x in range(w):
            r, g, b = arr[y, x, :3]
            if arr[y, x, 3] == 0:
                continue
            hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            deg = hh * 360
            if h_lo <= deg <= h_hi and ss > 0.12:
                nh = ((hh + delta / 360) % 1.0)
                nr, ng, nb = colorsys.hls_to_rgb(nh, ll, ss)
                out[y, x, :3] = (int(nr * 255), int(ng * 255), int(nb * 255))
    return out


def _pixelart_resize(arr, w, h, colors=24):
    """Downscale pixel art without shimmer.

    INTER_AREA averages the source pixels (no aliasing), then the visible
    pixels are re-quantized to a small palette so the result reads as hard
    pixel art instead of a blurry photo.
    """
    import cv2
    from PIL import Image as PILImage
    out = cv2.resize(arr, (w, h), interpolation=cv2.INTER_AREA)
    if out.shape[2] != 4:
        return out
    alpha = out[:, :, 3]
    vis = alpha > 8
    if vis.any():
        mean = out[:, :, :3][vis].mean(axis=0).astype(np.uint8)
        work = out[:, :, :3].copy()
        work[~vis] = mean
        q = PILImage.fromarray(work, "RGB").quantize(
            colors=colors, method=PILImage.MEDIANCUT, dither=PILImage.NONE).convert("RGB")
        out[:, :, :3] = np.where(vis[:, :, None], np.array(q), 0)
    return out


def _normalize_frame(art, mask, bbox, target_w, target_h, align="bottom"):
    """Scale one frame into a target_w x target_h cell.

    The baked cast shadow is excluded from the size calculation (it would
    otherwise blow the frame up) but the part of it directly under the body
    is kept, clipped to the body's width.

    `align` decides where the scaled subject sits inside the cell:
      - "bottom": the feet rest on the cell floor (the player sheet);
      - "center": the subject is centred, so a pivot of [0.5, 0.5] puts the
        body centre on the collider centre (the monsters, PRD 2.3 / Edge 14).
    """
    from PIL import Image as PILImage
    import cv2
    x, y, w, h = bbox
    sub = art[y:y + h, x:x + w]
    sub_mask = mask[y:y + h, x:x + w]
    body = ((sub[:, :, 3] > 8) & ~sub_mask).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(body, connectivity=8)
    best, best_area = None, 0
    for i in range(1, n):
        if stats[i][4] > best_area:
            best, best_area = stats[i], stats[i][4]
    if best is None:
        return np.zeros((target_h, target_w, 4), dtype=np.uint8)
    bx, by, bw, bh = best[0], best[1], best[2], best[3]
    bottom = by + bh
    below = sub_mask[by + bh:by + bh + 6, bx:bx + bw].any(axis=1)
    below_rows = np.where(below)[0]
    if len(below_rows):
        bottom = by + bh + int(below_rows.max()) + 1
    crop = sub[by:bottom, bx:bx + bw]
    ch, cw = crop.shape[:2]
    scale = min(target_w / cw, target_h / bh)
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    if nw < cw or nh < ch:
        # Shrinking: area average + palette quantisation keeps hard pixels.
        img = _pixelart_resize(crop, nw, nh)
    else:
        img = PILImage.fromarray(crop, "RGBA").resize((nw, nh), PILImage.NEAREST)
        img = np.array(img)
    out = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    ox = max(0, (target_w - nw) // 2)
    if align == "center":
        oy = max(0, (target_h - nh) // 2)
    else:
        oy = max(0, target_h - nh)
    sw, sh = min(nw, target_w - ox), min(nh, target_h - oy)
    if sw > 0 and sh > 0:
        out[oy:oy + sh, ox:ox + sw] = np.asarray(img)[:sh, :sw]
    return out


# -------------------------------------------------------------------- jobs


PLAYER_ACTIONS = ["idle", "move", "dash", "hurt", "dead"]

# action -> (source sheet, grid cols, grid rows, row index or None)
# None = a 2x2 sheet whose four cells are the four frames in reading order.
PLAYER_SOURCES = {
    "idle": ("player_idle.png", 2, 2, None),
    "move": ("player_all.png", 5, 4, 0),
    "dash": ("player_dash.png", 2, 2, None),
    "hurt": ("player_all.png", 5, 4, 3),
    "dead": ("player_dead.png", 2, 2, None),
}


def job_player():
    """One 20-frame atlas built from the generated action sheets."""
    frames = []
    cells_report = {}
    for action in PLAYER_ACTIONS:
        file, cols, rows, row = PLAYER_SOURCES[action]
        src = os.path.join(RAW, file)
        art, mask, bg = _art_sheet(src)
        groups, report = _grid_groups(art, cols=cols, rows=rows, min_area=40, merge_gap=8)
        cells_report[action] = report
        print(f"{action}: {file} art {art.shape[1]}x{art.shape[0]} bg {bg.tolist()}")
        if row is None:
            picked = groups[:4]
        else:
            picked = groups[row * cols:(row + 1) * cols][:4]
        shift = file == "player_all.png"
        for i, items in enumerate(picked):
            g = _pick_group(items)
            if g is None:
                raise SystemExit(f"player {action}: empty cell {i}")
            if shift:
                # green-teal robe -> the blue-teal of the other clips
                art = _hue_shift(art, 95, 165, -22)
            frames.append((f"{action}_{i}", art, mask, g["bbox"]))

    # The engine draws the player in a 30x43 box -> author every frame in
    # exactly that cell so the runtime renders 1 art px = 1 screen px.
    cell_w, cell_h = 30, 43
    cols, rows = 4, 5
    atlas = np.zeros((rows * cell_h, cols * cell_w, 4), dtype=np.uint8)
    bboxes = {}
    for i, (name, art, mask, bbox) in enumerate(frames):
        norm = _normalize_frame(art, mask, bbox, cell_w, cell_h)
        cx = (i % cols) * cell_w
        cy = (i // cols) * cell_h
        atlas[cy:cy + cell_h, cx:cx + cell_w] = norm
        ap.save_png(norm, os.path.join(WORK, f"player_{name}.png"))
        content = np.where(norm[:, :, 3] > 8)
        if len(content[0]):
            y0, y1 = int(content[0].min()), int(content[0].max()) + 1
            x0, x1 = int(content[1].min()), int(content[1].max()) + 1
            bboxes[name] = [cx + x0, cy + y0, x1 - x0, y1 - y0]
        else:
            bboxes[name] = [cx, cy, cell_w, cell_h]

    ap.save_png(atlas, os.path.join(SPR, "player_sheet.png"))
    _report("player", {"cell": [cell_w, cell_h], "atlas": [cols * cell_w, rows * cell_h],
                        "bboxes": bboxes, "cells": cells_report})
    print(f"player atlas {cols * cell_w}x{rows * cell_h}, cell {cell_w}x{cell_h}")
    for k, v in bboxes.items():
        print(f"   {k:8s} {v}")


def job_enemy(name, src_name=None, target=44):
    src = os.path.join(RAW, src_name or f"{name}.png")
    art, mask, bg = _art_sheet(src)
    print(f"{name}: art {art.shape[1]}x{art.shape[0]} bg {bg.tolist()}")
    boxes = ap.components(art, 30)
    if not boxes:
        raise SystemExit(f"{name}: no components found")
    items = ap.merge_row_items(boxes, 40)
    g = _pick_group(items)
    frame = _normalize_frame(art, mask, g["bbox"], target, target, align="center")
    ap.save_png(frame, os.path.join(SPR, f"{name}.png"))
    _report(name, {"source": src, "art_size": [art.shape[1], art.shape[0]],
                   "components": len(boxes), "bbox": g["bbox"],
                   "size": [frame.shape[1], frame.shape[0]]})
    print(f"{name}: {frame.shape[1]}x{frame.shape[0]} bbox {g['bbox']}")


LEGACY_ENEMIES = {
    "enemy_charger": "enemy_beast_spines.png",
    "enemy_slinger": "enemy_statue_guard.png",
    "enemy_bladder": "enemy_beast_crystal.png",
    "enemy_splitter": "enemy_sac_brown.png",
    "enemy_shieldbearer": "enemy_golem_sand.png",
}


def job_enemy_legacy(target=44):
    """Re-fit the five monsters drawn in the first art round.

    They were painted at a larger pixel size; they are re-fitted into the
    same art cell as the freshly generated monsters so every enemy shares
    one scale (1 art px = 1 screen px).  The originals stay untouched.
    """
    for name, file in LEGACY_ENEMIES.items():
        src = os.path.join(SPR, file)
        arr = np.array(Image.open(src).convert("RGBA"))
        shadow = (np.all(arr[:, :, :3] == np.array(SHADOW_RGB, dtype=np.uint8), axis=2)
                  & (arr[:, :, 3] > 0))
        boxes = ap.components(arr, 30)
        if not boxes:
            raise SystemExit(f"{name}: no components found")
        items = ap.merge_row_items(boxes, 40)
        g = _pick_group(items)
        frame = _normalize_frame(arr, shadow, g["bbox"], target, target, align="center")
        ap.save_png(frame, os.path.join(SPR, f"{name}.png"))
        _report(name, {"source": src, "size": [frame.shape[1], frame.shape[0]],
                       "bbox": g["bbox"], "origin": "legacy"})
        print(f"{name}: {frame.shape[1]}x{frame.shape[0]} (from {file})")


def job_boss():
    src = os.path.join(RAW, "boss_overseer.png")
    art, mask, bg = _art_sheet(src)
    groups, report = _grid_groups(art, cols=3, rows=1, min_area=60, merge_gap=10)
    print(f"boss: art {art.shape[1]}x{art.shape[0]} bg {bg.tolist()}")
    frames = []
    for i, phase in enumerate(["phase_1", "phase_2", "phase_3"]):
        g = _pick_group(groups[i])
        if g is None:
            raise SystemExit(f"boss: empty cell for {phase}")
        frames.append((phase, art, mask, g["bbox"]))

    cell = 64
    atlas = np.zeros((cell, cell * 3, 4), dtype=np.uint8)
    bboxes = {}
    for i, (name, art, mask, bbox) in enumerate(frames):
        norm = _normalize_frame(art, mask, bbox, cell, cell)
        x0 = i * cell
        atlas[:, x0:x0 + cell] = norm
        content = np.where(norm[:, :, 3] > 8)
        if len(content[0]):
            y0, y1 = int(content[0].min()), int(content[0].max()) + 1
            xa, xb = int(content[1].min()), int(content[1].max()) + 1
            bboxes[name] = [x0 + xa, y0, xb - xa, y1 - y0]
        else:
            bboxes[name] = [x0, 0, cell, cell]
        ap.save_png(norm, os.path.join(WORK, f"boss_{name}.png"))
    ap.save_png(atlas, os.path.join(SPR, "boss_overseer.png"))
    _report("boss", {"source": src, "art_size": [art.shape[1], art.shape[0]],
                      "cell": [cell, cell], "bboxes": bboxes, "cells": report})
    print(f"boss atlas {cell * 3}x{cell}")
    for k, v in bboxes.items():
        print(f"   {k:8s} {v}")


# The floor tiles sit on top of the seamless ground sheet; they are a tint,
# not a surface.  The hollow and every structural tile stay opaque so a
# walkable cell never reads as a solid block (PRD Edge 3).
FLOOR_TILES = ("sand", "sand_alt", "plaza")
FLOOR_ALPHA = 0.35


def job_tileset():
    """Assemble the semantic arena tileset from the extracted tile blocks.

    The model does not draw a strict grid, so the tiles were cut as
    connected blocks (assets/artifacts/work/tiles/) and each semantic tile
    was assigned to a block by eye.  The mapping below is that decision.

    Layout: 5 columns x 4 rows of 40 px tiles - exactly the layout the
    engine's colour fallback uses (cols = ceil(sqrt(18)) = 5), so the index
    -> cell mapping is identical with the real sheet and with the fallback.

    Manifest index order:
      0 sand 1 sand_alt 2 plaza 3 hollow 4 pillar_face 5 pillar_top
      6 altar_face 7 altar_top 8 tower_face 9 tower_top 10 rubble_face
      11 rubble_top 12 wall_face 13 wall_top 14 well_face 15 well_top
      16 bound_face 17 bound_top
    """
    tiles_dir = os.path.join(WORK, "tiles")
    assignment = {
        "sand": 0,          # plain sand
        "sand_alt": 7,      # sand with pebbles
        "plaza": 19,        # pale paved stone floor
        "hollow": 22,       # darker rocky ground
        "pillar_face": 2,   # column base, reads as a solid block
        "pillar_top": 4,    # round worn stone cap
        "altar_face": 11,   # low stone block
        "altar_top": 30,    # square slab with a carved glyph
        "tower_face": 28,   # heavy brown stone wall
        "tower_top": 16,    # flat brick cap seen from above
        "rubble_face": 10,  # stacked red bricks
        "rubble_top": 15,   # sand scattered with broken stones
        "wall_face": 27,    # pale brick wall
        "wall_top": 18,     # flat brick cap seen from above
        "well_face": 24,    # stone rim around dark water
        "well_top": 23,     # the well hole
        "bound_face": 17,   # arena boundary wall
        "bound_top": 29,    # dark gravel along the boundary
    }
    index_names = [
        "sand", "sand_alt", "plaza", "hollow", "pillar_face", "pillar_top",
        "altar_face", "altar_top", "tower_face", "tower_top", "rubble_face",
        "rubble_top", "wall_face", "wall_top", "well_face", "well_top",
        "bound_face", "bound_top",
    ]

    tiles = {}
    for name, block in assignment.items():
        files = [f for f in os.listdir(tiles_dir) if f.startswith(f"{block:02d}_")]
        if not files:
            raise SystemExit(f"tileset: block {block} for '{name}' not found")
        cell = np.array(Image.open(os.path.join(tiles_dir, files[0])).convert("RGBA"))
        tile = _fit_tile(cell, name)
        tiles[name] = tile
        print(f"  {name:12s} <- block {block:2d} ({files[0]}) -> {tile.shape[1]}x{tile.shape[0]}")

    cols, rows = 5, 4
    atlas = np.zeros((rows * TILE, cols * TILE, 4), dtype=np.uint8)
    for i, name in enumerate(index_names):
        cx = (i % cols) * TILE
        cy = (i // cols) * TILE
        cell = tiles[name]
        if name in FLOOR_TILES:
            # The plain sand tiles are only a tint over the seamless desert
            # sheet: the sheet is the arena floor, the tile just keeps the
            # subtle speckle and the warm tone (PRD 2.3 rule 5 / Edge 4).
            cell = cell.copy()
            cell[:, :, 3] = (cell[:, :, 3].astype(np.float32) * FLOOR_ALPHA).astype(np.uint8)
        atlas[cy:cy + TILE, cx:cx + TILE] = cell
    ap.save_png(atlas, os.path.join(SPR, "tileset_arena.png"))
    _report("tileset", {"index_names": index_names, "tileSize": TILE,
                        "size": [cols * TILE, rows * TILE],
                        "assignment": assignment})
    print(f"tileset {cols * TILE}x{rows * TILE}")


def _fit_tile(cell, name):
    """Resample a tile cell to exactly 40x40 art px.

    Floor tiles are full-bleed (the transparent rim is filled by extending the
    neighbouring pixels inward).  Structural tiles are square-fitted so the
    object keeps its proportions.
    """
    from PIL import Image as PILImage
    img = PILImage.fromarray(cell, "RGBA")
    floor = name in ("sand", "sand_alt", "plaza", "hollow")
    if floor:
        arr = np.array(img)
        a = arr[:, :, 3]
        if (a == 0).any():
            # edge-extend: fill transparent pixels with the nearest opaque one
            filled = arr.copy()
            for _ in range(64):
                holes = filled[:, :, 3] == 0
                if not holes.any():
                    break
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    shifted = np.roll(filled, (dy, dx), axis=(0, 1))
                    take = holes & (shifted[:, :, 3] > 0)
                    filled[take, :3] = shifted[take, :3]
                    filled[take, 3] = shifted[take, 3]
                    holes = filled[:, :, 3] == 0
                if not holes.any():
                    break
            arr = filled
            img = PILImage.fromarray(arr, "RGBA")
    return np.array(img.resize((TILE, TILE), PILImage.LANCZOS))


# The model paints the two filled bars in a dark red / dark blue.  A gamma
# curve lifts the mid tones so the numbers stay readable against the black
# slot interior, without touching the hue.
BAR_GRADES = {"hp_bar": 0.6, "xp_bar": 0.6}


def _grade(arr, gamma):
    """Lift the dark end of the curve (v' = 255 * (v/255) ** gamma)."""
    out = arr.astype(np.float32).copy()
    out[:, :, :3] = 255.0 * np.power(np.clip(out[:, :, :3] / 255.0, 0, 1), gamma)
    return out.astype(np.uint8)


UI_TARGETS = {
    "hp_slot": (220, 14),
    "hp_bar": (216, 10),
    "xp_slot": (220, 8),
    "xp_bar": (216, 6),
    "ui_slot_active": (28, 28),
    "ui_slot_passive": (28, 28),
    "joystick_base": (120, 120),
    "dash_button": (64, 64),
    "rotate_hint": (64, 64),
    "rotate_button": (48, 48),
    "fullscreen_button": (48, 48),
    "berserk_badge": (32, 32),
    "quality_icon": (32, 32),
}

# sheet -> (columns, rows, names in reading order)
UI_SHEETS = {
    # The generated sheet draws them in this order: bronze empty frame,
    # steel empty frame, red filled bar, blue filled bar.
    "ui_bars": (1, 4, ["hp_slot", "xp_slot", "hp_bar", "xp_bar"]),
    "ui_icons": (3, 3, ["ui_slot_active", "ui_slot_passive", "joystick_base",
                        "dash_button", "rotate_hint", "rotate_button",
                        "fullscreen_button", "berserk_badge", "quality_icon"]),
}


def job_tiles_extract():
    """Cut every drawn tile out of the two generated sheets.

    The model does not honour a strict grid, so the tiles are found as
    connected components (they are separated by magenta gaps) and sorted
    row by row.  Each tile is written to assets/artifacts/work/tiles/ so the
    semantic assignment can be done by eye.
    """
    os.makedirs(os.path.join(WORK, "tiles"), exist_ok=True)
    found = []
    for sheet in ["tiles_a", "tiles_b"]:
        src = os.path.join(RAW, f"{sheet}.png")
        rgb = ap.load_rgb(src)
        bg = ap.sample_background(rgb)
        alpha = ap.remove_background(rgb, bg)
        rgb2, alpha2 = ap.recolor_shadow(rgb, alpha, bg)
        rgba = np.dstack([rgb2, alpha2])
        art, _mask = ap.to_art_space(rgba, block=6)
        h, w = art.shape[:2]
        boxes = ap.components(art, 120)
        # Only the big square blocks are tiles; the small crumbs are texture.
        tiles = []
        for b in boxes:
            x, y, bw, bh = b["bbox"]
            if bw < 12 or bh < 12:
                continue
            if abs(bw - bh) > max(bw, bh) * 0.45:
                continue
            tiles.append(b)
        rows = ap.group_rows(tiles, 8, row_tol=max(12, h // 8))
        for ri, row in enumerate(rows):
            row.sort(key=lambda b: b["bbox"][0])
            for bi, b in enumerate(row):
                found.append({"sheet": sheet, "row": ri, "col": bi,
                              "bbox": b["bbox"], "area": b["area"]})
        print(f"{sheet}: art {w}x{h}, {len(tiles)} tile blocks in {len(rows)} rows")
    for i, t in enumerate(found):
        t["index"] = i
        x, y, bw, bh = t["bbox"]
        cell = None
        print(f"  {i:2d} {t['sheet']} r{t['row']}c{t['col']} bbox={t['bbox']}")
    _report("tiles_found", found)


# Drawn by tools/make_ui_icons.py, not by the image model.
DRAWN_ICONS = ("rotate_hint", "rotate_button", "fullscreen_button")


def job_ui():
    """UI icon sheets -> individual transparent PNGs under assets/ui/.

    Every icon is re-fitted into the exact pixel size the HUD / touch
    controls expect, so nothing has to be stretched at runtime.

    The three icons that carry a *function* are not drawn by the image
    model - it cannot make a glyph a player can read.  They are drawn
    deterministically by tools/make_ui_icons.py and are skipped here.
    """
    out = {}
    for sheet, (cols, rows, names) in UI_SHEETS.items():
        src = os.path.join(RAW, f"{sheet}.png")
        rgb = ap.load_rgb(src)
        bg = ap.sample_background(rgb)
        alpha = ap.remove_background(rgb, bg)
        rgb2, alpha2 = ap.recolor_shadow(rgb, alpha, bg)
        rgba = np.dstack([rgb2, alpha2])
        art, _mask = ap.to_art_space(rgba, block=6)
        h, w = art.shape[:2]
        cw, ch = w / cols, h / rows
        for i, name in enumerate(names):
            if name in DRAWN_ICONS:
                continue
            cx = int(round((i % cols) * cw))
            cy = int(round((i // cols) * ch))
            ex = int(round((i % cols + 1) * cw))
            ey = int(round((i // cols + 1) * ch))
            cell = art[cy:ey, cx:ex]
            boxes = ap.components(cell, 12)
            items = ap.merge_row_items(boxes, 24)
            if not items:
                raise SystemExit(f"ui: empty cell {name}")
            g = _pick_group(items)
            icon = ap.crop(cell, g["bbox"])
            tw, th = UI_TARGETS[name]
            if name in BAR_GRADES:
                icon = _grade(icon, BAR_GRADES[name])
            icon = _pixelart_resize(icon, tw, th, colors=16)
            ap.save_png(icon, os.path.join(UI, f"{name}.png"))
            out[name] = {"size": [icon.shape[1], icon.shape[0]], "sheet": sheet}
            print(f"  {name:16s} {icon.shape[1]}x{icon.shape[0]}")
    _report("ui", out)


if __name__ == "__main__":
    job = sys.argv[1]
    if job == "player":
        job_player()
    elif job == "enemy":
        job_enemy(sys.argv[2])
    elif job == "enemy_legacy":
        job_enemy_legacy()
    elif job == "boss":
        job_boss()
    elif job == "tileset":
        job_tileset()
    elif job == "tiles_extract":
        job_tiles_extract()
    elif job == "ui":
        job_ui()
    else:
        raise SystemExit(f"unknown job {job}")
