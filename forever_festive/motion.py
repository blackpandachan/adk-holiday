"""Cheap motion extras, no video model needed.

* 360 spin: ONE Nano Banana image of a turntable contact sheet (8 views in a 2x4 grid, about
  3 cents on 2.1), sliced and looped locally into a GIF. Idea from Google's Creative Studio
  "R2V Orbital Render" template, which does the same with Veo video at a much higher cost.
* Holo card: a foil shine swept across a finished card, drawn locally for free.
"""
from __future__ import annotations

import io

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROWS, COLS = 2, 4

TURNTABLE_PROMPT = (
    "A product turntable contact sheet for a sneaker 360 spin animation. Preserve (do not change): "
    "the shoe from Image 1, its shape, every panel, material and colour. Generate: a grid of 8 equal "
    "cells in 2 rows of 4, each showing the same single shoe rotated clockwise on a turntable in "
    "45-degree steps: row 1 at 0, 45, 90 and 135 degrees, row 2 at 180, 225, 270 and 315 degrees, "
    "where 0 degrees is the side view with the toe pointing left. Same camera height (eye level, "
    "10 degrees down), same distance and scale, the shoe centred in each cell on an identical "
    "seamless {backdrop} paper backdrop with a soft floor shadow, hard studio key light from the "
    "upper left. Thin plain gaps between cells, no numbers, labels or text."
)


def slice_grid(sheet: bytes, rows: int = ROWS, cols: int = COLS, inset: float = 0.03) -> list[Image.Image]:
    """Cut a contact sheet into equal cells, trimming a little to drop the gutters."""
    img = Image.open(io.BytesIO(sheet)).convert("RGB")
    cw, ch = img.width / cols, img.height / rows
    dx, dy = int(cw * inset), int(ch * inset)
    frames = []
    for r in range(rows):
        for c in range(cols):
            box = (int(c * cw) + dx, int(r * ch) + dy, int((c + 1) * cw) - dx, int((r + 1) * ch) - dy)
            frames.append(img.crop(box))
    size = min(f.size for f in frames)
    return [f.resize(size) for f in frames]


def _gif(frames: list[Image.Image], durations: list[int]) -> bytes:
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
    out = io.BytesIO()
    pal[0].save(out, format="GIF", save_all=True, append_images=pal[1:], duration=durations,
                loop=0, optimize=True, disposal=2)
    return out.getvalue()


def spin_gif(frames: list[Image.Image], hold_ms: int = 120, blends: int = 1, width: int = 400) -> bytes:
    """Loop the views with short cross-fades so 8 stills read as a smooth turn."""
    h = int(frames[0].height * width / frames[0].width)
    frames = [f.resize((width, h), Image.LANCZOS) for f in frames]
    seq, dur = [], []
    for i, f in enumerate(frames):
        nxt = frames[(i + 1) % len(frames)]
        seq.append(f)
        dur.append(hold_ms)
        for b in range(1, blends + 1):
            seq.append(Image.blend(f, nxt, b / (blends + 1)))
            dur.append(60)
    return _gif(seq, dur)


def _rainbow(w: int, h: int) -> Image.Image:
    """A diagonal pastel rainbow, the colour of foil on a holo card."""
    stops = [(255, 120, 200), (255, 220, 120), (140, 255, 180), (120, 200, 255), (200, 140, 255)]
    strip = Image.new("RGB", (len(stops), 1))
    for i, c in enumerate(stops):
        strip.putpixel((i, 0), c)
    return strip.resize((w + h, 1), Image.BILINEAR).resize((w + h, h)).transform(
        (w, h), Image.AFFINE, (1, 0.6, 0, 0, 1, 0))


def holo_gif(card_png: bytes, steps: int = 12, width: int = 420) -> bytes:
    """A holographic foil shine sweeping across the card, then a pause."""
    card = Image.open(io.BytesIO(card_png)).convert("RGB")
    card = card.resize((width, int(card.height * width / card.width)), Image.LANCZOS)
    w, h = card.size
    foil = ImageChops.screen(card, _rainbow(w, h))
    seq, dur = [], []
    band = int(w * 0.45)
    slope = int(h * 0.45)
    for i in range(steps):
        x = int(-band - slope + (w + band + slope) * i / (steps - 1))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(x, h), (x + band, h), (x + band + slope, 0), (x + slope, 0)],
                                     fill=170)
        seq.append(Image.composite(foil, card, mask.filter(ImageFilter.GaussianBlur(band // 4))))
        dur.append(60)
    seq.append(card)
    dur.append(1800)
    return _gif(seq, dur)
