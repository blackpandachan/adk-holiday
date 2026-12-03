"""Live samples of photo input: composition, editing and edit-again. About 20 cents on 2.1.

    uv run python scripts/photo_samples.py

Runs workflows through the web app's Workshop with the stand-in phone photos in
docs/gallery/photos/inputs/ and copies each result into docs/gallery/photos/ as JPEG/GIF.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from record_demos import compress  # noqa: E402

INPUTS = ROOT / "docs" / "gallery" / "photos" / "inputs"
OUT = ROOT / "docs" / "gallery" / "photos"

RUNS = [  # (sample name, workflow, form, [(slot, input file)])
    ("booth-santa-hat", "photo_booth", {"edit": "santa hat"}, [("source", "corgi.jpg")]),
    ("legends-corgi-office", "holiday_legends",
     {"display_name": "Biscuit Blitz", "archetype": "it help-desk hero", "art_style": "sports campaign",
      "season": "christmas"}, [("star", "corgi.jpg"), ("place", "office.jpg")]),
    ("globe-corgi-office", "snow_globe", {"product_id": "speedcat", "season": "christmas",
                                          "dedication": "For the 4th floor"},
     [("figurines", "corgi.jpg"), ("place", "office.jpg")]),
    ("sweater-corgi", "ugly_sweater", {"theme": "christmas", "absurdity": 4}, [("wearer", "corgi.jpg")]),
]


async def run(shop, form, photos):
    form, uploads = dict(form), []
    for role, path in photos:
        uploads.append((Path(path).read_bytes(), "image/png" if str(path).endswith(".png") else "image/jpeg"))
        form.setdefault("photos", []).append(role)
    r = await shop.start(form.pop("_wf"), form, uploads)
    while True:
        await r.task
        if r.status == "waiting":
            await shop.reply(r, (r.pending.get("payload") or {}).get("favourite") or "a")
            continue
        return r


def outputs(tmp: Path, r) -> dict[str, Path]:
    folder = tmp / r.workflow / r.session_id[:8]
    return {p.name: p for p in folder.glob("*") if not p.name.startswith(("your-", "run"))}


async def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="festive-photos-"))
    os.environ["FESTIVE_OUTPUT_DIR"] = str(tmp)
    os.environ.setdefault("FESTIVE_BUDGET_USD", "1.0")
    from holiday_workshop.web.server import Workshop
    shop = Workshop(persist=True)
    if not shop.auth.ok:
        sys.exit(f"No credentials: {shop.auth.detail}")
    for name, wf, form, photos in RUNS:
        print(f"{name} ...", flush=True)
        r = await run(shop, {**form, "_wf": wf}, [(role, INPUTS / f) for role, f in photos])
        if r.status != "done":
            print("  ", r.status, [e.get("text") for e in r.events if e["kind"] == "error"])
            continue
        files = outputs(tmp, r)
        for fname, path in sorted(files.items()):
            print("   ", compress(path, OUT, f"{name}-{fname.rsplit('-v', 1)[0]}{path.suffix}"))
        if wf == "photo_booth":  # edit the edit again, as the "Edit this again" button does
            edit = next(p for n, p in files.items() if n.startswith("edit-1"))
            r2 = await run(shop, {"_wf": wf, "edit": "", "instruction": "now make it a snowy night "
                                  "with warm string lights"}, [("source", edit)])
            for fname, path in sorted(outputs(tmp, r2).items()):
                print("   ", compress(path, OUT, f"{name}-again-{fname.rsplit('-v', 1)[0]}{path.suffix}"))
    print("spend:", shop.services.ledger.budget())
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
