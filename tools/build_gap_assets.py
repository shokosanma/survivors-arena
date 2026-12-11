"""Turn the generated gap-fill sources into runtime-ready assets.

Sources live in assets/artifacts/raw/gapfill/.  Each one is keyed off the
magenta marker background, resampled onto the art-pixel grid, tight-cropped
and re-fitted into the exact canvas the runtime expects, so nothing has to
be stretched at runtime.

Jobs:
    icons   12 skill / trait icons   -> assets/ui/icon_<id>.png        (28x28)
    fx       7 spell sprites         -> assets/sprites/fx_<id>.png
    marks    3 enemy status marks    -> assets/marks/mark_<id>.png     (20x20)
    boss     roar / shatter / berserk overlay + screen vignette
"""

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artpipe as ap  # noqa: E402

RAW = "assets/artifacts/raw/gapfill"
UI = "assets/ui"
SPR = "assets/sprites"
MARKS = "assets/marks"
WORK = "assets/artifacts/work/gapfill"

os.makedirs(MARKS, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

ICONS = [
    "returning_blades", "chain_lightning", "scorching_field", "stinger_swarm",
    "frost_nova", "blood_scythe",
    "swift_stride", "bloodline", "scavenging_intuition", "swift_casting",
    "fatal_weakness", "sharpening",
]

FX = {
    "blade": 28, "scythe": 28, "frost": 32, "sand_arc": 32,
    "dust": 16, "rock": 16, "stinger": 16,
}

MARKS_LIST = ["frozen", "burning", "slowed"]


# ------------------------------------------------------------------ helpers


def pixelart_resize(arr, w, h, colors=16):
    """Area-average downscale + palette re-quantise (hard pixel art)."""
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


def marker_color(rgb):
    """The dominant colour of the image = the marker background.

    Sampling the border fails when the model dresses the subject in a dark
    panel: the border then reports the panel colour and the magenta plate
    inside survives as foreground.  The mode of the whole image is the
    marker, whatever frame the model wrapped it in.
    """
    q = (rgb >> 3).astype(np.int32)
    key = q[:, :, 0] * 1024 + q[:, :, 1] * 32 + q[:, :, 2]
    vals, counts = np.unique(key, return_counts=True)
    k = int(vals[int(counts.argmax())])
    return np.array([(k // 1024) * 8 + 4, ((k // 32) % 32) * 8 + 4, (k % 32) * 8 + 4],
                     dtype=np.int16)


def key_out(rgb, bg, tol=70):
    """Alpha=0 for every pixel close to the marker colour.

    The removal is global, not border-connected: a framed plate is filled
    with the marker colour too, and it must go as well.
    """
    dist = np.linalg.norm(rgb.astype(np.float32) - bg.astype(np.float32), axis=2)
    near = dist < tol
    # soft marker edges: keep a narrow halo, drop the far tail
    alpha = np.where(near, 0, 255).astype(np.uint8)
    return alpha


def art_source(path, block=6, center=0.72):
    """Source PNG -> art-pixel RGBA + the painted cast-shadow mask.

    `center` crops the middle of the frame: the model often dresses a single
    subject in a decorative panel or drops a logo in a corner, and both sit
    outside the middle band.
    """
    rgb = ap.load_rgb(path).astype(np.uint8)
    bg = marker_color(rgb)
    alpha = key_out(rgb, bg)
    rgb, alpha = remove_plate(rgb, alpha, min_share=0.35)
    rgb2, alpha2 = ap.recolor_shadow(rgb, alpha, bg)
    art, mask = ap.to_art_space(np.dstack([rgb2, alpha2]), block=block)
    if center < 1.0:
        h, w = art.shape[:2]
        x0, x1 = int(w * (1 - center) / 2), int(w * (1 + center) / 2)
        y0, y1 = int(h * (1 - center) / 2), int(h * (1 + center) / 2)
        art = art[y0:y1, x0:x1]
        mask = mask[y0:y1, x0:x1]
    return art, mask


def subject(art, shadow_mask=None, min_area=6):
    """Tight bbox of the subject, ignoring the painted cast shadow.

    A decorative panel the model wraps a subject in runs into the image edge
    while the subject does not; but a subject may also be cropped by the
    frame, so the inner pieces only win when they are about as big as the
    biggest one.
    """
    if shadow_mask is not None:
        art = art.copy()
        art[shadow_mask] = 0
    h, w = art.shape[:2]
    boxes = ap.components(art, min_area)
    if not boxes:
        return None

    def touches_border(b):
        bx, by, bw, bh = b["bbox"]
        return bx <= 0 or by <= 0 or bx + bw >= w or by + bh >= h

    boxes.sort(key=lambda b: b["area"], reverse=True)
    biggest = boxes[0]
    inner = [b for b in boxes if not touches_border(b)]
    if inner and max(b["area"] for b in inner) >= biggest["area"] * 0.45:
        pool = inner
    else:
        pool = boxes
    base = max(pool, key=lambda b: b["area"])

    # Union of the significant pieces (symbol + glow + sparks), but fall back
    # to the single biggest piece when the union is mostly unrelated speckle.
    floor = max(min_area, base["area"] * 0.08)
    keep = [b for b in pool if b["area"] >= floor]
    if not keep:
        keep = [base]
    x0 = min(b["bbox"][0] for b in keep)
    y0 = min(b["bbox"][1] for b in keep)
    x1 = max(b["bbox"][0] + b["bbox"][2] for b in keep)
    y1 = max(b["bbox"][1] + b["bbox"][3] for b in keep)
    union = [x0, y0, x1 - x0, y1 - y0]
    ba = base["bbox"]
    if union[2] * union[3] > (ba[2] * ba[3]) * 2.6:
        return ba
    return union


def fit_into(arr, box_w, box_h, colors=16, margin=0):
    """Scale a subject to fit a box (keeping aspect) and centre it."""
    sub = arr
    scale = min(box_w / sub.shape[1], box_h / sub.shape[0])
    nw = max(1, int(round(sub.shape[1] * scale)))
    nh = max(1, int(round(sub.shape[0] * scale)))
    if nw < sub.shape[1] or nh < sub.shape[0]:
        img = pixelart_resize(sub, nw, nh, colors=colors)
    else:
        img = np.array(Image.fromarray(sub, "RGBA").resize((nw, nh), Image.NEAREST))
    out = np.zeros((box_h, box_w, 4), dtype=np.uint8)
    ox = max(0, (box_w - nw) // 2)
    oy = max(0, (box_h - nh) // 2)
    sw, sh = min(nw, box_w - ox), min(nh, box_h - oy)
    if sw > 0 and sh > 0:
        out[oy:oy + sh, ox:ox + sw] = img[:sh, :sw]
    return out


def write_report(name, data):
    with open(os.path.join(WORK, f"{name}.json"), "w") as fh:
        json.dump(data, fh, indent=2)


# -------------------------------------------------------------------- jobs


def remove_plate(rgb, alpha, rounds=1, min_share=0.22, tol=22):
    """Strip the flat plate the model puts behind a subject.

    The plate is one uniform colour covering a large share of the frame;
    after the marker background is keyed it becomes the dominant remaining
    colour, so it can be removed by colour distance.  The share gate keeps
    the step from eating a subject that happens to be the biggest blob.
    """
    out_rgb = rgb.copy()
    out_a = alpha.copy()
    for _ in range(rounds):
        vis = out_a > 8
        total = int(vis.sum())
        if not total:
            break
        px = out_rgb[vis].astype(np.int32)
        q = px >> 3
        key = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
        vals, counts = np.unique(key, return_counts=True)
        k = int(vals[int(counts.argmax())])
        if counts.max() / total < min_share:
            break
        plate = np.array([(k // 1024) * 8 + 4, ((k // 32) % 32) * 8 + 4,
                          (k % 32) * 8 + 4], dtype=np.int32)
        d = np.linalg.norm(out_rgb.astype(np.float32) - plate.astype(np.float32), axis=2)
        out_a[(d < tol) & (out_a > 8)] = 0
    return out_rgb, out_a


def sheet_symbols(src, n_cols=2, n_rows=2, block=6):
    """Cut the symbols out of a multi-symbol sheet.

    The model frames each symbol with a plate and a drawn border, and
    captions it with junk text; all three are flat or thin.  A real symbol
    is a compact solid blob, so keep the components that are both chunky
    and solid, then cluster them onto the sheet grid and keep the biggest
    component of each cell.
    """
    rgb = ap.load_rgb(src).astype(np.uint8)
    bg = marker_color(rgb)
    alpha = key_out(rgb, bg)
    rgb, alpha = remove_plate(rgb, alpha, min_share=0.22)
    rgb2, alpha2 = ap.recolor_shadow(rgb, alpha, bg)
    art, mask = ap.to_art_space(np.dstack([rgb2, alpha2]), block=block)

    keep = []
    for b in ap.components(art, 8):
        x, y, w, h = b["bbox"]
        fill = b["area"] / float(max(1, w * h))
        if fill >= 0.25 and min(w, h) >= 8:
            keep.append(b)
    if not keep:
        return []
    keep.sort(key=lambda b: b["area"], reverse=True)

    k = n_cols * n_rows
    pts = np.array([[b["cx"], b["cy"]] for b in keep], dtype=np.float64)
    areas = np.array([b["area"] for b in keep], dtype=np.float64)
    cent = pts[:min(k, len(keep))].copy()
    assign = np.zeros(len(keep), dtype=int)
    for _ in range(30):
        d = ((pts[:, None, :] - cent[None, :, :]) ** 2).sum(axis=2)
        assign = d.argmin(axis=1)
        moved = False
        for j in range(len(cent)):
            m = assign == j
            if m.any():
                w = areas[m][:, None]
                new = (pts[m] * w).sum(axis=0) / w.sum()
                if not np.allclose(new, cent[j]):
                    moved = True
                cent[j] = new
        if not moved:
            break

    out = []
    for j in range(len(cent)):
        m = np.where(assign == j)[0]
        if not len(m):
            out.append((cent[j], None))
            continue
        best = max(m, key=lambda i: areas[i])
        b = keep[best]
        x, y, w, h = b["bbox"]
        crop = art[y:y + h, x:x + w].copy()
        crop[mask[y:y + h, x:x + w]] = 0
        out.append((cent[j], crop))

    # place every cluster on the sheet grid: split the clusters into rows by
    # their vertical position, then number the columns inside each row.
    idx = sorted(range(len(out)), key=lambda j: out[j][0][1])
    per_row = max(1, len(out) // n_rows)
    grid = {}
    for r in range(n_rows):
        row_idx = idx[r * per_row:(r + 1) * per_row] if r < n_rows - 1 else idx[r * per_row:]
        if not row_idx:
            continue
        row_idx.sort(key=lambda j: out[j][0][0])
        for c, j in enumerate(row_idx):
            grid[(r, c)] = out[j][1]
    return grid


def job_sheet(src, picks, cols=2, rows=2, cell=28, subject=22,
              out_dir=UI, prefix="icon_", colors=16):
    """Write the symbols of a sheet into individual canvases.

    `picks` maps a name to its (row, col) cell in the sheet.
    """
    grid = sheet_symbols(src, n_cols=cols, n_rows=rows)
    for name, (r, c) in picks.items():
        sym = grid.get((r, c))
        if sym is None:
            print(f"  !! {prefix}{name}: sheet cell ({r},{c}) missing")
            continue
        fitted = fit_into(sym, subject, subject, colors=colors)
        canvas = np.zeros((cell, cell, 4), dtype=np.uint8)
        o = (cell - subject) // 2
        canvas[o:o + subject, o:o + subject] = fitted
        ap.save_png(canvas, os.path.join(out_dir, f"{prefix}{name}.png"))
        print(f"  {prefix}{name:22s} {cell}x{cell} (sheet cell {r},{c}: {sym.shape[1]}x{sym.shape[0]})")


def job_icons():
    out = {}
    for icon_id in ICONS:
        src = os.path.join(RAW, f"icon_{icon_id}.png")
        art, mask = art_source(src)
        bbox = subject(art, mask)
        if bbox is None:
            print(f"  !! icon_{icon_id}: no subject found")
            continue
        x, y, w, h = bbox
        crop = art[y:y + h, x:x + w].copy()
        cm = mask[y:y + h, x:x + w]
        crop[cm] = 0
        fitted = fit_into(crop, 22, 22, colors=16)
        canvas = np.zeros((28, 28, 4), dtype=np.uint8)
        canvas[3:25, 3:25] = fitted
        ap.save_png(canvas, os.path.join(UI, f"icon_{icon_id}.png"))
        out[icon_id] = {"size": [28, 28], "subject": [w, h], "bbox": bbox}
        print(f"  icon_{icon_id:24s} 28x28 (subject {w}x{h})")
    write_report("icons", out)
    return out


def job_fx():
    out = {}
    for fx_id, size in FX.items():
        src = os.path.join(RAW, f"fx_{fx_id}.png")
        art, mask = art_source(src)
        bbox = subject(art, mask)
        if bbox is None:
            print(f"  !! fx_{fx_id}: no subject found")
            continue
        x, y, w, h = bbox
        crop = art[y:y + h, x:x + w].copy()
        crop[mask[y:y + h, x:x + w]] = 0
        fitted = fit_into(crop, size, size, colors=20)
        ap.save_png(fitted, os.path.join(SPR, f"fx_{fx_id}.png"))
        out[fx_id] = {"size": [size, size], "subject": [w, h], "bbox": bbox}
        print(f"  fx_{fx_id:12s} {size}x{size} (subject {w}x{h})")
    write_report("fx", out)
    return out


def job_marks():
    out = {}
    for mark_id in MARKS_LIST:
        # frozen / slowed have a second pass with a truly hollow centre
        src = os.path.join(RAW, {"frozen": "mark_frozen2.png",
                                 "slowed": "mark_slowed2.png"}.get(
                                     mark_id, f"mark_{mark_id}.png"))
        art, mask = art_source(src)
        bbox = subject(art, mask)
        if bbox is None:
            print(f"  !! mark_{mark_id}: no subject found")
            continue
        x, y, w, h = bbox
        crop = art[y:y + h, x:x + w].copy()
        crop[mask[y:y + h, x:x + w]] = 0
        fitted = fit_into(crop, 20, 20, colors=20)
        ap.save_png(fitted, os.path.join(MARKS, f"mark_{mark_id}.png"))
        out[mark_id] = {"size": [20, 20], "subject": [w, h], "bbox": bbox}
        print(f"  mark_{mark_id:12s} 20x20 (subject {w}x{h})")
    write_report("marks", out)
    return out


def _boss_frames(src, cell=64, cols=2, rows=2):
    """2x2 boss sheet -> list of cell-sized RGBA frames."""
    art, mask = art_source(src, center=1.0)
    h, w = art.shape[:2]
    cw, ch = w / cols, h / rows
    frames = []
    for ry in range(rows):
        for rx in range(cols):
            x0 = int(round(rx * cw))
            x1 = int(round((rx + 1) * cw))
            y0 = int(round(ry * ch))
            y1 = int(round((ry + 1) * ch))
            cell_img = art[y0:y1, x0:x1]
            cell_mask = mask[y0:y1, x0:x1]
            bbox = subject(cell_img, cell_mask)
            if bbox is None:
                print("  !! empty boss cell", rx, ry)
                frames.append(None)
                continue
            x, y, w, h = bbox
            crop = cell_img[y:y + h, x:x + w].copy()
            crop[cell_mask[y:y + h, x:x + w]] = 0
            frames.append(fit_into(crop, cell, cell, colors=24))
    return frames


def _rim_layer(arr):
    """Turn a boss sprite into a red rage layer.

    The silhouette edge keeps a high alpha and a hot crimson colour, the
    flat body keeps a low alpha crimson tint: drawn over any phase sprite
    the boss reads as glowing with berserk rage while the phase art stays
    visible underneath.
    """
    import cv2
    a = arr[:, :, 3]
    solid = (a > 8).astype(np.uint8)
    if not solid.any():
        return arr
    eroded = cv2.erode(solid, np.ones((3, 3), np.uint8), iterations=1)
    rim = (solid - eroded) > 0
    out = np.zeros_like(arr)
    edge = np.stack([np.full(a.shape, 250), np.full(a.shape, 52),
                      np.full(a.shape, 34)], axis=2).astype(np.uint8)
    body = np.stack([np.full(a.shape, 214), np.full(a.shape, 30),
                     np.full(a.shape, 40)], axis=2).astype(np.uint8)
    out[:, :, :3] = np.where(rim[:, :, None], edge, body)
    alpha = np.zeros(a.shape, dtype=np.uint8)
    alpha[rim] = 235
    alpha[solid > 0] = np.maximum(alpha[solid > 0], 62)
    out[:, :, 3] = alpha
    out[out[:, :, 3] < 8] = 0
    return out


def job_boss():
    out = {}

    for name in ("roar", "shatter"):
        src = os.path.join(RAW, f"boss_{name}.png")
        frames = _boss_frames(src)
        if any(f is None for f in frames):
            print(f"  !! boss_{name}: missing frames")
            continue
        atlas = np.zeros((64 * 2, 64 * 2, 4), dtype=np.uint8)
        bboxes = {}
        for i, f in enumerate(frames):
            cx = (i % 2) * 64
            cy = (i // 2) * 64
            atlas[cy:cy + 64, cx:cx + 64] = f
            ap.save_png(f, os.path.join(WORK, f"boss_{name}_{i}.png"))
            ys, xs = np.where(f[:, :, 3] > 8)
            if len(xs):
                bboxes[f"{name}_{i}"] = [cx + int(xs.min()), cy + int(ys.min()),
                                        int(xs.max() - xs.min() + 1),
                                        int(ys.max() - ys.min() + 1)]
            else:
                bboxes[f"{name}_{i}"] = [cx, cy, 64, 64]
        ap.save_png(atlas, os.path.join(SPR, f"boss_{name}.png"))
        out[name] = {"size": [128, 128], "bboxes": bboxes}
        print(f"  boss_{name:8s} atlas 128x128  {bboxes}")

    # Berserk overlay: a red rage layer derived from the canonical phase
    # sprite, so it sits exactly on the boss silhouette and can be drawn over
    # ANY of the three phases (they share the same shape).
    src = os.path.join(SPR, "boss_overseer.png")
    arr = np.array(Image.open(src).convert("RGBA"))
    phase = arr[0:64, 0:64]
    rim_layer = _rim_layer(phase)
    ap.save_png(rim_layer, os.path.join(SPR, "boss_berserk_overlay.png"))
    ys, xs = np.where(rim_layer[:, :, 3] > 8)
    out["berserk_overlay"] = {"size": [64, 64],
                               "bbox": [int(xs.min()), int(ys.min()),
                                        int(xs.max() - xs.min() + 1),
                                        int(ys.max() - ys.min() + 1)] if len(xs) else [0, 0, 64, 64]}
    print(f"  boss_berserk_overlay 64x64 (red rage layer from phase_1 silhouette)")

    # screen vignette: keep the red border ring, drop the magenta centre
    src = os.path.join(RAW, "screen_berserk_vignette.png")
    rgb = ap.load_rgb(src).astype(np.uint8)
    bg = marker_color(rgb)
    alpha = key_out(rgb, bg)
    rgba = np.dstack([rgb, alpha])
    vig = pixelart_resize(rgba, 480, 270, colors=24)
    ap.save_png(vig, os.path.join(UI, "screen_berserk_vignette.png"))
    out["vignette"] = {"size": [480, 270]}
    print("  screen_berserk_vignette 480x270")

    write_report("boss", out)
    return out


if __name__ == "__main__":
    which = sys.argv[1:] or ["icons", "fx", "marks", "boss"]
    for w in which:
        print(f"[{w}]")
        if w == "fix4":
            job_sheet(os.path.join(RAW, "icons_fix4.png"),
                      {"returning_blades": (0, 0), "scorching_field": (0, 1),
                       "swift_casting": (1, 1)}, cols=2, rows=2)
            continue
        if w == "fix2":
            job_sheet(os.path.join(RAW, "icons_fix2.png"),
                      {"fatal_weakness": (0, 0), "frost_nova": (0, 1),
                       "stinger_swarm": (1, 1), "blood_scythe": (1, 2)},
                      cols=3, rows=2)
            continue
        if w == "fxfix":
            # fx_fix4 is a 4x3 sheet; pick the bold red crescent, the dust
            # cloud, the rock and the wasp.
            # the small sprites need a coarser art grid so a 16 px sprite is
            # a 1:1 (or 2:1) reduction instead of a 3:1 mush
            grid = sheet_symbols(os.path.join(RAW, "fx_fix4.png"), n_cols=4, n_rows=3)
            small = sheet_symbols(os.path.join(RAW, "fx_fix4.png"), n_cols=4, n_rows=3,
                                  block=12)
            picks = {"scythe": ((1, 0), 28, grid), "dust": ((1, 1), 16, small),
                     "rock": ((2, 1), 16, small), "stinger": ((2, 2), 16, small)}
            for name, (cell_rc, size, src_grid) in picks.items():
                sym = src_grid.get(cell_rc)
                if sym is None:
                    print(f"  !! fx_{name}: sheet cell {cell_rc} missing")
                    continue
                fitted = fit_into(sym, size - 2, size - 2, colors=20)
                canvas = np.zeros((size, size, 4), dtype=np.uint8)
                canvas[1:size - 1, 1:size - 1] = fitted
                ap.save_png(canvas, os.path.join(SPR, f"fx_{name}.png"))
                print(f"  fx_{name:12s} {size}x{size} (sheet cell {cell_rc}: {sym.shape[1]}x{sym.shape[0]})")
            continue
        if w == "marksfix":
            job_sheet(os.path.join(RAW, "marks_fix.png"),
                      {"frozen": (0, 0), "slowed": (1, 0), "burning": (2, 0)},
                      cols=1, rows=3, cell=20, subject=20,
                      out_dir=MARKS, prefix="mark_", colors=20)
            continue
        {"icons": job_icons, "fx": job_fx, "marks": job_marks, "boss": job_boss}[w]()
