"""Extract per-frame bboxes from a sprite sheet and print the manifest block.

The engine's `atlas` manifest entries declare every frame as

    "sprites": { "<frame name>": { "bbox": [x, y, w, h] } }

with the bbox in **final art pixels**. This script derives those boxes from a
regular sheet so nobody has to measure them by hand.

Usage
-----
    python3 tools/atlas_bboxes.py <sheet.png> --cols 5 --rows 4 \
        --names idle_0,idle_1,idle_2,idle_3

    # or one name prefix for a whole row-major sequence
    python3 tools/atlas_bboxes.py <sheet.png> --cols 5 --rows 4 --prefix idle

The bboxes are the **content** boxes (the opaque pixels of each cell), so a
frame with a transparent margin reports only the drawn part. Pass --full-cell
to report the uniform cell box instead.

The output is a JSON object ready to be pasted into assets/manifest.json.
"""

import argparse
import json
import sys

import numpy as np
from PIL import Image


def content_boxes(sheet, cols, rows, full_cell=False, alpha_threshold=8):
    """Return the bbox of every cell of a regular grid, in row-major order."""
    img = Image.open(sheet).convert("RGBA")
    arr = np.array(img)
    height, width = arr.shape[:2]

    if cols * rows == 0:
        raise SystemExit("cols/rows must be positive")

    cell_w = width / cols
    cell_h = height / rows
    if not (cell_w.is_integer() and cell_h.is_integer()):
        raise SystemExit(
            f"sheet {width}x{height} does not divide into a {cols}x{rows} grid of whole pixels"
        )
    cell_w = int(cell_w)
    cell_h = int(cell_h)

    alpha = arr[:, :, 3]
    boxes = []
    for row in range(rows):
        for col in range(cols):
            x0 = col * cell_w
            y0 = row * cell_h
            if full_cell:
                boxes.append((x0, y0, cell_w, cell_h))
                continue
            cell = alpha[y0:y0 + cell_h, x0:x0 + cell_w]
            ys, xs = np.where(cell > alpha_threshold)
            if len(ys) == 0:
                boxes.append((x0, y0, cell_w, cell_h))
                continue
            bx = int(xs.min())
            by = int(ys.min())
            bw = int(xs.max()) - bx + 1
            bh = int(ys.max()) - by + 1
            boxes.append((x0 + bx, y0 + by, bw, bh))
    return boxes, cell_w, cell_h


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sheet")
    parser.add_argument("--cols", type=int, required=True)
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--names", default="", help="comma separated frame names, row-major")
    parser.add_argument("--prefix", default="", help="prefix for sequential names")
    parser.add_argument("--suffix", default="", help="suffix for sequential names")
    parser.add_argument("--start", type=int, default=0, help="first index of the sequential names")
    parser.add_argument("--full-cell", action="store_true", help="use the uniform cell box")
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args()

    boxes, cell_w, cell_h = content_boxes(args.sheet, args.cols, args.rows, args.full_cell)

    if args.names:
        names = [n.strip() for n in args.names.split(",") if n.strip()]
    elif args.prefix:
        names = [f"{args.prefix}{args.start + i}{args.suffix}" for i in range(len(boxes))]
    else:
        names = [f"frame_{i}" for i in range(len(boxes))]

    if len(names) != len(boxes):
        raise SystemExit(f"{len(names)} names for {len(boxes)} cells")

    out = {name: {"bbox": list(box)} for name, box in zip(names, boxes)}
    print(json.dumps(out, indent=args.indent))
    print(f"# sheet {args.sheet}: {args.cols}x{args.rows} cells of {cell_w}x{cell_h}", file=sys.stderr)


if __name__ == "__main__":
    main()
