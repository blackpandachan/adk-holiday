"""Cheap motion extras, no video model needed.

* 360 spin: ONE Nano Banana image of a turntable contact sheet (8 views in a 2x4 grid, about
  3 cents on 2.1), sliced and looped locally into a GIF. Idea from Google's Creative Studio
  "R2V Orbital Render" template, which does the same with Veo video at a much higher cost.
* Holo card: a foil shine swept across a finished card, drawn locally for free.
"""
from __future__ import annotations

import io

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROWS, COLS = 3, 4  # 12 views, 30 degrees apart

TURNTABLE_PROMPT = (
    "A product turntable contact sheet for a sneaker 360 spin animation, like frames from a "
    "motorised turntable shoot. Preserve (do not change): the shoe from Image 1, its shape, every "
    "panel, material and colour. Generate: a grid of 12 equal cells in 3 rows of 4, each showing the "
    "same single shoe rotated clockwise in 30-degree steps (cell 1 = 0 degrees, side view with the toe "
    "pointing left; cell 4 = 90 degrees, heel toward camera; cell 7 = 180 degrees, side view toe "
    "pointing right; cell 10 = 270 degrees, toe toward camera), reading left to right, top to bottom. "
    "Locked-off camera: identical height (eye level, 10 degrees down), distance, framing and scale in "
    "every cell, the shoe's centre at the exact centre of each cell, filling about 60 percent of the "
    "cell width. Identical seamless {backdrop} paper backdrop and soft floor shadow, hard studio key "
    "light from the upper left. Thin white gaps between cells, no numbers, labels or text."
)
SHEET_ASPECT = "4:3"


