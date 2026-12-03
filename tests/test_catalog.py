"""The bundled PUMA catalog: real products, packshots in the repo, wired into workflows and the UI."""
from fastapi.testclient import TestClient

from holiday_workshop.art_direction import UPLOAD_CULTURE, culture_for
from holiday_workshop.review import CATALOG_IMAGES, catalog, catalog_image, reference_part
from holiday_workshop.web.server import create_app
from holiday_workshop.workflows import multiverse
from tests.fakes import Harness, SchemaLlm, final_output, install_services
from tests.test_multiverse import BRIEF


def test_every_product_ships_a_small_packshot():
    products = catalog()
    assert 10 <= len(products) <= 20
    for p in products.values():
        path = catalog_image(p)
        assert path is not None and path.parent == CATALOG_IMAGES.resolve(), p.product_id
        assert path.read_bytes()[:3] == b"\xff\xd8\xff" and path.stat().st_size < 80_000
        assert p.source_url.startswith("https://us.puma.com/") and p.culture and p.colorway
    assert sum(f.stat().st_size for f in CATALOG_IMAGES.iterdir()) < 1_000_000


def test_reference_comes_from_the_bundle_without_any_setup(monkeypatch):
    monkeypatch.delenv("FESTIVE_CATALOG_DIR", raising=False)
    part = reference_part(catalog()["palermo"])
    assert part is not None and part.inline_data.mime_type == "image/jpeg"


def test_override_folder_replaces_the_bundle(tmp_path, monkeypatch):
    monkeypatch.setenv("FESTIVE_CATALOG_DIR", str(tmp_path))
    assert reference_part(catalog()["palermo"]) is None  # empty override: no silent fallback


def test_each_product_brings_its_own_culture():
    assert "terrace" in culture_for("palermo") and "marathon" in culture_for("deviate-nitro-4")
    assert culture_for("upload") == UPLOAD_CULTURE
    assert len({culture_for(pid) for pid in catalog()}) == len(catalog())


async def test_surprise_product_is_any_catalog_product_with_its_packshot():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": BRIEF})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"universe": "space"}'))
    assert result is not None and svc.images.calls[0]["n_refs"] == 1


def test_web_lists_products_and_serves_packshots():
    install_services()
    with TestClient(create_app(model_for=lambda role: SchemaLlm(calls=[], answers={}))) as c:
        info = c.get("/api/info").json()
        assert len(info["products"]) == len(catalog())
        sneaker = next(w for w in info["workflows"] if w["id"] == "sneaker_lab")
        field = next(f for f in sneaker["fields"] if f["name"] == "product_id")
        assert field["labels"]["mb06"] == "MB.06" and field["preview"] == "product"
        r = c.get("/" + info["products"][0]["image"])
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert c.get("/api/catalog/not-a-shoe/image").status_code == 404
        assert c.get("/api/catalog/..%2F..%2Fpyproject.toml/image").status_code == 404
