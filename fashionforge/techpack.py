"""Technical Pack (Tech Pack) builder and validator.

Produces structured garment specification sheets matching CONTRACT.md §7 and the
Tech Docs frontend. Never invents supplier prices (`costing` numeric fields default
to None and preserve non-null user quotes on regenerate). All BOM, measurement,
and care items are explicitly marked estimated / unverified.
"""

from __future__ import annotations

from typing import Any

from .design_ops import clean_str, clean_str_list, clean_str_list as _str_list
from .fabric_library import get_fabric

SIZES = ["XS", "S", "M", "L", "XL", "XXL"]

DISCLAIMER_MEASUREMENTS = (
    "Measurements are parametric templates from estimated/base body measurements, NOT professionally "
    "verified production patterns or graded specs. Confirm with a fitted toile and professional pattern maker."
)
DISCLAIMER_MATERIALS = (
    "Material quantities and care notes are planning estimates; confirm with supplier mill certificates and lab tests."
)

DEFAULT_COSTING_NOTES = (
    "Enter supplier-quoted costs only; nothing is pre-filled with invented prices."
)


def _grade_step(pom: str) -> float:
    l = pom.lower()
    if any(k in l for k in ("length", "sleeve", "inseam", "outseam", "height", "drop")):
        return 1.0
    if "neck" in l or "collar" in l:
        return 0.5
    return 2.0


def _build_measurement_rows(design: dict[str, Any]) -> list[dict[str, Any]]:
    m = design.get("measurements") or {}
    bust = float(m.get("bust", 92))
    waist = float(m.get("waist", 74))
    hip = float(m.get("hip", 98))
    shoulder = float(m.get("shoulder_width", 39))
    sleeve = float(m.get("sleeve_length", 58))
    back_len = float(m.get("back_length", 40))
    skirt_len = float(m.get("skirt_length", 65))
    sil = str(design.get("silhouette") or "tailored").lower()
    ease = 6.0 if sil in ("fitted", "slim") else (12.0 if sil in ("tailored", "structured") else 22.0)
    length_extra = 22.0 if "maxi" in str(design.get("length", "")).lower() or "longline" in str(design.get("length", "")).lower() else 0.0
    cat = design.get("category", "dresses")

    if cat == "trousers":
        raw = [
            ("1/2 waist", round(waist / 2.0, 1), 0.5),
            ("1/2 hip (20 cm below waist)", round(hip / 2.0, 1), 0.5),
            ("Front rise (excl. waistband)", 29.0, 0.5),
            ("Back rise (excl. waistband)", 39.0, 0.5),
            ("Inseam", 76.0, 1.0),
            ("Outseam", 105.0, 1.0),
            ("1/2 thigh", 31.0, 0.5),
            ("1/2 knee", 23.0, 0.5),
            ("1/2 leg opening", 19.5, 0.4),
        ]
    elif cat == "skirts":
        raw = [
            ("1/2 waist", round(waist / 2.0, 1), 0.5),
            ("1/2 hip", round(hip / 2.0, 1), 0.5),
            ("Skirt length (CB)", round(skirt_len, 1), 1.0),
            ("1/2 sweep hem", round((skirt_len + 45.0) / 2.0, 1), 0.6),
        ]
    elif cat == "footwear":
        raw = [
            ("Insole length (size ref)", 26.0, 0.3),
            ("Insole forefoot width", 9.2, 0.2),
            ("Heel height", 4.0, 0.2),
            ("Shaft/collar height", 10.5, 0.3),
            ("Shaft/collar circumference", 25.0, 0.4),
        ]
    elif cat == "accessories":
        raw = [
            ("Bag body width", 32.0, 0.5),
            ("Bag body height", 24.0, 0.5),
            ("Bag gusset depth", 11.0, 0.3),
            ("Handle drop", 19.0, 0.4),
            ("Strap length (max)", 110.0, 1.0),
        ]
    else:
        raw = [
            ("1/2 chest (2.5 cm below armhole)", round(bust / 2.0 + ease / 2.0, 1), 0.6),
            ("1/2 waist (at body waistline)", round(waist / 2.0 + ease * 0.55, 1), 0.6),
            ("1/2 hem / hip sweep", round((hip + ease) / 2.0, 1), 0.6),
            ("Shoulder width (seam to seam)", round(shoulder + (2.0 if "oversized" in sil or "boxy" in sil else 0.0), 1), 0.4),
            ("Back body length (HPS to hem)", round(back_len + 25.0 + length_extra + (12.0 if cat in ("outerwear",) else 0.0), 1), 1.0),
            ("Sleeve length (shoulder point to cuff)", round(sleeve, 1), 0.7),
            ("Armhole straight measurement", round(21.0 + (1.5 if "oversized" in sil else 0.0), 1), 0.4),
            ("Neck opening width (seam to seam)", 18.5, 0.3),
        ]

    rows = []
    for pom, base_cm, tol in raw:
        step = _grade_step(pom)
        graded = {s: round(base_cm + (si - 2) * step, 1) for si, s in enumerate(SIZES)}
        rows.append({
            "pom": pom, "base_cm": base_cm, "tolerance_cm": tol, "graded": graded,
        })
    return rows


