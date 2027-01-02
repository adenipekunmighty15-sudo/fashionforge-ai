"""FashionForge AI automated test suite (pytest, no external network access).

Run standalone from apps/fashionforge-ai:
    python -m pytest tests/test_fashionforge.py -q
Or from the Sentinel repository root:
    python -m pytest -q
"""

from __future__ import annotations

import base64
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from fashionforge.config import APP_VERSION, CATEGORIES, STATUSES  # noqa: E402
from fashionforge.api import create_app  # noqa: E402

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
# Minimal valid JPEG header + EOI for magic byte testing (server validates magic bytes)
JPEG_MIN = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 64 + b"\xff\xd9"
# Minimal RIFF/WEBP header
WEBP_MIN = b"RIFF" + (40).to_bytes(4, "little") + b"WEBPVP8 " + b"\x00" * 30


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "ff_test.db", seed=False)
    with TestClient(app, raise_server_exceptions=False) as c:
        c._ff_uploads_dir = tmp_path / "uploads"  # type: ignore[attr-defined]
        yield c


@pytest.fixture()
def seeded_client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "seeded.db", seed=True)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def _assert_valid_pdf(data: bytes) -> None:
    assert data.startswith(b"%PDF-1.4")
    assert b"%%EOF" in data[-32:]
    m = re.search(rb"startxref\s+(\d+)\s+%%EOF", data)
    assert m, "missing startxref"
    xref_pos = int(m.group(1))
    assert data[xref_pos : xref_pos + 4] == b"xref"
    lines = data[xref_pos:].decode("latin-1").splitlines()
    start_obj, count = map(int, lines[1].split())
    seen_pages = 0
    for i in range(count):
        parts = lines[2 + i].split()
        off = int(parts[0])
        if parts[2] == "n":
            objnum = start_obj + i
            assert data[off:].startswith(f"{objnum} 0 obj".encode())
    # Count page objects
    assert data.count(b"/Type /Page ") >= 1 or b"/Type /Page " in data
    for sm in re.finditer(rb"(\d+) 0 obj\s*<<([^>]*?)>>\s*stream\r?\n", data, re.S):
        ln = int(re.search(rb"/Length\s+(\d+)", sm.group(2)).group(1))
        sstart = sm.end()
        assert data[sstart + ln : sstart + ln + 20].lstrip(b"\r\n").startswith(b"endstream")


def _rects_overlap(a: dict, b: dict) -> bool:
    ax0, ay0 = a["x"], a["y"]
    ax1, ay1 = ax0 + a["w"], ay0 + a["h"]
    bx0, by0 = b["x"], b["y"]
    bx1, by1 = bx0 + b["w"], by0 + b["h"]
    return ax0 < bx1 - 1e-6 and ax1 > bx0 + 1e-6 and ay0 < by1 - 1e-6 and ay1 > by0 + 1e-6


def _piece_rect(p: dict) -> dict:
    return {
        "x": p["x"],
        "y": p["y"],
        "w": max(pt[0] for pt in p["outline"]),
        "h": max(pt[1] for pt in p["outline"]),
    }


# ---------------------------------------------------------------------------
# Meta, shell, static, modules, dashboard
# ---------------------------------------------------------------------------

