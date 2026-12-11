"""The manifest is the contract between the art pipeline and the runtime.

Every real asset entry has to point at a file that really exists, every pivot
has to be [0.5, 0.5] and the sheet layouts have to match the frame counts the
engine expects. This file is static: it needs no runtime, so a broken path is
caught before the browser even loads.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def png_size(path):
    """Read the width/height out of a PNG header (no PIL dependency)."""
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    width = int.from_bytes(head[16:20], "big")
    height = int.from_bytes(head[20:24], "big")
    return width, height


manifest = json.load(open(os.path.join(ROOT, "assets", "manifest.json"), encoding="utf-8"))
report = {"entries": {}, "problems": []}

print("== every real asset really exists ==")
real_keys = []
for key, entry in manifest.items():
    kind = entry.get("type")
    if kind not in ("image", "atlas", "tileset"):
        continue
    path = entry.get("path")
    if not path:
        report["problems"].append(f"{key}: real type but no path")
        continue
    absolute = os.path.join(ROOT, "assets", path)
    if not os.path.isfile(absolute):
        report["problems"].append(f"{key}: path does not exist -> {path}")
        continue
    real_keys.append(key)
    report["entries"][key] = {"type": kind, "path": path, "size": list(png_size(absolute))}
check(not report["problems"], f"no broken manifest paths ({report['problems']})")
check(len(real_keys) >= 30, f"the manifest holds the real assets ({len(real_keys)} entries)")

print("== every pivot is centered ==")
bad_pivot = [k for k in real_keys if manifest[k].get("pivot") != [0.5, 0.5]]
check(not bad_pivot, f"all real assets use pivot [0.5,0.5] ({bad_pivot})")

print("== the sprite sheets have the expected layout ==")
# The player sheet is 4 columns x 5 rows of 30x43 cells -> 20 frames.
player = report["entries"]["player"]["size"]
check(player == [120, 215], f"the player sheet is 4x5 cells of 30x43 ({player})")
check(len(manifest["player"].get("sprites", {})) == 20, "the player atlas declares 20 frames")
# The boss sheet is 3 side-by-side 64x64 states.
boss = report["entries"]["boss"]["size"]
check(boss == [192, 64], f"the boss sheet is 3x64x64 ({boss})")
check(sorted(manifest["boss"].get("sprites", {}).keys()) == ["phase_1", "phase_2", "phase_3"],
      "the boss atlas declares the three phases")
# The tile set is 5 columns x 4 rows of 40px, row major, and the semantic
# tile list has to address it in exactly that order.
tileset = report["entries"]["arena_semantic"]["size"]
check(tileset == [200, 160], f"the tile set is 5x4 cells of 40px ({tileset})")
semantic = manifest["arena_semantic"]
check(len(semantic.get("tiles", [])) == 18, f"the arena has 18 semantic tiles ({len(semantic.get('tiles', []))})")
check(semantic.get("path") == "sprites/tileset_arena.png", "the tile set is the one the engine loads")

print("== the monster sheets are square and uniform ==")
monsters = [k for k in real_keys if k.startswith("enemy_")]
check(len(monsters) == 8, f"all eight monsters have their own sheet ({len(monsters)})")
sizes = {k: tuple(report["entries"][k]["size"]) for k in monsters}
uniform = {v for v in sizes.values()}
check(len(uniform) == 1, f"the monster sheets share one size ({sizes})")
only = uniform.pop() if len(uniform) == 1 else None
if only:
    check(only == (44, 44), f"the monster sheets are 44x44 ({only})")

print("== the ui icons are there ==")
for key in ("hp_slot", "hp_bar", "xp_slot", "xp_bar", "ui_slot_active", "ui_slot_passive",
            "joystick_base", "dash_button", "rotate_hint", "rotate_button",
            "fullscreen_button", "berserk_badge", "quality_icon"):
    check(key in real_keys, f"the ui asset [{key}] is registered and exists")

print("== the reference sheet never enters the game ==")
refs = [k for k, e in manifest.items() if "reference" in str(e.get("path", ""))]
check(not refs, f"assets/reference.png is not in the manifest ({refs})")

with open(os.path.join(EVIDENCE, "manifest_report.json"), "w", encoding="utf-8") as handle:
    json.dump(report, handle, indent=2, ensure_ascii=False)
print("MANIFEST_OK")
