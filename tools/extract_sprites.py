"""Cut pixel-art sprites out of the magenta-background source sheets.

Sources:
  roster.png   -> player + 5 monsters (style anchor for the project)
  props_fx.png -> 3 ruin props + 2 chain-lightning fx + 1 fire-ring fx

Background is removed with a border-connected flood of "background-like"
pixels, so baked drop shadows (a darker magenta) survive the key and can be
recoloured to the GDD's teal-blue shadow ramp.

Outputs:
  assets/sprites/<name>.png   (RGBA, transparent)
  assets/artifacts/cut_report.json
"""

import json
import os

import cv2
import numpy as np
from PIL import Image

RAW = "assets/artifacts/raw/reference"
OUT = "assets/sprites"
ART = "assets/artifacts"

BG_TOL = 70           # RGB distance under which a pixel counts as background
SHADOW_RGB = (62, 84, 138)   # dusk teal-blue shadow
SHADOW_ALPHA = 168


def load_rgb(path):
    return np.array(Image.open(path).convert("RGB")).astype(np.int16)


def remove_background(rgb, bg):
    """Alpha=0 for background pixels.

    Two rules, combined:
      * background-like pixels connected to the image border (handles the
        soft gradient of the source backdrop)
      * pure background pixels that are enclosed by a subject (holes the
        subject art would otherwise trap, e.g. a magenta patch under a
        beast's belly).  Enclosed *scorched* red stays, it is not pure bg.
    """
    dist = np.linalg.norm(rgb.astype(np.float32) - bg.astype(np.float32), axis=2)
    bg_like = (dist < BG_TOL).astype(np.uint8)
    _, labels = cv2.connectedComponents(bg_like, connectivity=4)
    border_labels = set(labels[0, :].tolist()) | set(labels[-1, :].tolist())
    border_labels |= set(labels[:, 0].tolist()) | set(labels[:, -1].tolist())
    border_labels.discard(0)   # label 0 = "not background-like", never background
    border_bg = np.isin(labels, list(border_labels))
    pure_bg = dist < 25
    alpha = np.where(border_bg | pure_bg, 0, 255).astype(np.uint8)
    return alpha


def recolor_shadow(rgb, alpha, bg):
    """Baked shadows are bg colour scaled down. Detect them and repaint with
    the GDD's teal-blue shadow colour, keeping their shape."""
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
    out = rgb.copy()
    out[shadow] = np.array(SHADOW_RGB, dtype=np.int16)
    a = alpha.copy()
    a[shadow] = SHADOW_ALPHA
    return out.astype(np.uint8), a


def components(rgba, min_area):
    """Connected components of the opaque pixels -> tight bboxes."""
    alpha = rgba[:, :, 3]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(
        (alpha > 8).astype(np.uint8), connectivity=8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        boxes.append({"bbox": [int(x), int(y), int(w), int(h)], "area": int(area),
                      "cy": y + h / 2})
    return boxes


def rows_of(boxes):
    """Cluster components into visual rows (by vertical centre), then order
    each row left-to-right."""
    rows = []
    for b in sorted(boxes, key=lambda b: b["cy"]):
        for r in rows:
            if abs(r[0]["cy"] - b["cy"]) < 120:
                r.append(b)
                break
        else:
            rows.append([b])
    return [sorted(r, key=lambda b: b["bbox"][0]) for r in rows]


def save_sprite(rgba, bbox, name):
    x, y, w, h = bbox
    crop = rgba[y:y + h, x:x + w]
    img = Image.fromarray(crop, "RGBA")
    path = os.path.join(OUT, name + ".png")
    img.save(path)
    return {"name": name, "path": path, "bbox_in_source": bbox,
            "size": [img.width, img.height]}


def process(src, bg, name_rows, min_area):
    rgb = load_rgb(os.path.join(RAW, src))
    alpha = remove_background(rgb, bg)
    rgb2, alpha2 = recolor_shadow(rgb, alpha, bg)
    rgba = np.dstack([rgb2, alpha2])
    boxes = components(rgba, min_area)
    rows = rows_of(boxes)
    expected = sum(len(r) for r in name_rows)
    print(f"{src}: {len(boxes)} components in {len(rows)} rows (expected {expected})")
    if len(boxes) != expected or len(rows) != len(name_rows):
        for i, r in enumerate(rows):
            print("   row", i, [(b["bbox"], b["area"]) for b in r])
        raise SystemExit(f"component count mismatch for {src}")
    results = []
    for row, names in zip(rows, name_rows):
        for b, name in zip(row, names):
            results.append(save_sprite(rgba, b["bbox"], name))
            print("  ->", name, b["bbox"])
    return results


def main():
    os.makedirs(OUT, exist_ok=True)
    report = {}

    roster_bg = np.array([184, 37, 194], dtype=np.int16)
    report["roster"] = process(
        "roster.png", roster_bg,
        [["player_lightpicker",
          "enemy_beast_spines",
          "enemy_beast_crystal"],
         ["enemy_sac_brown",
          "enemy_golem_sand",
          "enemy_statue_guard"]],
        min_area=20000)

    props_bg = np.array([125, 4, 85], dtype=np.int16)
    report["props"] = process(
        "props_fx.png", props_bg,
        [["prop_pillar_broken",
          "prop_ruin_wall",
          "prop_rubble_pile"],
         ["fx_chain_lightning",
          "fx_fire_ring",
          "fx_chain_lightning_b"]],
        min_area=8000)

    with open(os.path.join(ART, "cut_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    print("wrote", os.path.join(ART, "cut_report.json"))


if __name__ == "__main__":
    main()
