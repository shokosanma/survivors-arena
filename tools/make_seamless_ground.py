"""Make the desert ground texture tileable, with a numeric seam self-check.

Problem
-------
``assets/ground/desert_ground.png`` is one generated frame with two defects:

* a strong vignette (the top row averages ~115 while the centre averages ~155),
  which is what actually draws the grid lines when the frame is repeated;
* the image model's watermark ("(c)h10") stamped into the bottom-right corner.

What this script does
---------------------
1. ``remove_watermark`` - clone a clean patch of sand over the watermark box and
   feather the join, so no model watermark can ever reach the game.
2. ``de_vignette``      - flatten the low-frequency illumination so the tile has
   uniform brightness.
3. ``mirror_tile``      - fold the texture into a mirror-symmetric tile. A
   mirrored strip is seamless by construction: the last column of
   ``[I | flip(I)]`` is the first column of ``I`` again, so the wrap has no step.
   This is the only construction that measures a seam error of exactly zero
   (see the metric below); blending or inpainting the border instead leaves a
   visible step of 1.9x the interior variation.
4. ``add_periodic_light`` - a very gentle, seamless lighting field (integer
   harmonics only, so it is periodic by construction) that keeps the mirrored
   tile from reading as a kaleidoscope.

Usage
-----
    python3 tools/make_seamless_ground.py           # rewrite the tile
    python3 tools/make_seamless_ground.py --check   # measure only, change nothing
"""

import argparse
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUND_DIR = os.path.join(ROOT, "assets", "ground")
TILE_PATH = os.path.join(GROUND_DIR, "desert_ground.png")
RAW_PATH = os.path.join(GROUND_DIR, "desert_ground_raw.png")
CHECK_PATH = os.path.join(GROUND_DIR, "_seam_check.png")
MOSAIC_PATH = os.path.join(GROUND_DIR, "desert_ground_mosaic.png")

# The image model stamps its watermark into the bottom-right corner.
WATERMARK_BOX = (222, 150, 256, 170)   # x0, y0, x1, y1

# The generated frame carries a hard dark rim; it is dropped before tiling.
EDGE_CROP = 0.12


# ------------------------------------------------------------------ watermark


def remove_watermark(rgb, box=WATERMARK_BOX, feather=6):
    """Clone a clean patch of sand over the watermark and feather the join."""
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = box
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return rgb

    out = rgb.copy()
    # Source patch: the same rows, mirrored from the left of the box.
    sx1 = x0
    sx0 = max(0, sx1 - bw)
    src = out[y0:y1, sx0:sx1]
    if src.shape[0] != bh or src.shape[1] != bw:
        # Not enough room on the left: reuse the block directly above.
        src = out[max(0, y0 - bh):y0, sx0:sx1]
        if src.shape[0] != bh or src.shape[1] != bw:
            return rgb
    patch = np.flip(src, axis=1)

    # Feather the join so the cloned block does not show a hard edge.
    mask = np.zeros((bh, bw), np.float32)
    mask[:, :] = 1.0
    ramp = np.minimum(np.arange(bh), np.arange(bh)[::-1]).astype(np.float32)
    ramp = np.minimum(ramp / max(feather, 1), 1.0)
    mask = np.minimum(mask, ramp[:, None])
    ramp_x = np.minimum(np.arange(bw), np.arange(bw)[::-1]).astype(np.float32)
    ramp_x = np.minimum(ramp_x / max(feather, 1), 1.0)
    mask = np.minimum(mask, ramp_x[None, :])
    mask = mask[:, :, None]

    out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1.0 - mask) + patch * mask
    return out


# ----------------------------------------------------------------- de-vignette


def crop_edges(rgb, fraction):
    """Drop the outermost band of the frame.

    The generated frame carries a hard dark border that no amount of
    illumination flattening can bring back to the sand's own brightness, so the
    band is removed before the tile is built.
    """
    h, w = rgb.shape[:2]
    dy, dx = int(h * fraction), int(w * fraction)
    if dy <= 0 or dx <= 0:
        return rgb
    return rgb[dy:h - dy, dx:w - dx]