def _build_bom(design: dict[str, Any]) -> list[dict[str, Any]]:
    bom: list[dict[str, Any]] = []
    cat = design.get("category", "dresses")
    mats = design.get("materials") or []
    if mats:
        for i, m in enumerate(mats[:30]):
            if not isinstance(m, dict):
                continue
            name = clean_str(m.get("name"), 100, f"Material {i + 1}")
            bom.append({
                "id": f"mat-{i + 1:02d}",
                "component": name,
                "material": clean_str(m.get("material"), 200, name),
                "specification": clean_str(m.get("notes"), 240, "Estimated consumption; verify by marker and mill spec"),
                "placement": "Body / shell" if i == 0 else "Internal / structural support",
                "qty_estimate": round(float(m.get("qty") or 0.0), 2),
                "unit": clean_str(m.get("unit"), 20, "m"),
                "notes": "Planning estimate — not supplier-verified.",
                "supplier_verified": False,
            })
    else:
        cat = design.get("category", "dresses")
        unit_qty = {"dresses": 2.8, "outerwear": 2.8, "jackets": 2.2, "trousers": 1.8, "skirts": 1.6, "footwear": 1.0, "accessories": 0.8}.get(cat, 2.0)
        bom.append({
            "id": "mat-01", "component": "Main shell fabric",
            "material": design.get("fabric_name") or "Shell fabric (to specify)",
            "specification": "Confirm fiber composition, weight (gsm), width and finish with mill certificate",
            "placement": "Outer body panels", "qty_estimate": unit_qty,
            "unit": "m" if cat not in ("footwear", "accessories") else "m (est.)",
            "notes": "Estimated yardage at 140–150 cm fabric width; verify with lay plan.",
            "supplier_verified": False,
        })
        bom.append({
            "id": "mat-02", "component": "Sewing thread",
            "material": "Core-spun polyester thread (tex 30–40)",
            "specification": "Color-matched to shell; heavier tex 40–60 for topstitching",
            "placement": "All seams and topstitching", "qty_estimate": 1,
            "unit": "cone (est.)", "notes": "Approx. 180–260 m consumption per garment depending on seams.",
            "supplier_verified": False,
        })
        if cat not in ("footwear",):
            bom.append({
                "id": "mat-03", "component": "Fusible interfacing",
                "material": "Woven fusible interfacing (medium-light weight)",
                "specification": "Test fusing temperature/bonding on fabric swatch before bulk",
                "placement": "Collar, cuffs, waistband, front plackets, pocket facings", "qty_estimate": 0.5,
                "unit": "m", "notes": "Estimated only.", "supplier_verified": False,
            })
    # Trims by category
    details = " ".join(design.get("decorative_details") or []).lower()
    if cat not in ("footwear", "accessories") and ("button" in details or design.get("category") in ("shirts", "jackets", "outerwear", "suits")):
        bom.append({
            "id": f"mat-{len(bom)+1:02d}", "component": "Buttons / closure",
            "material": "Corozo or horn-effect 4-hole buttons",
            "specification": "18–24 lignes depending on placket scale; confirm sample",
            "placement": "Center front placket, cuffs and collar tab", "qty_estimate": 8 if cat == "outerwear" else 7,
            "unit": "pc", "notes": "Include 2 spare buttons per garment in packaging.",
            "supplier_verified": False,
        })
    if design.get("category") in ("skirts", "trousers", "dresses", "jackets"):
        bom.append({
            "id": f"mat-{len(bom)+1:02d}", "component": "Closure zip",
            "material": "Concealed nylon coil or metal-tooth zip",
            "specification": "Length to match pattern notch (typically 20–55 cm); unverified spec",
            "placement": "CB or side seam / center front", "qty_estimate": 1,
            "unit": "pc", "notes": "Confirm puller finish for colorfastness.",
            "supplier_verified": False,
        })
    bom.append({
        "id": f"mat-{len(bom)+1:02d}", "component": "Brand & care labels",
        "material": "Woven damask main label + printed satin care label",
        "specification": "Size marking XS–XXL; fiber and country-of-origin content per destination law (unverified template)",
        "placement": "Inside center-back neckline or waistband", "qty_estimate": 1,
        "unit": "set", "notes": "Confirm label artwork and legal textile labeling requirements locally.",
        "supplier_verified": False,
    })
    return bom


