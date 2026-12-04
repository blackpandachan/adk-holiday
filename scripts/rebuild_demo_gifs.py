"""Redraw the recorded demos' GIFs from their stills with the current motion code (free).

The GIFs are drawn locally from the generated images, so after improving holiday_workshop/motion.py
there is no need to re-record (and re-pay for) a demo: run this instead.

    uv run python scripts/rebuild_demo_gifs.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMOS = ROOT / "holiday_workshop" / "web" / "static" / "demos"

from holiday_workshop.cards.fx import holo_for  # noqa: E402
from scripts.record_demos import shrink_gif  # noqa: E402

MAX_BYTES = 2_500_000  # keep the repo light; bigger GIFs are redrawn 400 px wide
from holiday_workshop.motion import (cycle_gif, panels_gif, push_in_gif, shake_gif, slice_grid,  # noqa: E402
                                    spin_gif, stamp_gif, unbox_gif)


def path(wf: str, name: str) -> Path:
    """A demo file by its plain name: recordings save it as <stem>-<run id><ext>."""
    stem, ext = name.rsplit(".", 1)
    found = sorted((DEMOS / wf).glob(f"{stem}-??????.{ext}"))
    return found[0] if found else DEMOS / wf / name


def read(wf: str, name: str) -> bytes:
    return path(wf, name).read_bytes()


def run_text(wf: str) -> str:
    return (DEMOS / wf / "run.json").read_text()


def sweater_score() -> str:
    data = json.loads(run_text("ugly_sweater"))
    pick = next((e["text"].strip() for e in data["events"] if e["kind"] == "you"), None)
    for ev in data["events"]:
        for v in (ev.get("payload") or {}).get("verdicts", []):
            if v.get("concept_id") == pick:
                return f"UGLINESS {v['ugliness']}/10"
    return "UGLY!"


def sneaker_names() -> list[str]:
    text = run_text("sneaker_lab")
    title = json.loads(text)["events"][-1].get("result", {}).get("title") or "Holiday drop"
    colorways = list(dict.fromkeys(re.findall(r'\\"name\\": \\"([^\\"]+)\\"', text)))
    colorways = [c for c in colorways if c.lower() not in {"speedcat", "palermo", "suede", "rs-x"}][:2]
    return [title] + [f"{c.title()} colorway" for c in colorways]


def legend_rarity() -> str:
    m = re.search(r"(Common|Uncommon|Rare|Epic|Legendary|Mythic) card", run_text("holiday_legends"))
    return m.group(1) if m else "Rare"


JOBS = {
    ("sneaker_lab", "spin.gif"): lambda: spin_gif(slice_grid(read("sneaker_lab", "spin-sheet.jpg"))),
    ("sneaker_lab", "colorways.gif"): lambda: cycle_gif(
        [read("sneaker_lab", f) for f in ("sneaker.jpg", "colorway-a.jpg", "colorway-b.jpg")], sneaker_names()),
    ("multiverse", "push-in.gif"): lambda: push_in_gif(read("multiverse", "hero.jpg")),
    ("snow_globe", "shake.gif"): lambda: shake_gif(read("snow_globe", "globe.jpg")),
    ("ugly_sweater", "score-stamp.gif"): lambda: stamp_gif(read("ugly_sweater", "sweater.jpg"), sweater_score()),
    ("holiday_comic", "panels.gif"): lambda: panels_gif(read("holiday_comic", "comic.jpg")),
    ("action_figure", "unboxing.gif"): lambda: unbox_gif(read("action_figure", "figure.jpg")),
    ("holiday_legends", "card-holo.gif"): lambda: holo_for(read("holiday_legends", "card.jpg"), legend_rarity()),
}


def main() -> None:
    for (wf, name), make in JOBS.items():
        out = path(wf, name)
        before = out.stat().st_size if out.exists() else 0
        out.write_bytes(make())
        if out.stat().st_size > MAX_BYTES:
            shrink_gif(out, 400)
        print(f"{wf}/{name}: {before // 1024} KB -> {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
