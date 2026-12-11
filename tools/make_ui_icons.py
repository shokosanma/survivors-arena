"""Draw the functional UI icons.

The image model is good at props and monsters and bad at interface glyphs:
its "rotate" button came out as a brown square with an X and its "fullscreen"
button as a blue diamond.  A player cannot guess what those mean, and the
portrait mask depends on the rotate hint being unmistakable (PRD 3.2.1 /
3.2.3).

So the icons that carry a *function* are drawn here, deterministically, in
the project's palette and in a chunky pixel style:

  rotate_hint.png      a phone with a circular arrow around it
  rotate_button.png    the circular arrow on its own
  fullscreen_button.png  the four corner brackets

The decorative icons (the berserk badge, the quality badge, the bars) stay as
the artist drew them.

Usage:
    python3 tools/make_ui_icons.py
"""

import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, "assets", "ui")

# The project palette: warm sand for the body, cyan for the action.
SAND = (239, 224, 189, 255)
SAND_DARK = (138, 108, 70, 255)
CYAN = (143, 216, 240, 255)
CYAN_DARK = (74, 138, 166, 255)
INK = (42, 31, 22, 255)
TRANSPARENT = (0, 0, 0, 0)


def blank(size):
    return Image.new("RGBA", size, TRANSPARENT)


def arc(draw, cx, cy, radius, start_deg, end_deg, color, width):
    """A chunky pixel arc: points along the circle, squares instead of dots."""
    steps = max(8, int(abs(end_deg - start_deg) * radius / 2))
    for i in range(steps + 1):
        angle = math.radians(start_deg + (end_deg - start_deg) * i / steps)
        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius
        draw.rectangle([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=color)


def arrow_head(draw, cx, cy, radius, angle_deg, color, size):
    """A filled triangle at the end of an arc, pointing along the tangent."""
    angle = math.radians(angle_deg)
    tip = (cx + math.cos(angle) * radius, cy + math.sin(angle) * radius)
    tangent = angle + math.pi / 2
    base_a = (tip[0] - math.cos(tangent) * size, tip[1] - math.sin(tangent) * size)
    base_b = (tip[0] + math.cos(tangent) * size, tip[1] + math.sin(tangent) * size)
    back = angle + math.pi
    tail = (tip[0] + math.cos(back) * size * 0.9, tip[1] + math.sin(back) * size * 0.9)
    draw.polygon([tip, base_a, tail, base_b], fill=color)


def phone(draw, x, y, w, h):
    """A phone: sand body, dark screen, a cyan home dot."""
    draw.rectangle([x, y, x + w, y + h], fill=SAND)
    draw.rectangle([x + 1, y + 1, x + w - 1, y + h - 1], fill=INK)
    draw.rectangle([x + 3, y + 4, x + w - 3, y + h - 8], fill=CYAN_DARK)
    draw.rectangle([x + 3, y + 4, x + w - 3, y + h - 8], outline=CYAN)
    draw.rectangle([x + w // 2 - 1, y + h - 5, x + w // 2 + 1, y + h - 3], fill=SAND)


def make_rotate_hint():
    size = 64
    img = blank((size, size))
    draw = ImageDraw.Draw(img)
    # The circular arrow wraps around the phone.
    arc(draw, 32, 32, 24, 200, 340, CYAN, 4)
    arrow_head(draw, 32, 32, 24, 340, CYAN, 7)
    arrow_head(draw, 32, 32, 24, 200, CYAN, 7)
    phone(draw, 22, 12, 20, 38)
    return img


def make_rotate_button():
    size = 48
    img = blank((size, size))
    draw = ImageDraw.Draw(img)
    arc(draw, 24, 24, 17, 200, 340, SAND, 4)
    arrow_head(draw, 24, 24, 17, 340, SAND, 6)
    arrow_head(draw, 24, 24, 17, 200, SAND, 6)
    # A small phone in the middle of the ring.
    phone(draw, 18, 10, 12, 28)
    return img


def make_fullscreen_button():
    size = 48
    img = blank((size, size))
    draw = ImageDraw.Draw(img)
    arm = 12
    thick = 4
    inset = 6
    lo, hi = inset, size - inset - 1
    corners = [
        (lo, lo, 1, 1),      # top left
        (hi, lo, -1, 1),     # top right
        (lo, hi, 1, -1),     # bottom left
        (hi, hi, -1, -1),    # bottom right
    ]
    for x, y, sx, sy in corners:
        def box(dx, dy, w, h, color):
            x0, x1 = sorted((x + sx * dx, x + sx * (dx + w)))
            y0, y1 = sorted((y + sy * dy, y + sy * (dy + h)))
            draw.rectangle([x0, y0, x1, y1], fill=color)

        box(0, 0, arm, thick, CYAN)
        box(0, 0, thick, arm, CYAN)
        box(1, 1, arm - 1, thick - 1, CYAN_DARK)
        box(1, 1, thick - 1, arm - 1, CYAN_DARK)
    return img


def main():
    os.makedirs(UI, exist_ok=True)
    for name, builder in (
        ("rotate_hint", make_rotate_hint),
        ("rotate_button", make_rotate_button),
        ("fullscreen_button", make_fullscreen_button),
    ):
        img = builder()
        path = os.path.join(UI, f"{name}.png")
        img.save(path)
        print(f"{name:20s} {img.width}x{img.height} -> {path}")


if __name__ == "__main__":
    main()
