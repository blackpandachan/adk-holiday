"""Deterministic card/poster rendering (no model calls).

All typography, stats and the fictional label are drawn here, never by the
image model. Brand logos/fonts are NOT bundled: point FESTIVE_FONT_DIR at the
approved, licensed font files once PUMA provides them (open decision in docs/06).
"""
from __future__ import annotations

import io
import os
import textwrap
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

# Visual direction from docs/01: deep red, charcoal, warm ivory, festive gold.
RED = (180, 20, 35)
CHARCOAL = (34, 34, 38)
IVORY = (250, 244, 230)
GOLD = (212, 168, 67)

FICTIONAL_LABEL = "FICTIONAL AI HOLIDAY CREATION - FOREVER FESTIVE"

RARITY_COLOURS = {
    "Common": (190, 190, 196),
    "Rare": (90, 160, 230),
    "Epic": (170, 110, 230),
    "Legendary": GOLD,
    "Mythic": (235, 90, 120),
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_dir = os.environ.get("FESTIVE_FONT_DIR")
    if font_dir:
        name = "Heading.ttf" if bold else "Body.ttf"
        path = os.path.join(font_dir, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _fit(d: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    """Clip text with an ellipsis so it fits max_w pixels."""
    if d.textlength(text, font=font) <= max_w:
        return text
    while text and d.textlength(text + "\u2026", font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + "\u2026"


def _title_font(d: ImageDraw.ImageDraw, text: str, max_w: int):
    """Largest heading size (44 down to 28) that fits; caller clips if even 28 overflows."""
    for size in range(44, 27, -2):
        f = _font(size, True)
        if d.textlength(text, font=f) <= max_w:
            return f
    return f


@dataclass
class CardSpec:
    title: str
    subtitle: str = ""
    body: str = ""
    stats: list[tuple[str, int]] = field(default_factory=list)  # label, 1-99
    footer: str = ""
    frame: tuple[int, int, int] = GOLD  # border colour, e.g. by rarity
    badge: str = ""  # small label drawn on the artwork's top-right corner


def render_card(artwork: bytes, spec: CardSpec, width: int = 768) -> bytes:
    """Portrait trading-card layout: art on top, text panel below."""
    art = Image.open(io.BytesIO(artwork)).convert("RGB")
    pad = 24
    art_w = width - 2 * pad
    art = art.resize((art_w, int(art.height * art_w / art.width)) if art.width else (art_w, art_w))
    art_h = min(art.height, art_w)
    art = art.crop((0, 0, art_w, art_h))

    sub_f, body_f, small_f = _font(24, True), _font(22), _font(16)
    body_lines = textwrap.wrap(spec.body, width=60)[:7]
    panel_h = 90 + (36 if spec.subtitle else 0) + 28 * len(body_lines) + 34 * len(spec.stats) + 70
    height = pad + art_h + panel_h + pad

    card = Image.new("RGB", (width, height), CHARCOAL)
    d = ImageDraw.Draw(card)
    d.rectangle((6, 6, width - 7, height - 7), outline=spec.frame, width=8 if spec.frame != GOLD else 4)
    card.paste(art, (pad, pad))
    if spec.badge:
        bf = _font(20, True)
        bw = int(d.textlength(spec.badge, font=bf)) + 24
        d.rounded_rectangle((width - pad - bw - 10, pad + 10, width - pad - 10, pad + 44), radius=10,
                            fill=spec.frame)
        d.text((width - pad - bw - 10 + 12, pad + 17), spec.badge, font=bf, fill=CHARCOAL)
    y = pad + art_h + 16
    d.rectangle((pad, y - 8, width - pad, y - 4), fill=RED)
    text_w = width - 2 * pad
    title = spec.title.upper()
    title_f = _title_font(d, title, text_w)
    d.text((pad, y), _fit(d, title, title_f, text_w), font=title_f, fill=IVORY)
    y += 60
    if spec.subtitle:
        d.text((pad, y), _fit(d, spec.subtitle, sub_f, text_w), font=sub_f, fill=GOLD)
        y += 36
    for line in body_lines:
        d.text((pad, y), line, font=body_f, fill=IVORY)
        y += 28
    y += 6
    for label, value in spec.stats:
        v = max(1, min(99, int(value)))
        d.text((pad, y), label.upper()[:22], font=small_f, fill=IVORY)
        bar_x, bar_w = pad + 260, width - 2 * pad - 320
        d.rectangle((bar_x, y + 2, bar_x + bar_w, y + 18), outline=GOLD)
        d.rectangle((bar_x, y + 2, bar_x + int(bar_w * v / 99), y + 18), fill=RED)
        d.text((bar_x + bar_w + 12, y), str(v), font=small_f, fill=GOLD)
        y += 34
    if spec.footer:
        d.text((pad, height - pad - 44), _fit(d, spec.footer, small_f, text_w), font=small_f, fill=GOLD)
    d.text((pad, height - pad - 20), FICTIONAL_LABEL, font=small_f, fill=IVORY)

    out = io.BytesIO()
    card.save(out, format="PNG")
    return out.getvalue()


def placeholder_art(seed: str, size: int = 768) -> bytes:
    """Locally drawn fallback art (no model call): festive gradient, snowflakes, monogram."""
    import hashlib
    import random

    rnd = random.Random(hashlib.sha256(seed.encode()).digest())
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):  # red to charcoal vertical gradient
        t = y / size
        d.line([(0, y), (size, y)], fill=tuple(int(RED[i] * (1 - t) + CHARCOAL[i] * t) for i in range(3)))
    for _ in range(60):
        x, y, r = rnd.randrange(size), rnd.randrange(size), rnd.randrange(2, 7)
        d.ellipse((x - r, y - r, x + r, y + r), fill=IVORY)
    c = size // 2
    d.ellipse((c - 170, c - 170, c + 170, c + 170), outline=GOLD, width=10)
    initials = "".join(w[0] for w in seed.split()[:2]).upper() or "?"
    f = _font(160, True)
    d.text((c, c), initials, font=f, fill=GOLD, anchor="mm")
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
