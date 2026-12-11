"""Compose the project reference image (assets/reference.png, 960x540).

Everything in frame is real game art:
  * ground  <- ground_tex.png resampled to the art-pixel grid, tiled
  * props   <- prop_pillar_broken / prop_ruin_wall / prop_rubble_pile
  * actors  <- player_lightpicker + the 5 roster monsters
  * fx      <- chain lightning (x2) + the fire ring
  * HUD     <- drawn as crisp pixel bars/glyphs, no text labels except
               the timer digits

Top-down 2.5D: every actor carries the same south-west drop shadow, so
the low dusk sun reads consistently.

The ground gets the dusk grade the engine is expected to apply (less
saturated sand, cool shadow vignette) — the raw texture stays untouched in
assets/ground/desert_ground.png.
"""

import os

from PIL import Image, ImageEnhance

SPR = "assets/sprites"
GROUND = "assets/ground/desert_ground.png"
OUT = "assets/reference.png"

W, H = 960, 540

SHADOW_COL = (58, 84, 138)


def load(name):
    return Image.open(os.path.join(SPR, name + ".png")).convert("RGBA")


def draw_ground():
    """Tile the art-pixel ground, flipping tiles so the repeat is subtle."""
    g = Image.open(GROUND).convert("RGB")
    tw, th = g.width, g.height
    cols = -(-W // tw)
    rows = -(-H // th)
    canvas = Image.new("RGB", (W, H))
    for r in range(rows):
        for c in range(cols):
            tile = g
            if r % 2 == 1:
                tile = tile.transpose(Image.FLIP_LEFT_RIGHT)
            if c % 2 == 1:
                tile = tile.transpose(Image.FLIP_TOP_BOTTOM)
            canvas.paste(tile, (c * tw, r * th))
    return canvas


def grade_ground(img):
    """Dusk grade: pull the saturation down and push the shadows cool."""
    img = ImageEnhance.Color(img).enhance(0.82)
    img = ImageEnhance.Brightness(img).enhance(0.95)
    cool = Image.new("RGB", img.size, SHADOW_COL)
    # multiply-style cool tint weighted to the lower part of the frame
    grad = Image.new("L", (1, H))
    for y in range(H):
        t = y / (H - 1)
        grad.putpixel((0, y), int(28 + 46 * t))
    grad = grad.resize((W, H))
    return Image.composite(cool, img, grad.point(lambda v: int(v * 0.55)))


def hud_digits():
    return {
        "0": ["111", "101", "101", "101", "111"],
        "1": ["010", "110", "010", "010", "111"],
        "2": ["111", "001", "111", "100", "111"],
        "3": ["111", "001", "111", "001", "111"],
        "4": ["101", "101", "111", "001", "001"],
        "5": ["111", "100", "111", "001", "111"],
        "6": ["111", "100", "111", "101", "111"],
        "7": ["111", "001", "010", "010", "010"],
        "8": ["111", "101", "111", "101", "111"],
        "9": ["111", "101", "111", "001", "111"],
        ":": ["000", "010", "000", "010", "000"],
    }


def draw_digits(base, text, x, y, color, digits):
    for ch in text:
        for gy, row in enumerate(digits[ch]):
            for gx, bit in enumerate(row):
                if bit == "1":
                    base.paste(color, (x + gx, y + gy, x + gx + 1, y + gy + 1))
        x += 4
    return base


def draw_hud(base):
    # --- top-left: HP bar -------------------------------------------------
    px, py = 14, 12
    bw, bh = 148, 9
    base.paste((16, 17, 26), (px - 2, py - 2, px + bw + 2, py + bh + 2))
    base.paste((58, 40, 46), (px, py, px + bw, py + bh))
    hp = int(bw * 0.62)
    base.paste((206, 68, 54), (px, py, px + hp, py + bh))
    base.paste((255, 142, 98), (px, py, px + hp, py + 2))
    base.paste((104, 62, 66), (px + hp, py, px + bw, py + bh))
    base.paste((24, 20, 28), (px, py + bh, px + bw, py + bh + 1))

    # --- top-right: timer -------------------------------------------------
    digits = hud_digits()
    label = "2:41"
    w = len(label) * 4
    base.paste((16, 17, 26), (W - 20 - w - 2, 10, W - 18, 24))
    draw_digits(base, label, W - 20 - w, 13, (250, 232, 196), digits)

    # --- bottom-left: skill icon row --------------------------------------
    ix, iy = 16, H - 38
    for name in ("fx_chain_lightning", "fx_fire_ring"):
        thumb = load(name).crop((0, 0, 30, 30)).resize((24, 24), Image.NEAREST)
        base.paste((16, 19, 28), (ix - 2, iy - 2, ix + 26, iy + 26))
        base.alpha_composite(thumb, (ix, iy))
        ix += 30

    # --- bottom-right: dodge pip ------------------------------------------
    base.paste((16, 19, 28), (W - 42, H - 42, W - 14, H - 14))
    base.paste((56, 72, 104), (W - 38, H - 38, W - 18, H - 18))
    base.paste((150, 190, 226), (W - 34, H - 34, W - 22, H - 22))
    return base


def build():
    scene = grade_ground(draw_ground()).convert("RGBA")

    # depth order: far scenery, then actors sorted by their ground line
    placements = [
        ("prop_ruin_wall", 54, 74),
        ("prop_pillar_broken", 806, 58),
        ("prop_rubble_pile", 640, 296),
        ("prop_pillar_broken", 120, 236),
        ("prop_rubble_pile", 452, 96),
        ("enemy_statue_guard", 132, 108),
        ("enemy_beast_crystal", 690, 138),
        ("enemy_sac_brown", 268, 158),
        ("enemy_beast_spines", 636, 318),
        ("enemy_golem_sand", 158, 348),
        ("player_lightpicker", 428, 268),
    ]
    for name, x, y in placements:
        scene.alpha_composite(load(name), (x, y))

    # --- skill fx ---------------------------------------------------------
    # chain lightning arcing across the arena (electric = cyan-white)
    scene.alpha_composite(load("fx_chain_lightning"), (300, 118))
    scene.alpha_composite(load("fx_chain_lightning_b"), (566, 224))
    # scorching field ring glowing around the player
    scene.alpha_composite(load("fx_fire_ring"), (416, 322))

    scene = draw_hud(scene)
    scene.convert("RGB").save(OUT)
    print("wrote", OUT, scene.size)


if __name__ == "__main__":
    build()
