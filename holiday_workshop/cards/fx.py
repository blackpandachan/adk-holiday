"""Card game visuals, all drawn locally for free: the card face, variant frames, condition wear,
the card back, foil GIFs, the flip reveal, the five-card pack opening, the showdown replay and
the shareable binder poster.
"""
from __future__ import annotations

import io
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..motion import encode_gif
from ..render import INK, RED, WHITE, CardSpec, _face, _slanted_text, _tracked, _tracked_len, render_card
from .game import ABILITIES, GRADE_NAMES, HOUSES, RARITY_COLOURS, VARIANTS, CardRecord

# ---------------------------------------------------------------- card face


def render_record(art: bytes, card: CardRecord) -> bytes:
    """The full card: face, variant frame, then condition wear."""
    s = card.stats
    ab = ABILITIES.get(card.ability, {"name": "", "text": ""})
    sub = " - ".join(x for x in [card.title or card.species, f"{card.house} House", card.number_label()] if x)
    img = render_card(art, CardSpec(
        title=card.name, subtitle=sub, body=card.flavour,
        stats=[("Cheer", s["cheer"]), ("Throw", s["throw"]), ("Dash", s["dash"])],
        footer=f"{ab['name']}: {ab['text']}",
        frame=RARITY_COLOURS.get(card.rarity, RED), badge=f"{card.rating} {card.rarity}",
        kicker=f"Lv {card.level} / {card.house}" + (" / Lucky" if card.lucky else ""),
    ), as_image=True)
    img = variant_frame(img, card.variant, card.card_id)
    img = apply_wear(img, card.grade, card.card_id)
    out = io.BytesIO()
    img.save(out, format="PNG", compress_level=4)  # optimize=True is 10x slower for ~8% smaller
    return out.getvalue()


def _rainbow(w: int, h: int, stops) -> Image.Image:
    strip = Image.new("RGB", (len(stops), 1))
    for i, c in enumerate(stops):
        strip.putpixel((i, 0), c)
    return strip.resize((w + h, 1), Image.BILINEAR).resize((w + h, h)).transform(
        (w, h), Image.AFFINE, (1, 0.6, 0, 0, 1, 0))


RAINBOW = [(255, 120, 200), (255, 220, 120), (140, 255, 180), (120, 200, 255), (200, 140, 255)]
PRISM = [(255, 60, 120), (255, 200, 60), (60, 255, 160), (60, 160, 255), (220, 80, 255), (255, 60, 120)]
GOLDS = [(255, 236, 170), (232, 182, 72), (255, 250, 220), (190, 130, 40), (255, 236, 170)]


def _border_mask(size, width: int) -> Image.Image:
    w, h = size
    m = Image.new("L", size, 255)
    ImageDraw.Draw(m).rectangle((width, width, w - 1 - width, h - 1 - width), fill=0)
    return m


