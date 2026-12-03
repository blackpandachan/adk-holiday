"""Paint the base art for the Series 2 set list once (25 images on Nano Banana 2.1, about 84 cents).

    uv run python scripts/make_legend_art.py              # skips creatures that already have art
    uv run python scripts/make_legend_art.py --only midnight --force

Writes holiday_workshop/cards/assets/legends/<id>.jpg. The art is committed, so opening a pack
never pays for these; only Alt Art pulls paint something new.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from holiday_workshop.art_direction import CARD_FRAMING, UNBRANDED  # noqa: E402
from holiday_workshop.auth import configure_auth  # noqa: E402
from holiday_workshop.cards.art import LEGEND_ASSETS, legend_prompt  # noqa: E402
from holiday_workshop.cards.sets import LEGENDS  # noqa: E402
from holiday_workshop.services import get_services  # noqa: E402


async def one(svc, model, lid: str, force: bool, sem) -> None:
    out = LEGEND_ASSETS / f"{lid}.jpg"
    if out.exists() and not force:
        print("skip", lid)
        return
    async with sem:
        res = await svc.images.generate(prompt=f"{legend_prompt(LEGENDS[lid])} {CARD_FRAMING} {UNBRANDED}",
                                        aspect_ratio="4:5", model=model, operation_key=f"legend-art/{lid}")
    img = Image.open(io.BytesIO(res.data)).convert("RGB")
    img.thumbnail((720, 900))
    img.save(out, format="JPEG", quality=84, optimize=True)
    print("made", lid, out.stat().st_size // 1024, "KB", flush=True)


async def main(force: bool, only: list[str]) -> None:
    configure_auth()
    svc = get_services()
    model = svc.settings.image_model_for("card_pack")
    LEGEND_ASSETS.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(4)
    ids = only or list(LEGENDS)
    results = await asyncio.gather(*(one(svc, model, i, force, sem) for i in ids), return_exceptions=True)
    for i, r in zip(ids, results):
        if isinstance(r, Exception):
            print("FAILED", i, r)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", nargs="*", default=[])
    a = ap.parse_args()
    asyncio.run(main(a.force, a.only))