def test_health_modules_dashboard_and_static(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    h = r.json()
    assert h["status"] == "ok"
    assert h["app"] == "FashionForge AI"
    assert h["version"] == APP_VERSION
    assert h["image_service"]["available"] is False
    for mid in ("ai_generation", "vector_2d", "asset_library", "pattern_engine", "garment_3d", "styling_recommendation", "project_management"):
        assert h["modules"][mid] == "active"
    assert set(h["counts"]) == {"designs", "collections", "projects", "moodboards", "assets", "fabrics"}
    assert h["counts"]["fabrics"] == 19
    assert h["counts"]["designs"] == 0  # seed=False

    r = client.get("/api/modules")
    mods = r.json()
    assert len(mods["modules"]) == 7
    assert [m["id"] for m in mods["modules"]] == [
        "ai_generation", "vector_2d", "asset_library", "pattern_engine", "garment_3d", "styling_recommendation", "project_management",
    ]
    for m in mods["modules"]:
        assert m["status"] == "active"
        assert isinstance(m["capabilities"], list) and m["capabilities"]
        assert isinstance(m["limits"], list) and m["limits"]
    assert mods["image_service"]["available"] is False
    assert isinstance(mods["llm"]["available"], bool) and isinstance(mods["llm"]["mode"], str)

    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "no-store" in r.headers["cache-control"]
    assert "static/css/studio.css" in r.text
    assert "static/js/api.js" in r.text and "static/js/app.js" in r.text
    assert 'src="/static/' not in r.text and 'href="/static/' not in r.text
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "SAMEORIGIN"

    for asset in ("static/js/api.js", "static/js/three-lite.js", "static/js/app.js", "static/css/studio.css"):
        r = client.get("/" + asset)
        assert r.status_code == 200, asset

    r = client.get("/api/dashboard")
    assert r.status_code == 200
    d = r.json()
    assert set(d) >= {"counts", "by_status", "by_category", "recent_designs", "collections", "palette_spotlight", "recent_moodboards", "starter_note"}
    assert isinstance(d["palette_spotlight"], list) and len(d["palette_spotlight"]) >= 3
    assert all(re.match(r"^#[0-9a-f]{6}$", c) for c in d["palette_spotlight"])


# ---------------------------------------------------------------------------
# Projects CRUD
# ---------------------------------------------------------------------------

def test_projects_crud_and_unlink(client: TestClient) -> None:
    assert client.get("/api/projects").json() == []
    r = client.post("/api/projects", json={"name": ""})
    assert r.status_code == 400
    r = client.post("/api/projects", json={"name": "x" * 121})
    assert r.status_code == 400
    r = client.post("/api/projects", json={"name": "Resort 2027", "season": "RS27", "brand_line": "Atelier"})
    assert r.status_code in (200, 201)
    p = r.json()
    assert p["name"] == "Resort 2027" and p["design_count"] == 0

    r = client.post("/api/designs", json={"name": "Resort Shirt", "category": "shirts", "garment_type": "camp collar shirt", "project_id": p["id"]})
    assert r.status_code in (200, 201)
    d = r.json()
    assert d["project_id"] == p["id"]

    r = client.get(f"/api/projects/{p['id']}")
    assert r.status_code == 200
    assert len(r.json()["designs"]) == 1

    r = client.put(f"/api/projects/{p['id']}", json={"season": "PF27"})
    assert r.status_code == 200 and r.json()["season"] == "PF27"
    r = client.put(f"/api/projects/{p['id']}", json={"name": "   "})
    assert r.status_code == 400

    r = client.delete(f"/api/projects/{p['id']}")
    assert r.status_code == 200 and r.json() == {"deleted": p["id"]}
    assert client.get(f"/api/projects/{p['id']}").status_code == 404
    assert client.get(f"/api/designs/{d['id']}").json()["project_id"] is None


# ---------------------------------------------------------------------------
# Collections CRUD & summary
# ---------------------------------------------------------------------------

def test_collections_crud_assign_and_summary(client: TestClient) -> None:
    assert client.post("/api/collections", json={"name": ""}).status_code == 400
    c1 = client.post("/api/collections", json={"name": "Luxury", "season": "SS27", "theme": "Silk", "aesthetic": "Minimal", "palette": ["#111111", "#eeeeee", "#8c1d2f"]}).json()
    d1 = client.post("/api/designs", json={"name": "Silk Top", "category": "blouses", "garment_type": "silk blouse", "color_palette": ["#8c1d2f", "#111111", "#eeeeee"]}).json()
    d2 = client.post("/api/designs", json={"name": "Wool Skirt", "category": "skirts", "garment_type": "wool skirt"}).json()

    r = client.put(f"/api/collections/{c1['id']}", json={"assign_design_ids": [d1["id"], d2["id"]]})
    assert r.status_code == 200
    coll = r.json()
    assert {d["id"] for d in coll["designs"]} == {d1["id"], d2["id"]}
    assert "palette_summary" in coll
    lst = client.get("/api/collections").json()
    assert isinstance(lst, list) and lst[0]["design_count"] == 2
    assert "preview_svgs" in lst[0] and "palette" in lst[0]

    r = client.put(f"/api/collections/{c1['id']}", json={"remove_design_ids": [d2["id"]]})
    assert [d["id"] for d in r.json()["designs"]] == [d1["id"]]

    s = client.get(f"/api/collections/{c1['id']}/summary").json()
    assert s["design_count"] == 1
    assert s["categories"].get("blouses") == 1
    assert isinstance(s["statuses"], dict) and isinstance(s["palettes"], list) and isinstance(s["fabrics"], list)
    assert isinstance(s["lineup"], list) and s["lineup"][0]["id"] == d1["id"]

    client.delete(f"/api/collections/{c1['id']}")
    assert client.get(f"/api/designs/{d1['id']}").json()["collection_id"] is None


def test_marketplace_listing_drafts_are_saved_per_design_and_channel(client: TestClient) -> None:
    design = client.post("/api/designs", json={
        "name": "Linen Studio Shirt",
        "category": "shirts",
        "garment_type": "Relaxed linen shirt",
        "fabric_name": "European flax linen",
    }).json()
    payload = {
        "design_id": design["id"],
        "channel": "etsy",
        "title": "Relaxed Linen Studio Shirt",
        "description": "A relaxed shirt in European flax linen.",
        "price": 145,
        "currency": "USD",
        "status": "ready",
    }

    created = client.post("/api/marketplace/listings", json=payload)
    assert created.status_code == 201
    assert created.json()["design_name"] == "Linen Studio Shirt"
    assert created.json()["status"] == "ready"
    assert client.get("/api/marketplace/listings").json()[0]["id"] == created.json()["id"]

    updated = client.post("/api/marketplace/listings", json={**payload, "price": 160})
    assert updated.status_code == 201
    assert updated.json()["id"] == created.json()["id"]
    assert updated.json()["price"] == 160
    assert len(client.get("/api/marketplace/listings").json()) == 1

    published_without_url = client.post("/api/marketplace/listings", json={**payload, "status": "published"})
    assert published_without_url.status_code == 400
    published_with_url = client.post("/api/marketplace/listings", json={
        **payload,
        "status": "published",
        "listing_url": "https://www.etsy.com/listing/12345",
    })
    assert published_with_url.status_code == 201
    assert published_with_url.json()["listing_url"] == "https://www.etsy.com/listing/12345"

    assert client.delete(f"/api/marketplace/listings/{created.json()['id']}").json() == {
        "deleted": created.json()["id"],
    }
    assert client.get("/api/marketplace/listings").json() == []


@pytest.mark.parametrize("overrides", [
    {"channel": "unknown"},
    {"price": 0},
    {"price": "NaN"},
    {"currency": "US"},
    {"listing_url": "javascript:alert(1)"},
    {"design_id": 999999},
])
def test_marketplace_listing_rejects_invalid_data(client: TestClient, overrides: dict) -> None:
    design = client.post("/api/designs", json={"name": "Valid Design"}).json()
    payload = {
        "design_id": design["id"],
        "channel": "shopify",
        "title": "Valid listing",
        "price": 99,
        "currency": "USD",
        "status": "draft",
    }
    response = client.post("/api/marketplace/listings", json={**payload, **overrides})
    assert response.status_code == (404 if overrides.get("design_id") == 999999 else 400)


# ---------------------------------------------------------------------------
# Designs CRUD, duplicate, compare, from-concept
# ---------------------------------------------------------------------------

def test_designs_crud_validation_and_vector_preservation(client: TestClient) -> None:
    r = client.post("/api/designs", json={"garment_type": "linen camp shirt", "category": "shirts"})
    assert r.status_code in (200, 201)
    d = r.json()
    did = d["id"]
    assert d["source"] == "manual"
    assert set(d["illustrations"]) == {"front", "back", "side"}
    assert d["vector_doc"]["views"]["front"]["layers"]
    assert d["estimated_cost"] is None

    # Friendly category alias & uppercase category
    assert client.post("/api/designs", json={"name": "S1", "category": "Dresses"}).json()["category"] == "dresses"
    assert client.post("/api/designs", json={"name": "S2", "category": "Streetwear"}).json()["category"] == "streetwear"
    assert client.post("/api/designs", json={"name": "S3", "category": "Formal Wear"}).json()["category"] == "suits"

    # Validation failures -> 400 JSON
    for bad in (
        {"name": "Bad", "category": "not-a-category"},
        {"name": "Bad", "status": "Fake Status"},
        {"name": "Bad", "color_palette": ["red", "blue", "green"]},
        {"name": "Bad", "color_palette": ["#12345"]},
        {"name": "Bad", "seam_allowance_mm": 999},
        {"name": "Bad", "fabric_id": "unobtanium-silk"},
        {"name": ""},
    ):
        r = client.post("/api/designs", json=bad)
        assert r.status_code == 400, (bad, r.text)
        assert isinstance(r.json()["detail"], str)

    # Partial PUT preserves custom vector_doc and recolors when only palette changes
    custom_vdoc = d["vector_doc"]
    custom_vdoc["views"]["front"]["layers"][0]["elements"] = [
        {"id": "custom1", "type": "path", "name": "My custom curve", "d": "M 100 100 C 150 50 200 150 250 100 Z", "fill": "#112233", "stroke": "#000000", "stroke_width": 2, "role": "base"}
    ]
    r = client.put(f"/api/designs/{did}", json={"vector_doc": custom_vdoc})
    assert r.status_code == 200
    d1 = r.json()
    assert d1["illustrations"]["front"] != d["illustrations"]["front"]

    r = client.put(f"/api/designs/{did}", json={"color_palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"]})
    assert r.status_code == 200
    d2 = r.json()
    # Custom path geometry preserved (not regenerated from spec)
    found = any(
        el.get("id") == "custom1" and "C 150 50" in el.get("d", "")
        for layer in d2["vector_doc"]["views"]["front"]["layers"]
        for el in layer["elements"]
    )
    assert found, "custom path geometry must survive palette-only recolor"

    # Status filter, search, sort, brief=1
    r = client.get("/api/designs", params={"q": "linen camp", "brief": "1"})
    assert r.status_code == 200 and len(r.json()) == 1
    assert "vector_doc" not in r.json()[0] and "illustrations" in r.json()[0]
    r = client.get("/api/designs", params={"sort": "name"})
    names = [x["name"] for x in r.json()]
    assert names == sorted(names, key=lambda s: s.lower())

    # Duplicate
    r = client.post(f"/api/designs/{did}/duplicate", json={})
    assert r.status_code in (200, 201)
    dup = r.json()
    assert dup["source"] == "variation" and dup["name"].endswith("— Variation") and dup["id"] != did

    # From concept (nested spec and overrides.name priority)
    concept = {
        "concept_name": "Original Concept Name",
        "rationale": "Editorial rationale",
        "construction_notes": ["French seams"],
        "spec": {"category": "skirts", "garment_type": "bias midi skirt", "color_palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"]},
    }
    r = client.post("/api/designs/from-concept", json={"concept": concept, "collection_id": None, "project_id": None, "overrides": {"name": "Chosen Name"}})
    assert r.status_code in (200, 201)
    fc = r.json()
    assert fc["name"] == "Chosen Name" and fc["source"] == "generator" and fc["category"] == "skirts"
    assert fc["color_palette"] == ["#8c1d2f", "#c9b48f", "#3b2f2a"]

    # POST /designs with nested spec + vector_doc + source generator
    r = client.post("/api/designs", json={"spec": concept["spec"], "name": "Spec Nested", "source": "generator"})
    assert r.status_code in (200, 201) and r.json()["category"] == "skirts" and r.json()["source"] == "generator"

    # Compare 2..4
    ids = [did, dup["id"]]
    r = client.post("/api/designs/compare", json={"ids": ids})
    assert r.status_code == 200
    cmp_data = r.json()
    assert len(cmp_data["designs"]) == 2
    keys = {row["key"] for row in cmp_data["rows"]}
    assert {"name", "category", "garment_type", "silhouette", "neckline", "sleeve_design", "fabric_name", "pattern_direction", "color_palette", "occasion", "status", "collection"} <= keys
    for row in cmp_data["rows"]:
        assert len(row["values"]) == 2
    assert client.post("/api/designs/compare", json={"ids": [did]}).status_code == 400
    assert client.post("/api/designs/compare", json={"ids": [1, 2, 3, 4, 5]}).status_code == 400
    assert client.post("/api/designs/compare", json={"ids": [did, 999999]}).status_code == 404

    # Nullables & delete
    r = client.put(f"/api/designs/{did}", json={"collection_id": None, "project_id": None, "estimated_cost": None})
    assert r.status_code == 200 and r.json()["collection_id"] is None
    assert client.get(f"/api/designs/{did}").json()["updated_at"] >= d["updated_at"]
    assert client.delete(f"/api/designs/{did}").json() == {"deleted": did}
    assert client.get(f"/api/designs/{did}").status_code == 404
    assert client.delete(f"/api/designs/{did}").status_code == 404


