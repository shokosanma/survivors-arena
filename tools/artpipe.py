"""Shared pixel-art pipeline for task 005 assets.

Pipeline (one pass per source sheet):

  1. source RGB  -> background key (solid magenta marker) removed with a
     border-connected flood fill, so baked drop shadows survive the key.
  2. baked shadows recoloured to the GDD dusk teal-blue (62,84,138).
  3. source RGBA -> art-pixel space (1 art px = 1 game px) by sampling the
     6x6 screen-pixel blocks on the detected art-pixel grid phase.
  4. art-pixel RGBA -> connected components -> visual rows -> frame groups
     (merged by horizontal gap) -> tight-cropped frames.

Everything downstream (assembling atlases, padding to a display aspect) is
deterministic and lives in `build_art_assets.py`.
"""

import json
import os

import cv2
import numpy as np
from PIL import Image

BG_TOL = 70           # RGB distance under which a pixel counts as background
SHADOW_RGB = (62, 84, 138)   # dusk teal-blue shadow
SHADOW_ALPHA = 168


# ---------------------------------------------------------------- loading


def load_rgb(path):
    return np.array(Image.open(path).convert("RGB")).astype(np.int16)


def sample_background(rgb):
    """Median colour of the image border -> the marker background colour."""
    h, w = rgb.shape[:2]
    border = np.concatenate([
        rgb[0, :, :], rgb[h - 1, :, :], rgb[:, 0, :], rgb[:, w - 1, :],
    ], axis=0)
    return np.median(border.astype(np.float32), axis=0).astype(np.int16)


# ------------------------------------------------------- background removal


def remove_background(rgb, bg):
    """Alpha=0 for background pixels.

    * background-like pixels connected to the image border (handles a soft
      gradient of the source backdrop)
    * pure background pixels enclosed by a subject (holes the subject art
      would otherwise trap)
    """
    dist = np.linalg.norm(rgb.astype(np.float32) - bg.astype(np.float32), axis=2)
    bg_like = (dist < BG_TOL).astype(np.uint8)
    _, labels = cv2.connectedComponents(bg_like, connectivity=4)
    border_labels = set(labels[0, :].tolist()) | set(labels[-1, :].tolist())
    border_labels |= set(labels[:, 0].tolist()) | set(labels[:, -1].tolist())
    border_labels.discard(0)
    border_bg = np.isin(labels, list(border_labels))
    pure_bg = dist < 25
    alpha = np.where(border_bg | pure_bg, 0, 255).astype(np.uint8)
    return alpha


def recolor_shadow(rgb, alpha, bg):
    """Repaint baked shadows with the GDD teal-blue, keeping their shape."""
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        rb = np.where(b > 0, r / np.maximum(b, 1), 0.0)
        gb = np.where(b > 0, g / np.maximum(b, 1), 9.9)
    bg_b = float(bg[2])
    shadow = (
        (rb >= 0.78) & (rb <= 1.20) & (gb <= 0.33)
        & (b >= bg_b * 0.38) & (b <= bg_b * 0.94)
        & (alpha > 0)
    )
    # Pure near-black cast shadows (the model paints them flat black instead
    # of shading the marker colour).  They are neutral/warm-dark, while the
    # sprite outlines are dark navy (green and blue clearly above red), so
    # "red above green" separates the two reliably.
    lum = rgb.max(axis=2)
    spread = lum - rgb.min(axis=2)
    # Flat near-black cast shadows only: a dark saturated red or brown is
    # artwork (a health bar, a leather strap), not a shadow.
    dark_neutral = (
        (rgb[:, :, 0] > rgb[:, :, 1] + 4) & (lum < 70) & (spread < 22)
        & (alpha > 0)
    )
    shadow = shadow | dark_neutral
    # Saturated magenta/purple shadow blobs: the model paints the cast
    # shadow in a purple the hue ratio above misses.  Nothing in this game
    # uses magenta, so such pixels are shadow.
    magenta_shadow = (
        (r > g + 30) & (b > g + 20) & (r < 220) & (alpha > 0)
    )
    shadow = shadow | magenta_shadow
    # Dark cool shadow blobs: the model also paints the cast shadow as a
    # flat dark indigo (blue far above red, green below red, overall dark).
    # No character in this game uses that colour.
    cool_shadow = (
        (b > r + 25) & (g < r + 12) & (rgb.max(axis=2) < 130) & (alpha > 0)
    )
    shadow = shadow | cool_shadow
    out = rgb.copy()
    out[shadow] = np.array(SHADOW_RGB, dtype=np.int16)
    a = alpha.copy()
    a[shadow] = SHADOW_ALPHA
    return out.astype(np.uint8), a


def source_to_rgba(path):
    """Source sheet -> RGBA at source resolution, background already keyed."""
    rgb = load_rgb(path)
    bg = sample_background(rgb)
    alpha = remove_background(rgb, bg)
    rgb2, alpha2 = recolor_shadow(rgb, alpha, bg)
    return np.dstack([rgb2, alpha2]), bg