def _subject_box(cell: Image.Image) -> tuple[int, int, int, int] | None:
    """Bounding box of whatever differs from the backdrop (sampled from the cell's corners)."""
    small = cell.resize((cell.width // 4 or 1, cell.height // 4 or 1))
    w, h = small.size
    corners = [small.getpixel((x, y)) for x in (0, w - 1) for y in (0, h - 1)]
    bg = tuple(sorted(c[i] for c in corners)[len(corners) // 2] for i in range(3))
    diff = ImageChops.difference(small, Image.new("RGB", small.size, bg)).convert("L")
    mask = diff.point(lambda v: 255 if v > 70 else 0).filter(ImageFilter.MedianFilter(3))
    box = mask.getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.02 * w * h:
        return None
    return tuple(v * 4 for v in box)


def slice_grid(sheet: bytes, rows: int = ROWS, cols: int = COLS, inset: float = 0.02,
               align: bool = True) -> list[Image.Image]:
    """Cut a contact sheet into cells and, if asked, line the shoes up.

    Models never place the shoe at exactly the same spot in every cell, which makes a spin
    jitter. Aligning each subject's horizontal centre and bottom edge (the floor) fixes that.
    """
    img = Image.open(io.BytesIO(sheet)).convert("RGB")
    cw, ch = img.width / cols, img.height / rows
    dx, dy = int(cw * inset), int(ch * inset)
    cells = []
    for r in range(rows):
        for c in range(cols):
            cells.append(img.crop((int(c * cw) + dx, int(r * ch) + dy,
                                   int((c + 1) * cw) - dx, int((r + 1) * ch) - dy)))
    w, h = min(c.width for c in cells), min(c.height for c in cells)
    cells = [c.resize((w, h)) for c in cells]
    if not align:
        return cells
    boxes = [_subject_box(c) for c in cells]
    found = [b for b in boxes if b]
    if len(found) < len(cells) // 2:
        return cells
    floor = sorted(b[3] for b in found)[len(found) // 2]  # median bottom edge
    shifts = [((w // 2 - (b[0] + b[2]) // 2), floor - b[3]) if b else (0, 0) for b in boxes]
    # Crop the same-size window from every cell around its own subject, small enough that no
    # window runs off its cell, so there are no uncovered strips.
    mx = min(max(abs(x) for x, _ in shifts), w // 6)
    my = min(max(abs(y) for _, y in shifts), h // 6)
    out = []
    for cell, (sx, sy) in zip(cells, shifts):
        sx, sy = max(-mx, min(mx, sx)), max(-my, min(my, sy))
        left, top = mx - sx, my - sy
        out.append(cell.crop((left, top, left + w - 2 * mx, top + h - 2 * my)))
    return out


def _shared_palette(frames: list[Image.Image], colors: int = 255) -> Image.Image:
    """One palette for the whole loop, built from a sample of every frame.

    Per-frame adaptive palettes make colours shimmer from frame to frame and push the
    ditherer into visible noise on soft gradients (soles, snow, skin). A shared palette keeps
    every frame on the same colours, so only what actually moves changes.
    """
    thumbs = [f.convert("RGB").resize((max(1, f.width // 3), max(1, f.height // 3))) for f in frames]
    strip = Image.new("RGB", (sum(t.width for t in thumbs), max(t.height for t in thumbs)))
    x = 0
    for t in thumbs:
        strip.paste(t, (x, 0))
        x += t.width
    return strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)


def encode_gif(frames: list[Image.Image], durations: list[int]) -> bytes:
    """Write frames as a looping GIF on one shared palette (see _shared_palette)."""
    palette = _shared_palette(frames)
    # No dithering: with one shared 255-colour palette photos hold up, and dither noise
    # both shimmers between frames and roughly doubles the file size.
    pal = [f.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    out = io.BytesIO()
    pal[0].save(out, format="GIF", save_all=True, append_images=pal[1:], duration=durations,
                loop=0, optimize=True, disposal=1)
    return out.getvalue()


_gif = encode_gif


def _snow(w: int, h: int, n: int, seed: int = 7) -> list[tuple[float, float, float, float]]:
    import random
    rnd = random.Random(seed)
    return [(rnd.random() * w, rnd.random() * h, rnd.uniform(1.2, 3.2), rnd.uniform(0.6, 1.4))
            for _ in range(n)]


def _draw_snow(img: Image.Image, flakes, t: float) -> Image.Image:
    """Flakes fall one full screen per loop (t in 0-1), so the GIF loops seamlessly."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    w, h = img.size
    for x, y, r, speed in flakes:
        yy = (y + t * h * round(speed)) % h if round(speed) else (y + t * h) % h
        xx = (x + 6 * ((t * 6.283 * speed) % 6.283 - 3.14) / 3.14) % w
        d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(255, 255, 255))
    return img


def spin_gif(frames: list[Image.Image], hold_ms: int = 95, width: int = 420, snow: bool = True) -> bytes:
    """Loop the aligned views as a turntable, with light snowfall over the top."""
    h = int(frames[0].height * width / frames[0].width)
    frames = [f.resize((width, h), Image.LANCZOS) for f in frames]
    flakes = _snow(width, h, 40) if snow else []
    seq = [_draw_snow(f, flakes, i / len(frames)) if snow else f for i, f in enumerate(frames)]
    return _gif(seq, [hold_ms] * len(seq))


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


# --- Free motion extras made from images a workflow already has (no model calls) ---------

def _fit_width(img: Image.Image, width: int) -> Image.Image:
    img = img.convert("RGB")
    return img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)


def _zoom(img: Image.Image, scale: float, cx: float = 0.5, cy: float = 0.5) -> Image.Image:
    w, h = img.size
    zw, zh = w / scale, h / scale
    left = min(max(cx * w - zw / 2, 0), w - zw)
    top = min(max(cy * h - zh / 2, 0), h - zh)
    return img.resize((w, h), Image.LANCZOS, box=(left, top, left + zw, top + zh))


def push_in_gif(image: bytes, frames: int = 16, zoom: float = 1.1, width: int = 480,
                snow: bool = True) -> bytes:
    """A slow cinematic push-in with snowfall, for wide key visuals (Multiverse)."""
    base = _fit_width(Image.open(io.BytesIO(image)), width)
    flakes = _snow(*base.size, 50, seed=11) if snow else []
    seq = []
    for i in range(frames):
        t = i / (frames - 1)
        ease = t * t * (3 - 2 * t)
        f = _zoom(base, 1 + (zoom - 1) * ease)
        seq.append(_draw_snow(f, flakes, i / frames) if snow else f)
    seq += seq[-2:0:-1]  # glide back out so the loop has no jump
    return _gif(seq, [90] * len(seq))


def shake_gif(image: bytes, width: int = 360) -> bytes:
    """Snow globe: a quick shake, then the snow settles."""
    base = _fit_width(Image.open(io.BytesIO(image)), width)
    w, h = base.size
    flakes = _snow(w, h, 110, seed=5)
    seq, dur = [], []
    wobble = [0, -3, 3, -2.5, 2, -1.2, 0.6, 0]
    for i, a in enumerate(wobble):  # shake: tilt and blizzard
        f = _zoom(base.rotate(a, resample=Image.BICUBIC, center=(w / 2, h * 0.8)), 1.06)
        seq.append(_draw_snow(f, flakes, i / 4))
        dur.append(60)
    for i in range(10):  # settle: snow drifts down slowly
        seq.append(_draw_snow(_zoom(base, 1.06), flakes[: 110 - i * 8], i / 20))
        dur.append(140)
    dur[-1] = 1200
    return _gif(seq, dur)


def cycle_gif(images: list[bytes], labels: list[str], width: int = 480) -> bytes:
    """Colorway cycle: the hero and its recolours, cross-fading with a label chip."""
    from .render import RED, WHITE, _face, _slash, _tracked, _tracked_len  # shared type style

    bases = [_fit_width(Image.open(io.BytesIO(b)), width) for b in images]
    size = bases[0].size
    bases = [b.resize(size) for b in bases]
    font = _face("label_italic", int(width * 0.05))

    def chip(img: Image.Image, text: str) -> Image.Image:
        img = img.copy()
        d = ImageDraw.Draw(img)
        lw = _tracked_len(d, text, font, 0.05) + 36
        lh = int(font.size * 1.5)
        y = size[1] - lh - 18
        _slash(d, 10, y, lw, lh, RED)
        _tracked(d, (30, y + int(lh * 0.12)), text, font, WHITE, 0.05)
        return img

    labelled = [chip(b, t.upper()) for b, t in zip(bases, labels)]
    seq, dur = [], []
    for i, img in enumerate(labelled):
        nxt = bases[(i + 1) % len(bases)]
        seq.append(img)
        dur.append(1100)
        for k in (1, 2, 3):
            seq.append(Image.blend(bases[i], nxt, k / 4))
            dur.append(70)
    return _gif(seq, dur)


def stamp_gif(image: bytes, text: str, width: int = 420) -> bytes:
    """Ugly Sweater: two camera flashes, then the judge's score stamp slams down."""
    from .render import RED, _face

    base = _fit_width(Image.open(io.BytesIO(image)), width)
    w, h = base.size
    white = Image.new("RGB", (w, h), (255, 255, 255))
    seq, dur = [base, Image.blend(base, white, 0.85), base, Image.blend(base, white, 0.7), base], [500, 60, 160, 60, 300]
    font = _face("display", int(w * 0.12))
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = probe.textbbox((0, 0), text, font=font)
    pad = int(w * 0.04)
    stamp = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle((3, 3, stamp.width - 4, stamp.height - 4), radius=pad // 2, outline=RED + (255,), width=6)
    sd.text((pad - l, pad - t), text, font=font, fill=RED + (255,))
    stamp = stamp.rotate(-12, expand=True, resample=Image.BICUBIC)
    for scale, ms in ((1.8, 50), (1.35, 50), (1.0, 60), (1.06, 60), (1.0, 2200)):
        s = stamp.resize((int(stamp.width * scale), int(stamp.height * scale)), Image.LANCZOS)
        f = base.copy()
        f.paste(s, (int(w * 0.95) - s.width, int(h * 0.97) - s.height), s)
        seq.append(f)
        dur.append(ms)
    return _gif(seq, dur)


def panels_gif(image: bytes, rows: int = 2, cols: int = 2, width: int = 440) -> bytes:
    """Comic strip: read it panel by panel (a slow push on each), then the whole page.

    Generated gutters are never exactly on the halves, so each panel is cropped with a little
    margin and eased in, which reads as a camera move rather than a misaligned slice.
    """
    page = _fit_width(Image.open(io.BytesIO(image)), width * 2)
    pw, ph = page.size
    out_h = int(width * ph / pw)
    seq, dur = [], []
    for r in range(rows):
        for c in range(cols):
            pad = 0.03
            box = (max(0, (c / cols - pad) * pw), max(0, (r / rows - pad) * ph),
                   min(pw, ((c + 1) / cols + pad) * pw), min(ph, ((r + 1) / rows + pad) * ph))
            panel = page.crop(tuple(int(v) for v in box)).resize((width, out_h), Image.LANCZOS)
            for k in range(3):
                seq.append(_zoom(panel, 1 + 0.02 * k))
                dur.append(400 if k < 2 else 1500)
    full = page.resize((width, out_h), Image.LANCZOS)
    seq += [Image.blend(seq[-1], full, 0.5), full]
    dur += [90, 2600]
    return _gif(seq, dur)


def unbox_gif(image: bytes, width: int = 420) -> bytes:
    """Action figure: the boxed figure slides up, wobbles as it lands, and a glint crosses the window."""
    base = _fit_width(Image.open(io.BytesIO(image)), width)
    w, h = base.size
    bg = Image.new("RGB", (w, h), (12, 12, 14))
    seq, dur = [], []
    for i in range(8):  # slide up from below with a slight overshoot
        t = i / 7
        ease = 1 - (1 - t) ** 3
        y = int(h * (1 - ease) * 0.6) - (int(h * 0.02) if i == 6 else 0)
        f = bg.copy()
        f.paste(base, (0, y))
        seq.append(f)
        dur.append(60)
    for a in (1.6, -1.2, 0.8, -0.4, 0):  # wobble as it lands
        seq.append(_zoom(base.rotate(a, resample=Image.BICUBIC, center=(w / 2, h), fillcolor=(12, 12, 14)), 1.03))
        dur.append(90)
    for k in range(6):  # a glint across the plastic window
        mask = Image.new("L", (w, h), 0)
        x = int((k / 5) * (w * 1.6)) - int(w * 0.3)
        ImageDraw.Draw(mask).polygon([(x, 0), (x + w * 0.12, 0), (x - w * 0.18, h), (x - w * 0.3, h)], fill=110)
        mask = mask.filter(ImageFilter.GaussianBlur(w * 0.02))
        f = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), _zoom(base, 1.03), mask)
        seq.append(f)
        dur.append(70)
    seq.append(_zoom(base, 1.03))
    dur.append(2200)
    return _gif(seq, dur)


def wipe_gif(before: bytes, after: bytes, width: int = 420, steps: int = 14) -> bytes:
    """Photo Booth: a slanted red wipe from the original photo to the edit, and back."""
    from .render import RED

    b = _fit_width(Image.open(io.BytesIO(after)), width)
    a = _fit_width(Image.open(io.BytesIO(before)), width).resize(b.size, Image.LANCZOS)
    w, h = b.size
    slant = int(h * 0.18)

    def frame(t: float) -> Image.Image:
        x = int(-slant + (w + 2 * slant) * t)  # wipe edge at the top; the bottom leads by slant
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(0, 0), (x, 0), (x - slant, h), (0, h)], fill=255)
        img = Image.composite(b, a, mask)
        d = ImageDraw.Draw(img)
        d.line([(x, 0), (x - slant, h)], fill=RED, width=max(4, w // 70))
        return img

    seq = [a] + [frame((i + 1) / steps) for i in range(steps)] + [b]
    dur = [900] + [60] * steps + [1400]
    back = [frame(1 - (i + 1) / steps) for i in range(steps)]
    return _gif(seq + back, dur + [45] * steps)