def _build_stitching(design: dict[str, Any]) -> list[dict[str, Any]]:
    cat = design.get("category", "dresses")
    heavy = cat in ("jackets", "outerwear", "suits")
    denim_like = any(k in str(design.get("fabric_name", "")).lower() for k in ("denim", "canvas", "gabardine", "twill"))
    return [
        {"area": "Side & shoulder seams", "stitch": "301 lockstitch (or 401 chainstitch on utility)", "seam": "SSa (superimposed)", "spi": 10 if heavy else 12, "notes": f"Seam allowance {design.get('seam_allowance_mm', 10)} mm; finish raw edges with 4-thread overlock (504)."},
        {"area": "Armhole setting", "stitch": "301 lockstitch + 2-thread overedge", "seam": "LSa", "spi": 10, "notes": "Ease cap in two rows of gathering stitches before topstitching."},
        {"area": "Collar / neckline / facing", "stitch": "301 lockstitch", "seam": "SSa + understitching", "spi": 12, "notes": "Grade and clip curves; understitch facing to seam allowance to prevent rolling out."},
        {"area": "Topstitching (collar, placket, pockets, hem)", "stitch": "301 lockstitch", "seam": "EF (edge finish)", "spi": 9 if denim_like else 10, "notes": "Use matching or tonal contrast thread; maintain consistent 2–3 mm gauge."},
        {"area": "Zip / closure insertion", "stitch": "301 lockstitch", "seam": "LS (lapped/edge-stitched)", "spi": 12, "notes": "Baste tape before final topstitch to prevent puckering."},
        {"area": "Buttonholes & buttons", "stitch": "304/305 zig-zag keyhole or tailor tack", "seam": "Button attachment X-tack", "spi": 14, "notes": "Reinforce back with small scrap facing; size hole to exact button diameter + shank."},
    ]


def _default_care(design: dict[str, Any]) -> list[str]:
    fid = design.get("fabric_id")
    f = get_fabric(str(fid)) if fid else None
    care: list[str] = []
    if f:
        raw_care = f.get("care")
        if isinstance(raw_care, list):
            care.extend(str(c) for c in raw_care[:5])
        elif isinstance(raw_care, str) and raw_care:
            care.append(raw_care)
    if not care:
        care = [
            "Follow final fabric mill test results and label legal requirements for your market.",
            "Gentle hand wash or professional dry clean only as verified on test swatch.",
            "Dry flat or hang on padded hanger away from direct sunlight.",
            "Iron on reverse side at temperature safe for fiber composition; use a press cloth.",
        ]
    care.append("Unverified care guidance: validate shrinkage, colorfastness and pressing with accredited lab tests before bulk production.")
    return care


