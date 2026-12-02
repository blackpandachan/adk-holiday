"""Card game visuals, all drawn locally for free: card render, card back, foil GIFs,
the flip reveal, the three-card pack opening and the Snowball Showdown replay.
"""
from __future__ import annotations

import io
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..render import (INK, RARITY_COLOURS, RED, WHITE, CardSpec, _face, _slanted_text, _tracked,
                      _tracked_len, render_card)
from .game import HOUSES, STAT_LABELS, STATS, CardRecord, RoundResult

GIF_COLOURS = 128


# ---------------------------------------------------------------- rendering


def render_record(art: bytes, card: CardRecord) -> bytes:
    """The card face for a game card (same house look as Holiday Legends)."""
    sub = " - ".join(x for x in [card.title, card.archetype.title(), card.department] if x)
    body = card.origin + (f' "{card.catchphrase}"' if card.catchphrase else "")
    return render_card(art, CardSpec(
        title=card.name, subtitle=sub, body=body,
        stats=[(STAT_LABELS[s].replace("Snowball aim", "Snowball aim"), card.stats[s]) for s in STATS],
        footer=f"Special: {card.special}" if card.special else "",
        frame=RARITY_COLOURS.get(card.rarity, RED), badge=card.rarity.upper(),
        kicker=("Boss" if card.boss else "Legends") + f" / {card.house} House",
    ))