def variant_frame(img: Image.Image, variant: str, seed: str) -> Image.Image:
    """Holo: rainbow edge and a faint sheen. Gold: an ornate gold border. Prism: rainbow border
    with sparkles. Alt Art: gold filigree corners and an ALT ART ribbon."""
    if variant == "normal":
        return img
    w, h = img.size
    bw = max(10, w // 45)
    if variant == "holo":
        sheen = ImageChops.screen(img, _rainbow(w, h, RAINBOW))
        img = Image.blend(img, sheen, 0.12)
        img.paste(_rainbow(w, h, RAINBOW), (0, 0), _border_mask((w, h), bw // 2))
        return img
    stops = GOLDS if variant in ("gold", "alt_art") else PRISM
    img.paste(_rainbow(w, h, stops), (0, 0), _border_mask((w, h), bw))
    d = ImageDraw.Draw(img)
    inner = (bw + 6, bw + 6, w - bw - 7, h - bw - 7)
    d.rectangle(inner, outline=(255, 240, 200), width=2)
    # Corner flourishes: quarter-circle scrolls and a diamond.
    for cx, cy, sx, sy in ((bw, bw, 1, 1), (w - bw, bw, -1, 1), (bw, h - bw, 1, -1), (w - bw, h - bw, -1, -1)):
        for r in (26, 44, 62):
            box = (cx - r, cy - r, cx + r, cy + r)
            start = {(1, 1): 0, (-1, 1): 90, (-1, -1): 180, (1, -1): 270}[(sx, sy)]
            d.arc(box, start, start + 90, fill=(255, 226, 150), width=3)
        dx, dy = cx + sx * 30, cy + sy * 30
        d.polygon([(dx, dy - 9), (dx + 9, dy), (dx, dy + 9), (dx - 9, dy)], fill=(255, 250, 230))
    if variant == "prism":
        sheen = ImageChops.screen(img, _rainbow(w, h, PRISM))
        img = Image.blend(img, sheen, 0.16)
        _sparkles(img, random.Random(seed), 14, max_y=0.75)
    if variant == "alt_art":
        f = _face("label_italic", int(w * 0.03))
        txt = "ALT ART"
        tw = _tracked_len(d, txt, f, 0.12)
        y = int(h * 0.105)
        d.polygon([(w - tw - 70, y), (w - bw, y), (w - bw, y + f.size + 14), (w - tw - 52, y + f.size + 14)],
                  fill=(232, 182, 72))
        _tracked(d, (w - tw - 40, y + 5), txt, f, INK, 0.12)
    return img


def _sparkles(img: Image.Image, rnd: random.Random, n: int, max_y: float = 0.7) -> None:
    d = ImageDraw.Draw(img)
    w, h = img.size
    for _ in range(n):
        x, y, r = rnd.randint(0, w), rnd.randint(0, int(h * max_y)), rnd.randint(5, 13)
        d.line((x - r, y, x + r, y), fill=WHITE, width=2)
        d.line((x, y - r, x, y + r), fill=WHITE, width=2)
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=WHITE)


# ---------------------------------------------------------------- condition wear


def apply_wear(img: Image.Image, grade: int, seed: str) -> Image.Image:
    """Visible condition, deterministic per card. 10 is flawless; every step down adds damage:
    corner and edge whitening, scratches, a crease, a smudge, a coffee ring, a torn notch."""
    if grade >= 10:
        return img
    rnd = random.Random(f"wear/{seed}")
    w, h = img.size
    img = img.convert("RGBA")
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    severity = 10 - grade  # 1..9
    # Corner whitening.
    for cx, cy in ((0, 0), (w, 0), (0, h), (w, h)):
        for _ in range(4 + severity * 6):
            r = rnd.randint(2, 6 + severity * 3)
            x = cx + (rnd.randint(0, 10 + severity * 6) * (1 if cx == 0 else -1))
            y = cy + (rnd.randint(0, 10 + severity * 6) * (1 if cy == 0 else -1))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(60, 150 + severity * 10)))
    # Edge whitening (grade 8 and below).
    if grade <= 8:
        for _ in range(severity * 30):
            side = rnd.randint(0, 3)
            t = rnd.random()
            x, y = ((t * w, rnd.randint(0, 4)), (t * w, h - rnd.randint(1, 5)),
                    (rnd.randint(0, 4), t * h), (w - rnd.randint(1, 5), t * h))[side]
            d.ellipse((x - 3, y - 2, x + 3, y + 2), fill=(255, 255, 255, rnd.randint(80, 200)))
    # Scratches (8 and below).
    for _ in range(max(0, 9 - grade) * 2):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        ang, ln = rnd.uniform(-0.6, 0.6), rnd.randint(40, 160)
        d.line((x, y, x + ln * math.cos(ang), y + ln * math.sin(ang)), fill=(255, 255, 255, 90), width=1)
    img = Image.alpha_composite(img, over)
    # Crease (6 and below): a light/dark ridge across the card.
    if grade <= 6:
        cr = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cr)
        y0, y1 = rnd.randint(int(h * 0.2), int(h * 0.7)), rnd.randint(int(h * 0.2), int(h * 0.7))
        cd.line((0, y0, w, y1), fill=(255, 255, 255, 120), width=3)
        cd.line((0, y0 + 4, w, y1 + 4), fill=(0, 0, 0, 110), width=3)
        img = Image.alpha_composite(img, cr.filter(ImageFilter.GaussianBlur(1.2)))
    # Smudge / thumbprint (5 and below).
    if grade <= 5:
        sm = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sm)
        x, y = rnd.randint(int(w * 0.2), int(w * 0.8)), rnd.randint(int(h * 0.2), int(h * 0.6))
        for r in range(8, 70, 7):
            sd.ellipse((x - r, y - int(r * 1.3), x + r, y + int(r * 1.3)), outline=(230, 220, 210, 45), width=2)
        sd.ellipse((x - 60, y - 70, x + 60, y + 70), fill=(120, 110, 100, 40))
        img = Image.alpha_composite(img, sm.filter(ImageFilter.GaussianBlur(2)))
    # Coffee ring (4 and below).
    if grade <= 4:
        ring = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring)
        x, y, r = rnd.randint(int(w * 0.3), int(w * 0.8)), rnd.randint(int(h * 0.35), int(h * 0.8)), rnd.randint(90, 140)
        rd.ellipse((x - r, y - r, x + r, y + r), outline=(120, 70, 30, 150), width=9)
        rd.ellipse((x - r + 8, y - r + 6, x + r - 6, y + r - 8), fill=(150, 95, 40, 35))
        img = Image.alpha_composite(img, ring.filter(ImageFilter.GaussianBlur(2.5)))
    # Torn notch (3 and below) and a big tear (1).
    if grade <= 3:
        td = ImageDraw.Draw(img)
        edge = rnd.choice(["top", "right"])
        depth = 40 + (3 - grade) * 50
        if edge == "top":
            x = rnd.randint(int(w * 0.2), int(w * 0.8))
            pts = [(x - 30, 0), (x - 8, depth * 0.6), (x + 4, depth), (x + 18, depth * 0.5), (x + 34, 0)]
        else:
            y = rnd.randint(int(h * 0.2), int(h * 0.7))
            pts = [(w, y - 30), (w - depth * 0.6, y - 6), (w - depth, y + 6), (w - depth * 0.5, y + 20), (w, y + 34)]
        td.polygon(pts, fill=(18, 18, 22, 255))
        td.line(pts, fill=(245, 240, 230, 255), width=3)  # paper fibres
    if grade <= 2:  # water damage: a wavy dull patch
        wd = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(wd).ellipse((rnd.randint(-100, 100), int(h * 0.55), w + rnd.randint(-80, 120), h + 120),
                                   fill=(160, 150, 120, 70))
        img = Image.alpha_composite(img, wd.filter(ImageFilter.GaussianBlur(18)))
    return img.convert("RGB")


