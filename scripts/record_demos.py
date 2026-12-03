"""Record one real run of each workflow as a demo the web app can replay with no key.

    uv run python scripts/record_demos.py                  # all workflows (~$0.40 on 2.1)
    uv run python scripts/record_demos.py holiday_comic    # just one

Runs each workflow through the web app's own Workshop (real models, real ADK sessions in a
temporary folder), then copies the run's trace and its images into
holiday_workshop/web/static/demos/<workflow>/ as small JPEG/GIF files named <file>-<run id>, so a
re-recording never reuses an old URL (update the README and docs/gallery links after recording; the
docs link test fails until you do), rewrites the file links
and updates demos/index.json. The "Watch demo" buttons replay these events in the browser.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMOS = ROOT / "holiday_workshop" / "web" / "static" / "demos"

from holiday_workshop.motion import encode_gif  # noqa: E402 (needs ROOT on sys.path)

FORMS = {
    "holiday_legends": {"display_name": "Comet Kowalski", "department": "IT help desk",
                        "q_snow_day": "ski the steepest run", "q_drink": "peppermint iced latte",
                        "q_role": "spots the mistake", "q_move": "freeze them mid-throw",
                        "q_spirit": "snow owl"},
    "action_figure": {"figure_name": "Biscuit Blitz", "job": "IT help desk",
                      "accessories": ["tiny headset", "chew-toy keyboard", "golden bone trophy"],
                      "flair": "red knitted scarf, light-up reindeer antlers, tiny gold high-top sneakers",
                      "pose": "superhero landing", "finish": "classic plastic",
                      "slogan": "Have you tried a belly rub?", "box_colours": ["signal red", "mint", "gold"],
                      "packaging": "collector box", "season": "christmas"},
    "sneaker_lab": {"product_id": "speedcat", "theme": "christmas", "palette": "candy cane",
                    "scene": "surprise", "description": "Santa's race-day Speedcats, built for one very long night",
                    "campaign": True},
    "holiday_comic": {"department": "Footwear design", "premise": "secret santa chaos",
                      "style": "sunday funnies", "cast": "a sleepy sneaker designer, a very organised product manager",
                      "season": "christmas"},
    "ugly_sweater": {"theme": "christmas", "wearer": "corgi", "style": "surprise", "absurdity": 5,
                     "department_joke": "endless spreadsheets"},
    "snow_globe": {"product_id": "palermo", "scene": "stadium", "season": "snow day",
                   "who": "our whole team in scarves", "dedication": "For the Football team"},
    "multiverse": {"product_id": "rs-x", "universe": "gingerbread", "brief": "hero shot at the cookie castle gates"},
    "photo_booth": {"edit": "", "instruction": "put the dog in a tiny wooden sleigh on the desk, pulled "
                    "by two staplers, and dress the whole office for Christmas"},
    "nice_list": {"name": "Leo, age 10", "elf_pick": "basketball",
                  "about": "Runs laps of the frozen park before school every morning. Shovels the "
                           "snow off his elderly neighbour's path on the way home, and sneaks one cookie "
                           "from Santa's plate."},
}
# Input photos for workflows that need them (stand-in phone photos, see docs/gallery/photos).
INPUTS = ROOT / "docs" / "gallery" / "photos" / "inputs"
PHOTOS = {"photo_booth": [("source", "office.jpg"), ("add_1", "corgi.jpg")],
          "action_figure": [("star", "corgi.jpg")]}
COVER = {"sneaker_lab": "poster"}  # the showcase image; else the final card
ART = {"sneaker_lab": "sneaker", "holiday_legends": "portrait", "multiverse": "hero", "ugly_sweater": "sweater",
       "snow_globe": "globe", "holiday_comic": "comic", "action_figure": "figure", "photo_booth": "edit-1", "nice_list": "story"}  # raw art for the workflow cards


def shrink_gif(path: Path, width: int) -> None:
    """Resample a large GIF to a smaller width so the repo stays light (shared palette)."""
    src = Image.open(path)
    frames, durations = [], []
    try:
        while True:
            f = src.convert("RGB")
            frames.append(f.resize((width, round(f.height * width / f.width)), Image.LANCZOS))
            durations.append(src.info.get("duration", 100))
            src.seek(src.tell() + 1)
    except EOFError:
        pass
    path.write_bytes(encode_gif(frames, durations))


def compress(src: Path, dest_dir: Path, name: str, max_w: int = 1080) -> str:
    """Copy one output into the demo folder, small enough for the repo."""
    if src.suffix == ".gif":
        out = dest_dir / name
        shutil.copyfile(src, out)
        if out.stat().st_size > 1_200_000:
            shrink_gif(out, 400)
        return out.name
    img = Image.open(src).convert("RGB")
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    out = dest_dir / (Path(name).stem + ".jpg")
    img.save(out, "JPEG", quality=84, optimize=True, progressive=True)
    return out.name


async def record(shop, wf: str) -> dict:
    form, uploads = dict(FORMS[wf]), []
    for role, name in PHOTOS.get(wf, []):
        uploads.append(((INPUTS / name).read_bytes(), "image/jpeg"))
        form.setdefault("photos", []).append(role)
    run = await shop.start(wf, form, uploads)
    while True:
        await run.task
        if run.status == "waiting":  # the ugly sweater asks you to pick: take Frost's favourite
            payload = run.pending.get("payload") or {}
            await shop.reply(run, payload.get("favourite") or "a")
            continue
        break
    return json.loads(json.dumps({"id": run.id, "workflow": wf, "session_id": run.session_id,
                                  "form": run.form, "started": run.started, "status": run.status,
                                  "events": run.events}, default=str))


def export(data: dict, out_root: Path) -> dict:
    wf = data["workflow"]
    dest = DEMOS / wf
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    mapping: dict[str, str] = {}  # /out/... -> demos/<wf>/<file>
    tag = data["id"][:6]  # every recording gets new file names, so no browser or GitHub cache

    def local(url: str, filename: str) -> str:  # can show an old picture under a new caption
        if url not in mapping:
            src = out_root / url.removeprefix("/out/")
            named = f"{Path(filename).stem}-{tag}{Path(filename).suffix}"
            mapping[url] = f"demos/{wf}/{compress(src, dest, named)}" if src.exists() else url
        return mapping[url]

    for ev in data["events"]:
        if ev["kind"] == "artifact" and ev.get("file") and not ev["filename"].startswith("your-"):
            ev["file"] = local(ev["file"], ev["filename"])
            ev.pop("url", None)
        if ev["kind"] == "result":
            refs = [ev["result"]["artwork"], *(ev["result"].get("extra_artifacts") or [])]
            ev["files"] = {k: local(v, next(r["filename"] for r in refs if r and f"{r['filename']}@{r['version']}" == k))
                           for k, v in ev.get("files", {}).items()}
            ev.pop("url", None)
        if ev["kind"] == "message":  # local paths from the recording machine mean nothing here
            ev["text"] = ev["text"].split("\nSaved to ")[0]
    data["demo"] = True
    (dest / "run.json").write_text(json.dumps(data, indent=1))
    result = next((e for e in reversed(data["events"]) if e["kind"] == "result"), None)  # the final one
    cover = None
    if result:
        art = result["result"]["artwork"]
        files = result["files"]
        want = COVER.get(wf)
        cover = next((v for k, v in files.items() if k.split("@")[0].rsplit(".", 1)[0] == want), None) \
            or files.get(f"{art['filename']}@{art['version']}")
    art_img = next((v for k, v in (result or {}).get("files", {}).items()
                    if k.split("@")[0].rsplit(".", 1)[0] == ART.get(wf)), cover)
    return {"run": f"demos/{wf}/run.json", "cover": cover, "art": art_img,
            "title": result["result"]["title"] if result else None}


async def main(names: list[str]) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="festive-demos-"))
    os.environ["FESTIVE_OUTPUT_DIR"] = str(tmp)
    os.environ.setdefault("FESTIVE_BUDGET_USD", "1.5")
    from holiday_workshop.web.server import Workshop

    shop = Workshop(persist=True)
    if not shop.auth.ok:
        sys.exit(f"No credentials: {shop.auth.detail}")
    index_path = DEMOS / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    for wf in names:
        print(f"recording {wf} ...", flush=True)
        data = await record(shop, wf)
        if data["status"] != "done":
            print(f"  {wf} ended {data['status']}: {[e.get('text') for e in data['events'] if e['kind'] == 'error']}")
            continue
        index[wf] = export(data, tmp)
        print(f"  ok: {index[wf]['title']} -> {index[wf]['cover']}")
    DEMOS.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, indent=1))
    spend = shop.services.ledger.budget()
    print(f"spend: {spend}")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(FORMS)))