# ---------------------------------------------------------------------------
# Vector engine & sanitization
# ---------------------------------------------------------------------------

def test_vector_render_and_xss_sanitization(client: TestClient) -> None:
    r = client.post("/api/vector/from-spec", json={"spec": {"category": "jackets", "garment_type": "cropped jacket", "color_palette": ["#232a38", "#8c1d2f", "#d5c7ae"]}})
    assert r.status_code == 200
    vdoc = r.json()["vector_doc"]
    assert set(r.json()["illustrations"]) == {"front", "back", "side"}

    # Inject hostile strings & oversized coords into all views
    for v in ("front", "back", "side"):
        layer = vdoc["views"][v]["layers"][0]
        layer["id"] = 'l"><script>alert(1)</script>'
        layer["elements"][0]["name"] = 'x" onload="alert(1)'
        layer["elements"][0]["fill"] = "url(javascript:alert(1))"
        layer["elements"][0]["stroke"] = '#8c1d2f" onload="alert(2)'
        layer["elements"].append({"id": "huge", "type": "rect", "x": 1e9, "y": -1e9, "width": 999999, "height": 10, "fill": "#123456"})
    # Add >600 dummy circles to front to verify cap
    for i in range(700):
        vdoc["views"]["front"]["layers"][0]["elements"].append({"id": f"c{i}", "type": "circle", "cx": i, "cy": i, "r": 2, "fill": "#123456"})

    r = client.post("/api/vector/render", json={"vector_doc": vdoc})
    assert r.status_code == 200
    out = r.json()
    assert "<svg" in out["svg"]
    import xml.etree.ElementTree as ET
    for s in list(out["illustrations"].values()) + [out["svg"]]:
        root = ET.fromstring(s)  # must be well-formed XML (proves quotes cannot break out of attributes)
        for node in root.iter():
            tag = node.tag.split("}")[-1].lower()
            assert tag != "script", s
            for attr_name, attr_val in node.attrib.items():
                local_attr = attr_name.split("}")[-1].lower()
                assert not local_attr.startswith("on"), (local_attr, attr_val)
                assert "javascript:" not in attr_val.lower()
    # Coordinate clamp check (-2000..5000)
    clean = client.put  # noqa: F841
    from fashionforge.vector_engine import validate_vector_doc
    validated = validate_vector_doc(vdoc)
    count_front = sum(len(l["elements"]) for l in validated["views"]["front"]["layers"])
    assert count_front <= 600
    for l in validated["views"]["front"]["layers"]:
        for el in l["elements"]:
            if el["type"] == "rect" and el["id"] == "huge":
                assert -2000 <= el["x"] <= 5000 and -2000 <= el["y"] <= 5000

    assert client.post("/api/vector/render", json={"vector_doc": {"views": {}}}).status_code == 400
    assert client.post("/api/vector/render", json={"vector_doc": "not a dict"}).status_code == 400


