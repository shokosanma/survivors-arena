"""Turn the raw AI pixel-art cuts into runtime-resolution assets.

The source sheets are 1536x1024 with 6 screen px per art pixel.  Every
asset is resampled on that grid (grid-aligned median sampling, so blocks
never drift) down to 1 art px = 1 screen px, which is the game's pixel
resolution.

Writes:
  assets/sprites/<name>.png        final runtime sprite (transparent)
  assets/ground/desert_ground.png   256x170 art-pixel ground tile (RGB)
  assets/artifacts/cut/<name>.png   the 6px-per-art-pixel intermediate
"""

import json
import os

import cv2
import numpy as np
from PIL import Image
from perfect_pixel.perfect_pixel import refine_grids

CUT = "assets/artifacts/cut"
SPR = "assets/sprites"
GROUND_DIR = "assets/ground"
GROUND_SRC = "assets/artifacts/raw/reference/ground_tex.png"

BLOCK = 6           # screen px per art px in the source sheets


def grid_sample(rgba, block=BLOCK):
    """Resample an RGBA image onto the art-pixel grid.

    The block phase is found from gradient energy: art-block borders carry
    far more edge energy than block interiors, so the offset whose every
    `block`-th column/row lands on a border wins.  Cells are then median
    sampled, which keeps the flat pixel-art look (no fractional resampling
    blur).
    """
    h, w = rgba.shape[:2]
    rgb = rgba[:, :, :3].astype(np.float32)
    alpha = rgba[:, :, 3].astype(np.float32) / 255.0
    gx = np.abs(np.diff(rgb, axis=1)).sum(axis=2) * alpha[:, :-1]
    gy = np.abs(np.diff(rgb, axis=0)).sum(axis=2) * alpha[:-1, :]

    def phase_score(energy, axis_len, block):
        scores = []
        for off in range(block):
            idx = np.arange(off, axis_len, block)
            idx = idx[idx < energy.shape[0]]
            scores.append(float(energy[idx].sum()) if len(idx) else -1.0)
        return int(np.argmax(scores))

    off_x = phase_score(gx, w, block)
    off_y = phase_score(gy, h, block)

    nx = max(1, int(round((w - off_x) / block)))
    ny = max(1, int(round((h - off_y) / block)))
    xs = [off_x + i * block for i in range(nx + 1)]
    ys = [off_y + j * block for j in range(ny + 1)]
    xs[-1], ys[-1] = w, h

    out = np.zeros((ny, nx, 4), dtype=np.uint8)
    for j in range(ny):
        for i in range(nx):
            cell = rgba[ys[j]:ys[j + 1], xs[i]:xs[i + 1]]
            if cell.size == 0:
                continue
            if float(cell[:, :, 3].mean()) < 128:
                continue
            mask = cell[:, :, 3] >= 200
            src = cell[:, :, :3][mask] if mask.any() else cell[:, :, :3].reshape(-1, 3)
            out[j, i, :3] = np.median(src, axis=0)
            out[j, i, 3] = 255
    return out


def median_downscale(arr, factor):
    h, w, c = arr.shape
    h2, w2 = h // factor, w // factor
    cropped = arr[:h2 * factor, :w2 * factor]
    blocks = cropped.reshape(h2, factor, w2, factor, c).transpose(0, 2, 4, 1, 3)
    return np.median(blocks, axis=(3, 4)).astype(np.uint8)


def build_sprites():
    os.makedirs(CUT, exist_ok=True)
    os.makedirs(SPR, exist_ok=True)
    report = {}
    for name in sorted(os.listdir(CUT)):
        if not name.endswith(".png"):
            continue
        src = Image.open(os.path.join(CUT, name)).convert("RGBA")
        art = grid_sample(np.array(src))
        Image.fromarray(art, "RGBA").save(os.path.join(SPR, name))
        report[name[:-4]] = {
            "native": [src.width, src.height],
            "final": [art.shape[1], art.shape[0]],
        }
        print(f"{name[:-4]:24s} {src.width}x{src.height} -> {art.shape[1]}x{art.shape[0]}")
    return report


def build_ground():
    os.makedirs(GROUND_DIR, exist_ok=True)
    src = np.array(Image.open(GROUND_SRC).convert("RGB"))
    art = grid_sample(np.dstack([src, np.full(src.shape[:2], 255, np.uint8)]))
    rgb = art[:, :, :3]
    path = os.path.join(GROUND_DIR, "desert_ground.png")
    Image.fromarray(rgb, "RGB").save(path)
    print("ground", path, rgb.shape[1], "x", rgb.shape[0])
    return path


def main():
    report = build_sprites()
    build_ground()
    with open("assets/artifacts/asset_build.json", "w") as fh:
        json.dump(report, fh, indent=2)


if __name__ == "__main__":
    main()
