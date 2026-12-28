"""Design spec normalization, validation, and vector synchronization."""

from __future__ import annotations

import re
from typing import Any

from .color_utils import normalize_hex, normalize_palette
from .config import CATEGORIES, CATEGORY_ALIASES, DEFAULT_PALETTE, normalize_category, normalize_status
from .fabric_library import all_fabrics, get_fabric
from .pattern_engine import build_pattern
from .vector_engine import build_vector_doc, recolor_vector_doc, render_illustrations, render_svg, validate_vector_doc

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

DEFAULT_MEASUREMENTS = {
    "bust": 92, "waist": 74, "hip": 98, "sleeve_length": 58,
    "skirt_length": 65, "shoulder_width": 39, "back_length": 40,
}

SPEC_KEYS = (
    "category", "garment_type", "silhouette", "neckline", "sleeve_design", "length",
    "fabric_id", "fabric_name", "color_palette", "pattern_direction", "decorative_details",
    "occasion", "season", "style_tags", "measurements", "description", "inspiration",
    "project_id", "collection_id", "seam_allowance_mm", "status", "tech_notes",
    "production_notes", "source", "materials", "estimated_cost", "currency", "name",
)


def parse_hex_list(values: Any, min_n: int = 3, max_n: int = 8, fill_from: list[str] | None = None) -> list[str]:
    """Validate a list of #RRGGBB strings -> lowercase hex; pad/truncate to [min_n, max_n]."""
    out: list[str] = []
    if isinstance(values, list):
        for v in values:
            s = str(v or "").strip()
            if not HEX_RE.match(s):
                raise ValueError(f"Invalid hex color {v!r}; expected #RRGGBB")
            if s.lower() not in out:
                out.append(s.lower())
            if len(out) >= max_n:
                break
    fallback = list(fill_from or DEFAULT_PALETTE)
    idx = 0
    while len(out) < min_n:
        out.append(normalize_hex(fallback[idx % len(fallback)], DEFAULT_PALETTE[idx % 3]).lower())
        idx += 1
    return out[:max_n]


def parse_category(value: Any, default: str = "dresses") -> str:
    if value is None or str(value).strip() == "":
        return default
    key = str(value).strip().lower()
    if key in CATEGORIES:
        return key
    if key in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[key]
    raise ValueError(f"Invalid category {value!r}; expected one of: {', '.join(CATEGORIES)}")


def parse_optional_id(value: Any, field: str = "id") -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer or null")
    try:
        iv = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an integer or null")
    if iv <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return iv


def clean_str(value: Any, max_len: int = 4000, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        raise ValueError("Expected a text value")
    s = str(value).strip()
    if len(s) > max_len:
        s = s[:max_len]
    return s


def clean_str_list(value: Any, max_items: int = 30, max_len: int = 240) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in re.split(r"[,;\n]", value) if p.strip()]
        return [clean_str(p, max_len) for p in parts[:max_items]]
    if not isinstance(value, list):
        raise ValueError("Expected a list of strings")
    out = []
    for item in value[:max_items]:
        if item is None:
            continue
        s = clean_str(item, max_len)
        if s:
            out.append(s)
    return out


def clean_measurements(value: Any, base: dict[str, Any] | None = None) -> dict[str, float]:
    m = dict(DEFAULT_MEASUREMENTS)
    if base:
        for k, v in base.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                m[k] = round(float(v), 2)
    if value is not None:
        if not isinstance(value, dict):
            raise ValueError("measurements must be an object of cm numbers")
        for k, v in value.items():
            key = clean_str(k, 40)
            if not key or not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            fv = float(v)
            if not (10.0 <= fv <= 300.0):
                raise ValueError(f"Measurement {key}={fv} cm out of sane bounds (10..300)")
            m[key] = round(fv, 2)
    return m