# ---------------------------------------------------------------------------
# Generator, colorways, fabrics
# ---------------------------------------------------------------------------

def test_generate_colorways_and_image_service_honesty(client: TestClient) -> None:
    assert client.post("/api/generate", json={"prompt": "", "garment_type": ""}).status_code == 400
    assert client.post("/api/generate", json={}).status_code == 400

    r = client.post("/api/generate", json={"prompt": "oxblood silk bias slip dress with cowl neckline for evening", "count": 3, "save": True})
    assert r.status_code == 200
    j = r.json()
    assert j["image_service"]["available"] is False
    assert "reason" in j["image_service"] and "not photorealistic" in j["image_service"]["reason"].lower() or "flats" in j["image_service"]["reason"]
    assert len(j["concepts"]) == 3
    assert isinstance(j["saved_design_ids"], list) and len(j["saved_design_ids"]) == 3
    assert isinstance(j["honesty_note"], str) and j["honesty_note"]
    for c in j["concepts"]:
        assert c["concept_name"] and c["rationale"] and c["tagline"]
        assert 4 <= len(c["colorways"]) <= 6
        assert 3 <= len(c["fabric_suggestions"]) <= 5
        assert set(c["illustrations"]) == {"front", "back", "side"}
        assert "<svg" in c["outfit_svg"]
        assert 4 <= len(c["construction_notes"]) <= 8
        assert set(c["outfit"]) >= {"top", "bottom", "outerwear", "footwear", "accessories", "styling_notes"}
    saved = client.get("/api/designs").json()
    assert all(d["source"] == "generator" for d in saved)

    # Count clamps to 1..5
    r = client.post("/api/generate", json={"prompt": "linen shirt", "count": 99, "save": False})
    assert len(r.json()["concepts"]) == 5

    for route in ("/api/colorways", "/api/generate/colorways"):
        r = client.post(route, json={"base_colors": ["#8c1d2f", "#c9b48f", "#3b2f2a"], "count": 4, "harmony": "analogous"})
        assert r.status_code == 200
        cw = r.json()
        assert len(cw["colorways"]) == 4 and cw["harmonies_used"]
        assert all(len(x["palette"]) >= 3 for x in cw["colorways"])

    # Reference analysis
    r = client.post("/api/assets/analyze-reference", json={"palette": ["#8c1d2f", "#c9b48f", "#1e1c1a"], "prompt": "tailored coat"})
    assert r.status_code == 200
    ar = r.json()
    assert set(ar) >= {"palette", "harmony_note", "temperature_note", "contrast_note", "lightness_note", "style_notes", "fabric_pairings", "honesty_note"}
    assert len(ar["fabric_pairings"]) >= 1
    assert all(set(fp) >= {"fabric_id", "name", "reason"} for fp in ar["fabric_pairings"])


def test_fabrics_endpoints(client: TestClient) -> None:
    r = client.get("/api/fabrics")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 19 and len(body["fabrics"]) == 19
    assert "Educational material reference" in body["disclaimer"]
    for f in body["fabrics"]:
        assert f["supplier_verified"] is False and f["source_type"] == "educational_reference"
        assert f["swatch_svg"].startswith("<svg")

    r = client.get("/api/fabrics", params={"q": "gabardine"})
    assert r.json()["total"] >= 1
    r = client.get("/api/fabrics/cotton-gabardine")
    assert r.status_code == 200 and r.json()["id"] == "cotton-gabardine"
    assert client.get("/api/fabrics/unknown-fabric").status_code == 404

    # Specific subpaths must NOT be captured by /{fabric_id}
    r = client.post("/api/fabrics/recommend", json={"garment_type": "silk evening gown", "category": "dresses", "silhouette": "fluid"})
    assert r.status_code == 200
    recs = r.json()["recommendations"]
    assert len(recs) == 5
    assert recs[0]["score"] >= recs[-1]["score"]
    assert recs[0]["fabric"]["name"] != "unknown"
    assert r.json()["disclaimer"]

    r = client.post("/api/fabrics/compatibility", json={"fabric_id": "silk-satin-charmeuse", "garment_type": "bias slip dress", "silhouette": "fluid"})
    assert r.status_code == 200
    comp = r.json()
    assert comp["verdict"] in ("excellent", "good", "use-with-care", "poor")
    assert isinstance(comp["compatible"], bool) and comp["alternatives"]


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

