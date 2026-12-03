"""Deterministic card/poster rendering (no model calls).

All typography, stats and the fictional label are drawn here, never by the image model.

Design (2026-12 refresh): sports-campaign graphics instead of a generic festive frame.
Full-bleed art, a huge condensed headline slanted forward for speed, black/white with one
hot accent, stat blocks like a match-day graphic. Fonts are bundled open-licence (SIL OFL)
stand-ins in holiday_workshop/fonts: Anton for headlines, Barlow / Barlow Condensed (a
DIN-like grotesk) for everything else. To use PUMA's licensed fonts instead, point
FESTIVE_FONT_DIR at a folder with Heading.ttf, Body.ttf and optionally Label.ttf.
No logos are drawn; the kicker names the campaign in plain type.
"""
from __future__ import annotations

import hashlib
import io
import os
import textwrap
import unicodedata
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

INK = (12, 12, 14)
WHITE = (255, 255, 255)
RED = (226, 35, 26)  # signal red, the main accent
GOLD = (232, 182, 72)
ICE = (150, 215, 255)
MINT = (120, 230, 190)
# Older names, kept for callers.
CHARCOAL = INK
IVORY = (246, 242, 234)

FICTIONAL_LABEL = "FICTIONAL AI HOLIDAY CREATION"
CAMPAIGN = "PUMA NORTH POLE"

RARITY_COLOURS = {
    "Common": (205, 205, 210),
    "Rare": (70, 165, 255),
    "Epic": (175, 100, 255),
    "Legendary": GOLD,
    "Mythic": (255, 60, 120),
}

_BUNDLED = Path(__file__).parent / "fonts"
_FACES = {  # role -> (bundled file, FESTIVE_FONT_DIR override file)
    "display": ("Anton-Regular.ttf", "Heading.ttf"),
    "label": ("BarlowCondensed-Bold.ttf", "Label.ttf"),
    "label_italic": ("BarlowCondensed-ExtraBoldItalic.ttf", "Label.ttf"),
    "body": ("Barlow-Medium.ttf", "Body.ttf"),
}


@lru_cache(maxsize=128)
def _face(role: str, size: int):
    bundled, override = _FACES[role]
    font_dir = os.environ.get("FESTIVE_FONT_DIR")
    for path in ((Path(font_dir) / override) if font_dir else None, _BUNDLED / bundled):
        if path is not None and path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


_BRAND = Path(__file__).parent / "brand"


@lru_cache(maxsize=16)
def _logo(height: int, colour: str = "white") -> Image.Image | None:
    """The PUMA wordmark at a given cap height (internal kit only, see brand/README.md)."""
    path = _BRAND / f"puma-wordmark-{colour}.png"
    if not path.exists():
        return None
    img = Image.open(path).convert("RGBA")
    return img.resize((max(1, round(img.width * height / img.height)), height), Image.LANCZOS)


def _campaign_mark(canvas: Image.Image, xy: tuple[int, int], font, colour=WHITE) -> int:
    """Draw 'PUMA' (the wordmark when available) + 'NORTH POLE'; returns the width used."""
    x, y = xy
    d = ImageDraw.Draw(canvas)
    logo = _logo(max(8, int(font.size * 0.8)))
    if logo is None:
        return _tracked(d, xy, CAMPAIGN, font, colour, 0.14)
    top = y + int(font.size * 0.16)  # sit on the label's cap height
    canvas.alpha_composite(logo, (x, top)) if canvas.mode == "RGBA" else canvas.paste(logo, (x, top), logo)
    gap = int(font.size * 0.7)
    w = _tracked(d, (x + logo.width + gap, y), "NORTH POLE", font, colour, 0.14)
    return logo.width + gap + w


def _has_ttf() -> bool:
    return isinstance(_face("body", 12), ImageFont.FreeTypeFont)


_ASCII = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                        "–": "-", "—": " - ", "…": "...", " ": " "})


def safe_text(text: str) -> str:
    """Text the font can draw. The bundled fonts cover accents; Pillow's built-in fallback
    font does not (appliqué drew a box), so without a TTF accents fall back to plain letters."""
    if not text or _has_ttf():
        return text
    text = unicodedata.normalize("NFKD", text.translate(_ASCII))
    return text.encode("ascii", "ignore").decode()