def default_materials(fabric_name: str, category: str, details: list[str]) -> list[dict[str, Any]]:
    lower = (fabric_name or "").lower()
    unit_qty = 2.4
    if category in ("trousers", "skirts"):
        unit_qty = 1.8
    elif category in ("dresses", "traditional"):
        unit_qty = 2.8
    elif category == "outerwear":
        unit_qty = 3.0
    elif category in ("footwear", "accessories"):
        unit_qty = 1.0
    materials = [
        {
            "name": "Main fabric",
            "material": fabric_name or "Main shell fabric (to be specified)",
            "qty": unit_qty,
            "unit": "m" if category not in ("footwear", "accessories") else "m (est.)",
            "notes": "Planning estimate only — confirm consumption with marker",
        }
    ]
    if category in ("jackets", "outerwear", "suits", "skirts", "dresses"):
        materials.append({
            "name": "Lining", "material": "Viscose or cupro twill lining (estimate)", "qty": 1.4, "unit": "m",
            "notes": "Confirm breathability & drape pairing",
        })
    materials.append({
        "name": "Interfacing", "material": "Fusible woven interfacing (weight TBC)", "qty": 0.6, "unit": "m",
        "notes": "Test fusing compatibility on fabric scrap",
    })
    if any("button" in d.lower() or "blazer" in lower for d in details) or category in ("jackets", "outerwear", "shirts", "suits"):
        materials.append({
            "name": "Buttons", "material": "Horn-effect or corozo buttons (unverified)", "qty": 6, "unit": "pc",
            "notes": "Confirm size and quantity on sample",
        })
    return materials


def fabric_defaults(spec: dict[str, Any]) -> tuple[str | None, str]:
    fid = spec.get("fabric_id")
    fname = clean_str(spec.get("fabric_name"), 160, "")
    if fid:
        f = get_fabric(str(fid))
        if f:
            return f["id"], fname or f["name"]
        raise ValueError(f"Unknown fabric_id {fid!r}")
    if fname:
        for f in all_fabrics():
            if f["name"].lower() == fname.lower():
                return f["id"], f["name"]
        return None, fname
    # Choose a sensible default from library by category
    cat = spec.get("category", "dresses")
    prefer = {
        "dresses": "silk-satin-charmeuse", "skirts": "linen-blend-slub",
        "trousers": "wool-twill-suiting", "jackets": "wool-twill-suiting",
        "outerwear": "cotton-gabardine", "sportswear": "technical-poly-interlock",
        "streetwear": "heavyweight-cotton-jersey", "traditional": "handloom-cotton-ikat",
        "footwear": "leather-nappa", "accessories": "leather-nappa",
    }.get(cat)
    fab = get_fabric(prefer) if prefer else (all_fabrics()[0] if all_fabrics() else None)
    if fab:
        return fab["id"], fname or fab["name"]
    return None, fname or "Cotton Gabardine (reference)"


def build_illustrations(vdoc: dict[str, Any]) -> dict[str, str]:
    ill = render_illustrations(vdoc)
    return {"front": ill.get("front", ""), "back": ill.get("back", ""), "side": ill.get("side", "")}