def card_back(size: tuple[int, int]) -> Image.Image:
    """The back every card shares: signal red, a frost lattice and a slanted wordmark."""
    w, h = size
    img = Image.new("RGB", (w, h), RED)
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    # Frost lattice: faint six-armed flakes on a grid.
    step = max(40, w // 7)
    for gy in range(-step, h + step, step):
        for gx in range(-step, w + step, step):
            cx, cy = gx + (step // 2 if (gy // step) % 2 else 0), gy
            r = step * rnd.uniform(0.18, 0.3)
            for k in range(6):
                a = math.pi / 3 * k
                d.line((cx, cy, cx + r * math.cos(a), cy + r * math.sin(a)), fill=(240, 80, 70), width=2)
    # Speed slashes.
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
    text = "COLLECT / TRADE / THROW SNOWBALLS"
    _tracked(d, ((w - _tracked_len(d, text, sf, 0.14)) // 2, int(h * 0.7)), text, sf, (255, 220, 210), 0.14)
    return img


# ---------------------------------------------------------------- foils


def _rainbow(w: int, h: int, stops) -> Image.Image:
    strip = Image.new("RGB", (len(stops), 1))
    for i, c in enumerate(stops):
        strip.putpixel((i, 0), c)
    return strip.resize((w + h, 1), Image.BILINEAR).resize((w + h, h)).transform(
        (w, h), Image.AFFINE, (1, 0.6, 0, 0, 1, 0))


FOIL_STOPS = {
    "matte": [(255, 255, 255)] * 2,
    "holo": [(255, 120, 200), (255, 220, 120), (140, 255, 180), (120, 200, 255), (200, 140, 255)],
    "gold foil": [(255, 236, 170), (232, 182, 72), (255, 250, 220), (200, 140, 40)],
    "prism foil": [(255, 60, 120), (255, 200, 60), (60, 255, 160), (60, 160, 255), (220, 80, 255),
                   (255, 60, 120)],
}
FOIL_STRENGTH = {"matte": 90, "holo": 170, "gold foil": 190, "prism foil": 215}


def _sweep_frames(card: Image.Image, foil: str, steps: int = 12) -> list[Image.Image]:
    w, h = card.size
    sheen = ImageChops.screen(card, _rainbow(w, h, FOIL_STOPS.get(foil, FOIL_STOPS["holo"])))
    band, slope = int(w * 0.45), int(h * 0.45)
    frames = []
    for i in range(steps):
        x = int(-band - slope + (w + band + slope) * i / (steps - 1))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(x, h), (x + band, h), (x + band + slope, 0), (x + slope, 0)],
                                     fill=FOIL_STRENGTH.get(foil, 170))
        f = Image.composite(sheen, card, mask.filter(ImageFilter.GaussianBlur(band // 4)))
        if foil == "prism foil":
            _sparkles(f, random.Random(i), 7)
        frames.append(f)
    return frames


def _sparkles(img: Image.Image, rnd: random.Random, n: int) -> None:
    d = ImageDraw.Draw(img)
    w, h = img.size
    for _ in range(n):
        x, y, r = rnd.randint(0, w), rnd.randint(0, int(h * 0.7)), rnd.randint(4, 11)
        d.line((x - r, y, x + r, y), fill=WHITE, width=2)
        d.line((x, y - r, x, y + r), fill=WHITE, width=2)


def _gif(frames: list[Image.Image], durations: list[int]) -> bytes:
    pal = [f.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=GIF_COLOURS) for f in frames]
    out = io.BytesIO()
    pal[0].save(out, format="GIF", save_all=True, append_images=pal[1:], duration=durations,
                loop=0, optimize=True, disposal=2)
    return out.getvalue()


def _open(png: bytes, width: int) -> Image.Image:
    img = Image.open(io.BytesIO(png)).convert("RGB")
    return img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)


def holo_for(card_png: bytes, rarity: str, width: int = 420) -> bytes:
    """The foil GIF for a card: matte glint, holo, gold foil or prism foil by rarity."""
    from .game import FOIL

    foil = FOIL.get(rarity, "holo")
    card = _open(card_png, width)
    frames = _sweep_frames(card, foil)
    return _gif(frames + [card], [60] * len(frames) + [1800])


# ---------------------------------------------------------------- reveal and pack


def _stage(size, glow: tuple[int, int, int] | None, t: float) -> Image.Image:
    w, h = size
    bg = Image.new("RGB", size, INK)
    if glow and t > 0:
        g = Image.new("L", size, 0)
        r = int(min(w, h) * (0.3 + 0.25 * t))
        ImageDraw.Draw(g).ellipse((w // 2 - r, h // 2 - int(r * 1.4), w // 2 + r, h // 2 + int(r * 1.4)),
                                  fill=int(200 * min(1, t)))
        g = g.filter(ImageFilter.GaussianBlur(r // 2))
        bg = Image.composite(Image.new("RGB", size, glow), bg, g)
    return bg


def _flip_frame(stage: Image.Image, face: Image.Image, scale_x: float, lift: int = 0) -> Image.Image:
    out = stage.copy()
    w = max(2, int(face.width * abs(scale_x)))
    squeezed = face.resize((w, face.height))
    x = (out.width - w) // 2
    y = (out.height - face.height) // 2 - lift
    out.paste(squeezed, (x, y))
    return out


def reveal_frames(card_png: bytes, rarity: str, width: int = 360) -> tuple[list[Image.Image], list[int]]:
    from .game import FOIL

    front = _open(card_png, width)
    back = card_back(front.size)
    m = int(width * 0.12)
    size = (front.width + 2 * m, front.height + 2 * m)
    glow = RARITY_COLOURS.get(rarity) if rarity in ("Epic", "Legendary", "Mythic") else None
    frames, durs = [], []
    # Wobble on the back: the pack is about to open.
    for i in range(6):
        frames.append(_flip_frame(_stage(size, None, 0), back.rotate(3 * math.sin(i * 1.6), resample=Image.BICUBIC,
                                                                     fillcolor=INK), 1.0))
        durs.append(70)
    for i in range(1, 5):  # back closes
        frames.append(_flip_frame(_stage(size, glow, i / 8), back, 1 - i / 5, lift=i * 3))
        durs.append(45)
    for i in range(1, 6):  # front opens
        frames.append(_flip_frame(_stage(size, glow, 0.5 + i / 10), front, i / 5, lift=(5 - i) * 3))
        durs.append(45)
    stage = _stage(size, glow, 1.0)
    for f in _sweep_frames(front, FOIL.get(rarity, "holo"), steps=10):
        frames.append(_flip_frame(stage, f, 1.0))
        durs.append(60)
    frames.append(_flip_frame(stage, front, 1.0))
    durs.append(2200)
    return frames, durs


def reveal_gif(card_png: bytes, rarity: str, width: int = 360) -> bytes:
    """The card flips over from its back, with a glow for Epic and up, then a foil sweep."""
    return _gif(*reveal_frames(card_png, rarity, width))


def pack_gif(cards: list[tuple[bytes, str]], width: int = 260) -> bytes:
    """A pack opening: all cards face down, then they flip one by one (rarest last)."""
    from .game import FOIL, RARITIES

    order = sorted(range(len(cards)), key=lambda i: RARITIES.index(cards[i][1]) if cards[i][1] in RARITIES else 0)
    fronts = [_open(png, width) for png, _ in cards]
    h = max(f.height for f in fronts)
    gap = int(width * 0.08)
    W = len(cards) * width + (len(cards) + 1) * gap
    H = h + 2 * gap
    back = card_back((width, h))
    state = [0.0] * len(cards)  # 0 back, 1 front

    def frame(glow_i=None, glow_t=0.0, sweep: Image.Image | None = None, sweep_i=None):
        img = Image.new("RGB", (W, H), INK)
        if glow_i is not None and cards[glow_i][1] in ("Epic", "Legendary", "Mythic"):
            cx = gap + glow_i * (width + gap) + width // 2
            g = Image.new("L", (W, H), 0)
            r = int(width * (0.5 + 0.2 * glow_t))
            ImageDraw.Draw(g).ellipse((cx - r, H // 2 - int(r * 1.3), cx + r, H // 2 + int(r * 1.3)),
                                      fill=int(190 * glow_t))
            img = Image.composite(Image.new("RGB", (W, H), RARITY_COLOURS[cards[glow_i][1]]), img,
                                  g.filter(ImageFilter.GaussianBlur(r // 2)))
        for i in range(len(cards)):
            s = state[i]
            face = (sweep if (sweep is not None and i == sweep_i) else fronts[i]) if s >= 0.5 else back
            sx = abs(1 - 2 * s) if 0 < s < 1 else 1.0
            fw = max(2, int(width * sx))
            x = gap + i * (width + gap) + (width - fw) // 2
            img.paste(face.resize((fw, face.height)), (x, gap + (h - face.height) // 2))
        return img

    frames, durs = [frame()], [600]
    for i in order:
        for k in range(1, 7):
            state[i] = k / 6
            frames.append(frame(i, k / 6))
            durs.append(45)
        state[i] = 1.0
        if cards[i][1] in ("Rare", "Epic", "Legendary", "Mythic"):
            for f in _sweep_frames(fronts[i], FOIL.get(cards[i][1], "holo"), steps=8):
                frames.append(frame(i, 1.0, f, i))
                durs.append(55)
        frames.append(frame(i, 1.0))
        durs.append(450)
    frames.append(frame())
    durs.append(2400)
    return _gif(frames, durs)


# ---------------------------------------------------------------- Snowball Showdown replay


def showdown_frames(you_png: bytes, rival_png: bytes, you: CardRecord, rival: CardRecord,
                    rounds: list[RoundResult], winner: str, width: int = 250):
    a, b = _open(you_png, width), _open(rival_png, width)
    h = max(a.height, b.height)
    W, H = int(width * 2.9), h + int(width * 0.75)
    lx, rx = int(width * 0.12), W - width - int(width * 0.12)
    top = int(width * 0.32)
    big = _face("display", int(width * 0.34))
    lab = _face("label", int(width * 0.085))
    small = _face("label", int(width * 0.07))

    def base(ax, bx, dim=None):
        img = Image.new("RGB", (W, H), INK)
        d = ImageDraw.Draw(img)
        for i in range(-H, W, 46):  # speed stripes
            d.line((i, H, i + H * 0.6, 0), fill=(24, 24, 28), width=14)
        ca = a if dim != "you" else a.convert("L").convert("RGB")
        cb = b if dim != "rival" else b.convert("L").convert("RGB")
        img.paste(ca, (ax, top))
        img.paste(cb, (bx, top))
        return img

    def header(img, text, colour=WHITE):
        d = ImageDraw.Draw(img)
        tw = _tracked_len(d, text, lab, 0.1)
        _tracked(d, ((W - tw) // 2, int(width * 0.1)), text, lab, colour, 0.1)

    frames, durs = [], []
    for i in range(1, 7):  # slide in
        t = i / 6
        e = 1 - (1 - t) ** 3
        frames.append(base(int(-width + (lx + width) * e), int(W - (W - rx) * e)))
        durs.append(40)
    vs = base(lx, rx)
    layer = _slanted_text("VS", big, RED)
    for s in (1.6, 1.25, 1.0):
        f = vs.copy()
        L = layer.resize((int(layer.width * s), int(layer.height * s)))
        f.paste(L, ((W - L.width) // 2, top + h // 2 - L.height // 2), L)
        header(f, "SNOWBALL SHOWDOWN")
        frames.append(f)
        durs.append(70 if s > 1 else 700)
    score_you = score_rival = 0
    for r in rounds:
        score_you += r.winner == "you"
        score_rival += r.winner == "rival"
        for flash in (0, 1):
            f = base(lx, rx)
            d = ImageDraw.Draw(f)
            header(f, f"ROUND {r.round}: {STAT_LABELS[r.stat].upper()}",
                   (255, 220, 120) if flash else WHITE)
            for x, total, won, special in ((lx, r.you_total, r.winner == "you", r.you_special),
                                           (rx, r.rival_total, r.winner == "rival", r.rival_special)):
                col = (120, 230, 160) if won else (200, 200, 205)
                t = _slanted_text(str(total), _face("display", int(width * 0.24)), col)
                f.paste(t, (x + (width - t.width) // 2, top + h + int(width * 0.04)), t)
                if won:
                    d.rectangle((x - 6, top - 6, x + width + 6, top + h + 6), outline=col, width=6)
                if special:
                    sp = "SPECIAL +15"
                    _tracked(d, (x + (width - _tracked_len(d, sp, small, 0.08)) // 2, top + h + int(width * 0.32)),
                             sp, small, (255, 220, 120), 0.08)
            # Snowball flying from caller to the other side.
            p = 0.3 + 0.4 * flash
            sx = int(lx + width + (rx - lx - width) * (p if r.caller == "you" else 1 - p))
            sy = top + int(h * 0.3) - int(math.sin(p * math.pi) * width * 0.3)
            d.ellipse((sx - 16, sy - 16, sx + 16, sy + 16), fill=WHITE, outline=(200, 220, 255), width=3)
            mid = f"{score_you}-{score_rival}"
            sf = _face("display", int(width * 0.2))
            mw = d.textlength(mid, font=sf)
            d.text(((W - mw) // 2, top + int(h * 0.55)), mid, font=sf, fill=WHITE)
            frames.append(f)
            durs.append(500 if flash == 0 else 1100)
    dim = "rival" if winner == "you" else "you" if winner == "rival" else None
    end = base(lx, rx, dim)
    d = ImageDraw.Draw(end)
    rnd = random.Random(3)
    msg = ("YOU WIN" if winner == "you" else f"{rival.name.upper()} WINS" if winner == "rival"
           else "SNOWED IN: DRAW")
    end_frames = []
    for k in range(10):  # celebration snow
        f = end.copy()
        fd = ImageDraw.Draw(f)
        for _ in range(40):
            x, y = rnd.randint(0, W), (rnd.randint(0, H) + k * 25) % H
            fd.ellipse((x, y, x + 5, y + 5), fill=WHITE)
        t = _slanted_text(msg, _face("display", int(width * 0.26)), WHITE if winner != "rival" else RED)
        f.paste(t, ((W - t.width) // 2, top + h + int(width * 0.02)), t)
        header(f, f"FINAL {score_you} - {score_rival}", (255, 220, 120))
        end_frames.append(f)
    frames += end_frames
    durs += [90] * (len(end_frames) - 1) + [2600]
    return frames, durs


def showdown_gif(*args, **kwargs) -> bytes:
    return _gif(*showdown_frames(*args, **kwargs))


def showdown_still(*args, **kwargs) -> bytes:
    frames, _ = showdown_frames(*args, **kwargs)
    out = io.BytesIO()
    frames[-1].save(out, format="PNG", optimize=True)
    return out.getvalue()


def house_chip_colour(house: str) -> tuple[int, int, int]:
    return HOUSES.get(house, {}).get("colour", (200, 200, 200))