# ---------------------------------------------------------- art-pixel grid


def detect_phase(rgba, block):
    """Find the (x, y) offset of the art-pixel grid.

    Art-block borders carry far more edge energy than block interiors, so the
    offset whose every `block`-th column/row lands on a border wins.
    """
    h, w = rgba.shape[:2]
    rgb = rgba[:, :, :3].astype(np.float32)
    alpha = rgba[:, :, 3].astype(np.float32) / 255.0
    gx = np.abs(np.diff(rgb, axis=1)).sum(axis=2) * alpha[:, :-1]
    gy = np.abs(np.diff(rgb, axis=0)).sum(axis=2) * alpha[:-1, :]

    def phase_score(energy, axis_len):
        scores = []
        for off in range(block):
            idx = np.arange(off, axis_len, block)
            idx = idx[idx < energy.shape[0]]
            scores.append(float(energy[idx].sum()) if len(idx) else -1.0)
        return int(np.argmax(scores))

    return phase_score(gx, w), phase_score(gy, h)


def to_art_space(rgba, block=6):
    """Resample RGBA onto the art-pixel grid (1 art px = 1 game px).

    Each block contributes the dominant colour of its opaque pixels; the
    block's mean alpha is preserved so translucent sprites stay translucent.

    Returns (art_rgba, shadow_mask).  The shadow mask marks the art pixels
    that belong to the recoloured cast shadow, so callers can exclude them
    from a sprite's body bounding box.
    """
    h, w = rgba.shape[:2]
    off_x, off_y = detect_phase(rgba, block)
    nx = max(1, int((w - off_x) // block))
    ny = max(1, int((h - off_y) // block))
    shadow_src = (np.all(rgba[:, :, :3] == np.array(SHADOW_RGB, dtype=np.uint8), axis=2)
                  & (rgba[:, :, 3] == SHADOW_ALPHA))
    out = np.zeros((ny, nx, 4), dtype=np.uint8)
    mask = np.zeros((ny, nx), dtype=bool)
    for j in range(ny):
        y0 = off_y + j * block
        y1 = min(h, y0 + block)
        for i in range(nx):
            x0 = off_x + i * block
            x1 = min(w, x0 + block)
            cell = rgba[y0:y1, x0:x1]
            if cell.size == 0:
                continue
            a = cell[:, :, 3]
            if float(a.mean()) < 8:
                continue
            opaque = a >= 200
            if opaque.any():
                src = cell[:, :, :3][opaque]
            else:
                src = cell[:, :, :3].reshape(-1, 3)
            out[j, i, :3] = np.median(src, axis=0)
            out[j, i, 3] = int(round(float(a.mean())))
            sh = shadow_src[y0:y1, x0:x1]
            mask[j, i] = sh.sum() * 2 > sh.size
    return out, mask


# ------------------------------------------------------------- components


def components(rgba, min_area):
    """Connected components of the non-transparent pixels -> tight bboxes."""
    alpha = rgba[:, :, 3]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(
        (alpha > 8).astype(np.uint8), connectivity=8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        boxes.append({"bbox": [int(x), int(y), int(w), int(h)], "area": int(area),
                      "cx": x + w / 2, "cy": y + h / 2})
    return boxes


def group_rows(boxes, row_count, row_tol=None):
    """Cluster components into visual rows by vertical centre."""
    if not boxes:
        return []
    if row_tol is None:
        row_tol = 120
    rows = []
    for b in sorted(boxes, key=lambda b: b["cy"]):
        for r in rows:
            if abs(r[0]["cy"] - b["cy"]) < row_tol:
                r.append(b)
                break
        else:
            rows.append([b])
    rows.sort(key=lambda r: min(b["cy"] for b in r))
    return rows


def merge_row_items(items, gap):
    """Merge horizontally-adjacent components (segmented bodies, glow blobs)."""
    items = sorted(items, key=lambda b: b["bbox"][0])
    merged = []
    for b in items:
        if merged:
            prev = merged[-1]
            px, py, pw, ph = prev["bbox"]
            bx, by, bw, bh = b["bbox"]
            gap_x = bx - (px + pw)
            gap_y = max(by - (py + ph), py - (by + bh))
            if gap_x <= gap and gap_y <= max(ph, bh):
                nx = min(px, bx)
                ny = min(py, by)
                nx2 = max(px + pw, bx + bw)
                ny2 = max(py + ph, by + bh)
                prev["bbox"] = [nx, ny, nx2 - nx, ny2 - ny]
                prev["area"] += b["area"]
                prev["cx"] = nx + (nx2 - nx) / 2
                prev["cy"] = ny + (ny2 - ny) / 2
                continue
        merged.append(dict(b))
    return merged


def crop(rgba, bbox):
    x, y, w, h = bbox
    return rgba[y:y + h, x:x + w]


def save_png(arr, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr, "RGBA").save(path)


def write_json(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2)
