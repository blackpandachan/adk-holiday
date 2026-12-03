"""Make the four North Pole Boss portraits once (4 images on Nano Banana 2.1, about 13 cents).

    uv run python scripts/make_boss_art.py            # skips bosses that already have art
    uv run python scripts/make_boss_art.py --force

Writes holiday_workshop/cards/assets/bosses/<id>.jpg (committed, so players never pay for them).
"""
from __future__ import annotations

import argparse
import asyncio
import io
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from holiday_workshop.art_direction import CARD_FRAMING, HOUSE_LOOK, UNBRANDED  # noqa: E402
from holiday_workshop.auth import configure_auth  # noqa: E402
from holiday_workshop.cards.bosses import ASSETS, BOSSES  # noqa: E402
from holiday_workshop.services import get_services  # noqa: E402


async def main(force: bool) -> None:
    configure_auth()
    svc = get_services()
    model = svc.settings.image_model_for("card_pack")
    ASSETS.mkdir(parents=True, exist_ok=True)
    for boss_id, b in BOSSES.items():
        out = ASSETS / f"{boss_id}.jpg"
        if out.exists() and not force:
            print("skip", boss_id)
            continue
        prompt = (f"A collectible trading-card image of a boss character for a playful PUMA holiday "
                  f"sports card game: {b['portrait']}. Full body, dynamic diagonal pose, room above "
                  f"the head. {HOUSE_LOOK} {CARD_FRAMING} {UNBRANDED}")
        res = await svc.images.generate(prompt=prompt, aspect_ratio="4:5", model=model,
                                        operation_key=f"boss-art/{boss_id}")
        img = Image.open(io.BytesIO(res.data)).convert("RGB")
        img.thumbnail((900, 1125))
        img.save(out, format="JPEG", quality=84, optimize=True)
        print("made", boss_id, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    asyncio.run(main(ap.parse_args().force))
