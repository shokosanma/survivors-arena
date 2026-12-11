"""Colour corrections for the gap-fill assets.

The GDD fixes the colour semantics: fire = orange, bee = honey yellow.
The model came back with a yellow fire swirl and a pink ember arc, so the
hues are corrected here instead of by another generation round.
"""

import colorsys
import sys

import numpy as np
from PIL import Image


def shift_hue(arr, lo, hi, delta, sat_mul=1.0):
    out = arr.copy()
    h, w = arr.shape[:2]
    for y in range(h):
        for x in range(w):
            if arr[y, x, 3] == 0:
                continue
            r, g, b = arr[y, x, :3] / 255.0
            hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
            deg = hh * 360
            if lo <= deg <= hi and ss > 0.12:
                nh = ((hh + delta / 360) % 1.0)
                ns = min(1.0, ss * sat_mul)
                nr, ng, nb = colorsys.hls_to_rgb(nh, ll, ns)
                out[y, x, :3] = (int(nr * 255), int(ng * 255), int(nb * 255))
    return out


JOBS = [
    # (path, hue window, delta, saturation multiplier)
    ("assets/sprites/fx_sand_arc.png", (250, 360), -271, 1.0),   # pink -> orange
    ("assets/ui/icon_scorching_field.png", (40, 70), -20, 1.05),  # yellow -> orange
    ("assets/ui/icon_stinger_swarm.png", (18, 42), 14, 1.05),     # amber -> honey yellow
]

if __name__ == "__main__":
    for path, (lo, hi), delta, sm in JOBS:
        a = np.array(Image.open(path).convert("RGBA"))
        b = shift_hue(a, lo, hi, delta, sm)
        Image.fromarray(b, "RGBA").save(path)
        print(f"shifted {path}: hues {lo}-{hi} by {delta:+d}")
