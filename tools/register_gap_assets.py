"""Register the gap-fill assets in assets/manifest.json.

The seven effect keys already exist as `placeholder_image` entries (the
runtime references them by name), so they are replaced in place - the key
and its position in the file stay exactly as they were.  Everything else is
appended.

Atlas bboxes are measured from the delivered PNG, so the manifest can never
drift from the file on disk.
"""

import json
import os

import numpy as np
from PIL import Image

MANIFEST = "assets/manifest.json"

ICON_IDS = [
    "returning_blades", "chain_lightning", "scorching_field", "stinger_swarm",
    "frost_nova", "blood_scythe", "swift_stride", "bloodline",
    "scavenging_intuition", "swift_casting", "fatal_weakness", "sharpening",
]

MARK_IDS = ["burning", "frozen", "slowed"]

# placeholder key -> delivered file
FX_REPLACE = {
    "dust_puff": "sprites/fx_dust.png",
    "blade_placeholder": "sprites/fx_blade.png",
    "rock_placeholder": "sprites/fx_rock.png",
    "stinger_placeholder": "sprites/fx_stinger.png",
    "scythe_placeholder": "sprites/fx_scythe.png",
    "frost_placeholder": "sprites/fx_frost.png",
    "sand_arc_placeholder": "sprites/fx_sand_arc.png",
}

# Each effect is anchored on the art's own rotation / contact point, not on
# the canvas centre.  See the delivery report for the reasoning.
FX_PIVOT = {
    "dust_puff": [0.38, 0.5],          # the visible dust cloud mass
    "blade_placeholder": [0.42, 0.68],  # the steel blade body it spins about
    "rock_placeholder": [0.44, 0.48],   # the stone mass
    "stinger_placeholder": [0.34, 0.56],  # the wasp body, wings sweep behind
    "scythe_placeholder": [0.57, 0.58],   # the crescent's mass centre
    "frost_placeholder": [0.5, 0.5],      # the ice ring's hole
    "sand_arc_placeholder": [0.5, 0.88],  # the ember arc's ground contact
}

# atlas key -> (file, frame prefix, cell size)
ATLASES = {
    "boss_roar": ("sprites/boss_roar.png", "roar", 64),
    "boss_shatter": ("sprites/boss_shatter.png", "shatter", 64),
}


def atlas_bboxes(path, prefix, cell):
    """Measure every frame bbox of a grid atlas, in atlas coordinates."""
    arr = np.array(Image.open(os.path.join("assets", path)).convert("RGBA"))
    h, w = arr.shape[:2]
    cols, rows = w // cell, h // cell
    out = {}
    for ry in range(rows):
        for rx in range(cols):
            frame = arr[ry * cell:(ry + 1) * cell, rx * cell:(rx + 1) * cell]
            ys, xs = np.where(frame[:, :, 3] > 8)
            idx = ry * cols + rx
            if len(xs):
                out[f"{prefix}_{idx}"] = [
                    rx * cell + int(xs.min()), ry * cell + int(ys.min()),
                    int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1),
                ]
            else:
                out[f"{prefix}_{idx}"] = [rx * cell, ry * cell, cell, cell]
    return out


def main():
    with open(MANIFEST) as fh:
        manifest = json.load(fh)

    changed = []

    # 1. the seven effect keys, replaced in place
    for key, path in FX_REPLACE.items():
        if key not in manifest:
            raise SystemExit(f"manifest key {key} is missing")
        manifest[key] = {
            "type": "image",
            "path": path,
            "pivot": FX_PIVOT[key],
        }
        changed.append(key)

    # 2. the twelve skill / trait icons
    for icon_id in ICON_IDS:
        key = f"ui_icon_{icon_id}"
        manifest[key] = {
            "type": "image",
            "path": f"ui/icon_{icon_id}.png",
            "pivot": [0.5, 0.5],
        }
        changed.append(key)

    # 3. the three enemy status marks
    for mark_id in MARK_IDS:
        key = f"mark_{mark_id}"
        manifest[key] = {
            "type": "image",
            "path": f"marks/mark_{mark_id}.png",
            "pivot": [0.5, 0.5],
        }
        changed.append(key)

    # 4. the boss additions
    for key, (path, prefix, cell) in ATLASES.items():
        manifest[key] = {
            "type": "atlas",
            "path": path,
            "pivot": [0.5, 0.5],
            "sprites": {name: {"bbox": bbox}
                        for name, bbox in atlas_bboxes(path, prefix, cell).items()},
        }
        changed.append(key)

    manifest["boss_berserk_overlay"] = {
        "type": "image",
        "path": "sprites/boss_berserk_overlay.png",
        "pivot": [0.5, 0.5],
    }
    changed.append("boss_berserk_overlay")

    manifest["screen_berserk_vignette"] = {
        "type": "image",
        "path": "ui/screen_berserk_vignette.png",
        "pivot": [0.5, 0.5],
    }
    changed.append("screen_berserk_vignette")

    with open(MANIFEST, "w") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"{len(changed)} manifest entries written:")
    for key in changed:
        print(f"  {key}")


if __name__ == "__main__":
    main()