def create_design_fields(payload: dict[str, Any], default_source: str = "manual") -> dict[str, Any]:
    """Build a full design record dict from a flat/nested POST payload."""
    spec_in = payload.get("spec") if isinstance(payload.get("spec"), dict) else {}
    merged: dict[str, Any] = {}
    for k in SPEC_KEYS:
        if k in spec_in:
            merged[k] = spec_in[k]
    for k in SPEC_KEYS:
        if k in payload:
            merged[k] = payload[k]

    concept = payload.get("concept") if isinstance(payload.get("concept"), dict) else None
    if concept:
        cspec = concept.get("spec") if isinstance(concept.get("spec"), dict) else {}
        for k in SPEC_KEYS:
            if k in cspec and k not in payload and k not in spec_in:
                merged[k] = cspec[k]
        if not merged.get("name"):
            merged["name"] = concept.get("concept_name") or concept.get("name")
        if not merged.get("description"):
            merged["description"] = concept.get("rationale", "")
        if not merged.get("tech_notes") and concept.get("construction_notes"):
            merged["tech_notes"] = "\n".join(str(x) for x in concept["construction_notes"][:12])

    category = parse_category(merged.get("category"), "dresses")
    gtype = clean_str(merged.get("garment_type"), 160, "") or clean_str(payload.get("concept_name"), 160, "") or "tailored studio garment"
    raw_name = str(merged.get("name") or payload.get("concept_name") or merged.get("garment_type") or "").strip()
    if len(raw_name) > 120:
        raise ValueError("name must be 1..120 characters")
    name = clean_str(raw_name, 120, "")
    if not name:
        raise ValueError("name is required (or supply garment_type / concept_name to derive one)")

    status = normalize_status(merged.get("status"), "Concept")
    palette = parse_hex_list(merged.get("color_palette") or merged.get("palette") or DEFAULT_PALETTE, 3, 8)
    details = clean_str_list(merged.get("decorative_details"), 30, 160)
    tags = clean_str_list(merged.get("style_tags"), 24, 60) or [category, clean_str(merged.get("silhouette"), 40, "tailored")]

    spec_for_vec = {
        "name": name,
        "category": category,
        "garment_type": gtype,
        "silhouette": clean_str(merged.get("silhouette"), 60, "tailored"),
        "neckline": clean_str(merged.get("neckline"), 100, "round jewel"),
        "sleeve_design": clean_str(merged.get("sleeve_design"), 120, "long set-in sleeve"),
        "length": clean_str(merged.get("length"), 60, "midi"),
        "color_palette": palette,
        "pattern_direction": clean_str(merged.get("pattern_direction"), 40, "solid"),
        "decorative_details": details,
        "occasion": clean_str(merged.get("occasion"), 120, ""),
        "season": clean_str(merged.get("season"), 40, "SS27"),
        "aesthetic": clean_str(payload.get("aesthetic") or (concept or {}).get("spec", {}).get("aesthetic") if isinstance((concept or {}).get("spec"), dict) else payload.get("aesthetic"), 80, ""),
    }

    vdoc_in = payload.get("vector_doc") or (concept or {}).get("vector_doc")
    if vdoc_in is not None:
        vdoc = validate_vector_doc(vdoc_in)
    else:
        vdoc = build_vector_doc(spec_for_vec)
    illustrations = payload.get("illustrations")
    if vdoc_in is not None or not isinstance(illustrations, dict) or not illustrations.get("front"):
        illustrations = build_illustrations(vdoc)

    fid, fname = fabric_defaults({**merged, "category": category})
    measurements = clean_measurements(merged.get("measurements") or (concept.get("spec", {}).get("measurements") if isinstance((concept or {}).get("spec"), dict) else None))
    seam = merged.get("seam_allowance_mm", 10.0)
    try:
        seam_f = float(seam)
    except (TypeError, ValueError):
        raise ValueError("seam_allowance_mm must be a number")
    if not (0.0 <= seam_f <= 40.0):
        raise ValueError("seam_allowance_mm must be between 0 and 40")

    est_cost = merged.get("estimated_cost")
    if est_cost is not None:
        try:
            est_cost = float(est_cost)
        except (TypeError, ValueError):
            raise ValueError("estimated_cost must be a number or null")
        if est_cost < 0:
            raise ValueError("estimated_cost cannot be negative")

    source = clean_str(merged.get("source") or default_source, 30, default_source)
    if source not in ("seed", "generator", "manual", "variation"):
        source = default_source if default_source in ("seed", "generator", "manual", "variation") else "manual"

    return {
        "project_id": parse_optional_id(merged.get("project_id"), "project_id"),
        "collection_id": parse_optional_id(merged.get("collection_id"), "collection_id"),
        "name": name,
        "category": category,
        "garment_type": gtype,
        "status": status,
        "description": clean_str(merged.get("description"), 6000, ""),
        "inspiration": clean_str(merged.get("inspiration"), 3000, ""),
        "fabric_id": fid,
        "fabric_name": fname,
        "color_palette": palette,
        "pattern_direction": clean_str(merged.get("pattern_direction"), 40, "solid"),
        "sleeve_design": spec_for_vec["sleeve_design"],
        "neckline": spec_for_vec["neckline"],
        "silhouette": spec_for_vec["silhouette"],
        "length": spec_for_vec["length"],
        "decorative_details": details,
        "occasion": spec_for_vec["occasion"],
        "season": spec_for_vec["season"] or "SS27",
        "style_tags": tags,
        "measurements": measurements,
        "seam_allowance_mm": seam_f,
        "vector_doc": vdoc,
        "illustrations": illustrations,
        "materials": merged.get("materials") if isinstance(merged.get("materials"), list) and merged["materials"] else default_materials(fname, category, details),
        "tech_notes": clean_str(merged.get("tech_notes"), 6000, ""),
        "production_notes": clean_str(merged.get("production_notes"), 6000, ""),
        "source": source,
        "estimated_cost": est_cost,
        "currency": clean_str(merged.get("currency"), 10, "USD") or "USD",
    }


