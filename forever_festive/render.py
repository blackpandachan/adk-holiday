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

FICTIONAL_LABEL = "FICTIONAL INTERNAL AI CONCEPT - NOT A PUMA PRODUCT"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_dir = os.environ.get("FESTIVE_FONT_DIR")
    if font_dir:
        name = "Heading.ttf" if bold else "Body.ttf"
        path = os.path.join(font_dir, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


@dataclass
class CardSpec:
    title: str
    subtitle: str = ""
    body: str = ""
    stats: list[tuple[str, int]] = field(default_factory=list)  # label, 1-99
    footer: str = ""


def render_card(artwork: bytes, spec: CardSpec, width: int = 768) -> bytes:
    """Portrait trading-card layout: art on top, text panel below."""
    art = Image.open(io.BytesIO(artwork)).convert("RGB")
    pad = 24
    art_w = width - 2 * pad
    art = art.resize((art_w, int(art.height * art_w / art.width)) if art.width else (art_w, art_w))
    art_h = min(art.height, art_w)
    art = art.crop((0, 0, art_w, art_h))

    title_f, sub_f, body_f, small_f = _font(44, True), _font(24, True), _font(22), _font(16)
    body_lines = textwrap.wrap(spec.body, width=60)[:7]
    panel_h = 90 + (36 if spec.subtitle else 0) + 28 * len(body_lines) + 34 * len(spec.stats) + 70
    height = pad + art_h + panel_h + pad

    card = Image.new("RGB", (width, height), CHARCOAL)
    d = ImageDraw.Draw(card)
    d.rectangle((6, 6, width - 7, height - 7), outline=GOLD, width=4)
    card.paste(art, (pad, pad))
    y = pad + art_h + 16
    d.rectangle((pad, y - 8, width - pad, y - 4), fill=RED)
    d.text((pad, y), spec.title.upper()[:28], font=title_f, fill=IVORY)
    y += 60
    if spec.subtitle:
        d.text((pad, y), spec.subtitle[:48], font=sub_f, fill=GOLD)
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
        d.text((pad, height - pad - 44), spec.footer[:70], font=small_f, fill=GOLD)
    d.text((pad, height - pad - 20), FICTIONAL_LABEL, font=small_f, fill=IVORY)

    out = io.BytesIO()
    card.save(out, format="PNG")
    return out.getvalue()
