#!/usr/bin/env python3
"""Assert the captured viewport is a rendered frame, not a blank canvas.

Usage: assert_canvas_not_blank.py <screenshot.png>
A blank canvas renders as a single flat color (or a near-empty PNG), so the
check is "many distinct colors + a real PNG payload" -- deliberately loose so
it survives art swaps.
"""
import os
import sys


def main():
    if len(sys.argv) < 2:
        print("FAIL assert_canvas_not_blank: missing screenshot path")
        return 1
    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"FAIL assert_canvas_not_blank: {path} not found")
        return 1

    size = os.path.getsize(path)
    errors = []
    colors = None
    try:
        from PIL import Image

        with Image.open(path) as im:
            im = im.convert("RGB")
            frame_size = im.size
            colors = len(im.getcolors(maxcolors=1 << 24) or [])
        if colors < 8:
            errors.append(f"only {colors} distinct colors in {frame_size} frame (blank canvas?)")
    except ImportError:
        # No PIL: fall back to payload size only.
        if size < 5000:
            errors.append(f"png payload only {size} bytes (blank canvas?)")

    if size < 5000:
        errors.append(f"png payload only {size} bytes (blank canvas?)")

    if errors:
        print("FAIL assert_canvas_not_blank:")
        for err in errors:
            print("  -", err)
        return 1

    print(f"PASS assert_canvas_not_blank: {path} bytes={size} distinct_colors={colors}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
