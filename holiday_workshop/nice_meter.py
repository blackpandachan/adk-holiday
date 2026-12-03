"""Drawn locally, free: the Nice-o-Meter GIF and the gift check's readout sheet.

Both show the Decisions API's calibrated probabilities as they are, so the numbers on the
picture are the numbers that routed the workflow.
"""
from __future__ import annotations

import io
import math

from PIL import Image, ImageDraw

from .motion import encode_gif
from .render import GOLD, INK, RED, WHITE, _face, safe_text

GREEN = (46, 170, 92)
DIM = (70, 70, 78)


def _lerp(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _dial(w: int, h: int, name: str) -> Image.Image:
    """The meter face: a red-to-green arc from NAUGHTY to NICE."""
    img = Image.new("RGB", (w, h), INK)
    d = ImageDraw.Draw(img)
    cx, cy, r = w // 2, int(h * 0.70), int(w * 0.36)
    band = int(r * 0.22)
    for i in range(180):
        t = i / 179
        col = _lerp(RED, GOLD, t * 2) if t < 0.5 else _lerp(GOLD, GREEN, (t - 0.5) * 2)
        a0, a1 = 180 + i, 181 + i
        d.arc((cx - r, cy - r, cx + r, cy + r), a0, a1, fill=col, width=band)
    for k in range(11):  # ticks every 10 percent
        a = math.radians(180 + k * 18)
        r0, r1 = r + 6, r + (22 if k % 5 == 0 else 13)
        d.line((cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
               fill=WHITE, width=3)
    lab = _face("label", int(w * 0.045))
    d.text((cx - r, cy + 14), "NAUGHTY", font=lab, fill=RED)
    tw = d.textlength("NICE", font=lab)
    d.text((cx + r - tw, cy + 14), "NICE", font=lab, fill=GREEN)
    title = _face("display", int(w * 0.075))
    t = "NICE-O-METER"
    d.text(((w - d.textlength(t, font=title)) / 2, int(h * 0.05)), t, font=title, fill=WHITE)
    sub = _face("label", int(w * 0.034))
    s = safe_text(f"The case of {name}").upper()[:40]
    d.text(((w - d.textlength(s, font=sub)) / 2, int(h * 0.05) + int(title.size * 1.25)), s, font=sub, fill=GOLD)
    return img


def _needle(base: Image.Image, p: float, readout: str, colour=WHITE, caption: str = "") -> Image.Image:
    img = base.copy()
    w, h = img.size
    d = ImageDraw.Draw(img)
    cx, cy, r = w // 2, int(h * 0.70), int(w * 0.36)
    a = math.radians(180 + 180 * max(0.0, min(1.0, p)))
    tip = (cx + (r - 8) * math.cos(a), cy + (r - 8) * math.sin(a))
    d.line((cx, cy, *tip), fill=colour, width=7)
    d.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=colour)
    big = _face("display", int(w * 0.1))
    tw = d.textlength(readout, font=big)
    d.text(((w - tw) / 2, cy + 18), readout, font=big, fill=WHITE)
    if caption:
        cf = _face("label", int(w * 0.034))
        d.text(((w - d.textlength(caption, font=cf)) / 2, h - cf.size - 10), caption, font=cf, fill=GOLD)
    return img


def _stamp(img: Image.Image, text: str, colour) -> Image.Image:
    w, h = img.size
    font = _face("display", int(w * 0.11))
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = probe.textbbox((0, 0), text, font=font)
    pad = int(w * 0.03)
    st = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    sd.rounded_rectangle((3, 3, st.width - 4, st.height - 4), radius=pad, outline=colour + (255,), width=6)
    sd.text((pad - l, pad - t), text, font=font, fill=colour + (255,))
    st = st.rotate(-8, expand=True, resample=Image.BICUBIC)
    out = img.convert("RGBA")
    out.alpha_composite(st, ((w - st.width) // 2, int(h * 0.70 - w * 0.36 * 0.45) - st.height // 2))
    return out.convert("RGB")


def meter_gif(p_nice: float, verdict: str, *, p_appeal: float | None = None, name: str = "the defendant",
              width: int = 480) -> bytes:
    """The needle sweeps, checks twice, settles on P(nice); an appeal swings it again; stamp."""
    h = int(width * 0.8)
    dial = _dial(width, h, name)
    frames, durs = [], []

    def sweep(path: list[float], label_final: str, caption: str, ms: int = 70):
        for i, p in enumerate(path):
            label = f"{round(p * 100)}%" if i < len(path) - 1 else label_final
            frames.append(_needle(dial, p, label, caption=caption))
            durs.append(ms)

    wobble = [0.5, 0.15, 0.85, 0.3, 0.7]  # "checking it twice"
    path = []
    for a, b in zip([0.0, *wobble], [*wobble, p_nice]):
        path += [a + (b - a) * t / 4 for t in range(1, 5)]
    sweep(path, f"{round(p_nice * 100)}%", "CHECKING IT TWICE...")
    durs[-1] = 900
    if p_appeal is not None:
        frames.append(_stamp(frames[-1], "APPEAL!", GOLD))
        durs.append(900)
        sweep([p_nice + (p_appeal - p_nice) * t / 8 for t in range(1, 9)], f"{round(p_appeal * 100)}%",
              "MRS. CLAUS HEARS THE APPEAL")
        durs[-1] = 600
    nice = verdict.startswith("nice")
    word = "NICE" if nice else "NAUGHTY"
    final = _stamp(frames[-1], word, GREEN if nice else RED)
    frames += [final, frames[-1], final]
    durs += [300, 120, 2600]
    return encode_gif(frames, durs)


def readout_png(rows: list[dict], *, title: str, footer: str, width: int = 900) -> bytes:
    """A printout of every judgment with its top probabilities as bars."""
    pad = 48
    head = _face("display", 52)
    lab = _face("label", 24)
    body = _face("body", 22)
    heights = [64 if "section" in r else 40 + 30 * len(r["bars"][:3]) + 24 for r in rows]
    h = pad * 2 + 130 + sum(heights) + 50
    img = Image.new("RGB", (width, h), (246, 242, 234))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, width, 12), fill=RED)
    d.text((pad, pad), "NICE-O-METER READOUT", font=lab, fill=RED)
    d.text((pad, pad + 32), safe_text(title)[:34], font=head, fill=INK)
    y = pad + 130
    bar_x, bar_w = pad + 280, width - pad * 2 - 280 - 70
    sect = _face("label", 20)
    for row, row_h in zip(rows, heights):
        if "section" in row:  # which input the judgments below looked at
            t = f"JUDGED FROM: {safe_text(row['section']).upper()}"
            d.text((pad, y + 22), t, font=sect, fill=(150, 140, 128))
            y += row_h
            continue
        d.text((pad, y), safe_text(row["label"]), font=lab, fill=INK)
        ans = safe_text(str(row["answer"]))[:32] + (" (close call)" if row.get("close") else "")
        d.text((width - pad - d.textlength(ans, font=lab), y), ans, font=lab, fill=RED)
        yy = y + 40
        for i, (name, p) in enumerate(row["bars"][:3]):
            d.text((pad + 16, yy), safe_text(str(name))[:26], font=body, fill=DIM)
            d.rounded_rectangle((bar_x, yy + 4, bar_x + bar_w, yy + 22), radius=9, fill=(225, 220, 210))
            fill = RED if name == row["answer"] or (i == 0 and row["answer"] not in [b[0] for b in row["bars"]]) else (180, 170, 160)
            d.rounded_rectangle((bar_x, yy + 4, bar_x + max(18, int(bar_w * p)), yy + 22), radius=9, fill=fill)
            pct = f"{round(p * 100)}%"
            d.text((bar_x + bar_w + 12, yy), pct, font=body, fill=INK)
            yy += 30
        y += row_h
        d.line((pad, y - 10, width - pad, y - 10), fill=(215, 208, 196), width=1)
    d.text((pad, h - pad - 10), safe_text(footer), font=body, fill=DIM)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