def update_design_fields(existing: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Apply partial PUT changes, preserving custom vector edits unless asked to regenerate."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")

    out: dict[str, Any] = {}
    spec_keys_present = [k for k in ("category", "garment_type", "silhouette", "neckline", "sleeve_design", "length", "pattern_direction", "decorative_details", "occasion", "season") if k in payload]

    if "name" in payload:
        raw_nm = "" if payload["name"] is None else str(payload["name"]).strip()
        if len(raw_nm) > 120:
            raise ValueError("name must be 1..120 characters")
        nm = clean_str(raw_nm, 120, "")
        if not nm:
            raise ValueError("name cannot be empty")
        out["name"] = nm
    if "category" in payload:
        out["category"] = parse_category(payload["category"], existing["category"])
    if "status" in payload:
        out["status"] = normalize_status(payload["status"], existing["status"])
    if "project_id" in payload:
        pid = parse_optional_id(payload["project_id"], "project_id")
        out["project_id"] = pid
    if "collection_id" in payload:
        cid = parse_optional_id(payload["collection_id"], "collection_id")
        out["collection_id"] = cid

    for k in ("garment_type", "silhouette", "neckline", "sleeve_design", "length", "pattern_direction", "occasion", "season", "fabric_name", "inspiration", "description", "tech_notes", "production_notes"):
        if k in payload:
            out[k] = clean_str(payload[k], 6000 if k in ("description", "tech_notes", "production_notes") else 200, "")

    if "fabric_id" in payload:
        fid = payload["fabric_id"]
        if fid in (None, ""):
            out["fabric_id"] = None
        else:
            f = get_fabric(str(fid))
            if not f:
                raise ValueError(f"Unknown fabric_id {fid!r}")
            out["fabric_id"] = f["id"]
            if "fabric_name" not in payload:
                out["fabric_name"] = f["name"]
    if "color_palette" in payload or "palette" in payload:
        pal_in = payload.get("color_palette", payload.get("palette"))
        out["color_palette"] = parse_hex_list(pal_in, 3, 8, fill_from=existing.get("color_palette") or DEFAULT_PALETTE)

    if "decorative_details" in payload:
        out["decorative_details"] = clean_str_list(payload["decorative_details"], 30, 160)
    if "style_tags" in payload:
        out["style_tags"] = clean_str_list(payload["style_tags"], 24, 60)
    if "measurements" in payload:
        out["measurements"] = clean_measurements(payload["measurements"], base=existing.get("measurements"))
    if "seam_allowance_mm" in payload:
        try:
            seam_f = float(payload["seam_allowance_mm"])
        except (TypeError, ValueError):
            raise ValueError("seam_allowance_mm must be a number")
        if not (0.0 <= seam_f <= 40.0):
            raise ValueError("seam_allowance_mm must be between 0 and 40")
        out["seam_allowance_mm"] = seam_f
    if "estimated_cost" in payload:
        ec = payload["estimated_cost"]
        if ec is not None:
            try:
                ec = float(ec)
            except (TypeError, ValueError):
                raise ValueError("estimated_cost must be a number or null")
            if ec < 0:
                raise ValueError("estimated_cost cannot be negative")
        out["estimated_cost"] = ec
    if "currency" in payload:
        out["currency"] = clean_str(payload["currency"], 10, "USD") or "USD"
    if "materials" in payload and isinstance(payload["materials"], list):
        mats = []
        for m in payload["materials"][:60]:
            if isinstance(m, dict):
                mats.append({
                    "name": clean_str(m.get("name"), 120),
                    "material": clean_str(m.get("material"), 200),
                    "qty": float(m.get("qty") or 0),
                    "unit": clean_str(m.get("unit"), 20, "m"),
                    "notes": clean_str(m.get("notes"), 400),
                })
        out["materials"] = mats

    # Vector handling per contract:
    # 1) explicit vector_doc -> validate + render illustrations
    # 2) regenerate_vectors true + spec changes -> rebuild from spec
    # 3) color_palette change only -> recolor_vector_doc preserving custom paths
    merged_spec = {**existing, **out}
    vdoc = existing.get("vector_doc")
    illustrations = existing.get("illustrations") or {}

    if "vector_doc" in payload and payload["vector_doc"] is not None:
        vdoc = validate_vector_doc(payload["vector_doc"])
        illustrations = build_illustrations(vdoc)
        out["vector_doc"] = vdoc
        out["illustrations"] = illustrations
    elif payload.get("regenerate_vectors") and (spec_keys_present or "color_palette" in out):
        vdoc = build_vector_doc({**merged_spec, "name": out.get("name", existing["name"])})
        illustrations = build_illustrations(vdoc)
        out["vector_doc"] = vdoc
        out["illustrations"] = illustrations
    elif "color_palette" in out:
        if vdoc:
            vdoc = recolor_vector_doc(vdoc, out["color_palette"])
            illustrations = build_illustrations(vdoc)
        else:
            vdoc = build_vector_doc(merged_spec)
            illustrations = build_illustrations(vdoc)
        out["vector_doc"] = vdoc
        out["illustrations"] = illustrations

    return out


