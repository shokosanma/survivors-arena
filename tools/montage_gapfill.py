"""Montage the gap-fill sources / built assets into one review sheet."""

import os
import sys

from PIL import Image

RAW = "assets/artifacts/raw/gapfill"


def sheet(paths, out, cell=128, cols=6, label_h=0, bg=(40, 40, 48)):
    rows = (len(paths) + cols - 1) // cols
    W, H = cols * cell, rows * (cell + label_h)
    canvas = Image.new("RGB", (W, H), bg)
    for i, p in enumerate(paths):
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert("RGBA")
        if max(im.size) < cell - 8:      # upscale small sprites for review
            k = max(1, (cell - 8) // max(im.size))
            im = im.resize((im.width * k, im.height * k), Image.NEAREST)
        else:
            im.thumbnail((cell - 8, cell - 8), Image.NEAREST)
        x = (i % cols) * cell + (cell - im.width) // 2
        y = (i // cols) * (cell + label_h) + (cell - im.height) // 2
        canvas.paste(im, (x, y), im)
    canvas.save(out)
    print(out, canvas.size)


if __name__ == "__main__":
    which = sys.argv[1]
    if which == "raw":
        names = sorted(f for f in os.listdir(RAW)
                       if f.endswith(".png") and f.startswith(("icon_", "fx_", "mark_")))
        sheet([os.path.join(RAW, n) for n in names],
              "assets/artifacts/work/gapfill/_review_raw.png")
    elif which == "built":
        groups = {
            "icons": sorted("assets/ui/" + f for f in os.listdir("assets/ui")
                            if f.startswith("icon_")),
            "fx": sorted("assets/sprites/" + f for f in os.listdir("assets/sprites")
                         if f.startswith("fx_") and f not in
                         ("fx_chain_lightning.png", "fx_chain_lightning_b.png",
                          "fx_fire_ring.png")),
            "marks": sorted("assets/marks/" + f for f in os.listdir("assets/marks")),
        }
        for g, paths in groups.items():
            sheet(paths, f"assets/artifacts/work/gapfill/_review_{g}.png")