# ---------------------------------------------------------------- card back


def card_back(size: tuple[int, int]) -> Image.Image:
    """The back every card shares: signal red, a frost lattice and a slanted wordmark."""
    w, h = size
    img = Image.new("RGB", (w, h), RED)
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    step = max(40, w // 7)
    for gy in range(-step, h + step, step):
        for gx in range(-step, w + step, step):
            cx, cy = gx + (step // 2 if (gy // step) % 2 else 0), gy
            r = step * rnd.uniform(0.18, 0.3)
            for k in range(6):
                a = math.pi / 3 * k
                d.line((cx, cy, cx + r * math.cos(a), cy + r * math.sin(a)), fill=(240, 80, 70), width=2)
    for i in range(5):
        y0 = int(h * (0.18 + i * 0.16))
        d.polygon([(0, y0), (w, y0 - int(w * 0.35)), (w, y0 - int(w * 0.35) + 10), (0, y0 + 10)],
                  fill=(190, 20, 18))
    pad = int(w * 0.07)
    d.rectangle((pad // 2, pad // 2, w - pad // 2, h - pad // 2), outline=WHITE, width=max(3, w // 160))
    f = _face("display", int(w * 0.16))
    for i, line in enumerate(["HOLIDAY", "LEGENDS"]):
        layer = _slanted_text(line, f, WHITE)
        img.paste(layer, ((w - layer.width) // 2, int(h * 0.36) + i * int(f.size * 1.02)), layer)
    kf = _face("label", int(w * 0.04))
    text = "PUMA NORTH POLE"
    _tracked(d, ((w - _tracked_len(d, text, kf, 0.2)) // 2, int(h * 0.3)), text, kf, WHITE, 0.2)
    sf = _face("label", int(w * 0.03))
    text = "CREATURES OF THE NORTH POLE"
    _tracked(d, ((w - _tracked_len(d, text, sf, 0.14)) // 2, int(h * 0.7)), text, sf, (255, 220, 210), 0.14)
    return img


# ---------------------------------------------------------------- GIFs

FOIL_FOR_VARIANT = {"normal": ([(255, 255, 255)] * 2, 80), "holo": (RAINBOW, 170), "gold": (GOLDS, 190),
                    "prism": (PRISM, 215), "alt_art": (GOLDS, 200)}


def _sweep_frames(card: Image.Image, variant: str, steps: int = 12) -> list[Image.Image]:
    w, h = card.size
    stops, strength = FOIL_FOR_VARIANT.get(variant, FOIL_FOR_VARIANT["holo"])
    sheen = ImageChops.screen(card, _rainbow(w, h, stops))
    band, slope = int(w * 0.45), int(h * 0.45)
    frames = []
    for i in range(steps):
        x = int(-band - slope + (w + band + slope) * i / (steps - 1))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(x, h), (x + band, h), (x + band + slope, 0), (x + slope, 0)], fill=strength)
        f = Image.composite(sheen, card, mask.filter(ImageFilter.GaussianBlur(band // 4)))
        if variant == "prism":
            _sparkles(f, random.Random(i), 7)
        frames.append(f)
    return frames


def _open(png: bytes, width: int) -> Image.Image:
    img = Image.open(io.BytesIO(png)).convert("RGB")
    return img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)


def holo_for(card_png: bytes, variant: str, width: int = 400) -> bytes:
    """A foil shine sweeping across the card, by variant."""
    card = _open(card_png, width)
    frames = _sweep_frames(card, variant)
    return encode_gif(frames + [card], [60] * len(frames) + [1800])


def _stage(size, glow, t: float) -> Image.Image:
    w, h = size
    bg = Image.new("RGB", size, INK)
    if glow and t > 0:
        g = Image.new("L", size, 0)
        r = int(min(w, h) * (0.3 + 0.25 * t))
        ImageDraw.Draw(g).ellipse((w // 2 - r, h // 2 - int(r * 1.4), w // 2 + r, h // 2 + int(r * 1.4)),
                                  fill=int(200 * min(1, t)))
        bg = Image.composite(Image.new("RGB", size, glow), bg, g.filter(ImageFilter.GaussianBlur(r // 2)))
    return bg


def _flip_frame(stage: Image.Image, face: Image.Image, scale_x: float, lift: int = 0) -> Image.Image:
    out = stage.copy()
    w = max(2, int(face.width * abs(scale_x)))
    x = (out.width - w) // 2
    out.paste(face.resize((w, face.height)), (x, (out.height - face.height) // 2 - lift))
    return out


def reveal_gif(card_png: bytes, rarity: str, variant: str = "normal", width: int = 340) -> bytes:
    """The card flips over from its back, with a rarity glow for Epic and up, then a foil sweep."""
    front = _open(card_png, width)
    back = card_back(front.size)
    m = int(width * 0.12)
    size = (front.width + 2 * m, front.height + 2 * m)
    glow = RARITY_COLOURS.get(rarity) if rarity in ("Epic", "Legendary", "Mythic", "Secret") else None
    frames, durs = [], []
    for i in range(6):
        frames.append(_flip_frame(_stage(size, glow, i / 12), back.rotate(3 * math.sin(i * 1.6), resample=Image.BICUBIC,
                                                                          fillcolor=INK), 1.0))
        durs.append(70)
    for i in range(1, 5):
        frames.append(_flip_frame(_stage(size, glow, 0.5 + i / 8), back, 1 - i / 5, lift=i * 3))
        durs.append(45)
    for i in range(1, 6):
        frames.append(_flip_frame(_stage(size, glow, 1.0), front, i / 5, lift=(5 - i) * 3))
        durs.append(45)
    stage = _stage(size, glow, 1.0)
    for f in _sweep_frames(front, variant if variant != "normal" else "holo", steps=10):
        frames.append(_flip_frame(stage, f, 1.0))
        durs.append(60)
    frames.append(_flip_frame(stage, front, 1.0))
    durs.append(2200)
    return encode_gif(frames, durs)


def pack_gif(cards: list[tuple[bytes, str, str]], width: int = 190) -> bytes:
    """Five cards face down, flipping one by one in reveal order (the best one last)."""
    fronts = [_open(png, width) for png, _, _ in cards]
    h = max(f.height for f in fronts)
    gap = int(width * 0.08)
    W, H = len(cards) * width + (len(cards) + 1) * gap, h + 2 * gap
    back = card_back((width, h))
    state = [0.0] * len(cards)

    def frame(glow_i=None, glow_t=0.0, sweep=None, sweep_i=None):
        img = Image.new("RGB", (W, H), INK)
        if glow_i is not None and cards[glow_i][1] in ("Epic", "Legendary", "Mythic", "Secret"):
            cx = gap + glow_i * (width + gap) + width // 2
            g = Image.new("L", (W, H), 0)
            r = int(width * (0.5 + 0.2 * glow_t))
            ImageDraw.Draw(g).ellipse((cx - r, H // 2 - int(r * 1.3), cx + r, H // 2 + int(r * 1.3)), fill=int(190 * glow_t))
            img = Image.composite(Image.new("RGB", (W, H), RARITY_COLOURS[cards[glow_i][1]]), img,
                                  g.filter(ImageFilter.GaussianBlur(r // 2)))
        for i in range(len(cards)):
            s = state[i]
            face = (sweep if (sweep is not None and i == sweep_i) else fronts[i]) if s >= 0.5 else back
            sx = abs(1 - 2 * s) if 0 < s < 1 else 1.0
            fw = max(2, int(width * sx))
            img.paste(face.resize((fw, face.height)), (gap + i * (width + gap) + (width - fw) // 2, gap + (h - face.height) // 2))
        return img

    frames, durs = [frame()], [600]
    for i in range(len(cards)):
        for k in range(1, 6):
            state[i] = k / 5
            frames.append(frame(i, k / 5))
            durs.append(45)
        state[i] = 1.0
        if cards[i][2] != "normal":
            for f in _sweep_frames(fronts[i], cards[i][2], steps=7):
                frames.append(frame(i, 1.0, f, i))
                durs.append(55)
        frames.append(frame(i, 1.0))
        durs.append(380 if i < len(cards) - 1 else 900)
    frames.append(frame())
    durs.append(2400)
    return encode_gif(frames, durs)


def showdown_gif(you: list[tuple[bytes, str]], rival: list[tuple[bytes, str]], kos: list[tuple[str, int]],
                 winner: str, title: str, width: int = 150) -> bytes:
    """Both teams face off; each knockout greys a card with a stamp; then the winner banner.
    you/rival: (card png, name). kos: ('you'|'rival', team index) in order."""
    a = [_open(p, width) for p, _ in you]
    b = [_open(p, width) for p, _ in rival]
    h = max(c.height for c in a + b)
    gap = int(width * 0.1)
    n = max(len(a), len(b))
    W = n * width + (n + 1) * gap
    head = int(width * 0.35)
    H = head + 2 * h + 3 * gap + int(width * 0.5)
    lab = _face("label", int(width * 0.14))
    big = _face("display", int(width * 0.3))
    down = {"you": set(), "rival": set()}

    def frame(banner: str | None = None, flash: tuple | None = None):
        img = Image.new("RGB", (W, H), INK)
        d = ImageDraw.Draw(img)
        for i in range(-H, W, 40):
            d.line((i, H, i + H * 0.6, 0), fill=(24, 24, 28), width=12)
        t = "SNOWBALL SHOWDOWN"
        _tracked(d, ((W - _tracked_len(d, t, lab, 0.12)) // 2, int(head * 0.3)), t, lab, (255, 220, 120), 0.12)
        for row, (team, who, y) in enumerate(((b, "rival", head), (a, "you", head + h + 2 * gap + int(width * 0.3)))):
            x0 = (W - (len(team) * width + (len(team) - 1) * gap)) // 2
            for i, c in enumerate(team):
                card = c.convert("L").convert("RGB") if i in down[who] else c
                img.paste(card, (x0 + i * (width + gap), y))
                if i in down[who]:
                    st = _slanted_text("SNOWED", _face("display", int(width * 0.2)), RED)
                    img.paste(st, (x0 + i * (width + gap) + (width - st.width) // 2, y + h // 2 - st.height), st)
                if flash == (who, i):
                    d.rectangle((x0 + i * (width + gap) - 5, y - 5, x0 + i * (width + gap) + width + 5, y + h + 5),
                                outline=WHITE, width=6)
        vs = _slanted_text("VS", big, RED)
        img.paste(vs, ((W - vs.width) // 2, head + h + gap - int(width * 0.05)), vs)
        if banner:
            t = _slanted_text(banner, _face("display", int(width * 0.32)), WHITE)
            band = Image.new("RGB", (W, t.height + 20), (0, 0, 0))
            img.paste(band, (0, H // 2 - band.height // 2))
            img.paste(t, ((W - t.width) // 2, H // 2 - t.height // 2), t)
        return img

    frames, durs = [frame()], [900]
    for who, i in kos:
        frames.append(frame(flash=(who, i)))
        durs.append(200)
        down[who].add(i)
        frames.append(frame())
        durs.append(600)
    frames.append(frame(title))
    durs.append(2600)
    return encode_gif(frames, durs)


def binder_poster(collector: str, score: int, rank: str, progress: str, showcase: list[bytes]) -> bytes:
    """A shareable PNG: your rank, binder score and three showcase cards."""
    W, H = 1200, 900
    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    for i in range(-H, W, 50):
        d.line((i, H, i + H * 0.6, 0), fill=(26, 26, 30), width=16)
    k = _face("label", 28)
    _tracked(d, (60, 50), "PUMA NORTH POLE  /  HOLIDAY LEGENDS BINDER", k, (255, 220, 120), 0.14)
    t = _slanted_text((collector or "A collector").upper(), _face("display", 96), WHITE)
    img.paste(t, (50, 90), t)
    d.text((62, 220), f"{rank.upper()}  ·  BINDER SCORE {score:,}  ·  {progress}", font=_face("label", 34), fill=(230, 230, 236))
    cw = 300
    x = (W - (len(showcase) * cw + (len(showcase) - 1) * 40)) // 2
    for png in showcase[:3]:
        c = _open(png, cw)
        img.paste(c, (x, 300 + (560 - c.height) // 2 if c.height < 560 else 300), None)
        x += cw + 40
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def house_colour(house: str) -> tuple[int, int, int]:
    return HOUSES.get(house, {}).get("colour", (200, 200, 200))


def grade_label(grade: int) -> str:
    return f"{grade} {GRADE_NAMES[grade].upper()}"


VARIANT_LABEL = {k: v[0] for k, v in VARIANTS.items()}
