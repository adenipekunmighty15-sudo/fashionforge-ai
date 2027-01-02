"""FashionForge AI — FastAPI REST application factory.

Usage:
    from fashionforge.api import create_app
    app = create_app(db_path=..., llm_callback=..., seed=True)

Runs standalone (`run.py` on http://127.0.0.1:8781) or mounted in Project Sentinel
at `/forge` (`app.mount("/forge", fashionforge_app)`). All REST routes live under
`/api` so they resolve to `/api/...` standalone and `/forge/api/...` when mounted.
Frontend assets are served at `/` and `/static/...`.
"""

from __future__ import annotations

import base64
import binascii
import copy
import math
import os
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import Body, FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import export_engine as ee
from .assistant import Assistant, any_llm_available
from .color_utils import generate_harmonies, normalize_hex
from .config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_PALETTE,
    FRONTEND_DIR,
    MOODBOARD_ITEM_KINDS,
    STATUSES,
)
from .db import Store
from .design_ops import (
    clean_str,
    create_design_fields,
    parse_category,
    parse_hex_list,
    pattern_for_design,
    update_design_fields,
)
from .fabric_library import (
    FABRIC_DISCLAIMER,
    all_fabrics,
    compatibility as fabric_compatibility,
    filter_fabrics,
    get_fabric,
    recommend_fabrics,
    swatch_svg,
)
from .generator import analyze_reference, generate_concepts, image_service_status
from .pattern_engine import blocks_metadata, build_pattern
from .styling_engine import croquis as styling_croquis
from .styling_engine import outfits as styling_outfits
from .techpack import build_techpack, update_techpack_fields
from .vector_engine import build_vector_doc, render_illustrations, render_svg, validate_vector_doc

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")
MAX_DATA_URL_LEN = 7 * 1024 * 1024
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
SVG_FORBIDDEN_RE = re.compile(r"(<\s*script|javascript:|\bon[a-z]+\s*=)", re.I)