def block_for_design(design: dict[str, Any]) -> str:
    from .pattern_engine import _block_from_category
    try:
        b = _block_from_category(design.get("category", "dresses"), design.get("garment_type", ""))
        if isinstance(b, tuple):
            return b[0]
        if isinstance(b, str) and b:
            return b
    except Exception:
        pass
    mapping = {
        "dresses": "dress_bodice_skirt", "shirts": "shirt", "blouses": "shirt",
        "trousers": "trousers", "skirts": "skirt", "jackets": "jacket_blazer",
        "suits": "jacket_blazer", "outerwear": "coat", "streetwear": "jacket_blazer",
        "sportswear": "shirt", "traditional": "dress_bodice_skirt",
        "accessories": "shirt", "footwear": "shirt",
    }
    return mapping.get(design.get("category", "dresses"), "dress_bodice_skirt")


def pattern_for_design(design: dict[str, Any]) -> dict[str, Any]:
    m = {k: v for k, v in (design.get("measurements") or {}).items() if isinstance(v, (int, float))}
    body = {
        "block": block_for_design(design),
        "category": design.get("category"),
        "garment_type": design.get("garment_type"),
        "measurements": m,
        "neckline": design.get("neckline"),
        "silhouette": design.get("silhouette"),
        "seam_allowance_mm": design.get("seam_allowance_mm", 10),
    }
    return build_pattern(body)


__all__ = [
    "SPEC_KEYS", "DEFAULT_MEASUREMENTS", "HEX_RE", "parse_hex_list", "parse_category",
    "parse_optional_id", "clean_str", "clean_str_list", "clean_measurements",
    "create_design_fields", "update_design_fields", "build_illustrations",
    "block_for_design", "pattern_for_design", "render_svg",
]