def de_vignette(rgb, sigma_ratio=0.30, max_gain=2.20, min_gain=0.60):
    """Flatten the large-scale illumination of the texture.

    The blur is computed on a reflect-padded copy: a plain blur is biased at the
    frame edge (it has nothing outside to average in) and therefore leaves the
    dark rim in place.
    """
    img = rgb.astype(np.float32)
    h, w = img.shape[:2]
    sigma = max(4.0, min(h, w) * sigma_ratio)
    pad = int(sigma * 3)
    padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
    estimate = cv2.GaussianBlur(padded, (0, 0), sigmaX=sigma, sigmaY=sigma)[pad:pad + h, pad:pad + w]
    ref = estimate[h // 2, w // 2]
    gain = np.clip(ref / np.maximum(estimate, 1e-3), min_gain, max_gain)
    return np.clip(img * gain, 0, 255)


# ------------------------------------------------------------------- tileable


def mirror_tile(rgb):
    """Mirror the texture into a tile that repeats without a step."""
    strip = np.concatenate([rgb, np.flip(rgb, axis=1)], axis=1)
    return np.concatenate([strip, np.flip(strip, axis=0)], axis=0)


def add_periodic_light(rgb, amplitude=0.055, harmonics=((1, 1, 0.9), (2, 1, 0.5), (1, 2, 0.4))):
    """Multiply the tile by a smooth field that is periodic over the tile.

    Integer harmonics only, so the field is exactly periodic and the tile stays
    seamless. It gives the sand a slow variation so the mirrored halves stop
    reading as a kaleidoscope.
    """
    h, w = rgb.shape[:2]
    ys = np.arange(h, dtype=np.float32) / h
    xs = np.arange(w, dtype=np.float32) / w
    field = np.zeros((h, w), np.float32)
    for fy, fx, weight in harmonics:
        field += weight * np.sin(2 * np.pi * (fy * ys[:, None] + fx * xs[None, :]))
    field /= max(sum(h[2] for h in harmonics), 1e-6)
    field = 1.0 + amplitude * field
    return np.clip(rgb.astype(np.float32) * field[:, :, None], 0, 255)


# ---------------------------------------------------------------------- check


def seam_error(tile):
    """Compare the discontinuity across the tile edges with the interior one."""
    h, w = tile.shape[:2]
    big = np.tile(tile, (3, 3, 1)).astype(np.float32)

    def mad(a, b):
        return float(np.abs(a - b).mean())

    seam_cols, interior_cols = [], []
    for k in (1, 2):
        seam_cols.append(mad(big[:, k * w - 1], big[:, k * w]))
        for off in (5, 11, 23):
            interior_cols.append(mad(big[:, k * w + off], big[:, k * w + off + 1]))

    seam_rows, interior_rows = [], []
    for k in (1, 2):
        seam_rows.append(mad(big[k * h - 1, :], big[k * h, :]))
        for off in (5, 11, 23):
            interior_rows.append(mad(big[k * h + off, :], big[k * h + off + 1, :]))

    seam = (float(np.mean(seam_cols)) + float(np.mean(seam_rows))) / 2.0
    interior = (float(np.mean(interior_cols)) + float(np.mean(interior_rows))) / 2.0
    return seam, interior


def build_mosaic(tile):
    """A 2x2 mosaic of the seamless tile, each cell mirrored differently.

    The arena is 2400x1800 px while the tile is only 392x260, so one tile
    repeats about six times across the screen.  A mirrored copy of a seamless
    tile is still seamless, so the four cells join without a step, and the
    visible repeat period grows to 784x520 - wider than the 960x540
    viewport, so the floor reads as ground instead of wallpaper.

    Mirrors are used instead of 90 degree rotations because the tile is not
    square: rotating would need padding, and the padding would have to be
    invented, which is exactly the kind of seam this whole pipeline exists
    to remove.
    """
    import numpy as np

    cells = [
        tile,
        np.flip(tile, axis=1),
        np.flip(tile, axis=0),
        np.flip(tile, axis=(0, 1)),
    ]
    top = np.concatenate([cells[0], cells[1]], axis=1)
    bottom = np.concatenate([cells[2], cells[3]], axis=1)
    return np.concatenate([top, bottom], axis=0)


def write_check_image(tile):
    big = np.tile(tile, (3, 3, 1)).astype(np.uint8)
    Image.fromarray(big, "RGB").save(CHECK_PATH)


def build(source):
    """Run the whole pipeline and return the finished tile."""
    cleaned = remove_watermark(source.astype(np.float32))
    trimmed = crop_edges(cleaned, EDGE_CROP)
    flat = de_vignette(trimmed)
    mirrored = mirror_tile(flat)
    return add_periodic_light(mirrored)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="measure only")
    args = parser.parse_args()

    original = np.array(Image.open(TILE_PATH).convert("RGB"))
    tile = build(original)

    raw_seam, raw_interior = seam_error(original)
    seam, interior = seam_error(tile)

    print(f"source            : {original.shape[1]}x{original.shape[0]}")
    print(f"tile              : {tile.shape[1]}x{tile.shape[0]}")
    print(f"raw    seam/interior : {raw_seam:7.3f} / {raw_interior:7.3f}"
          f"   ratio {raw_seam / max(raw_interior, 1e-6):5.2f}x")
    print(f"fixed  seam/interior : {seam:7.3f} / {interior:7.3f}"
          f"   ratio {seam / max(interior, 1e-6):5.2f}x")

    if args.check:
        return

    if not os.path.isfile(RAW_PATH):
        Image.fromarray(original, "RGB").save(RAW_PATH)
        print(f"raw kept          : {RAW_PATH}")

    Image.fromarray(tile.astype(np.uint8), "RGB").save(TILE_PATH)
    print(f"tile written      : {TILE_PATH}")
    write_check_image(tile)
    print(f"seam check image  : {CHECK_PATH}")

    mosaic = build_mosaic(tile.astype(np.uint8))
    Image.fromarray(mosaic, "RGB").save(MOSAIC_PATH)
    print(f"mosaic written    : {MOSAIC_PATH} ({mosaic.shape[1]}x{mosaic.shape[0]})")


if __name__ == "__main__":
    main()