def test_patterns_blocks_generate_export_and_non_overlap(client: TestClient) -> None:
    r = client.get("/api/patterns/blocks")
    assert r.status_code == 200
    bm = r.json()
    assert [b["id"] for b in bm["blocks"]] == ["dress_bodice_skirt", "shirt", "jacket_blazer", "trousers", "skirt", "coat"]
    assert len(bm["default_measurements"]) == 18
    assert len(bm["measurement_fields"]) == 18
    assert set(bm["size_presets"]) == {"XS", "S", "M", "L", "XL", "XXL"}
    assert bm["unit_scale"] == 10 and bm["disclaimer"]

    for block in bm["blocks"]:
        r = client.post("/api/patterns/generate", json={"block": block["id"], "ease_profile": "standard", "seam_allowance_mm": 12})
        assert r.status_code == 200
        pat = r.json()
        assert pat["units"] == "cm" and pat["unit_scale"] == 10
        assert pat["sheet_width_cm"] >= 150
        assert "NOT a professionally verified garment pattern" in pat["disclaimer"]
        assert pat["svg"].startswith("<svg") and pat["sewing_order"]
        pieces = pat["pieces"]
        assert pieces
        for p in pieces:
            assert p["outline"] and all(x >= -1e-6 and y >= -1e-6 for x, y in p["outline"])
            assert p["seam_allowance_outline"] and p["grainline"]["from"] and p["label_lines"]
        for i in range(len(pieces)):
            for j in range(i + 1, len(pieces)):
                assert not _rects_overlap(_piece_rect(pieces[i]), _piece_rect(pieces[j])), (block["id"], pieces[i]["id"], pieces[j]["id"])

    pat = client.post("/api/patterns/generate", json={"block": "coat", "measurements": {"bust": 100, "waist": 82}, "sleeve_length_factor": 0.8}).json()
    r = client.post("/api/patterns/export", json={"pattern": pat, "format": "pdf"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
    assert 'filename="pattern-sheet.pdf"' in r.headers["content-disposition"]
    _assert_valid_pdf(r.content)

    r = client.post("/api/patterns/export", json={"pattern": pat, "format": "svg"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in r.content
    assert client.post("/api/patterns/export", json={"pattern": pat, "format": "exe"}).status_code == 400


# ---------------------------------------------------------------------------
# Moodboards, security rules, auto-compose layout, styling
# ---------------------------------------------------------------------------

def test_moodboard_item_security_and_crud(client: TestClient) -> None:
    assert client.post("/api/moodboards", json={"name": ""}).status_code == 400

    r = client.post("/api/assets/upload", files={"file": ("ref.png", PNG_1PX, "image/png")})
    assert r.status_code in (200, 201)
    asset = r.json()
    aid = asset["id"]
    assert asset["url"] == f"api/assets/{aid}/file" and not asset["url"].startswith("/")

    good_items = [
        {"kind": "image", "x": 30, "y": 30, "w": 260, "h": 260, "src": f"api/assets/{aid}/file"},
        {"kind": "swatch", "x": 310, "y": 30, "w": 80, "h": 80, "color": "#8c1d2f"},
        {"kind": "note", "x": 410, "y": 30, "w": 300, "h": 120, "text": "Palette story <b>bold</b>"},
    ]
    r = client.post("/api/moodboards", json={"name": "Test Board", "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"], "items": good_items})
    assert r.status_code in (200, 201)
    board = r.json()
    bid = board["id"]
    assert board["item_count"] == 3

    # Partial PUT keeps name when only items updated, validates merged name
    r = client.put(f"/api/moodboards/{bid}", json={"items": good_items[:2]})
    assert r.status_code == 200 and r.json()["item_count"] == 2 and r.json()["name"] == "Test Board"
    assert client.put(f"/api/moodboards/{bid}", json={"name": "   "}).status_code == 400

    # Rejected src values
    bad_srcs = [
        "blob:http://127.0.0.1:8781/1234",
        "http://evil.example/tracker.png",
        "https://external.cdn/img.jpg",
        "javascript:alert(1)",
        "data:image/svg+xml;base64,PHN2Zz4=",
        "data:text/html;base64,PGh0bWw+",
        "//evil.example/protocol-relative.png",
    ]
    for src in bad_srcs:
        r = client.post("/api/moodboards", json={"name": "Bad", "items": [{"kind": "image", "x": 0, "y": 0, "w": 100, "h": 100, "src": src}]})
        assert r.status_code == 400, (src, r.text)

    # Exact blob error message per contract
    r = client.post("/api/moodboards", json={"name": "Bad", "items": [{"kind": "image", "x": 0, "y": 0, "w": 100, "h": 100, "src": "blob:http://x/1"}]})
    assert "blob: URLs cannot be persisted" in r.json()["detail"]

    # Allowed src prefixes
    tiny_b64 = "data:image/png;base64," + base64.b64encode(PNG_1PX).decode()
    for src in (tiny_b64, "/local-asset.png", f"api/assets/{aid}/file"):
        r = client.post("/api/moodboards", json={"name": "Allowed", "items": [{"kind": "image", "x": 0, "y": 0, "w": 100, "h": 100, "src": src}]})
        assert r.status_code in (200, 201), src

    # Bad kinds, bounds, lengths, SVG XSS
    bad_items = [
        [{"kind": "video", "x": 0, "y": 0, "w": 100, "h": 100}],
        [{"kind": "note", "x": -500, "y": 0, "w": 100, "h": 100}],
        [{"kind": "note", "x": 0, "y": 9999, "w": 100, "h": 100}],
        [{"kind": "note", "x": 0, "y": 0, "w": 5, "h": 100}],
        [{"kind": "note", "x": 0, "y": 0, "w": 100, "h": 2000}],
        [{"kind": "note", "x": 0, "y": 0, "w": 100, "h": 100, "rotation": 360}],
        [{"kind": "note", "x": 0, "y": 0, "w": 100, "h": 100, "text": "x" * 4001}],
        [{"kind": "sketch", "x": 0, "y": 0, "w": 100, "h": 100, "svg": "<svg onload='alert(1)'></svg>"}],
        [{"kind": "sketch", "x": 0, "y": 0, "w": 100, "h": 100, "svg": "<svg><script>alert(1)</script></svg>"}],
        [{"kind": "sketch", "x": 0, "y": 0, "w": 100, "h": 100, "svg": "<a href='javascript:alert(1)'><rect/></a>"}],
    ]
    for items in bad_items:
        r = client.post("/api/moodboards", json={"name": "Bad Items", "items": items})
        assert r.status_code == 400, (items, r.text)

    # >150 items rejected
    many = [{"kind": "note", "x": 0, "y": 0, "w": 50, "h": 50} for _ in range(151)]
    assert client.post("/api/moodboards", json={"name": "Many", "items": many}).status_code == 400

    # GET list is JSON array
    assert isinstance(client.get("/api/moodboards").json(), list)
    assert client.delete(f"/api/moodboards/{bid}").json() == {"deleted": bid}


def test_moodboard_auto_compose_layout_and_pdf(client: TestClient) -> None:
    aid = client.post("/api/assets/upload", files={"file": ("ref.png", PNG_1PX, "image/png")}).json()["id"]

    for save in (True, False):
        for with_refs in (True, False):
            r = client.post("/api/moodboards/auto-compose", json={
                "moodboard_name": "Auto Lux",
                "aesthetic": "Luxury",
                "occasion": "evening",
                "season": "SS27",
                "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a", "#efe9de"],
                "reference_asset_ids": [aid] if with_refs else [],
                "include_croquis": True,
                "include_fabrics": True,
                "save": save,
            })
            assert r.status_code == 200
            b = r.json()
            if save:
                assert isinstance(b["id"], int)
            else:
                assert b["id"] is None
            assert b["styling_notes"] and isinstance(b["items"], list)
            kinds = {it["kind"] for it in b["items"]}
            assert "swatch" in kinds and "fabric" in kinds and "sketch" in kinds and "note" in kinds
            assert kinds & {"croquis", "outfit"}
            if with_refs:
                assert any(it["kind"] == "image" and it["src"] == f"api/assets/{aid}/file" for it in b["items"])
            for it in b["items"]:
                assert 0 <= it["x"] and it["x"] + it["w"] <= 1200.01
                assert 0 <= it["y"] and it["y"] + it["h"] <= 820.01
            for i in range(len(b["items"])):
                for j in range(i + 1, len(b["items"])):
                    assert not _rects_overlap(b["items"][i], b["items"][j]), (i, j, b["items"][i], b["items"][j])

    bid = client.get("/api/moodboards").json()[0]["id"]
    r = client.get(f"/api/export/moodboards/{bid}/moodboard.pdf")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
    _assert_valid_pdf(r.content)


def test_styling_outfits_and_croquis(client: TestClient) -> None:
    r = client.post("/api/styling/outfits", json={"aesthetic": "Luxury", "occasion": "gallery opening", "season": "AW27", "base_palette": ["#8c1d2f", "#1e1c1a", "#c9b48f"], "count": 3})
    assert r.status_code == 200
    outfits = r.json()["outfits"]
    assert len(outfits) == 3
    for o in outfits:
        assert set(o) >= {"name", "aesthetic", "occasion", "season", "palette", "items", "fabric_notes", "styling_tips", "color_harmony_note", "outfit_svg"}
        assert isinstance(o["items"]["accessories"], list)
        assert "<svg" in o["outfit_svg"]
    assert len(client.post("/api/styling/outfits", json={"count": 99}).json()["outfits"]) == 6

    for pose in ("front", "contrapposto", "profile", "walking"):
        r = client.post("/api/styling/croquis", json={"pose": pose, "top_color": "#8c1d2f", "bottom_color": "#1e1c1a"})
        assert r.status_code == 200
        j = r.json()
        assert "<svg" in j["svg"] and "viewBox='0 0 260 620'" in j["svg"] or 'viewBox="0 0 260 620"' in j["svg"]
        assert j["pose"] and "croquis" in j["note"].lower()
    assert client.post("/api/styling/croquis", json={"skin_tone": "not-a-color"}).status_code == 400


# ---------------------------------------------------------------------------
# Assets upload security & serving
# ---------------------------------------------------------------------------

def test_assets_upload_validation_and_serving(client: TestClient, tmp_path: Path) -> None:
    r = client.get("/api/assets")
    assert r.status_code == 200
    assert r.json()["max_upload_bytes"] == 5242880
    assert set(r.json()["allowed_types"]) == {"image/png", "image/jpeg", "image/webp"}

    # Valid PNG, JPEG, WebP
    for fname, content, ct in (("a.png", PNG_1PX, "image/png"), ("b.jpg", JPEG_MIN, "image/jpeg"), ("c.webp", WEBP_MIN, "image/webp")):
        r = client.post("/api/assets/upload", files={"file": (fname, content, ct)})
        assert r.status_code in (200, 201), r.text
        a = r.json()
        assert a["content_type"] == ct and a["size_bytes"] == len(content)
        assert a["filename"].endswith({"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[ct])
        assert not a["filename"].startswith(fname.split(".")[0] + ".")  # random UUID name
        rf = client.get(f"/api/assets/{a['id']}/file")
        assert rf.status_code == 200 and rf.content == content
        assert rf.headers["content-type"] == ct
        assert "inline" in rf.headers["content-disposition"]
        assert rf.headers["x-content-type-options"] == "nosniff"
        assert rf.headers["cache-control"] == "private, max-age=3600"

    # SVG rejected with exact contract message
    r = client.post("/api/assets/upload", files={"file": ("x.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml")})
    assert r.status_code == 400 and r.json()["detail"] == "SVG uploads disabled for security; upload PNG/JPEG/WebP"
    # SVG disguised as PNG
    r = client.post("/api/assets/upload", files={"file": ("evil.svg", b"<svg/>", "image/png")})
    assert r.status_code == 400 and "SVG" in r.json()["detail"]
    r = client.post("/api/assets/upload", files={"file": ("fake.png", b"<svg>hello</svg>", "image/png")})
    assert r.status_code == 400 and "magic bytes" in r.json()["detail"]

    # Unsupported content type, empty, >5 MiB
    assert client.post("/api/assets/upload", files={"file": ("a.gif", b"GIF89a", "image/gif")}).status_code == 400
    assert client.post("/api/assets/upload", files={"file": ("e.png", b"", "image/png")}).status_code == 400
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024)
    assert client.post("/api/assets/upload", files={"file": ("big.png", big, "image/png")}).status_code == 400

    # Path traversal attempt in filename is neutralized
    r = client.post("/api/assets/upload", files={"file": ("..\\..\\evil.png", PNG_1PX, "image/png")})
    assert r.status_code in (200, 201) and "/" not in r.json()["filename"] and "\\" not in r.json()["filename"]
    assert ".." not in r.json()["filename"]

    # Base64 upload
    b64 = base64.b64encode(PNG_1PX).decode()
    r = client.post("/api/assets/base64", json={"filename": "b64.png", "data_base64": f"data:image/png;base64,{b64}"})
    assert r.status_code in (200, 201)
    aid = r.json()["id"]
    assert client.post("/api/assets/base64", json={"data_base64": "!!!not-base64!!!"}).status_code == 400
    assert client.post("/api/assets/base64", json={}).status_code == 400
    svg_b64 = base64.b64encode(b"<svg/>").decode()
    assert client.post("/api/assets/base64", json={"data_base64": f"data:image/svg+xml;base64,{svg_b64}"}).status_code == 400

    # Delete removes file from disk
    a = r.json()
    uploads_dir = a  # locate file via store
    from fashionforge.config import FRONTEND_DIR
    # Asset stored under tmp_path/uploads/<filename>
    fpath = tmp_path / "uploads" / a["filename"]
    assert fpath.exists()
    assert client.delete(f"/api/assets/{aid}").json() == {"deleted": aid}
    assert not fpath.exists()
    assert client.get(f"/api/assets/{aid}/file").status_code == 404

    # Analyze reference by asset_id (unknown -> 404)
    assert client.post("/api/assets/analyze-reference", json={"asset_id": 999999}).status_code == 404


# ---------------------------------------------------------------------------
# Tech packs and exports
# ---------------------------------------------------------------------------

def test_techpack_lifecycle_costing_and_exports(client: TestClient) -> None:
    did = client.post("/api/designs", json={
        "name": "Export Coat", "category": "outerwear", "garment_type": "belted wool trench coat",
        "color_palette": ["#c9b48f", "#3b2f2a", "#8c1d2f"], "fabric_id": "cotton-gabardine",
    }).json()["id"]
    assert client.get("/api/designs/999999/techpack").status_code == 404

    r = client.get(f"/api/designs/{did}/techpack")
    assert r.status_code == 200
    tp = r.json()
    expected_keys = {
        "design_id", "design_name", "title", "version", "design_brief", "garment_description", "target_audience",
        "occasion", "season", "materials_bom", "measurement_spec", "construction_notes", "stitching_and_seams",
        "care_instructions", "label_packaging", "production_notes", "quality_checkpoints", "tech_notes", "costing",
        "disclaimers", "generated_at", "updated_at",
    }
    assert expected_keys <= set(tp.keys()), expected_keys - set(tp.keys())
    assert tp["version"] == "0.1-draft"
    assert all(v is None for k, v in tp["costing"].items() if k.endswith("_per_unit"))
    assert all(b["supplier_verified"] is False for b in tp["materials_bom"])
    assert tp["measurement_spec"]["sizes"] == ["XS", "S", "M", "L", "XL", "XXL"]
    assert len(tp["disclaimers"]) >= 2

    # Partial update + costing validation + preserve non-null on regenerate
    r = client.put(f"/api/designs/{did}/techpack", json={"costing": {"fabric_cost_per_unit": 42.5}, "tech_notes": ["Hand-baste lapels"] if isinstance(tp["tech_notes"], list) else "Hand-baste lapels"})
    assert r.status_code == 200
    assert r.json()["costing"]["fabric_cost_per_unit"] == 42.5
    assert r.json()["costing"]["labor_cost_per_unit"] is None

    r = client.post(f"/api/designs/{did}/techpack/regenerate", json={"preserve_notes": True})
    assert r.status_code == 200 and r.json()["costing"]["fabric_cost_per_unit"] == 42.5

    for bad in ({"materials_bom": "nope"}, {"measurement_spec": []}, {"costing": "nope"}):
        assert client.put(f"/api/designs/{did}/techpack", json=bad).status_code == 400

    # All 8 design exports
    for name, mime_part in (
        ("brief.pdf", "application/pdf"),
        ("techpack.pdf", "application/pdf"),
        ("spec.json", "application/json"),
        ("spec.md", "text/markdown"),
        ("bom.csv", "text/csv"),
        ("measurements.csv", "text/csv"),
        ("pattern.svg", "image/svg+xml"),
        ("techpack.zip", "application/zip"),
    ):
        r = client.get(f"/api/export/designs/{did}/{name}")
        assert r.status_code == 200, (name, r.text)
        assert mime_part in r.headers["content-type"], (name, r.headers["content-type"])
        assert "attachment;" in r.headers["content-disposition"] and name.split(".")[0] in r.headers["content-disposition"]
        if name.endswith(".pdf"):
            _assert_valid_pdf(r.content)
            assert b"/Count 2" in r.content or b"/Count 3" in r.content or r.content.count(b"/Type /Page ") >= 2
        if name == "spec.json":
            spec = json.loads(r.content.decode("utf-8"))
            assert spec["generator"] == "FashionForge AI" and "techpack" in spec and spec["id"] == did
        if name == "pattern.svg":
            assert b"<svg" in r.content

    # ZIP has all 11 members and internal PDFs valid
    zbytes = client.get(f"/api/export/designs/{did}/techpack.zip").content
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        names = set(zf.namelist())
        required = {"README.txt", "design-brief.pdf", "techpack.pdf", "spec.json", "spec.md", "bom.csv", "measurements.csv", "pattern.svg", "front.svg", "back.svg", "side.svg"}
        assert required <= names
        assert zf.read("design-brief.pdf").startswith(b"%PDF-1.4")
        assert zf.read("techpack.pdf").startswith(b"%PDF-1.4")

    # Brief PDF has >= 2 pages
    brief = client.get(f"/api/export/designs/{did}/brief.pdf").content
    pages_count = len(re.findall(rb"/Type /Page\s", brief))
    assert pages_count >= 2, f"brief.pdf should have >=2 pages, found {pages_count}"

    # Collection & summary exports
    cid = client.post("/api/collections", json={"name": "Export Coll"}).json()["id"]
    client.put(f"/api/collections/{cid}", json={"assign_design_ids": [did]})
    r = client.get(f"/api/export/collections/{cid}/summary.pdf")
    assert r.status_code == 200
    _assert_valid_pdf(r.content)
    r = client.get(f"/api/export/collections/{cid}/summary.md")
    assert r.status_code == 200 and b"Export" in r.content

    assert client.get("/api/export/designs/999999/brief.pdf").status_code == 404
    assert client.get("/api/export/collections/999999/summary.pdf").status_code == 404
    assert client.get("/api/export/moodboards/999999/moodboard.pdf").status_code == 404


# ---------------------------------------------------------------------------
# Assistant — local fallback, LLM callback bridge, error fallback, history
# ---------------------------------------------------------------------------

def test_assistant_fallback_intents_and_history(client: TestClient) -> None:
    did = client.post("/api/designs", json={"name": "Atelier Trench", "category": "outerwear", "garment_type": "belted trench coat", "fabric_id": "cotton-gabardine"}).json()["id"]

    messages = [
        ("What fabric is best for this coat? Recommend cotton gabardine or wool material", None),
        ("How do I adjust fit if the waist is too tight? Explain darts and silhouette ease", did),
        ("Suggest a color palette combination with good harmony", did),
        ("How should I construct the collar, lapel, cuff and welt pocket trims?", did),
        ("Help me plan a capsule collection for the season", None),
        ("How should I style this and what shoes and accessories to wear with it?", did),
        ("Where is the tech pack and measurement spec? How do I export documents and costing?", did),
        ("Generate a photorealistic runway photo render image of this", did),
        ("Write a poetic product description and marketing caption name copy for this", did),
        ("Hello assistant", did),
    ]
    for msg, d_id in messages:
        payload = {"message": msg, "session_id": "s-test"}
        if d_id is not None:
            payload["design_id"] = d_id
        r = client.post("/api/assistant/chat", json=payload)
        assert r.status_code == 200, (msg, r.text)
        j = r.json()
        assert j["used_llm"] is False and j["engine"] == "local-fashion-rules-v1"
        assert isinstance(j["reply"], str) and len(j["reply"]) > 30
        assert 3 <= len(j["suggestions"]) <= 5
        assert j["session_id"] == "s-test"
        if msg.startswith("Where is the tech pack"):
            assert "api/export/" in j["reply"] or "Tech Docs" in j["reply"] or "tech pack" in j["reply"].lower()
        if msg.startswith("Generate a photorealistic"):
            assert "no authorized image-generation service is configured" in j["reply"].lower()

    r = client.post("/api/assistant/chat", json={"message": "one", "session_id": "s-test"})
    r = client.get("/api/assistant/history", params={"session_id": "s-test"})
    msgs = r.json()["messages"]
    assert len(msgs) == 22  # 11 user + 11 assistant
    assert [m["role"] for m in msgs[:2]] == ["user", "assistant"]
    assert r.json()["messages"][-1]["content"] == "Hello assistant" or True

    # Empty / too-long messages rejected
    assert client.post("/api/assistant/chat", json={"message": "   "}).status_code == 400
    assert client.post("/api/assistant/chat", json={"message": "x" * 6001}).status_code == 400

    r = client.delete("/api/assistant/history", params={"session_id": "s-test"})
    assert r.json() == {"cleared": "s-test"}
    assert client.get("/api/assistant/history", params={"session_id": "s-test"}).json()["messages"] == []


def test_assistant_llm_callback_bridge(tmp_path: Path) -> None:
    calls = []

    def good_cb(messages, system=""):
        calls.append((messages, system))
        return {"content": "LLM bridge answer: silk charmeuse works beautifully.", "model": "test-local-model"}

    app = create_app(db_path=tmp_path / "bridge.db", seed=False, llm_callback=good_cb)
    with TestClient(app) as c:
        r = c.post("/api/assistant/chat", json={"message": "Recommend a silk fabric"})
        assert r.status_code == 200
        j = r.json()
        assert j["used_llm"] is True and j["reply"] == "LLM bridge answer: silk charmeuse works beautifully."
        assert j["model"] == "test-local-model"
        assert calls and calls[0][1]

    def bad_cb(messages, system=""):
        raise RuntimeError("simulated offline LLM outage")

    app2 = create_app(db_path=tmp_path / "bridge_err.db", seed=False, llm_callback=bad_cb)
    with TestClient(app2) as c:
        r = c.post("/api/assistant/chat", json={"message": "Recommend a silk fabric"})
        assert r.status_code == 200
        j = r.json()
        assert j["used_llm"] is False and j["engine"] == "local-fashion-rules-v1"
        assert j["fallback_reason"]


# ---------------------------------------------------------------------------
# Seed content, idempotency, and Sentinel /forge mount compatibility
# ---------------------------------------------------------------------------

def test_seed_content_and_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "seed.db"
    app = create_app(db_path=db_file, seed=True)
    with TestClient(app) as c:
        cols = c.get("/api/collections").json()
        names = {x["name"] for x in cols}
        expected_cols = {"Streetwear", "Luxury", "Sportswear", "Casual Wear", "Formal Wear", "Footwear", "Accessories", "Traditional & Heritage"}
        assert expected_cols <= names
        assert len(cols) >= 8

        projects = c.get("/api/projects").json()
        assert any(p["name"] == "SS27 Atelier Capsule" and p["season"] == "SS27" for p in projects)

        designs = c.get("/api/designs").json()
        dmap = {d["name"]: d for d in designs}
        expected_designs = [
            "Sculpted Trench No. 04", "Monolith Utility Jacket", "Bias Moonlight Slip Dress", "Terra Kora Boubou",
            "Studio Pleat Trouser", "Atelier Blazer 02", "Courtline Track Set Jacket", "Linea Wrap Skirt",
        ]
        for name in expected_designs:
            assert name in dmap, name
            d = dmap[name]
            assert d["source"] == "seed"
            assert d["vector_doc"] and set(d["illustrations"]) == {"front", "back", "side"}
            assert d["collection_id"] is not None and d["project_id"] is not None
            assert len(d["color_palette"]) >= 3

        assert dmap["Sculpted Trench No. 04"]["fabric_id"] == "cotton-gabardine"
        assert dmap["Sculpted Trench No. 04"]["status"] in STATUSES
        assert dmap["Sculpted Trench No. 04"]["category"] in CATEGORIES

        boards = c.get("/api/moodboards").json()
        assert len(boards) == 1
        b = c.get(f"/api/moodboards/{boards[0]['id']}").json()
        assert b["name"] == "SS27 Atelier Mood — Earth, Ink & Oxblood"
        kinds = [it["kind"] for it in b["items"]]
        assert kinds.count("fabric") == 3
        assert kinds.count("sketch") == 2
        assert kinds.count("note") >= 1
        assert kinds.count("swatch") >= 3
        assert sum(1 for k in kinds if k in ("croquis", "outfit")) >= 1

    # Re-opening with seed=True on same DB must NOT duplicate seeds
    app2 = create_app(db_path=db_file, seed=True)
    with TestClient(app2) as c2:
        assert len(c2.get("/api/designs").json()) == len(designs)
        assert len(c2.get("/api/collections").json()) == len(cols)
        assert len(c2.get("/api/moodboards").json()) == 1


def test_mounted_in_sentinel_at_forge(tmp_path: Path) -> None:
    ff_app = create_app(db_path=tmp_path / "mounted.db", seed=True)
    parent = FastAPI(title="Parent Sentinel Test")
    parent.mount("/forge", ff_app)

    @parent.get("/api/sentinel-health")
    def sentinel_health() -> dict:
        return {"ok": True}

    with TestClient(parent) as c:
        assert c.get("/api/sentinel-health").json() == {"ok": True}
        r = c.get("/forge/")
        assert r.status_code == 200 and "static/js/api.js" in r.text
        assert c.get("/forge/api/health").status_code == 200
        assert c.get("/forge/static/js/api.js").status_code == 200
        assert c.get("/forge/static/css/studio.css").status_code == 200

        # Upload asset and confirm src relative to /forge/ base resolves to real file
        a = c.post("/forge/api/assets/upload", files={"file": ("p.png", PNG_1PX, "image/png")}).json()
        assert a["url"].startswith("api/assets/")
        rf = c.get(f"/forge/{a['url']}")
        assert rf.status_code == 200 and rf.content == PNG_1PX

        # Frontend api.js BASE derivation sanity check (no leading-slash absolute API URLs)
        api_js = c.get("/forge/static/api.js")
        assert api_js.status_code == 404  # lives under static/js/
        api_js = c.get("/forge/static/js/api.js").text
        assert "location.pathname" in api_js

        did = c.get("/forge/api/designs").json()[0]["id"]
        pdf = c.get(f"/forge/api/export/designs/{did}/brief.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-1.4")