def _fit(d: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    """Clip text with an ellipsis so it fits max_w pixels."""
    if d.textlength(text, font=font) <= max_w:
        return text
    while text and d.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(d: ImageDraw.ImageDraw, text: str, font, max_w: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if d.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _fit(d, lines[-1] + " ……", font, max_w)
    return lines


def _tracked(d: ImageDraw.ImageDraw, xy, text: str, font, fill, tracking: float = 0.08) -> int:
    """Letter-spaced label text; returns the drawn width."""
    x, y = xy
    gap = font.size * tracking
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + gap
    return int(x - xy[0] - gap)


def _tracked_len(d, text, font, tracking=0.08) -> int:
    return int(sum(d.textlength(ch, font=font) for ch in text) + font.size * tracking * max(len(text) - 1, 0))


def _fit_tracked(d, text: str, font, max_w: int, tracking: float = 0.08) -> str:
    """Like _fit, for letter-spaced labels."""
    if _tracked_len(d, text, font, tracking) <= max_w:
        return text
    while text and _tracked_len(d, text + "\u2026", font, tracking) > max_w:
        text = text[:-1]
    return text.rstrip() + "\u2026"


def _cover(img: Image.Image, w: int, h: int, focus_y: float = 0.4) -> Image.Image:
    """Scale and crop to exactly w x h, keeping the upper-middle (where subjects sit)."""
    scale = max(w / img.width, h / img.height)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    left = (img.width - w) // 2
    top = int((img.height - h) * focus_y)
    return img.crop((left, top, left + w, top + h))


def _fade(size: tuple[int, int], start: float, colour=INK, strength: float = 1.0) -> Image.Image:
    """RGBA overlay: transparent above `start` (0-1 of height), easing to solid colour."""
    w, h = size
    grad = Image.new("L", (1, h))
    s = int(h * start)
    for y in range(h):
        t = 0.0 if y < s else ((y - s) / max(1, h - s))
        grad.putpixel((0, y), int(255 * strength * min(1.0, t * t * (3 - 2 * t)) ))
    over = Image.new("RGBA", (w, h), colour + (0,))
    over.putalpha(grad.resize((w, h)))
    return over


def _slanted_text(text: str, font, fill, slant: float = 0.18, shadow: bool = True) -> Image.Image:
    """Render text forward-slanted (speed italic) on a transparent layer."""
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = probe.textbbox((0, 0), text, font=font)
    w, h = r - l, b - t
    extra = int(h * slant) + 8
    layer = Image.new("RGBA", (w + extra + 16, h + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if shadow:
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((8 - l + 4, 8 - t + 5), text, font=font, fill=(0, 0, 0, 150))
        layer = Image.alpha_composite(layer, sh.filter(ImageFilter.GaussianBlur(6)))
        d = ImageDraw.Draw(layer)
    d.text((8 - l, 8 - t), text, font=font, fill=fill)
    # Shear so the top leans right: x_src = x + slant*y - slant*h.
    return layer.transform(layer.size, Image.AFFINE, (1, slant, -slant * layer.height, 0, 1, 0),
                           resample=Image.BICUBIC)


def _headline(d, text: str, max_w: int, max_size: int, min_size: int, max_lines: int = 2):
    """Biggest display size at which the text fits in max_lines; returns (font, lines)."""
    for size in range(max_size, min_size - 1, -4):
        f = _face("display", size)
        lines = _wrap(d, text, f, int(max_w * 0.94), 99)
        if len(lines) <= max_lines and all(d.textlength(ln, font=f) <= max_w * 0.94 for ln in lines):
            return f, lines
    f = _face("display", min_size)
    return f, _wrap(d, text, f, int(max_w * 0.94), max_lines)


def _collector_no(seed: str) -> str:
    n = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % 999 + 1
    return f"N° {n:03d}"


def _slash(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, fill) -> None:
    """A forward-leaning parallelogram bar (the speed slash)."""
    k = int(h * 0.6)
    d.polygon([(x + k, y), (x + w + k, y), (x + w, y + h), (x, y + h)], fill=fill)


@dataclass
class CardSpec:
    title: str
    subtitle: str = ""
    body: str = ""
    stats: list[tuple[str, int]] = field(default_factory=list)  # label, 1-99
    footer: str = ""
    frame: tuple[int, int, int] = RED  # accent colour, e.g. by rarity
    badge: str = ""  # chip on the artwork's top-right corner
    kicker: str = ""  # small line above everything, e.g. the workflow name


def _png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def render_card(artwork: bytes, spec: CardSpec, width: int = 900, *, as_image: bool = False):
    """Full-bleed collectible card: art to the edges, type set over a fade at the bottom."""
    spec = replace(spec, title=safe_text(spec.title), subtitle=safe_text(spec.subtitle),
                   body=safe_text(spec.body), footer=safe_text(spec.footer),
                   kicker=safe_text(spec.kicker), badge=safe_text(spec.badge),
                   stats=[(safe_text(k), v) for k, v in spec.stats])
    accent = spec.frame
    art = Image.open(io.BytesIO(artwork)).convert("RGB")
    landscape = art.width > art.height * 1.15
    if landscape and width == 900:
        width = 1280
    pad = int(width * 0.055)
    text_w = width - 2 * pad
    art_h = int(width * (art.height / art.width)) if landscape else int(width * 1.25)
    art_h = min(art_h, int(width * 1.25))
    art_img = _cover(art, width, art_h)

    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    head_f, head_lines = _headline(probe, spec.title.upper(), text_w,
                                   max_size=int(width * (0.075 if landscape else 0.135)),
                                   min_size=int(width * (0.045 if landscape else 0.06)))
    sub_f = _face("label", int(width * 0.03))
    body_f = _face("body", int(width * (0.022 if landscape else 0.026)))
    body_lines = _wrap(probe, spec.body, body_f, text_w, 4 if landscape else 6) if spec.body else []
    line_h = int(body_f.size * 1.38)
    head_lh = int(head_f.size * 1.0)
    stat_h = int(width * 0.105) if spec.stats else 0

    # The headline overlaps the art; the panel below holds subtitle, body, stats, footer.
    overlap = int(head_lh * len(head_lines) + width * 0.05)
    panel_h = (int(sub_f.size * 1.9) if spec.subtitle else 0) + line_h * len(body_lines) \
        + (stat_h + int(width * 0.03) if spec.stats else 0) + int(min(width, 900) * 0.11)
    height = art_h + panel_h

    card = Image.new("RGBA", (width, height), INK + (255,))
    card.paste(art_img, (0, 0))
    card.alpha_composite(_fade((width, art_h), 0.62 if landscape else 0.52, INK, 1.0), (0, 0))
    # Top scrim so the kicker reads on bright skies.
    top = _fade((width, int(art_h * 0.16)), 0.0, INK, 0.55).transpose(Image.FLIP_TOP_BOTTOM)
    card.alpha_composite(top, (0, 0))
    d = ImageDraw.Draw(card)

    # Kicker and collector number, top-left.
    kf = _face("label", int(width * 0.024))
    ky = int(pad * 0.75)
    kw = _campaign_mark(card, (pad, ky), kf)
    if spec.kicker:  # accent slash + white text, readable on any backdrop colour
        sx = pad + kw + int(kf.size * 0.6)
        _slash(d, sx, ky + int(kf.size * 0.2), int(kf.size * 0.9), int(kf.size * 0.75), accent)
        _tracked(d, (sx + int(kf.size * 1.5), ky), spec.kicker.upper(), kf, WHITE, 0.14)
    nf = _face("label", int(width * 0.02))
    _tracked(d, (pad, ky + int(kf.size * 1.35)), _collector_no(spec.title + spec.subtitle), nf,
             (220, 220, 220), 0.14)

    # Badge chip, top-right, on a speed slash.
    if spec.badge:
        bf = _face("label_italic", int(width * 0.03))
        bw = _tracked_len(d, spec.badge.upper(), bf, 0.06) + int(bf.size * 1.4)
        bh = int(bf.size * 1.55)
        bx = width - pad - bw
        _slash(d, bx - int(bh * 0.3), ky - 4, bw, bh, accent)
        _tracked(d, (bx + int(bf.size * 0.45), ky - 4 + int(bh * 0.12)), spec.badge.upper(), bf,
                 INK if sum(accent) > 380 else WHITE, 0.06)

    # Headline: slanted, stacked, sitting on the fade.
    y = art_h - overlap + int(width * 0.01)
    for ln in head_lines:
        layer = _slanted_text(ln, head_f, WHITE)
        card.alpha_composite(layer, (pad - 10, y - 10))
        y += head_lh
    y += int(width * 0.012)
    d = ImageDraw.Draw(card)

    if spec.subtitle:
        _slash(d, pad, y + int(sub_f.size * 0.18), int(width * 0.05), int(sub_f.size * 0.7), accent)
        _tracked(d, (pad + int(width * 0.075), y), _fit(d, spec.subtitle.upper(), sub_f,
                 int(text_w * 0.86) - int(width * 0.075)), sub_f, accent, 0.07)
        y += int(sub_f.size * 1.9)
    for ln in body_lines:
        d.text((pad, y), ln, font=body_f, fill=(232, 232, 232))
        y += line_h

    if spec.stats:
        y += int(width * 0.03)
        n = len(spec.stats)
        gap = int(width * 0.018)
        cw = (text_w - gap * (n - 1)) // n
        num_f = _face("display", int(stat_h * 0.5))
        lab_f = _face("label", int(stat_h * 0.17))
        for i, (label, value) in enumerate(spec.stats):
            v = max(1, min(99, int(value)))
            x = pad + i * (cw + gap)
            d.rectangle((x, y, x + cw, y + stat_h), fill=(28, 28, 32))
            d.rectangle((x, y, x + int(cw * v / 99), y + int(stat_h * 0.06)), fill=accent)
            d.text((x + int(cw * 0.1), y + int(stat_h * 0.64)), str(v), font=num_f, fill=WHITE,
                   anchor="ls")
            _tracked(d, (x + int(cw * 0.1), y + int(stat_h * 0.72)),
                     _fit(d, label.upper(), lab_f, int(cw * 0.8)), lab_f, (190, 190, 196), 0.06)
        y += stat_h

    # Footer rule: fictional label left, footer right (or under it when long).
    ff = _face("label", int(width * 0.019))
    fy = height - int(width * 0.055)
    d.rectangle((pad, fy - int(width * 0.018), width - pad, fy - int(width * 0.018) + 2), fill=(60, 60, 66))
    lw = _tracked(d, (pad, fy), FICTIONAL_LABEL, ff, (150, 150, 156), 0.12)
    if spec.footer:
        room = text_w - lw - int(width * 0.04)
        foot = _fit_tracked(d, spec.footer.upper(), ff, room, 0.06)
        _tracked(d, (width - pad - _tracked_len(d, foot, ff, 0.06), fy), foot, ff, accent, 0.06)

    # Thin accent keyline around the card; rarer cards get a double line.
    d.rectangle((0, 0, width - 1, height - 1), outline=accent, width=max(3, width // 220))
    if accent in (RARITY_COLOURS["Legendary"], RARITY_COLOURS["Mythic"], RARITY_COLOURS["Epic"]):
        o = max(10, width // 70)
        d.rectangle((o, o, width - 1 - o, height - 1 - o), outline=accent + (140,), width=2)
    return card.convert("RGB") if as_image else _png(card)


def placeholder_art(seed: str, size: int = 768) -> bytes:
    """Locally drawn fallback art (no model call): bold speed-slash graphic with initials."""
    import random

    rnd = random.Random(hashlib.sha256(seed.encode()).digest())
    h = int(size * 1.25)
    img = Image.new("RGB", (size, h), INK)
    d = ImageDraw.Draw(img)
    for i in range(7):
        x = rnd.randrange(-size // 2, size)
        _slash(d, x, rnd.randrange(h), rnd.randrange(size // 3, size), rnd.randrange(12, 60),
               (RED, GOLD, WHITE, (40, 40, 46))[i % 4])
    for _ in range(80):
        x, y, r = rnd.randrange(size), rnd.randrange(h), rnd.randrange(2, 6)
        d.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)
    initials = "".join(w[0] for w in seed.split()[:2]).upper() or "?"
    layer = _slanted_text(initials, _face("display", int(size * 0.42)), WHITE)
    img.paste(layer, ((size - layer.width) // 2, int(h * 0.38) - layer.height // 2), layer)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def render_poster(hero: bytes, thumbs: list[tuple[str, bytes]], *, title: str, tagline: str,
                  body: str, kicker: str = "", width: int = 1080) -> bytes:
    """Campaign poster: full-bleed hero, giant slanted name, colorway tiles, tagline and copy."""
    title, tagline, body, kicker = map(safe_text, (title, tagline, body, kicker))
    thumbs = [(safe_text(n), b) for n, b in thumbs]
    pad = int(width * 0.06)
    text_w = width - 2 * pad
    hero_h = int(width * 1.25)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    head_f, head_lines = _headline(probe, title.upper(), text_w, int(width * 0.17), int(width * 0.08))
    tag_f = _face("label_italic", int(width * 0.046))
    body_f = _face("body", int(width * 0.03))
    body_lines = _wrap(probe, body, body_f, text_w, 4)
    line_h = int(body_f.size * 1.4)
    gap = int(width * 0.03)
    n = max(len(thumbs), 1)
    thumb_w = (text_w - gap * (n - 1)) // n
    thumb_h = int(thumb_w * 0.62)
    tag_lines = _wrap(probe, tagline.upper(), tag_f, text_w - int(width * 0.085), 2)
    copy_h = int(tag_f.size * 1.15) * len(tag_lines) + int(tag_f.size * 0.55) + line_h * len(body_lines)
    tiles_h = thumb_h + int(width * 0.06) if thumbs else 0
    panel_h = copy_h + tiles_h + int(width * 0.11)
    height = hero_h + panel_h

    poster = Image.new("RGBA", (width, height), INK + (255,))
    poster.paste(_cover(Image.open(io.BytesIO(hero)).convert("RGB"), width, hero_h), (0, 0))
    poster.alpha_composite(_fade((width, hero_h), 0.55, INK, 1.0), (0, 0))
    poster.alpha_composite(_fade((width, int(hero_h * 0.2)), 0.0, INK, 0.6).transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
    d = ImageDraw.Draw(poster)

    kf = _face("label", int(width * 0.026))
    kw = _campaign_mark(poster, (pad, pad), kf)
    if kicker:
        sx = pad + kw + int(kf.size * 0.6)
        _slash(d, sx, pad + int(kf.size * 0.2), int(kf.size * 0.9), int(kf.size * 0.75), RED)
        _tracked(d, (sx + int(kf.size * 1.5), pad), kicker.upper(), kf, WHITE, 0.16)
    lim = "LIMITED HOLIDAY DROP"
    _tracked(d, (width - pad - _tracked_len(d, lim, kf, 0.16), pad), lim, kf, WHITE, 0.16)

    head_lh = int(head_f.size * 0.98)
    y = hero_h - head_lh * len(head_lines) - int(width * 0.03)
    for ln in head_lines:
        poster.alpha_composite(_slanted_text(ln, head_f, WHITE), (pad - 12, y - 12))
        y += head_lh
    d = ImageDraw.Draw(poster)

    y = hero_h + int(width * 0.02)
    _slash(d, pad, y + int(tag_f.size * 0.25), int(width * 0.06), int(tag_f.size * 0.75), RED)
    for ln in tag_lines:
        d.text((pad + int(width * 0.085), y), ln, font=tag_f, fill=WHITE)
        y += int(tag_f.size * 1.15)
    y += int(tag_f.size * 0.55)
    for ln in body_lines:
        d.text((pad, y), ln, font=body_f, fill=(225, 225, 225))
        y += line_h

    if thumbs:  # colorway tiles in a row under the copy
        y += int(width * 0.045)
        lf = _face("label_italic", int(width * 0.028))
        for i, (name, data) in enumerate(thumbs):
            tx = pad + i * (thumb_w + gap)
            poster.paste(_cover(Image.open(io.BytesIO(data)).convert("RGB"), thumb_w, thumb_h, 0.5), (tx, y))
            label = _fit(d, name.upper() + " COLORWAY", lf, thumb_w - 30)
            lw = _tracked_len(d, label, lf, 0.05) + 28
            lh = int(lf.size * 1.45)
            _slash(d, tx - 6, y + thumb_h - lh // 2, lw, lh, RED)
            _tracked(d, (tx + 8, y + thumb_h - lh // 2 + int(lh * 0.1)), label, lf, WHITE, 0.05)

    ff = _face("label", int(width * 0.018))
    _tracked(d, (pad, height - int(width * 0.05)), FICTIONAL_LABEL + " - NOT FOR SALE", ff,
             (150, 150, 156), 0.12)
    d.rectangle((0, 0, width - 1, height - 1), outline=RED, width=6)
    return _png(poster)


def render_page(art: bytes, *, title: str, subtitle: str = "", kicker: str = "",
                footer: str = "", accent=RED, width: int = 1080) -> bytes:
    """A masthead page for art that must not be cropped (a comic page, a boxed toy):
    black header with the campaign mark and a slanted title, the art whole, a thin footer."""
    title, subtitle, kicker, footer = map(safe_text, (title, subtitle, kicker, footer))
    pad = int(width * 0.05)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    head_f, head_lines = _headline(probe, title.upper(), width - 2 * pad, int(width * 0.11), int(width * 0.06))
    head_lh = int(head_f.size * 0.98)
    kf = _face("label", int(width * 0.024))
    sf = _face("label_italic", int(width * 0.032))
    sub_lines = _wrap(probe, subtitle.upper(), sf, width - 2 * pad - int(width * 0.08), 2) if subtitle else []
    header_h = pad + int(kf.size * 2.2) + head_lh * len(head_lines) + int(sf.size * 1.2) * len(sub_lines) + int(pad * 0.6)
    img = Image.open(io.BytesIO(art)).convert("RGB")
    art_w = width - 2 * int(pad * 0.5)
    art_h = int(img.height * art_w / img.width)
    foot_h = int(width * 0.07)
    height = header_h + art_h + foot_h

    page = Image.new("RGBA", (width, height), INK + (255,))
    d = ImageDraw.Draw(page)
    kw = _campaign_mark(page, (pad, pad), kf)
    if kicker:
        sx = pad + kw + int(kf.size * 0.6)
        _slash(d, sx, pad + int(kf.size * 0.2), int(kf.size * 0.9), int(kf.size * 0.75), accent)
        _tracked(d, (sx + int(kf.size * 1.5), pad), kicker.upper(), kf, WHITE, 0.16)
    no = _collector_no(title)
    _tracked(d, (width - pad - _tracked_len(d, no, kf, 0.16), pad), no, kf, WHITE, 0.16)
    y = pad + int(kf.size * 2.0)
    for ln in head_lines:
        page.alpha_composite(_slanted_text(ln, head_f, WHITE, shadow=False), (pad - 12, y - 12))
        y += head_lh
    d = ImageDraw.Draw(page)
    if sub_lines:
        _slash(d, pad, y + int(sf.size * 0.25), int(width * 0.05), int(sf.size * 0.7), accent)
        for ln in sub_lines:
            d.text((pad + int(width * 0.075), y), ln, font=sf, fill=WHITE)
            y += int(sf.size * 1.2)
    ax = (width - art_w) // 2
    page.paste(img.resize((art_w, art_h), Image.LANCZOS), (ax, header_h))
    ff = _face("label", int(width * 0.018))
    fy = header_h + art_h + int(foot_h * 0.32)
    _tracked(d, (pad, fy), FICTIONAL_LABEL, ff, (150, 150, 156), 0.12)
    if footer:
        footer = _fit_tracked(d, footer.upper(), ff, width // 2, 0.12)
        _tracked(d, (width - pad - _tracked_len(d, footer, ff, 0.12), fy), footer, ff, (150, 150, 156), 0.12)
    d.rectangle((0, 0, width - 1, height - 1), outline=accent, width=6)
    return _png(page)
