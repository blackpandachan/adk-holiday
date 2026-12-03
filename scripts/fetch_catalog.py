"""Refresh the product catalog from us.puma.com: names, colorways and side-view packshots.

    uv run python scripts/fetch_catalog.py            # refresh every product
    uv run python scripts/fetch_catalog.py mb06 clyde  # just these

Reads each product's source_url in holiday_workshop/catalog/products.json, takes the product's
schema.org JSON-LD (colorway, style number) and downloads its side-view image as a 640 px JPEG
into holiday_workshop/catalog/images/. Hand-written fields (name, category, silhouette_notes,
culture) are left alone. To add a product, add an entry with a source_url and run this.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "holiday_workshop" / "catalog"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
SIZE = "f_jpg,q_80,b_rgb:fafafa,w_640,h_640"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def product_ld(page: str) -> dict:
    for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if data.get("@type") == "Product":
            return data
    raise ValueError("no Product JSON-LD on the page")


def main(only: list[str]) -> None:
    path = CATALOG / "products.json"
    doc = json.loads(path.read_text())
    (CATALOG / "images").mkdir(exist_ok=True)
    for p in doc["products"]:
        if only and p["product_id"] not in only:
            continue
        ld = product_ld(get(p["source_url"]).decode("utf-8", "replace"))
        side = next((u for u in ld["image"] if "/sv01/" in u), ld["image"][0])
        url = re.sub(r"/image/upload/[^/]+/", f"/image/upload/{SIZE}/", side)
        img = get(urllib.parse.quote(url, safe=":/,_"))
        p["reference_file"] = f"{p['product_id']}.jpg"
        (CATALOG / "images" / p["reference_file"]).write_bytes(img)
        p["colorway"] = re.sub(r"-\s+", "-", ld.get("color") or "") or p.get("colorway")
        p["style_number"] = ld.get("model") or p.get("style_number")
        print(f"{p['product_id']:24} {len(img) // 1024:4} KB  {p['colorway']}")
    body = ",\n".join("    " + json.dumps(p, ensure_ascii=False) for p in doc["products"])
    path.write_text('{\n  "_note": ' + json.dumps(doc["_note"]) + ',\n  "products": [\n' + body + "\n  ]\n}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