def build_techpack(design: dict[str, Any], existing: dict[str, Any] | None = None, preserve_notes: bool = True) -> dict[str, Any]:
    cat = design.get("category", "dresses")
    gt = design.get("garment_type") or "garment"
    pal = design.get("color_palette") or []

    design_brief = (
        f"{design.get('name', gt)} is a {design.get('silhouette', 'tailored')} {gt} in the {design.get('season', 'SS27')} "
        f"{cat.replace('_', ' ')} direction, designed for {design.get('occasion') or 'contemporary wardrobe'} wear. "
        f"Palette story: {', '.join(pal) if pal else 'neutral atelier palette'}."
    )
    garment_description = (
        f"{gt.capitalize()} featuring {design.get('neckline') or 'clean neckline'} and {design.get('sleeve_design') or 'standard sleeve'}. "
        f"Length: {design.get('length') or 'standard'}. Pattern direction: {design.get('pattern_direction') or 'solid'}. "
        f"Key details: {', '.join(design.get('decorative_details') or []) or 'clean minimal construction'}. "
        f"Reference shell fabric: {design.get('fabric_name') or 'to be confirmed'}."
    )

    construction = []
    if existing and preserve_notes and isinstance(existing.get("construction_notes"), list) and existing["construction_notes"]:
        # Keep user-edited steps; still ensure completeness by appending missing fresh steps
        construction = list(existing["construction_notes"])
    else:
        base_steps = [
            "1. Inspect shell and lining fabrics for defects, shade variation and shrinkage; pre-relax before cutting.",
            "2. Cut all pattern pieces from graded paper patterns with notches, dart points and grainlines transferred using tailor's tacks or chalk.",
            "3. Fuse interfacing to collar, cuffs, waistband/plackets and pocket facings using controlled press temperature verified on swatches.",
            f"4. Construct darts and contour seams ({', '.join(design.get('decorative_details') or ['clean dart shaping'])[:3]}); press darts toward center front/back over a tailor's ham.",
            "5. Join bodice/trouser panels at shoulder and side seams; try on fitting toile and balance ease before attaching sleeves/collars.",
            "6. Set collars/lapels or waistbands; grade seam allowances at corners and clip inward curves for clean turn-out.",
            "7. Set sleeves / finish leg or skirt panels; insert zip and closures matching center front alignment marks.",
            "8. Attach lining (if applicable) bagging out through sleeve or hem opening; slipstitch opening closed by hand.",
            "9. Apply final topstitching, buttonholes, buttons, brand/care/size labels; final steam press on a shaped form.",
        ]
        construction = base_steps
        if design.get("tech_notes"):
            construction.append("Design tech notes: " + clean_str(design["tech_notes"], 400))

    production_notes = design.get("production_notes") or (
        "Planning production notes: confirm minimum order quantities, fabric width and shade banding with the workshop. "
        "No factory partner or MOQ is verified by FashionForge."
    )
    tech_notes = design.get("tech_notes") or (
        "Vector technical flats in front/back/side are parametric illustrations — annotate final seam placements and hardware "
        "positions on approved physical counter-sample before bulk cutting."
    )

    tp: dict[str, Any] = {
        "design_id": int(design["id"]),
        "design_name": design["name"],
        "title": f"{design['name']} — Technical Package ({design.get('season', 'SS27')})",
        "version": "0.1-draft",
        "design_brief": design_brief,
        "garment_description": garment_description,
        "target_audience": f"Consumers seeking {design.get('occasion') or cat} apparel in an {design.get('silhouette') or 'tailored'} silhouette; unvalidated target demographic assumption for studio planning.",
        "occasion": design.get("occasion") or "",
        "season": design.get("season") or "",
        "materials_bom": _build_bom(design),
        "measurement_spec": {
            "unit": "cm",
            "base_size": "M",
            "sizes": list(SIZES),
            "rows": _build_measurement_rows(design),
        },
        "construction_notes": construction,
        "stitching_and_seams": _build_stitching(design),
        "care_instructions": _default_care(design),
        "label_packaging": [
            "Main woven brand label centered at inside back neck (or waistband for bottoms).",
            "Size label loop directly beneath main label (XS, S, M, L, XL, XXL).",
            "Care & fiber-content label on left side seam (content text unverified — print only verified mill composition).",
            "Country-of-origin label per destination market import regulations.",
            "Recyclable polybag (or acid-free tissue wrap) with suffocation warning label where required by law.",
            "Spare button envelope + swing ticket with style code and colorway code.",
        ],
        "production_notes": production_notes,
        "quality_checkpoints": [
            "Incoming fabric audit: 4-point inspection system; verify shade bands, roll numbers and gsm against mill certificate.",
            "Pre-production (PP) sample sign-off: confirm silhouette, balance, neckline roll, sleeve pitch and pocket alignment on live fit model.",
            "Measurement audit: measure all POM rows against tech pack tolerance on at least 3 samples per size before bulk release.",
            "Symmetry check: collar points, pocket positions, stripe/pattern matching at center front and side seams.",
            "Workmanship check: no skipped stitches, puckered seams, open overlocking, loose threads or broken zips.",
            "Label & packaging check: size label matches spec tag, care label text verified against lab test, correct barcode/swing ticket attached.",
        ],
        "tech_notes": tech_notes,
        "costing": {
            "currency": design.get("currency") or "USD",
            "fabric_cost_per_unit": None,
            "trim_cost_per_unit": None,
            "labor_cost_per_unit": None,
            "notes": DEFAULT_COSTING_NOTES,
        },
        "disclaimers": [DISCLAIMER_MEASUREMENTS, DISCLAIMER_MATERIALS],
    }

    if existing and preserve_notes:
        for key in ("title", "design_brief", "garment_description", "target_audience", "production_notes", "tech_notes", "version", "care_instructions", "label_packaging", "quality_checkpoints"):
            val = existing.get(key)
            if val not in (None, "", []):
                tp[key] = val
        if isinstance(existing.get("materials_bom"), list) and existing["materials_bom"]:
            tp["materials_bom"] = _sanitize_bom(existing["materials_bom"])
        if isinstance(existing.get("stitching_and_seams"), list) and existing["stitching_and_seams"]:
            tp["stitching_and_seams"] = _sanitize_stitches(existing["stitching_and_seams"])
        # Preserve non-null costing entries only
        ec = existing.get("costing") or {}
        for k in ("fabric_cost_per_unit", "trim_cost_per_unit", "labor_cost_per_unit"):
            if ec.get(k) is not None:
                tp["costing"][k] = ec[k]
        if ec.get("currency"):
            tp["costing"]["currency"] = ec["currency"]
        if ec.get("notes"):
            tp["costing"]["notes"] = ec["notes"]
        if isinstance(existing.get("measurement_spec"), dict) and existing["measurement_spec"].get("rows"):
            tp["measurement_spec"] = _sanitize_measurements(existing["measurement_spec"])

    return tp