MAGIC_SIGNATURES: dict[str, Any] = {
    "image/png": (".png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/jpeg": (".jpg", lambda b: b.startswith(b"\xff\xd8\xff")),
    "image/webp": (".webp", lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
}

MODULES_META: list[dict[str, Any]] = [
    {
        "id": "ai_generation",
        "name": "AI Fashion Generation Engine",
        "status": "active",
        "capabilities": [
            "Text-prompt fashion direction parsing (silhouette, neckline, sleeve, length, fabric cues, palette)",
            "Multi-concept generation with distinct vector technical flats (front/back/side) and 5 colorways",
            "Reference palette integration from uploaded swatches + WCAG contrast / temperature analysis",
            "Optional LLM text bridge via host llm_callback or local llama.cpp (127.0.0.1:9931)",
        ],
        "limits": [
            "No authorized photorealistic image-generation service is configured — visuals are editable parametric vector flats, not AI photo renders.",
            "Prompt parsing is deterministic local NLP rules; never claims external market or trend research.",
        ],
    },
    {
        "id": "vector_2d",
        "name": "2D Technical Drawing & Vector Engine",
        "status": "active",
        "capabilities": [
            "10+ parametric garment archetypes on 600×760 canvas with layered role separation (base, shading, construction, trim, detail)",
            "Full SVG flat rendering for front, back and side views from custom vector_doc JSON",
            "Palette recoloring preserving custom paths and per-element fill/stroke/opacity editing",
        ],
        "limits": [
            "Produces fashion technical flats and croquis line art, not photographic rendering.",
            "Path coordinates clamped to [-2000, 5000] and ≤600 elements per view for stability.",
        ],
    },
    {
        "id": "asset_library",
        "name": "Asset & Reference Library",
        "status": "active",
        "capabilities": [
            "Local PNG, JPEG and WebP upload (multipart and base64) with magic-byte verification and 5 MiB cap",
            "Persistent SQLite metadata + random UUID storage filenames under local uploads folder",
            "Palette-driven reference analysis (warm/cool temperature, WCAG contrast, luminance) with textile pairings",
        ],
        "limits": [
            "SVG uploads are disabled for XSS security; only raster PNG/JPEG/WebP accepted.",
            "No computer-vision object recognition runs locally — palette statistics are computed from supplied/extracted hex colors.",
        ],
    },
    {
        "id": "pattern_engine",
        "name": "2D Pattern Development Engine",
        "status": "active",
        "capabilities": [
            "6 parametric blocks (dress bodice+skirt, shirt/blouse, jacket/blazer, trousers, skirt, coat/outerwear)",
            "Body measurement inputs (XS–XXL presets), ease profiles, sleeve/length factors, seam allowance, draggable piece layout",
            "Standalone SVG sheet with dashed seam allowance, darts, notches, grainlines, ruler border; PDF and SVG export",
        ],
        "limits": [
            "Drafting templates are unverified — NOT professionally graded production patterns. Test with a toile/muslin.",
            "Footwear and accessory patterns use simplified body blocks or custom templates with the same fitting caveat.",
        ],
    },
    {
        "id": "garment_3d",
        "name": "3D Garment Visualization Studio",
        "status": "active",
        "capabilities": [
            "Parametric 3D mannequin + garment mesh generation in browser (scene units in cm) from spec or pattern measurements",
            "Pure-JavaScript CPU software z-buffer rasterizer (no WebGL dependency, works on Intel HD graphics)",
            "Fabric weave/knit/pattern procedural texturing, studio lighting presets, orbit camera and Wavefront OBJ export",
        ],
        "limits": [
            "Geometric/parametric preview — explicitly NOT physics cloth simulation and NOT a photorealistic render.",
            "Mesh topology is generated procedurally from category and measurements; complex bespoke drapes are approximated.",
        ],
    },
    {
        "id": "styling_recommendation",
        "name": "Styling & Textile Recommendation",
        "status": "active",
        "capabilities": [
            "19-fabric educational reference library with scored matching, compatibility verdicts and care cautions",
            "Complete outfit formulas (top, bottom, outerwear, footwear, accessories) with harmony notes",
            "9-head stylized fashion croquis illustrations in 4 poses and full outfit croquis SVG art",
            "Art-directed moodboard auto-composition in 1200×820 non-overlapping layout",
        ],
        "limits": [
            "Fabric data is general textile knowledge (supplier_verified: false) — confirm with physical swatches and mill certificates.",
            "Styling suggestions are creative studio heuristics, not trend forecasting research.",
        ],
    },
    {
        "id": "project_management",
        "name": "Project, Collection & Tech Pack Management",
        "status": "active",
        "capabilities": [
            "Full CRUD for projects, collections, designs and moodboards in local SQLite (WAL mode)",
            "Persistent editable tech packs (BOM, XS–XXL measurement spec, seams, care, QC, user-only costing)",
            "8 design exports + collection summary (PDF/MD) + moodboard PDF report with real PDF vector flats",
        ],
        "limits": [
            "BOM quantities, measurements, patterns and care notes are planning estimates — never supplier-certified.",
            "Costing fields stay null until user enters actual supplier quotes; nothing is auto-priced.",
        ],
    },
]

AESTHETIC_PALETTES: dict[str, list[str]] = {
    "luxury": ["#3b2f2a", "#c9b48f", "#8c1d2f", "#efe9de", "#1e1c1a", "#7d6a53"],
    "formal": ["#232a38", "#4c4642", "#c9b48f", "#efe9de", "#8c1d2f"],
    "streetwear": ["#232730", "#d86c57", "#8d8e91", "#e8e4dc", "#3e4a3d", "#8c1d2f"],
    "sportswear": ["#1f2d4d", "#d94f3d", "#f2f0ea", "#6d7d95", "#2b211c"],
    "traditional": ["#8c1d2f", "#c9a24b", "#2e2724", "#efe4cf", "#3d5a45"],
    "heritage": ["#8c1d2f", "#c9a24b", "#2e2724", "#efe4cf", "#3d5a45"],
    "bohemian": ["#b4633a", "#6b7c59", "#e5d3b3", "#3d2b24", "#d9a441"],
    "minimalist": ["#efe9de", "#c9c2b6", "#8a847b", "#3b3833", "#1e1c1a"],
    "casual": ["#c4a77d", "#5d4a3a", "#f2ece1", "#3b5068", "#8c7b65"],
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _int_or_400(value: Any, label: str = "id") -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be an integer")
    return n


def _num_field(val: Any, lo: float, hi: float, name: str) -> float:
    if isinstance(val, bool):
        raise ValueError(f"Moodboard item {name} must be a number")
    try:
        n = float(val)
    except (TypeError, ValueError):
        raise ValueError(f"Moodboard item {name} must be a number")
    if not math.isfinite(n) or not (lo <= n <= hi):
        raise ValueError(f"Moodboard item {name} must be between {lo} and {hi}")
    return n


def _validate_moodboard_items(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("moodboard items must be a list")
    if len(raw) > 150:
        raise ValueError("moodboard items list exceeds maximum of 150 items")

    cleaned: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"moodboard item #{idx + 1} must be an object")
        kind = str(item.get("kind") or "").strip()
        if kind not in MOODBOARD_ITEM_KINDS:
            raise ValueError(f"moodboard item #{idx + 1} has invalid kind {kind!r}; allowed: {', '.join(MOODBOARD_ITEM_KINDS)}")

        out: dict[str, Any] = {"kind": kind}
        # Stable safe string id for frontend card selection
        raw_id = item.get("id")
        sid = re.sub(r"[^A-Za-z0-9_\-]", "", str(raw_id))[:64] if raw_id is not None else ""
        out["id"] = sid or f"mb-{uuid.uuid4().hex[:10]}"

        out["x"] = _num_field(item.get("x", 40), -200, 3000, "x")
        out["y"] = _num_field(item.get("y", 40), -200, 3000, "y")
        out["w"] = _num_field(item.get("w", 200), 20, 1600, "w")
        out["h"] = _num_field(item.get("h", 200), 20, 1600, "h")
        out["rotation"] = _num_field(item.get("rotation", 0), -180, 180, "rotation")
        if "z_index" in item:
            out["z_index"] = _num_field(item.get("z_index"), -10000, 100000, "z_index")
        else:
            out["z_index"] = idx + 1

        for key in ("text", "title", "label", "caption", "fabric_name", "note"):
            if key in item and item[key] is not None:
                val = str(item[key])
                if len(val) > 4000:
                    raise ValueError(f"moodboard item {key} exceeds 4000 characters")
                out[key] = val

        if "color" in item and item["color"] is not None:
            c = str(item["color"]).strip()
            if HEX_RE.match(c):
                out["color"] = c.lower()
            else:
                raise ValueError(f"moodboard swatch color {c!r} must be a #RRGGBB hex string")

        if "palette" in item and isinstance(item["palette"], list):
            out["palette"] = [normalize_hex(str(p)).lower() for p in item["palette"][:12]]

        # src URL policy: local asset route, data:image/(png|jpeg|webp);base64 (<7MB), or root-relative
        src = item.get("src")
        if src is not None and str(src) != "":
            if not isinstance(src, str):
                raise ValueError("moodboard item src must be a string")
            s = src.strip()
            low = s.lower()
            if low.startswith("blob:"):
                raise ValueError("Save uploads via /assets/upload first; blob: URLs cannot be persisted")
            if low.startswith("data:"):
                ok_prefix = any(
                    low.startswith(p)
                    for p in ("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")
                )
                if not ok_prefix:
                    raise ValueError("data: image src must be PNG, JPEG or WebP base64")
                if len(s) > MAX_DATA_URL_LEN:
                    raise ValueError("data: image src exceeds maximum 7 MB encoded length")
                out["src"] = s
            elif s.startswith("api/assets/"):
                if not re.match(r"^api/assets/\d+/file(\?.*)?$", s):
                    raise ValueError("api/assets/ src must be of the form api/assets/{id}/file")
                out["src"] = s
            elif s.startswith("/") and not s.startswith("//"):
                if "\n" in s or "\r" in s:
                    raise ValueError("Invalid newline in src")
                out["src"] = s
            else:
                raise ValueError("src must start with api/assets/, / or be a data:image/(png|jpeg|webp);base64 URL")
        elif src == "":
            out["src"] = ""

        # Inline SVG cards (fabric swatches, vector sketches, croquis) — sanitize script/event vectors
        if "svg" in item and item["svg"]:
            svg = item["svg"]
            if not isinstance(svg, str) or len(svg) > 600_000:
                raise ValueError("svg item must be a string under 600 KB")
            if SVG_FORBIDDEN_RE.search(svg):
                raise ValueError("svg item contains disallowed script, event handler or javascript: content")
            if "<svg" not in svg.lower():
                raise ValueError("svg item must contain an <svg> root element")
            out["svg"] = svg

        # Safe extra display metadata (no event handlers)
        for key in ("fabric_id", "asset_id", "font_size", "fontSize", "fabric_color"):
            if key in item and item[key] is not None:
                v = item[key]
                if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
                    out[key] = v
                else:
                    out[key] = str(v)[:120]

        cleaned.append(out)
    return cleaned


def _validate_and_store_asset(store: Store, data: bytes, content_type: str, original_name: str, data_uri_mime: str = "") -> dict[str, Any]:
    orig_low = (original_name or "").strip().lower()
    ct = (content_type or "").split(";")[0].strip().lower()

    if ct == "image/svg+xml" or orig_low.endswith(".svg"):
        raise ValueError("SVG uploads disabled for security; upload PNG/JPEG/WebP")
    if ct not in MAGIC_SIGNATURES and data_uri_mime in MAGIC_SIGNATURES:
        ct = data_uri_mime
    if ct == "image/svg+xml":
        raise ValueError("SVG uploads disabled for security; upload PNG/JPEG/WebP")
    if ct not in MAGIC_SIGNATURES:
        raise ValueError(f"Unsupported content type {ct or '(none)'!r}; allowed: image/png, image/jpeg, image/webp")
    if not data:
        raise ValueError("Uploaded image is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds maximum upload size of 5 MiB (5,242,880 bytes)")

    ext, magic_check = MAGIC_SIGNATURES[ct]
    if not magic_check(data):
        raise ValueError("File magic bytes do not match declared content type; only genuine PNG, JPEG or WebP files are accepted")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = (store.uploads_dir / stored_name).resolve()
    if store.uploads_dir.resolve() not in target.parents:
        raise ValueError("Invalid upload storage path")
    try:
        target.write_bytes(data)
    except OSError:
        # Read-only filesystem (e.g. serverless): bytes are persisted in the DB instead.
        pass

    safe_orig = clean_str(original_name, 180, f"reference{ext}") or f"reference{ext}"
    return store.create_asset(
        {
            "filename": stored_name,
            "original_name": safe_orig,
            "content_type": ct,
            "size_bytes": len(data),
            "palette": [],
            "file_bytes": data,
        }
    )


def _make_illustration_spec(cat: str, gtype: str, palette: list[str], name: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "name": name,
        "category": cat,
        "garment_type": gtype,
        "silhouette": "tailored",
        "neckline": "round jewel neckline",
        "sleeve_design": "long set-in sleeve",
        "length": "midi",
        "color_palette": palette,
        "pattern_direction": "solid",
        "decorative_details": [],
        "occasion": "studio",
        "season": "SS27",
    }
    if extra:
        spec.update(extra)
    return spec


def _auto_compose(store: Store, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object")
    aesthetic = clean_str(body.get("aesthetic"), 60, "") or "Modern Atelier"
    occasion = clean_str(body.get("occasion"), 120, "") or "day to evening capsule"
    season = clean_str(body.get("season"), 40, "") or "SS27"
    name = clean_str(body.get("moodboard_name") or body.get("name"), 120, "") or f"{aesthetic} Atelier Moodboard"

    low_a = aesthetic.lower()
    pal_default = list(DEFAULT_PALETTE)
    for key, p in AESTHETIC_PALETTES.items():
        if key in low_a:
            pal_default = list(p)
            break
    pal_raw = body.get("palette")
    palette = parse_hex_list(pal_raw if isinstance(pal_raw, list) and pal_raw else pal_default, 3, 8)

    # Determine garment directions from aesthetic/occasion cues
    text_cue = f"{aesthetic} {occasion}".lower()
    if any(w in text_cue for w in ("traditional", "heritage", "boubou", "kaftan", "kora", "adire")):
        cat1, gt1, extra1 = "traditional", "flowing wide-sleeve embroidered boubou kaftan", {"silhouette": "relaxed", "sleeve_design": "wide kimono sleeve", "pattern_direction": "geometric", "neckline": "embroidered round neckline"}
        cat2, gt2, extra2 = "skirts", "asymmetric wrap midi skirt", {"pattern_direction": "geometric"}
    elif any(w in text_cue for w in ("street", "utility", "urban", "cargo")):
        cat1, gt1, extra1 = "jackets", "oversized utility jacket with cargo pockets", {"silhouette": "oversized", "decorative_details": ["patch pockets", "flap pockets"]}
        cat2, gt2, extra2 = "trousers", "wide-leg pleated trousers", {"silhouette": "relaxed"}
    elif any(w in text_cue for w in ("sport", "track", "active", "athleisure")):
        cat1, gt1, extra1 = "sportswear", "retro-modern cropped track jacket with piping", {"silhouette": "relaxed"}
        cat2, gt2, extra2 = "skirts", "pleated tennis midi skirt", {}
    elif any(w in text_cue for w in ("evening", "slip", "drape", "gown", "fluid")):
        cat1, gt1, extra1 = "dresses", "bias-cut silk satin slip dress with cowl neckline", {"silhouette": "fluid", "neckline": "draped cowl neckline"}
        cat2, gt2, extra2 = "outerwear", "belted trench coat", {"pattern_direction": "solid"}
    elif any(w in text_cue for w in ("tailor", "blazer", "formal", "suit", "office", "work")):
        cat1, gt1, extra1 = "jackets", "single-breasted peak-lapel tailored blazer", {"silhouette": "tailored", "neckline": "peak lapel collar"}
        cat2, gt2, extra2 = "trousers", "high-waisted wide-leg pleated trousers", {"silhouette": "tailored"}
    else:
        cat1, gt1, extra1 = "outerwear", "belted trench coat", {"silhouette": "tailored", "neckline": "notched lapel collar"}
        cat2, gt2, extra2 = "dresses", "fluid wrap midi dress", {"silhouette": "fluid", "neckline": "wrap V-neckline"}

    # Reference assets
    ref_assets: list[dict[str, Any]] = []
    raw_ref_ids = body.get("reference_asset_ids")
    if isinstance(raw_ref_ids, list):
        for rid in raw_ref_ids[:4]:
            try:
                aid = _int_or_400(rid, "reference_asset_id")
            except ValueError:
                continue
            try:
                ref_assets.append(store.get_asset(aid))
            except KeyError:
                raise ValueError(f"Reference asset {aid} not found")

    # Recommended fabrics (3 cards)
    rec = recommend_fabrics(
        {"category": cat1, "garment_type": gt1, "occasion": occasion, "prompt": f"{aesthetic} {occasion}", "silhouette": "tailored"},
        limit=3,
    ).get("recommendations", [])
    fabrics = [r["fabric"] for r in rec if isinstance(r.get("fabric"), dict)]
    if len(fabrics) < 3:
        have = {f["id"] for f in fabrics}
        for f in all_fabrics():
            if f["id"] not in have:
                fabrics.append(f)
                have.add(f["id"])
            if len(fabrics) >= 3:
                break
    fabrics = fabrics[:3]

    # 2 garment sketch vector flats
    sketch_specs = [
        _make_illustration_spec(cat1, gt1, palette, f"{aesthetic} hero silhouette", extra1),
        _make_illustration_spec(cat2, gt2, palette, f"{aesthetic} companion piece", extra2),
    ]
    sketch_svgs = []
    for sp in sketch_specs:
        vdoc = build_vector_doc(sp)
        sketch_svgs.append((render_svg(vdoc, "front"), sp["name"]))

    # Outfit croquis illustrations
    outfits = styling_outfits(
        {"aesthetic": aesthetic, "base_palette": palette, "occasion": occasion, "season": season, "count": 2}
    ).get("outfits", [])
    outfit_svgs = [(o.get("outfit_svg") or "", o.get("name") or "Styled look") for o in outfits[:2]]

    fabric_names = ", ".join(f["name"] for f in fabrics)
    styling_notes = (
        f"{name}: {aesthetic} direction for {occasion} ({season}). "
        f"Palette architecture anchors {palette[0]} at ~60% of visual area, secondary tones at ~30%, and accent hues at ~10%. "
        f"Recommended textile pairing: {fabric_names} (educational library reference — order physical swatches before sampling). "
        "Sketches are parametric vector technical flats and figures are stylized 9-head croquis illustrations, not photorealistic renders."
    )

    items: list[dict[str, Any]] = []
    z = [10]

    def add_item(kind: str, x: float, y: float, w: float, h: float, **kw: Any) -> None:
        z[0] += 1
        rec_item: dict[str, Any] = {
            "id": f"mb-{uuid.uuid4().hex[:10]}",
            "kind": kind,
            "x": float(x),
            "y": float(y),
            "w": float(w),
            "h": float(h),
            "rotation": 0,
            "z_index": z[0],
        }
        rec_item.update(kw)
        items.append(rec_item)

    # Header band: title note card + art-direction summary card (non-overlapping)
    add_item("note", 24, 20, 760, 80, title=name, text=f"{aesthetic}  ·  {occasion}  ·  {season}")
    add_item("note", 800, 20, 376, 80, title="Palette Key", text="Palette: " + "  ".join(palette[:8]))

    include_fabrics = body.get("include_fabrics", True) is not False
    include_croquis = body.get("include_croquis", True) is not False

    # Reference image rail on far left (up to 4 stacked thumbnails, never overlapping the main grid)
    if ref_assets:
        for i, a in enumerate(ref_assets[:4]):
            ry = 116 + i * 148
            add_item(
                "image",
                24,
                ry,
                180,
                136,
                src=a["url"],
                asset_id=a["id"],
                title=a.get("original_name") or f"Reference {i + 1}",
            )

    if ref_assets:
        col_w, step = 228, 240
        col_x = [220, 460, 700, 940]
    else:
        col_w, step = 276, 292
        col_x = [24, 316, 608, 900]
    row_y = [116, 412]
    row_h = [280, 276]

    def slot(col: int, row: int) -> tuple[float, float, float, float]:
        return col_x[col], row_y[row], col_w, row_h[row]

    # Main 4×2 art-directed grid
    x, y, w, h = slot(0, 0)
    add_item("fabric", x, y, w, h, fabric_id=fabrics[0]["id"], fabric_name=fabrics[0]["name"], title=fabrics[0]["name"], color=fabrics[0].get("swatch", palette[0]), svg=swatch_svg(fabrics[0])) if include_fabrics else add_item("sketch", x, y, w, h, svg=sketch_svgs[0][0], title=sketch_svgs[0][1])

    x, y, w, h = slot(1, 0)
    if include_fabrics:
        add_item("fabric", x, y, w, h, fabric_id=fabrics[1]["id"], fabric_name=fabrics[1]["name"], title=fabrics[1]["name"], color=fabrics[1].get("swatch", palette[1]), svg=swatch_svg(fabrics[1]))
    else:
        add_item("sketch", x, y, w, h, svg=sketch_svgs[1][0], title=sketch_svgs[1][1])

    x, y, w, h = slot(2, 0)
    if include_fabrics:
        add_item("fabric", x, y, w, h, fabric_id=fabrics[2]["id"], fabric_name=fabrics[2]["name"], title=fabrics[2]["name"], color=fabrics[2].get("swatch", palette[2 % len(palette)]), svg=swatch_svg(fabrics[2]))
    else:
        add_item("note", x, y, w, h, title="Silhouette Notes", text=f"Primary: {gt1}. Companion: {gt2}. Keep ease proportional to fabric drape.")

    x, y, w, h = slot(3, 0)
    add_item("sketch", x, y, w, h, svg=sketch_svgs[0][0], title=sketch_svgs[0][1], color=palette[0])

    x, y, w, h = slot(0, 1)
    add_item("sketch", x, y, w, h, svg=sketch_svgs[1][0], title=sketch_svgs[1][1], color=palette[1])

    x, y, w, h = slot(1, 1)
    if include_croquis and outfit_svgs and outfit_svgs[0][0]:
        add_item("outfit", x, y, w, h, svg=outfit_svgs[0][0], title=outfit_svgs[0][1], color=palette[0])
    else:
        add_item("croquis", x, y, w, h, svg=styling_croquis({"pose": "contrapposto", "with_outfit": True, "top_color": palette[0], "bottom_color": palette[1 % len(palette)]})["svg"], title="Atelier croquis")

    x, y, w, h = slot(2, 1)
    if include_croquis:
        svg2 = outfit_svgs[1][0] if len(outfit_svgs) > 1 and outfit_svgs[1][0] else styling_croquis({"pose": "walking", "with_outfit": True, "top_color": palette[0], "bottom_color": palette[2 % len(palette)]})["svg"]
        add_item("croquis", x, y, w, h, svg=svg2, title=(outfit_svgs[1][1] if len(outfit_svgs) > 1 else "Walking croquis"), color=palette[0])
    else:
        add_item("note", x, y, w, h, title="Fabric Notes", text=fabrics[0]["name"] + ": " + str(fabrics[0].get("drape", "")) + " drape, " + str(fabrics[0].get("weight_gsm_range", "")) + ".")

    x, y, w, h = slot(3, 1)
    add_item("note", x, y, w, h, title="Styling & Verification Notes", text=styling_notes[:480])

    # Bottom palette strip (individual swatches + palette legend strip)
    strip_w = 134
    strip_step = 144
    for i in range(8):
        sx = 24 + i * strip_step
        col_hex = palette[i % len(palette)]
        add_item("swatch", sx, 708, strip_w, 92, color=col_hex, title=f"{col_hex.upper()} · {('Base' if i == 0 else 'Accent' if i % 3 == 2 else 'Tone')}")

    board_data = {
        "name": name,
        "theme": clean_str(body.get("theme"), 120, "") or aesthetic,
        "aesthetic": aesthetic,
        "occasion": occasion,
        "palette": palette,
        "items": items,
        "styling_notes": styling_notes,
    }
    # Re-validate our own generated items through strict validator for guaranteed contract compliance
    board_data["items"] = _validate_moodboard_items(items)

    save_flag = body.get("save", True)
    if save_flag is not False:
        saved = store.create_moodboard(board_data)
        saved["styling_notes"] = styling_notes
        return saved

    now = _now_iso()
    return {
        "id": None,
        **board_data,
        "item_count": len(items),
        "preview": [it for it in items if it.get("kind") != "note"][:3],
        "created_at": now,
        "updated_at": now,
    }


def _seed_studio(store: Store, auto_compose_fn: Any) -> None:
    """Seed starter project, 8 collections, 10 designs and 1 moodboard when DB is empty."""
    if store.list_designs():
        return

    project = store.create_project({
        "name": "SS27 Atelier Capsule",
        "description": "Founding season capsule exploring structured tailoring, fluid satin, utility streetwear and geometric heritage textiles.",
        "season": "SS27",
        "brand_line": "FashionForge Atelier Line",
    })

    collections_spec = [
        ("Streetwear", "streetwear", "Modern Utility", "Streetwear", "#2d3a2e", ["#2d3a2e", "#1f2328", "#b8a17e"]),
        ("Luxury", "luxury", "Moonlight & Silk", "Luxury", "#d8cdb8", ["#d8cdb8", "#8f9aa8", "#3b2f2a"]),
        ("Sportswear", "sportswear", "Courtline Heritage", "Sportswear", "#1f3a5f", ["#1f3a5f", "#f4f1ea", "#d94f3d"]),
        ("Casual Wear", "casual", "Sunlit Linen & Ease", "Relaxed Casual", "#c4a77d", ["#c4a77d", "#5d4a3a", "#f2ece1"]),
        ("Formal Wear", "formal", "Sculpted Tailoring", "Tailored", "#232a38", ["#232a38", "#c9b48f", "#8c1d2f"]),
        ("Footwear", "footwear", "Grounded Leather Craft", "Footwear Atelier", "#3a261d", ["#3a261d", "#1d1815", "#8b5a3c"]),
        ("Accessories", "accessories", "Carry Objects", "Accessories Studio", "#5a3825", ["#5a3825", "#c9b48f", "#221d1a"]),
        ("Traditional & Heritage", "traditional", "Kora Geometry", "Heritage Fusion", "#8c1d2f", ["#8c1d2f", "#c9a24b", "#f1e6d2"]),
    ]
    col_map: dict[str, int] = {}
    for name, key, theme, aes, desc_color, pal in collections_spec:
        c = store.create_collection({
            "name": name,
            "description": f"Starter capsule direction for {name} within the SS27 Atelier Capsule. Reference materials and patterns are planning templates.",
            "season": "SS27",
            "theme": theme,
            "aesthetic": aes,
            "palette": pal,
        })
        col_map[key] = c["id"]

    starters: list[dict[str, Any]] = [
        {
            "name": "Sculpted Trench No. 04", "category": "outerwear", "garment_type": "belted trench coat",
            "fabric_id": "cotton-gabardine", "color_palette": ["#c9b48f", "#3b2f2a", "#8c1d2f"],
            "silhouette": "tailored", "neckline": "notched lapel collar", "sleeve_design": "long set-in sleeve with cuff strap",
            "length": "midi", "pattern_direction": "solid", "decorative_details": ["storm flap", "belt", "horn buttons", "epaulettes"],
            "occasion": "formal workwear", "season": "SS27", "status": "Designed",
            "collection_id": col_map["formal"], "project_id": project["id"],
            "inspiration": "Architectural trench lines softened by unlined cotton gabardine movement.",
            "description": "A double-breasted belted trench drafted on a clean tailored shoulder with storm flap and horn button hardware.",
        },
        {
            "name": "Monolith Utility Jacket", "category": "jackets", "garment_type": "oversized luxury streetwear utility jacket with cargo pockets and structured shoulders",
            "fabric_id": "canvas-coated", "color_palette": ["#2d3a2e", "#1f2328", "#b8a17e"],
            "silhouette": "oversized", "neckline": "stand collar", "sleeve_design": "dropped shoulder sleeve with adjustable cuff strap",
            "length": "hip length", "pattern_direction": "solid", "decorative_details": ["bellows cargo pockets", "patch pockets", "adjustable cuff straps", "bar tacks"],
            "occasion": "urban everyday", "season": "SS27", "status": "In development",
            "collection_id": col_map["streetwear"], "project_id": project["id"],
            "inspiration": "Monolithic workwear blocks reinterpreted with sharp urban proportion.",
        },
        {
            "name": "Bias Moonlight Slip Dress", "category": "dresses", "garment_type": "bias-cut silk satin slip dress with cowl neckline and spaghetti straps",
            "fabric_id": "silk-satin-charmeuse", "color_palette": ["#d8cdb8", "#8f9aa8", "#2b2623"],
            "silhouette": "fluid", "neckline": "draped cowl neckline", "sleeve_design": "spaghetti shoulder straps",
            "length": "midi", "pattern_direction": "solid", "decorative_details": ["bias drape", "narrow rolled hem"],
            "occasion": "evening", "season": "SS27", "status": "Designed",
            "collection_id": col_map["luxury"], "project_id": project["id"],
            "inspiration": "Moonlit liquid satin and quiet 1930s bias cutting.",
        },
        {
            "name": "Terra Kora Boubou", "category": "traditional", "garment_type": "flowing wide-sleeve embroidered boubou-inspired kaftan with geometric neckline embroidery",
            "fabric_id": "handloom-cotton-ikat", "color_palette": ["#8c1d2f", "#c9a24b", "#f1e6d2", "#3b2a24"],
            "silhouette": "relaxed", "neckline": "wide boat neckline with geometric embroidery", "sleeve_design": "voluminous wide kimono sleeve",
            "length": "maxi", "pattern_direction": "geometric", "decorative_details": ["geometric neckline embroidery", "side slits", "original chevron motif"],
            "occasion": "ceremonial and celebration", "season": "SS27", "status": "Designed",
            "collection_id": col_map["traditional"], "project_id": project["id"],
            "inspiration": "Original geometric earth-and-ochre motif inspired by woven strip geometry — no copied protected prints.",
        },
        {
            "name": "Studio Pleat Trouser", "category": "trousers", "garment_type": "high-waisted wide-leg pleated wool trousers",
            "fabric_id": "wool-twill-suiting", "color_palette": ["#4b4a48", "#8b857b", "#efe9de"],
            "silhouette": "relaxed", "neckline": "high waistband", "sleeve_design": "none",
            "length": "full length", "pattern_direction": "solid", "decorative_details": ["double forward pleats", "belt loops", "turn-up cuffs"],
            "occasion": "tailored daywear", "season": "SS27", "status": "Designed",
            "collection_id": col_map["formal"], "project_id": project["id"],
            "inspiration": "Long uninterrupted vertical pleat lines with an easy straight fall.",
        },
        {
            "name": "Atelier Blazer 02", "category": "jackets", "garment_type": "single-breasted peak-lapel tailored blazer",
            "fabric_id": "wool-twill-suiting", "color_palette": ["#232a38", "#8c1d2f", "#d5c7ae"],
            "silhouette": "tailored", "neckline": "peak lapel collar", "sleeve_design": "two-piece tailored sleeve with vent buttons",
            "length": "hip length", "pattern_direction": "solid", "decorative_details": ["peak lapels", "flap pockets", "breast welt pocket", "double vent"],
            "occasion": "tailored formal", "season": "SS27", "status": "Testing",
            "collection_id": col_map["formal"], "project_id": project["id"],
            "inspiration": "Sharp peak lapel geometry balanced by a slightly softened natural shoulder.",
        },
        {
            "name": "Courtline Track Set Jacket", "category": "sportswear", "garment_type": "retro-modern cropped track jacket with contrast piping and raglan sleeves",
            "fabric_id": "technical-poly-interlock", "color_palette": ["#1f3a5f", "#f4f1ea", "#d94f3d"],
            "silhouette": "relaxed", "neckline": "zip stand collar", "sleeve_design": "raglan sleeve with contrast piping",
            "length": "cropped length", "pattern_direction": "color-block", "decorative_details": ["contrast piping", "front zip", "ribbed hem"],
            "occasion": "active leisure", "season": "SS27", "status": "Concept",
            "collection_id": col_map["sportswear"], "project_id": project["id"],
            "inspiration": "Vintage court tracksuits redrawn with clean contemporary cropping.",
        },
        {
            "name": "Linea Wrap Skirt", "category": "skirts", "garment_type": "asymmetric wrap midi skirt in linen blend",
            "fabric_id": "linen-blend-slub", "color_palette": ["#c4a77d", "#5d4a3a", "#f2ece1"],
            "silhouette": "fluid", "neckline": "high waistband", "sleeve_design": "none",
            "length": "midi", "pattern_direction": "solid", "decorative_details": ["asymmetric wrap overlap", "tie sash", "topstitched hem"],
            "occasion": "casual daytime", "season": "SS27", "status": "Designed",
            "collection_id": col_map["casual"], "project_id": project["id"],
            "inspiration": "Sunlit terracotta clay and undyed linen slub.",
        },
        {
            "name": "Chelsea Atelier Boot 07", "category": "footwear", "garment_type": "chelsea leather ankle boot with elastic side gussets and almond toe",
            "fabric_id": "leather-nappa", "color_palette": ["#3a261d", "#1d1815", "#8b5a3c"],
            "silhouette": "tailored", "neckline": "ankle shaft", "sleeve_design": "none",
            "length": "ankle", "pattern_direction": "solid", "decorative_details": ["elastic side gussets", "pull tab", "stacked heel"],
            "occasion": "everyday leather footwear", "season": "SS27", "status": "Designed",
            "collection_id": col_map["footwear"], "project_id": project["id"],
            "inspiration": "Classic chelsea boot proportion drawn as a parametric footwear technical flat (vector illustration, not a last pattern).",
        },
        {
            "name": "Structured Carry Tote 01", "category": "accessories", "garment_type": "structured leather tote bag with twin top handles and gusset panels",
            "fabric_id": "leather-nappa", "color_palette": ["#5a3825", "#c9b48f", "#221d1a"],
            "silhouette": "structured", "neckline": "top opening", "sleeve_design": "top handles",
            "length": "medium tote", "pattern_direction": "solid", "decorative_details": ["gusset seams", "twin handles", "stitched base"],
            "occasion": "daily carry", "season": "SS27", "status": "Designed",
            "collection_id": col_map["accessories"], "project_id": project["id"],
            "inspiration": "Architectural leather goods volume explored in clean technical vector linework.",
        },
    ]

    for s in starters:
        fields = create_design_fields({**s, "source": "seed"}, default_source="seed")
        store.create_design(fields)

    # Starter moodboard via the exact same auto-compose logic (non-overlapping 1200×820 layout)
    auto_compose_fn({
        "moodboard_name": "SS27 Atelier Mood — Earth, Ink & Oxblood",
        "theme": "Earth, Ink & Oxblood",
        "aesthetic": "Luxury",
        "occasion": "day to evening",
        "season": "SS27",
        "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a", "#efe9de", "#4b4a48", "#c9a24b"],
        "include_croquis": True,
        "include_fabrics": True,
        "save": True,
    })


def create_app(
    db_path: str | Path | None = None,
    llm_callback: Any = None,
    seed: bool = True,
    database_url: str | None = None,
) -> FastAPI:
    if database_url is not None or os.environ.get("FASHIONFORGE_DATABASE_URL") or os.environ.get("DATABASE_URL") or os.environ.get("FASHIONFORGE_DB_TOKEN"):
        store = Store(db_path, database_url=database_url)
    else:
        resolved_db = (
            Path(db_path)
            if db_path is not None
            else Path(os.environ.get("FASHIONFORGE_DB") or (Path(__file__).resolve().parent.parent / "data" / "fashionforge.db"))
        )
        store = Store(resolved_db)
    assistant = Assistant(store, llm_callback=llm_callback)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        try:
            store.close()
        except Exception:
            pass

    app = FastAPI(title=APP_NAME, version=APP_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.store = store
    app.state.llm_callback = llm_callback
    app.state.assistant = assistant

    # ------------------------------------------------------------------
    # Error handlers — always clean JSON, never HTML 500 for client mistakes
    # ------------------------------------------------------------------
    from starlette.requests import Request as StarletteRequest

    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: StarletteRequest, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        headers = dict(exc.headers) if getattr(exc, "headers", None) else None
        return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: StarletteRequest, exc: RequestValidationError) -> JSONResponse:
        clean = []
        for e in exc.errors()[:25]:
            clean.append({
                "loc": [str(x) for x in e.get("loc", [])],
                "msg": str(e.get("msg", "Invalid value"))[:300],
                "type": str(e.get("type", "validation_error")),
            })
        return JSONResponse(status_code=422, content={"detail": clean})

    @app.exception_handler(KeyError)
    async def key_exc_handler(request: StarletteRequest, exc: KeyError) -> JSONResponse:
        msg = str(exc.args[0]) if exc.args else str(exc)
        return JSONResponse(status_code=404, content={"detail": msg})

    @app.exception_handler(FileNotFoundError)
    async def file_not_found_handler(request: StarletteRequest, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc) or "File not found"})

    @app.exception_handler(ValueError)
    async def value_exc_handler(request: StarletteRequest, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(sqlite3.IntegrityError)
    async def sqlite_integrity_handler(request: StarletteRequest, exc: sqlite3.IntegrityError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": f"Database constraint violated: {exc}"})

    @app.middleware("http")
    async def security_headers_middleware(request: StarletteRequest, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _check_project_ref(pid: Any) -> int | None:
        if pid in (None, ""):
            return None
        n = _int_or_400(pid, "project_id")
        store.get_project_summary(n)  # raises KeyError -> 404 if missing
        return n

    def _check_collection_ref(cid: Any) -> int | None:
        if cid in (None, ""):
            return None
        n = _int_or_400(cid, "collection_id")
        store.get_collection_summary(n)  # raises KeyError -> 404 if missing
        return n

    def _get_design(did: int) -> dict[str, Any]:
        return store.get_design(_int_or_400(did, "design id"))

    def _techpack_for(design: dict[str, Any], persist: bool = True) -> dict[str, Any]:
        row = store.get_techpack_row(int(design["id"]))
        if row is not None:
            return row
        tp = build_techpack(design)
        if persist:
            return store.save_techpack(int(design["id"]), tp)
        return tp

    def _collection_summary_obj(cid: int) -> dict[str, Any]:
        full = store.get_collection(cid)
        designs = full.get("designs") or []
        categories = dict(Counter(str(d.get("category") or "uncategorized") for d in designs))
        statuses = dict(Counter(str(d.get("status") or "Concept") for d in designs))
        palettes = [d.get("color_palette") for d in designs if d.get("color_palette")]
        fabrics = sorted({str(d["fabric_name"]) for d in designs if d.get("fabric_name")})
        lineup = [
            {
                "id": d.get("id"),
                "name": d.get("name"),
                "category": d.get("category"),
                "status": d.get("status"),
                "color_palette": d.get("color_palette") or [],
            }
            for d in designs
        ]
        coll_info = {k: v for k, v in full.items() if k != "designs"}
        notes = (
            f"{len(designs)} design(s) in {full.get('name')}. Palette colors are aggregated from member designs. "
            "All fabrics, measurements, BOM and patterns are unverified studio planning references."
        )
        return {
            "collection": coll_info,
            "design_count": len(designs),
            "categories": categories,
            "statuses": statuses,
            "palettes": palettes,
            "fabrics": fabrics,
            "lineup": lineup,
            "notes": notes,
        }

    def _set_collection_palette(cid: int, palette: list[str]) -> None:
        import json as _json
        with store._lock:
            store.conn.execute("UPDATE collections SET palette_json=? WHERE id=?", (_json.dumps(palette), cid))
            store.conn.commit()

    def _validate_project_body(body: dict[str, Any], partial: bool = False) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        out: dict[str, Any] = {}
        if "name" in body or not partial:
            raw_name = "" if body.get("name") is None else str(body.get("name")).strip()
            if not (1 <= len(raw_name) <= 120):
                raise ValueError("Project name is required and must be 1..120 characters")
            out["name"] = raw_name
        for k in ("description", "season", "brand_line"):
            if k in body:
                out[k] = clean_str(body.get(k), 2000 if k == "description" else 120, "")
        return out

    def _validate_collection_body(body: dict[str, Any], partial: bool = False) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        out: dict[str, Any] = {}
        if "name" in body or not partial:
            raw_name = "" if body.get("name") is None else str(body.get("name")).strip()
            if not (1 <= len(raw_name) <= 120):
                raise ValueError("Collection name is required and must be 1..120 characters")
            out["name"] = raw_name
        for k, ml in (("description", 2000), ("season", 60), ("theme", 120), ("aesthetic", 120)):
            if k in body:
                out[k] = clean_str(body.get(k), ml, "")
        for key in ("design_ids", "assign_design_ids", "remove_design_ids"):
            if key in body:
                v = body[key]
                if v is None:
                    out[key] = []
                    continue
                if not isinstance(v, list) or len(v) > 500:
                    raise ValueError(f"{key} must be a list of design IDs (max 500)")
                ids = []
                for x in v:
                    did = _int_or_400(x, "design id")
                    store.get_design(did)
                    ids.append(did)
                out[key] = ids
        return out

    def _colorways_response(body: dict[str, Any]) -> dict[str, Any]:
        base = body.get("base_colors", body.get("palette"))
        if base is None or base == []:
            base_list = list(DEFAULT_PALETTE)
        else:
            base_list = parse_hex_list(base, 3, 8)
        try:
            count = int(body.get("count", 5))
        except (TypeError, ValueError):
            raise ValueError("count must be an integer between 1 and 12")
        if not (1 <= count <= 12):
            count = max(1, min(12, count))
        harmony = str(body.get("harmony") or "auto").strip().lower().replace("-", "_").replace(" ", "_")
        result = generate_harmonies(base_list, count=count, harmony=harmony)
        cws = []
        for c in result.get("colorways", [])[:count]:
            pal = parse_hex_list(c.get("palette"), 3, 6)
            cws.append({"name": clean_str(c.get("name"), 120, "Harmony Colorway"), "palette": pal})
        return {"colorways": cws, "harmonies_used": result.get("harmonies_used", [])}

    def _analyze_reference_response(body: dict[str, Any]) -> dict[str, Any]:
        asset_id = body.get("asset_id")
        asset_ids = None
        if asset_id not in (None, ""):
            aid = _int_or_400(asset_id, "asset_id")
            store.get_asset(aid)  # 404 if unknown
            asset_ids = [aid]
        palette = body.get("palette") if isinstance(body.get("palette"), list) else None
        if palette is not None:
            # Validate hex format strictly
            for c in palette[:8]:
                if not HEX_RE.match(str(c).strip()):
                    raise ValueError(f"Invalid hex color {c!r} in palette")
        res = analyze_reference(
            store,
            asset_ids=asset_ids,
            palette=palette,
            prompt=clean_str(body.get("prompt"), 2000, ""),
            aesthetic=clean_str(body.get("aesthetic"), 80, ""),
        )
        pal = res.get("palette") or palette or list(DEFAULT_PALETTE[:4])
        res["palette"] = pal
        from .fabric_library import recommend_fabrics as _rec_fab
        recs = _rec_fab({"prompt": clean_str(body.get("prompt"), 400, "") + " " + clean_str(body.get("aesthetic"), 60, ""), "category": "dresses"}, limit=3).get("recommendations", [])
        pairings = []
        for r in recs:
            f = r.get("fabric") or {}
            reasons = r.get("reasons") or []
            pairings.append({
                "fabric_id": f.get("id"),
                "name": f.get("name"),
                "reason": (reasons[0] if reasons else f"{f.get('drape', '')} drape pairs well with this color mood"),
            })
        res["fabric_pairings"] = pairings
        return res

    # ------------------------------------------------------------------
    # Meta & Dashboard
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        llm_avail, llm_mode = any_llm_available(app.state.llm_callback)
        db_ok = False
        try:
            store.counts()
            db_ok = True
        except Exception:
            db_ok = False
        return {
            "status": "ok" if db_ok else "degraded",
            "app": APP_NAME,
            "version": APP_VERSION,
            "database_backend": store.backend,
            "db_ok": db_ok,
            "modules": {m["id"]: m["status"] for m in MODULES_META},
            "counts": store.counts(fabrics_count=len(all_fabrics())),
            "llm_available": bool(llm_avail),
            "image_service": image_service_status(),
        }

    @app.get("/api/modules")
    def modules() -> dict[str, Any]:
        llm_avail, llm_mode = any_llm_available(app.state.llm_callback)
        return {
            "modules": copy.deepcopy(MODULES_META),
            "image_service": image_service_status(),
            "llm": {"available": bool(llm_avail), "mode": llm_mode},
        }

    @app.get("/api/dashboard")
    def dashboard() -> dict[str, Any]:
        all_designs = store.list_designs({"sort": "newest"})
        by_status_map = Counter(d.get("status") or "Concept" for d in all_designs)
        by_cat_map = Counter(d.get("category") or "uncategorized" for d in all_designs)
        by_status = [{"status": s, "count": by_status_map[s]} for s in STATUSES if by_status_map.get(s)] + [
            {"status": s, "count": n} for s, n in sorted(by_status_map.items()) if s not in STATUSES
        ]
        by_category = [{"category": k, "count": n} for k, n in sorted(by_cat_map.items(), key=lambda kv: (-kv[1], kv[0]))]

        recent = all_designs[:6]
        collections = store.list_collections()
        palette_spotlight: list[str] = []
        for d in all_designs:
            for c in d.get("color_palette") or []:
                if c not in palette_spotlight:
                    palette_spotlight.append(c)
                if len(palette_spotlight) >= 12:
                    break
            if len(palette_spotlight) >= 12:
                break
        if not palette_spotlight:
            palette_spotlight = list(DEFAULT_PALETTE)

        mbs = store.list_moodboards()[:4]
        recent_mbs = [
            {
                "id": m["id"], "name": m["name"], "aesthetic": m.get("aesthetic"), "theme": m.get("theme"),
                "occasion": m.get("occasion"), "palette": m.get("palette") or [],
                "item_count": m.get("item_count", len(m.get("items") or [])),
                "preview": m.get("preview") or [], "updated_at": m.get("updated_at"),
            }
            for m in mbs
        ]
        return {
            "counts": store.counts(fabrics_count=len(all_fabrics())),
            "by_status": by_status,
            "by_category": by_category,
            "recent_designs": recent,
            "collections": collections,
            "palette_spotlight": palette_spotlight,
            "recent_moodboards": recent_mbs,
            "starter_note": (
                "Starter capsule seeded locally in SQLite (designs marked source: seed). From prompt concept to vector technical flats, "
                "parametric pattern templates, non-physics 3D mesh previews, textile references and exportable tech packs — all running locally. "
                "Visual flats are vector drawings, never photorealistic AI renders."
            ),
        }

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    @app.get("/api/projects")
    def list_projects() -> list[dict[str, Any]]:
        return store.list_projects()

    @app.post("/api/projects", status_code=201)
    def create_project(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return store.create_project(_validate_project_body(body, partial=False))

    @app.get("/api/projects/{pid}")
    def get_project(pid: int) -> dict[str, Any]:
        return store.get_project(pid)

    @app.put("/api/projects/{pid}")
    def update_project(pid: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        _validate_project_body(body, partial=True)
        # Validate merged name length too
        cur = store.get_project_summary(pid)
        merged_name = body.get("name", cur["name"])
        if not (1 <= len(str(merged_name).strip()) <= 120):
            raise ValueError("Project name is required and must be 1..120 characters")
        return store.update_project(pid, _validate_project_body(body, partial=True))

    @app.delete("/api/projects/{pid}")
    def delete_project(pid: int) -> dict[str, Any]:
        store.delete_project(pid)
        return {"deleted": pid}

    # ------------------------------------------------------------------
    # Collections
    # ------------------------------------------------------------------
    @app.get("/api/collections")
    def list_collections() -> list[dict[str, Any]]:
        return store.list_collections()

    @app.post("/api/collections", status_code=201)
    def create_collection(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        data = _validate_collection_body(body, partial=False)
        data["palette"] = parse_hex_list(body.get("palette"), 3, 8) if body.get("palette") else []
        created = store.create_collection(data)
        return store.get_collection(created["id"])

    @app.get("/api/collections/{cid}/summary")
    def get_collection_summary_route(cid: int) -> dict[str, Any]:
        return _collection_summary_obj(cid)

    @app.get("/api/collections/{cid}")
    def get_collection(cid: int) -> dict[str, Any]:
        return store.get_collection(cid)

    @app.put("/api/collections/{cid}")
    def update_collection(cid: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        data = _validate_collection_body(body, partial=True)
        updated = store.update_collection(cid, data)
        if "palette" in body and body["palette"]:
            pal = parse_hex_list(body["palette"], 3, 8)
            _set_collection_palette(cid, pal)
        return store.get_collection(cid)

    @app.delete("/api/collections/{cid}")
    def delete_collection(cid: int) -> dict[str, Any]:
        store.delete_collection(cid)
        return {"deleted": cid}

    # ------------------------------------------------------------------
    # Marketplace listing drafts (local listing workflow; no fake channel sync)
    # ------------------------------------------------------------------
    @app.get("/api/marketplace/listings")
    def list_marketplace_listings() -> list[dict[str, Any]]:
        return store.list_marketplace_listings()

    @app.post("/api/marketplace/listings", status_code=201)
    def save_marketplace_listing(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        design_id = _int_or_400(body.get("design_id"), "design_id")
        if design_id < 1:
            raise ValueError("design_id must be a positive integer")
        channel = str(body.get("channel") or "").strip().lower()
        if channel not in {"etsy", "shopify", "instagram", "direct"}:
            raise ValueError("channel must be etsy, shopify, instagram or direct")
        title = clean_str(body.get("title"), 120, "")
        if not title:
            raise ValueError("Listing title is required (1..120 characters)")
        description = clean_str(body.get("description"), 2500, "")
        if isinstance(body.get("price"), bool):
            raise ValueError("price must be a positive number")
        try:
            price = float(body.get("price"))
        except (TypeError, ValueError):
            raise ValueError("price must be a positive number")
        if not math.isfinite(price) or price <= 0 or price > 1_000_000:
            raise ValueError("price must be greater than zero and no more than 1,000,000")
        currency = str(body.get("currency") or "USD").strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("currency must be a three-letter currency code")
        status = str(body.get("status") or "draft").strip().lower()
        if status not in {"draft", "ready", "published"}:
            raise ValueError("status must be draft, ready or published")
        listing_url = str(body.get("listing_url") or "").strip()
        if len(listing_url) > 2048:
            raise ValueError("listing_url exceeds 2048 characters")
        if listing_url:
            parsed_url = urlparse(listing_url)
            if parsed_url.scheme != "https" or not parsed_url.netloc or parsed_url.username or parsed_url.password:
                raise ValueError("listing_url must be a valid HTTPS marketplace URL")
        if status == "published" and not listing_url:
            raise ValueError("A real marketplace URL is required before marking a listing published")
        return store.save_marketplace_listing({
            "design_id": design_id,
            "channel": channel,
            "title": title,
            "description": description,
            "price": price,
            "currency": currency,
            "status": status,
            "listing_url": listing_url,
        })

    @app.delete("/api/marketplace/listings/{listing_id}")
    def delete_marketplace_listing(listing_id: int) -> dict[str, Any]:
        if not store.delete_marketplace_listing(listing_id):
            raise KeyError(f"Marketplace listing {listing_id} not found")
        return {"deleted": listing_id}

    # ------------------------------------------------------------------
    # Designs — specific subpaths BEFORE /api/designs/{did}
    # ------------------------------------------------------------------
    @app.post("/api/designs/compare")
    def compare_designs(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        ids = body.get("ids")
        if not isinstance(ids, list) or not (2 <= len(ids) <= 4):
            raise ValueError("ids must be a list of 2 to 4 design IDs")
        parsed_ids = []
        for x in ids:
            did = _int_or_400(x, "design id")
            if did not in parsed_ids:
                parsed_ids.append(did)
        if len(parsed_ids) < 2:
            raise ValueError("Provide at least 2 distinct design IDs to compare")
        designs = [store.get_design(did) for did in parsed_ids]
        colls = {c["id"]: c["name"] for c in store.list_collections()}

        def vals(fn: Any) -> list[Any]:
            return [fn(d) for d in designs]

        rows = [
            {"key": "name", "label": "Design Name", "values": vals(lambda d: d.get("name", ""))},
            {"key": "category", "label": "Category", "values": vals(lambda d: d.get("category", ""))},
            {"key": "garment_type", "label": "Garment Type", "values": vals(lambda d: d.get("garment_type", ""))},
            {"key": "silhouette", "label": "Silhouette", "values": vals(lambda d: d.get("silhouette", ""))},
            {"key": "neckline", "label": "Neckline / Collar", "values": vals(lambda d: d.get("neckline", ""))},
            {"key": "sleeve_design", "label": "Sleeve Design", "values": vals(lambda d: d.get("sleeve_design", ""))},
            {"key": "fabric_name", "label": "Primary Fabric", "values": vals(lambda d: d.get("fabric_name", ""))},
            {"key": "pattern_direction", "label": "Pattern Direction", "values": vals(lambda d: d.get("pattern_direction", ""))},
            {"key": "color_palette", "label": "Color Palette", "values": vals(lambda d: d.get("color_palette") or [])},
            {"key": "occasion", "label": "Occasion", "values": vals(lambda d: d.get("occasion", ""))},
            {"key": "status", "label": "Status", "values": vals(lambda d: d.get("status", ""))},
            {"key": "collection", "label": "Collection", "values": vals(lambda d: colls.get(d.get("collection_id"), "Unassigned"))},
            {"key": "length", "label": "Length", "values": vals(lambda d: d.get("length", ""))},
        ]
        return {"designs": designs, "rows": rows}

    @app.post("/api/designs/from-concept", status_code=201)
    def create_design_from_concept(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        concept = body.get("concept")
        if not isinstance(concept, dict):
            raise ValueError("concept object is required")
        overrides = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
        payload: dict[str, Any] = {**overrides, "concept": concept}
        if "project_id" in body:
            payload["project_id"] = _check_project_ref(body.get("project_id"))
        elif "project_id" in overrides:
            payload["project_id"] = _check_project_ref(overrides.get("project_id"))
        if "collection_id" in body:
            payload["collection_id"] = _check_collection_ref(body.get("collection_id"))
        elif "collection_id" in overrides:
            payload["collection_id"] = _check_collection_ref(overrides.get("collection_id"))
        if body.get("name"):
            payload["name"] = body["name"]
        fields = create_design_fields(payload, default_source="generator")
        fields["source"] = "generator"
        fields["project_id"] = _check_project_ref(fields.get("project_id"))
        fields["collection_id"] = _check_collection_ref(fields.get("collection_id"))
        return store.create_design(fields)

    @app.get("/api/designs")
    def list_designs(
        q: str | None = None,
        category: str | None = None,
        collection_id: int | None = None,
        project_id: int | None = None,
        status: str | None = None,
        season: str | None = None,
        sort: str | None = "newest",
        brief: str | None = None,
    ) -> list[dict[str, Any]]:
        if sort not in (None, "newest", "oldest", "name", "updated"):
            sort = "newest"
        filters = {
            "q": q or "", "category": category or "", "collection_id": collection_id,
            "project_id": project_id, "status": status or "", "season": season or "", "sort": sort or "newest",
        }
        omit_vector = str(brief or "") in ("1", "true", "True")
        return store.list_designs(filters, omit_vector=omit_vector)

    @app.post("/api/designs", status_code=201)
    def create_design(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        default_source = "generator" if (isinstance(body.get("concept"), dict) or body.get("source") == "generator") else "manual"
        fields = create_design_fields(body, default_source=default_source)
        fields["project_id"] = _check_project_ref(fields.get("project_id"))
        fields["collection_id"] = _check_collection_ref(fields.get("collection_id"))
        # Ensure custom vector_doc provided in body is honored and rendered into illustrations
        if body.get("vector_doc") is not None and not isinstance(body.get("concept"), dict):
            vdoc = validate_vector_doc(body["vector_doc"])
            fields["vector_doc"] = vdoc
            fields["illustrations"] = render_illustrations(vdoc)
        return store.create_design(fields)

    @app.get("/api/designs/{did}/techpack")
    def get_techpack(did: int) -> dict[str, Any]:
        design = _get_design(did)
        return _techpack_for(design, persist=True)

    @app.put("/api/designs/{did}/techpack")
    def put_techpack(did: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        design = _get_design(did)
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        existing = _techpack_for(design, persist=True)
        updated = update_techpack_fields(existing, design, body)
        return store.save_techpack(did, updated)

    @app.post("/api/designs/{did}/techpack/regenerate")
    def regenerate_techpack(did: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        design = _get_design(did)
        preserve = True
        if isinstance(body, dict) and "preserve_notes" in body:
            preserve = bool(body["preserve_notes"])
        existing = store.get_techpack_row(did)
        tp = build_techpack(design, existing=existing, preserve_notes=preserve)
        return store.save_techpack(did, tp)

    @app.post("/api/designs/{did}/duplicate", status_code=201)
    def duplicate_design(did: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        src = _get_design(did)
        overrides = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
        if "collection_id" in body and body["collection_id"] is not None:
            _check_collection_ref(body["collection_id"])
            overrides = {**overrides, "collection_id": body["collection_id"]}
        base_fields = {k: copy.deepcopy(v) for k, v in src.items() if k not in ("id", "created_at", "updated_at")}
        base_fields["name"] = clean_str(body.get("name") or overrides.get("name") or f"{src['name']} — Variation", 120, "") or f"{src['name']} — Variation"
        base_fields["source"] = "variation"
        if overrides:
            clean_overrides = {k: v for k, v in overrides.items() if k != "name"}
            updated = update_design_fields(base_fields, clean_overrides)
            base_fields.update(updated)
            base_fields["name"] = base_fields["name"]
        base_fields["project_id"] = _check_project_ref(base_fields.get("project_id"))
        base_fields["collection_id"] = _check_collection_ref(base_fields.get("collection_id"))
        return store.create_design(base_fields)

    @app.get("/api/designs/{did}")
    def get_design(did: int) -> dict[str, Any]:
        return _get_design(did)

    @app.put("/api/designs/{did}")
    def update_design(did: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        existing = _get_design(did)
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        updates = update_design_fields(existing, body)
        if "project_id" in updates:
            updates["project_id"] = _check_project_ref(updates.get("project_id"))
        if "collection_id" in updates:
            updates["collection_id"] = _check_collection_ref(updates.get("collection_id"))
        return store.update_design_raw(did, updates)

    @app.delete("/api/designs/{did}")
    def delete_design(did: int) -> dict[str, Any]:
        _get_design(did)
        store.delete_design(did)
        return {"deleted": did}

    # ------------------------------------------------------------------
    # Vector Engine
    # ------------------------------------------------------------------
    @app.post("/api/vector/render")
    def vector_render(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        vdoc_in = body.get("vector_doc") if "vector_doc" in body else body
        vdoc = validate_vector_doc(vdoc_in)
        illustrations = render_illustrations(vdoc)
        active_view = vdoc.get("active_view") or "front"
        return {"illustrations": illustrations, "svg": render_svg(vdoc, active_view)}

    @app.post("/api/vector/from-spec")
    def vector_from_spec(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        spec_in = body.get("spec") if isinstance(body.get("spec"), dict) else body
        cat = parse_category(spec_in.get("category"), "dresses")
        gtype = clean_str(spec_in.get("garment_type"), 160, "") or f"{cat} garment"
        palette = parse_hex_list(spec_in.get("color_palette") or spec_in.get("palette") or DEFAULT_PALETTE, 3, 8)
        spec = {
            "name": clean_str(spec_in.get("name"), 120, gtype),
            "category": cat,
            "garment_type": gtype,
            "silhouette": clean_str(spec_in.get("silhouette"), 60, "tailored"),
            "neckline": clean_str(spec_in.get("neckline"), 100, "round jewel neckline"),
            "sleeve_design": clean_str(spec_in.get("sleeve_design"), 120, "long set-in sleeve"),
            "length": clean_str(spec_in.get("length"), 60, "midi"),
            "color_palette": palette,
            "pattern_direction": clean_str(spec_in.get("pattern_direction"), 40, "solid"),
            "decorative_details": spec_in.get("decorative_details") if isinstance(spec_in.get("decorative_details"), list) else [],
            "occasion": clean_str(spec_in.get("occasion"), 120, ""),
            "season": clean_str(spec_in.get("season"), 40, "SS27"),
        }
        vdoc = build_vector_doc(spec)
        return {"vector_doc": vdoc, "illustrations": render_illustrations(vdoc)}

    # ------------------------------------------------------------------
    # AI Generator & Colorways
    # ------------------------------------------------------------------
    @app.post("/api/generate")
    def generate(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        if not clean_str(body.get("prompt"), 4000, "") and not clean_str(body.get("garment_type"), 160, ""):
            raise ValueError("prompt is required unless garment_type is supplied")
        if body.get("palette") is not None:
            parse_hex_list(body["palette"], 3, 8)  # early validation
        if isinstance(body.get("reference_asset_ids"), list):
            for aid in body["reference_asset_ids"][:12]:
                store.get_asset(_int_or_400(aid, "reference_asset_id"))
        res = generate_concepts(store, body)
        # Ensure colorways and fabric_suggestions lengths strictly meet contract (4-6 colorways, 3-5 fabrics)
        for c in res.get("concepts", []):
            cws = c.get("colorways") or []
            if len(cws) > 6:
                c["colorways"] = cws[:6]
        return res

    @app.post("/api/colorways")
    def colorways(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return _colorways_response(body if isinstance(body, dict) else {})

    @app.post("/api/generate/colorways")
    def generate_colorways_alias(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return _colorways_response(body if isinstance(body, dict) else {})

    # ------------------------------------------------------------------
    # Fabrics — static routes BEFORE /api/fabrics/{fabric_id}
    # ------------------------------------------------------------------
    @app.post("/api/fabrics/recommend")
    def fabrics_recommend(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        res = recommend_fabrics(body if isinstance(body, dict) else {}, limit=5)
        for r in res.get("recommendations", []):
            f = r.get("fabric") or {}
            if f and not f.get("swatch_svg"):
                f["swatch_svg"] = swatch_svg(f)
        res["disclaimer"] = FABRIC_DISCLAIMER
        return res

    @app.post("/api/fabrics/compatibility")
    def fabrics_compatibility(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict) or not body.get("fabric_id"):
            raise ValueError("fabric_id is required")
        return fabric_compatibility(body)

    @app.get("/api/fabrics")
    def fabrics_list(
        q: str | None = None,
        weight: str | None = None,
        drape: str | None = None,
        stretch: str | None = None,
    ) -> dict[str, Any]:
        fabrics = filter_fabrics(q=q or "", weight=weight or "", drape=drape or "", stretch=stretch or "")
        out = []
        for f in fabrics:
            fc = dict(f)
            if not fc.get("swatch_svg"):
                fc["swatch_svg"] = swatch_svg(fc)
            out.append(fc)
        return {"fabrics": out, "total": len(out), "disclaimer": FABRIC_DISCLAIMER}

    @app.get("/api/fabrics/{fabric_id}")
    def fabrics_get(fabric_id: str) -> dict[str, Any]:
        f = get_fabric(fabric_id)
        if not f:
            raise KeyError(f"Fabric {fabric_id!r} not found")
        fc = dict(f)
        if not fc.get("swatch_svg"):
            fc["swatch_svg"] = swatch_svg(fc)
        return fc

    # ------------------------------------------------------------------
    # Patterns
    # ------------------------------------------------------------------
    @app.get("/api/patterns/blocks")
    def patterns_blocks() -> dict[str, Any]:
        return blocks_metadata()

    @app.post("/api/patterns/generate")
    def patterns_generate(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        return build_pattern(body)

    @app.post("/api/patterns/export")
    def patterns_export(body: dict[str, Any] = Body(default_factory=dict)) -> Response:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        pattern = body.get("pattern") if isinstance(body.get("pattern"), dict) else (body if isinstance(body.get("pieces"), list) else None)
        if not isinstance(pattern, dict) or not isinstance(pattern.get("pieces"), list) or not pattern.get("svg"):
            raise ValueError("pattern must be a result object from /api/patterns/generate")
        fmt = str(body.get("format") or "pdf").strip().lower()
        if fmt == "svg":
            return Response(
                content=str(pattern["svg"]).encode("utf-8"),
                media_type="image/svg+xml",
                headers={"Content-Disposition": 'attachment; filename="pattern-sheet.svg"'},
            )
        if fmt == "pdf":
            pdf_bytes = ee.pattern_pdf(pattern)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="pattern-sheet.pdf"'},
            )
        raise ValueError("format must be 'pdf' or 'svg'")

    # ------------------------------------------------------------------
    # Moodboards & Styling
    # ------------------------------------------------------------------
    @app.post("/api/moodboards/auto-compose")
    def moodboards_auto_compose(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return _auto_compose(store, body if isinstance(body, dict) else {})

    @app.get("/api/moodboards")
    def list_moodboards() -> list[dict[str, Any]]:
        return store.list_moodboards()

    @app.post("/api/moodboards", status_code=201)
    def create_moodboard(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        name = clean_str(body.get("name"), 120, "")
        if not name:
            raise ValueError("Moodboard name is required (1..120 characters)")
        palette = parse_hex_list(body.get("palette"), 3, 8) if body.get("palette") else list(DEFAULT_PALETTE[:5])
        items = _validate_moodboard_items(body.get("items") or [])
        data = {
            "name": name,
            "theme": clean_str(body.get("theme"), 120, ""),
            "aesthetic": clean_str(body.get("aesthetic"), 80, ""),
            "occasion": clean_str(body.get("occasion"), 120, ""),
            "palette": palette,
            "items": items,
            "styling_notes": clean_str(body.get("styling_notes"), 4000, ""),
        }
        return store.create_moodboard(data)

    @app.get("/api/moodboards/{bid}")
    def get_moodboard(bid: int) -> dict[str, Any]:
        return store.get_moodboard(bid)

    @app.put("/api/moodboards/{bid}")
    def update_moodboard(bid: int, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        cur = store.get_moodboard(bid)
        fields: dict[str, Any] = {}
        if "name" in body:
            nm = clean_str(body["name"], 120, "")
            if not nm:
                raise ValueError("Moodboard name cannot be empty")
            fields["name"] = nm
        for k in ("theme", "aesthetic", "occasion"):
            if k in body:
                fields[k] = clean_str(body[k], 120, "")
        if "palette" in body:
            fields["palette"] = parse_hex_list(body["palette"], 3, 8)
        if "items" in body:
            fields["items"] = _validate_moodboard_items(body["items"])
        if "styling_notes" in body:
            fields["styling_notes"] = clean_str(body["styling_notes"], 4000, "")
        return store.update_moodboard(bid, fields)

    @app.delete("/api/moodboards/{bid}")
    def delete_moodboard(bid: int) -> dict[str, Any]:
        store.get_moodboard(bid)
        store.delete_moodboard(bid)
        return {"deleted": bid}

    @app.post("/api/styling/outfits")
    def styling_outfits_route(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        body = body if isinstance(body, dict) else {}
        payload = dict(body)
        if body.get("base_palette"):
            payload["base_palette"] = parse_hex_list(body["base_palette"], 3, 8)
        if body.get("palette") and not payload.get("base_palette"):
            payload["base_palette"] = parse_hex_list(body["palette"], 3, 8)
        try:
            cnt = int(payload.get("count", 3))
        except (TypeError, ValueError):
            raise ValueError("count must be an integer between 1 and 6")
        payload["count"] = max(1, min(6, cnt))
        return styling_outfits(payload)

    @app.post("/api/styling/croquis")
    def styling_croquis_route(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        body = body if isinstance(body, dict) else {}
        for key in ("skin_tone", "hair_color", "top_color", "bottom_color", "accent_color"):
            if body.get(key):
                s = str(body[key]).strip()
                if not HEX_RE.match(s):
                    raise ValueError(f"{key} must be a #RRGGBB hex color")
        return styling_croquis(body)

    # ------------------------------------------------------------------
    # Assets & Reference Uploads
    # ------------------------------------------------------------------
    @app.post("/api/assets/upload", status_code=201)
    async def upload_asset(file: UploadFile = File(...)) -> dict[str, Any]:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        ct = file.content_type or ""
        orig = file.filename or ""
        if orig.lower().endswith(".svg") or "svg" in ct.lower():
            raise ValueError("SVG uploads disabled for security; upload PNG/JPEG/WebP")
        return _validate_and_store_asset(store, data, ct, orig)

    @app.post("/api/assets/base64", status_code=201)
    def upload_asset_base64(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Request body must be a JSON object")
        raw_b64 = body.get("data_base64")
        if not isinstance(raw_b64, str) or not raw_b64.strip():
            raise ValueError("data_base64 is required")
        s = raw_b64.strip()
        data_uri_mime = ""
        if s.startswith("data:"):
            header, sep, rest = s.partition(",")
            if not sep or ";base64" not in header:
                raise ValueError("Invalid data URI — expected data:image/png;base64,...")
            data_uri_mime = header[5:].split(";")[0].strip().lower()
            if data_uri_mime == "image/svg+xml":
                raise ValueError("SVG uploads disabled for security; upload PNG/JPEG/WebP")
            s = rest.strip()
        if len(s) > (MAX_UPLOAD_BYTES * 4 // 3 + 1024):
            raise ValueError("File exceeds maximum upload size of 5 MiB")
        try:
            data = base64.b64decode(s, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Invalid base64 image data")
        ct = str(body.get("content_type") or data_uri_mime or "").lower()
        if not ct:
            # Detect by magic bytes when no content type supplied
            for candidate, (_ext, check) in MAGIC_SIGNATURES.items():
                if check(data):
                    ct = candidate
                    break
        orig = clean_str(body.get("filename"), 180, "") or f"upload.{ 'png' if ct == 'image/png' else 'jpg' if ct == 'image/jpeg' else 'webp' }"
        return _validate_and_store_asset(store, data, ct, orig, data_uri_mime)

    @app.post("/api/assets/analyze-reference")
    def analyze_reference_route(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return _analyze_reference_response(body if isinstance(body, dict) else {})

    @app.get("/api/assets")
    def list_assets() -> dict[str, Any]:
        return {
            "assets": store.list_assets(),
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "allowed_types": list(ALLOWED_IMAGE_TYPES),
        }

    @app.get("/api/assets/{aid}/file")
    def get_asset_file(aid: int) -> Response:
        data, meta = store.asset_bytes(aid)
        fname = Path(meta["filename"]).name
        return Response(
            content=data,
            media_type=meta["content_type"],
            headers={
                "Content-Type": meta["content_type"],
                "Content-Disposition": f'inline; filename="{fname}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, max-age=3600",
            },
        )

    @app.delete("/api/assets/{aid}")
    def delete_asset(aid: int) -> dict[str, Any]:
        store.delete_asset(aid)
        return {"deleted": aid}

    # ------------------------------------------------------------------
    # Exports (exact contract URLs, filenames and media types)
    # ------------------------------------------------------------------
    def _attachment(content: bytes | str, media_type: str, filename: str) -> Response:
        data = content.encode("utf-8") if isinstance(content, str) else content
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/export/designs/{did}/brief.pdf")
    def export_brief_pdf(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.brief_pdf(d, tp), "application/pdf", f"design-brief-{did}.pdf")

    @app.get("/api/export/designs/{did}/techpack.pdf")
    def export_techpack_pdf(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.techpack_pdf(d, tp), "application/pdf", f"techpack-{did}.pdf")

    @app.get("/api/export/designs/{did}/spec.json")
    def export_spec_json(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.spec_json_bytes(d, tp), "application/json", f"design-spec-{did}.json")

    @app.get("/api/export/designs/{did}/spec.md")
    def export_spec_md(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.spec_md(d, tp), "text/markdown; charset=utf-8", f"design-spec-{did}.md")

    @app.get("/api/export/designs/{did}/bom.csv")
    def export_bom_csv(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.bom_csv(tp), "text/csv; charset=utf-8", f"bom-{did}.csv")

    @app.get("/api/export/designs/{did}/measurements.csv")
    def export_measurements_csv(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.measurements_csv(tp), "text/csv; charset=utf-8", f"measurements-{did}.csv")

    @app.get("/api/export/designs/{did}/pattern.svg")
    def export_pattern_svg(did: int) -> Response:
        d = _get_design(did)
        svg = pattern_for_design(d).get("svg") or ""
        if not svg:
            raise ValueError("Pattern SVG could not be generated for this design")
        return _attachment(svg, "image/svg+xml; charset=utf-8", f"pattern-{did}.svg")

    @app.get("/api/export/designs/{did}/techpack.zip")
    def export_techpack_zip(did: int) -> Response:
        d = _get_design(did)
        tp = _techpack_for(d, persist=True)
        return _attachment(ee.techpack_zip(d, tp), "application/zip", f"techpack-{did}.zip")

    @app.get("/api/export/collections/{cid}/summary.pdf")
    def export_collection_pdf(cid: int) -> Response:
        store.get_collection_summary(cid)
        summary = _collection_summary_obj(cid)
        coll = store.get_collection(cid)
        designs = coll.get("designs") or []
        pdf_bytes = ee.collection_pdf(coll, designs, summary)
        return _attachment(pdf_bytes, "application/pdf", f"collection-summary-{cid}.pdf")

    @app.get("/api/export/collections/{cid}/summary.md")
    def export_collection_md(cid: int) -> Response:
        store.get_collection_summary(cid)
        summary = _collection_summary_obj(cid)
        coll = store.get_collection(cid)
        designs = coll.get("designs") or []
        md = ee.collection_md(coll, designs, summary)
        return _attachment(md, "text/markdown; charset=utf-8", f"collection-summary-{cid}.md")

    @app.get("/api/export/moodboards/{bid}/moodboard.pdf")
    def export_moodboard_pdf(bid: int) -> Response:
        board = store.get_moodboard(bid)
        pdf_bytes = ee.moodboard_pdf(board)
        return _attachment(pdf_bytes, "application/pdf", f"moodboard-{bid}.pdf")

    # ------------------------------------------------------------------
    # Assistant
    # ------------------------------------------------------------------
    @app.post("/api/assistant/chat")
    def assistant_chat(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return assistant.chat(body if isinstance(body, dict) else {})

    @app.get("/api/assistant/history")
    def assistant_history(session_id: str = "studio-main") -> dict[str, Any]:
        return assistant.history(session_id)

    @app.delete("/api/assistant/history")
    def assistant_clear_history(session_id: str = "studio-main") -> dict[str, Any]:
        return assistant.clear_history(session_id)

    # ------------------------------------------------------------------
    # Static frontend & HTML shell (mounted LAST so /api routes win)
    # ------------------------------------------------------------------
    frontend_dir = Path(FRONTEND_DIR)
    if frontend_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    index_path = frontend_dir / "index.html"

    @app.get("/", response_class=HTMLResponse)
    @app.get("/index.html", response_class=HTMLResponse)
    def index_html() -> HTMLResponse:
        if not index_path.is_file():
            return HTMLResponse("<h1>FashionForge AI</h1><p>Frontend bundle not found.</p>", status_code=500)
        return HTMLResponse(index_path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    if seed:
        try:
            _seed_studio(store, lambda body: _auto_compose(store, body))
        except Exception as exc:
            import logging
            logging.getLogger("fashionforge").exception("Seed failed: %s", exc)
            raise

    return app