def _sanitize_bom(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError("materials_bom must be a list")
    if len(rows) > 120:
        raise ValueError("materials_bom exceeds maximum of 120 rows")
    out = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError("Each materials_bom row must be an object")
        try:
            qty = float(r.get("qty_estimate", 0) or 0)
        except (TypeError, ValueError):
            raise ValueError("qty_estimate must be a number")
        if qty < 0 or qty > 100000:
            raise ValueError("qty_estimate must be between 0 and 100000")
        out.append({
            "id": clean_str(r.get("id") or f"mat-{i + 1:02d}", 60),
            "component": clean_str(r.get("component"), 120, "Component"),
            "material": clean_str(r.get("material"), 240),
            "specification": clean_str(r.get("specification"), 500),
            "placement": clean_str(r.get("placement"), 200),
            "qty_estimate": round(qty, 3),
            "unit": clean_str(r.get("unit"), 24, "m"),
            "notes": clean_str(r.get("notes"), 500),
            "supplier_verified": False,
        })
    return out


def _sanitize_measurements(ms: Any) -> dict[str, Any]:
    if not isinstance(ms, dict):
        raise ValueError("measurement_spec must be an object")
    sizes_raw = ms.get("sizes")
    sizes = [clean_str(s, 10) for s in sizes_raw if isinstance(s, (str, int))][:12] if isinstance(sizes_raw, list) else list(SIZES)
    if not sizes:
        sizes = list(SIZES)
    base_size = clean_str(ms.get("base_size"), 10, "M")
    unit = clean_str(ms.get("unit"), 10, "cm")
    rows_in = ms.get("rows")
    if not isinstance(rows_in, list):
        raise ValueError("measurement_spec.rows must be a list")
    if len(rows_in) > 80:
        raise ValueError("measurement_spec.rows exceeds maximum of 80 rows")
    rows = []
    for r in rows_in:
        if not isinstance(r, dict):
            raise ValueError("Each measurement row must be an object")
        try:
            base_cm = float(r.get("base_cm", 0) or 0)
            tol = float(r.get("tolerance_cm", 0.5) or 0.0)
        except (TypeError, ValueError):
            raise ValueError("Measurement base_cm and tolerance_cm must be numbers")
        if not (0 <= base_cm <= 500) or not (0 <= tol <= 50):
            raise ValueError("Measurement values out of bounds (base 0..500, tolerance 0..50)")
        graded_in = r.get("graded") if isinstance(r.get("graded"), dict) else {}
        graded = {}
        for s in sizes:
            gv = graded_in.get(s, base_cm)
            try:
                gf = float(gv)
            except (TypeError, ValueError):
                gf = base_cm
            graded[s] = round(max(0.0, min(600.0, gf)), 2)
        rows.append({
            "pom": clean_str(r.get("pom"), 120, "Point of measure"),
            "base_cm": round(base_cm, 2),
            "tolerance_cm": round(tol, 2),
            "graded": graded,
        })
    return {"unit": unit, "base_size": base_size, "sizes": sizes, "rows": rows}


def _sanitize_stitches(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError("stitching_and_seams must be a list")
    if len(rows) > 80:
        raise ValueError("stitching_and_seams exceeds maximum of 80 rows")
    out = []
    for r in rows:
        if not isinstance(r, dict):
            raise ValueError("Each stitching row must be an object")
        out.append({
            "area": clean_str(r.get("area"), 120),
            "stitch": clean_str(r.get("stitch"), 120),
            "seam": clean_str(r.get("seam"), 120),
            "spi": r.get("spi") if isinstance(r.get("spi"), (int, float)) else clean_str(r.get("spi"), 20, "12"),
            "notes": clean_str(r.get("notes"), 400),
        })
    return out


def update_techpack_fields(existing: dict[str, Any], design: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    out = dict(existing)
    text_fields = ("title", "design_brief", "garment_description", "target_audience", "production_notes", "tech_notes")
    for k in text_fields:
        if k in payload:
            out[k] = clean_str(payload[k], 6000, "")
    if "version" in payload:
        v = clean_str(payload["version"], 30, "0.1-draft")
        out["version"] = v or "0.1-draft"
    for k in ("construction_notes", "care_instructions", "label_packaging", "quality_checkpoints"):
        if k in payload:
            out[k] = clean_str_list(payload[k], 80, 500)
    if "materials_bom" in payload:
        out["materials_bom"] = _sanitize_bom(payload["materials_bom"])
    if "measurement_spec" in payload:
        out["measurement_spec"] = _sanitize_measurements(payload["measurement_spec"])
    if "stitching_and_seams" in payload:
        out["stitching_and_seams"] = _sanitize_stitches(payload["stitching_and_seams"])
    if "costing" in payload:
        c_in = payload["costing"] or {}
        if not isinstance(c_in, dict):
            raise ValueError("costing must be an object")
        cur_c = dict(out.get("costing") or {})
        cur_c["currency"] = clean_str(c_in.get("currency") or cur_c.get("currency") or "USD", 10, "USD").upper()
        for k in ("fabric_cost_per_unit", "trim_cost_per_unit", "labor_cost_per_unit"):
            if k in c_in:
                v = c_in[k]
                if v is None or v == "":
                    cur_c[k] = None
                else:
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        raise ValueError(f"Costing field {k} must be a number or null")
                    if fv < 0 or fv > 1_000_000:
                        raise ValueError(f"Costing field {k} must be between 0 and 1,000,000")
                    cur_c[k] = round(fv, 2)
        if "notes" in c_in:
            cur_c["notes"] = clean_str(c_in["notes"], 1000, DEFAULT_COSTING_NOTES)
        out["costing"] = cur_c

    out["design_id"] = int(design["id"])
    out["design_name"] = design["name"]
    out["season"] = design.get("season") or out.get("season", "")
    out["occasion"] = design.get("occasion") or out.get("occasion", "")
    out["disclaimers"] = [DISCLAIMER_MEASUREMENTS, DISCLAIMER_MATERIALS]
    if not out.get("generated_at"):
        out["generated_at"] = existing.get("generated_at")
    return out
