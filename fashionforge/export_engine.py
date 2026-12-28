"""Document and file export engine for FashionForge AI.

Builds real PDF 1.4 vector documents using `pdf_writer.PDFBuilder` without
external dependencies (no reportlab/Pillow). Garment flats are drawn directly
from validated `vector_doc` elements as PDF vector paths with proper y-axis flip.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from typing import Any

from .config import APP_NAME, APP_VERSION
from .color_utils import blend, normalize_hex
from .design_ops import pattern_for_design
from .fabric_library import get_fabric
from .pdf_writer import A4_H, A4_W, PDFBuilder, _hex_color, path_to_pdf_ops
from .techpack import DISCLAIMER_MATERIALS, DISCLAIMER_MEASUREMENTS
from .vector_engine import render_svg, render_illustrations, validate_vector_doc

PATH_D_RE = re.compile(r"^[0-9eE.,\-\sMmLlCcQqZzHhVvAaSsTt]*$")


def _safe_hex(val: Any, default: str = "#c9b48f") -> str:
    s = str(val or "").strip()
    if s.lower() in ("none", "transparent", ""):
        return ""
    try:
        return normalize_hex(s, default).lower()
    except Exception:
        return default


def _blend_alpha(hex_c: str, alpha: float, bg: str = "#faf8f4") -> str:
    alpha = max(0.0, min(1.0, alpha))
    if alpha >= 0.999:
        return hex_c
    return blend(hex_c, bg, round(1.0 - alpha, 3))


def draw_vector_doc_pdf(
    page: Any,
    vector_doc: dict[str, Any] | None,
    view: str,
    x: float,
    y_top: float,
    w: float,
    h: float,
) -> None:
    """Draw one technical flat view onto a PDFPage as real vector paths."""
    if not isinstance(vector_doc, dict):
        return
    views = vector_doc.get("views")
    if not isinstance(views, dict) or view not in views:
        return
    vw = views.get(view) or {}
    layers = vw.get("layers") or []
    canvas = vector_doc.get("canvas") or {}
    try:
        cw = float(canvas.get("width") or 600)
        ch = float(canvas.get("height") or 760)
    except (TypeError, ValueError):
        cw, ch = 600.0, 760.0
    if cw <= 0 or ch <= 0:
        return

    scale = min(w / cw, h / ch)
    off_x = x + (w - cw * scale) / 2.0
    off_y = y_top + (h - ch * scale) / 2.0
    tx = lambda sx: off_x + float(sx) * scale
    ty = lambda sy: page.height - (off_y + float(sy) * scale)

    page.rect(off_x, off_y, cw * scale, ch * scale, fill="#faf8f4", stroke="#d8d1c4", line_width=0.6)

    count = 0
    for layer in layers:
        if not isinstance(layer, dict) or layer.get("visible") is False:
            continue
        for el in layer.get("elements") or []:
            if count >= 600:
                return
            if not isinstance(el, dict) or el.get("visible") is False:
                continue
            count += 1
            t = str(el.get("type") or "path").lower()
            try:
                op = max(0.0, min(1.0, float(el.get("opacity", 1.0))))
                fop = op * max(0.0, min(1.0, float(el.get("fill_opacity", 1.0))))
            except (TypeError, ValueError):
                op, fop = 1.0, 1.0

            fill_c = _safe_hex(el.get("fill"), "#c9b48f") if str(el.get("fill") or "").lower() != "none" else ""
            stroke_c = _safe_hex(el.get("stroke"), "#2b2623") if str(el.get("stroke") or "").lower() not in ("none", "") else ""
            if fill_c and fop < 0.999:
                fill_c = _blend_alpha(fill_c, fop)
            if stroke_c and op < 0.999:
                stroke_c = _blend_alpha(stroke_c, op)

            try:
                sw = max(0.2, float(el.get("stroke_width") or el.get("stroke-width") or 1.0)) * scale
            except (TypeError, ValueError):
                sw = scale

            dash_raw = str(el.get("stroke_dash") or el.get("stroke-dasharray") or "").strip()
            dash_ops: list[str] = []
            if dash_raw and dash_raw.lower() != "none":
                nums = [float(v) * scale for v in re.findall(r"[0-9.]+", dash_raw)][:6]
                if nums and all(n >= 0 for n in nums):
                    dash_ops = ["[" + " ".join(f"{n:.2f}" for n in nums) + "] 0 d"]

            fill_rgb = _hex_color(fill_c) if fill_c else None
            stroke_rgb = _hex_color(stroke_c) if stroke_c else None
            if fill_rgb is None and stroke_rgb is None:
                continue

            d = ""
            if t == "path":
                d = str(el.get("d") or "")
                if len(d) > 60000 or not PATH_D_RE.match(d):
                    continue
            elif t == "rect":
                try:
                    rx, ry = float(el.get("x", 0)), float(el.get("y", 0))
                    rw, rh = float(el.get("width", 0)), float(el.get("height", 0))
                except (TypeError, ValueError):
                    continue
                if rw <= 0 or rh <= 0:
                    continue
                d = f"M {rx} {ry} H {rx + rw} V {ry + rh} H {rx} Z"
            elif t == "circle":
                try:
                    cx, cy, r = float(el.get("cx", 0)), float(el.get("cy", 0)), float(el.get("r", 0))
                except (TypeError, ValueError):
                    continue
                if r <= 0:
                    continue
                k = 0.55228475 * r
                d = (
                    f"M {cx + r} {cy} "
                    f"C {cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} "
                    f"C {cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} "
                    f"C {cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} "
                    f"C {cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} Z"
                )
            elif t == "ellipse":
                try:
                    cx, cy = float(el.get("cx", 0)), float(el.get("cy", 0))
                    rx, ry = float(el.get("rx", 0)), float(el.get("ry", 0))
                except (TypeError, ValueError):
                    continue
                if rx <= 0 or ry <= 0:
                    continue
                kx, ky = 0.55228475 * rx, 0.55228475 * ry
                d = (
                    f"M {cx + rx} {cy} "
                    f"C {cx + rx} {cy + ky} {cx + kx} {cy + ry} {cx} {cy + ry} "
                    f"C {cx - kx} {cy + ry} {cx - rx} {cy + ky} {cx - rx} {cy} "
                    f"C {cx - rx} {cy - ky} {cx - kx} {cy - ry} {cx} {cy - ry} "
                    f"C {cx + kx} {cy - ry} {cx + rx} {cy - ky} {cx + rx} {cy} Z"
                )
            elif t == "line":
                try:
                    x1, y1 = float(el.get("x1", 0)), float(el.get("y1", 0))
                    x2, y2 = float(el.get("x2", 0)), float(el.get("y2", 0))
                except (TypeError, ValueError):
                    continue
                d = f"M {x1} {y1} L {x2} {y2}"
                fill_rgb = None
            elif t in ("polyline", "polygon"):
                pts = el.get("points")
                coords: list[tuple[float, float]] = []
                if isinstance(pts, str):
                    nums = [float(v) for v in re.findall(r"[+-]?(?:\d*\.\d+|\d+)", pts)][:200]
                    coords = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
                elif isinstance(pts, list):
                    for p in pts[:100]:
                        if isinstance(p, (list, tuple)) and len(p) >= 2:
                            coords.append((float(p[0]), float(p[1])))
                if len(coords) < 2:
                    continue
                d = "M " + " L ".join(f"{px} {py}" for px, py in coords) + (" Z" if t == "polygon" else "")
                if t == "polyline":
                    fill_rgb = None
            else:
                continue

            ops = path_to_pdf_ops(d, tx, ty, fill=fill_rgb, stroke=stroke_rgb, line_width=sw)
            if ops:
                page.add("q")
                if dash_ops:
                    page.add(*dash_ops)
                page.add(*ops)
                page.add("[] 0 d", "Q")


def _view_label_boxes(page: Any, labels: list[str], x: float, y_top: float, w: float) -> None:
    col_w = w / max(1, len(labels))
    for i, lab in enumerate(labels):
        page.text(x + i * col_w + col_w / 2.0, y_top, lab, 8.5, bold=True, align="center", color="#4d463e")


def _draw_three_flats(pdf: PDFBuilder, y: float, vector_doc: dict[str, Any] | None, box_h: float = 205.0) -> float:
    margin = pdf.margin
    total_w = A4_W - 2 * margin
    y = pdf.ensure(box_h + 42, y)
    gap = 10.0
    box_w = (total_w - 2 * gap) / 3.0
    for i, v in enumerate(("front", "back", "side")):
        bx = margin + i * (box_w + gap)
        draw_vector_doc_pdf(pdf.page, vector_doc, v, bx, y, box_w, box_h - 20)
    _view_label_boxes(pdf.page, ["FRONT", "BACK", "SIDE"], margin, y + box_h - 8, total_w)
    return y + box_h + 8


def brief_pdf(design: dict[str, Any], techpack: dict[str, Any] | None = None) -> bytes:
    name = design.get("name", "Design")
    pdf = PDFBuilder(f"{name} — Design Brief")

    # Page 1: title block, metadata, front/back/side vector flats, palette, fabric summary
    y = pdf.start_page("Design Brief — Technical Flat Overview")
    pdf.page.text(pdf.margin, y - 6, f"{design.get('season', '')} · {str(design.get('category', '')).upper()} · {design.get('status', '')}", 9, color="#7e2636", bold=True)
    y += 16
    y = pdf.table(
        y,
        ["Field", "Value", "Field", "Value"],
        [
            ["Design name", name, "Category", design.get("category", "")],
            ["Garment type", design.get("garment_type", ""), "Status", design.get("status", "")],
            ["Silhouette", design.get("silhouette", ""), "Season", design.get("season", "")],
            ["Occasion", design.get("occasion", ""), "Source", f"{design.get('source', '')} (parametric vector)"],
        ],
        [78, 174, 64, 193],
        font_size=8.5,
    )
    y += 6
    y = pdf.section(y, "Technical Flats — Front / Back / Side (editable vector specification)")
    y = _draw_three_flats(pdf, y, design.get("vector_doc"), box_h=205.0)

    y = pdf.section(y, "Color Palette")
    y = pdf.swatches(y, design.get("color_palette") or [], label="Approved Concept Palette")

    y = pdf.ensure(64, y)
    y = pdf.section(y, "Fabric Summary (Reference — Unverified)")
    y = pdf.kv(y, "Primary Fabric", design.get("fabric_name") or "Not specified", label_w=110)
    fid = design.get("fabric_id")
    f = get_fabric(str(fid)) if fid else None
    if f:
        y = pdf.kv(y, "Composition", f.get("fiber_composition", ""), label_w=110)
        y = pdf.kv(y, "Weight / Drape", f"{f.get('weight_gsm_range', f.get('weight', ''))} · {f.get('drape', '')}", label_w=110)
    pdf.page.text(
        pdf.margin,
        y + 2,
        "Honesty note: illustrations are parametric vector flats, not photorealistic AI renders or cloth-physics simulations.",
        8,
        color="#7d5a2b",
    )

    # Page 2: description, specs, BOM, measurements, construction & disclaimers
    y = pdf.new_page_header("Design Brief — Specification, BOM & Fit Notes")
    y = pdf.section(y, "Garment Description & Design Rationale")
    desc = design.get("description") or "No additional narrative description entered."
    pdf.page.paragraph(pdf.margin, y, desc, A4_W - 2 * pdf.margin, 9.5, leading=13.0)
    y += max(38, len(desc) // 85 * 13 + 18)
    if design.get("inspiration"):
        y = pdf.kv(y, "Inspiration", design["inspiration"], label_w=95)

    y = pdf.section(y, "Customization & Style Specification")
    y = pdf.table(
        y,
        ["Attribute", "Specification", "Attribute", "Specification"],
        [
            ["Neckline", design.get("neckline", ""), "Sleeve design", design.get("sleeve_design", "")],
            ["Length", design.get("length", ""), "Pattern direction", design.get("pattern_direction", "")],
            ["Fabric ID", design.get("fabric_id") or "—", "Seam allowance", f"{design.get('seam_allowance_mm', 10)} mm"],
            ["Decorative details", ", ".join(design.get("decorative_details") or []) or "None specified", "Style tags", ", ".join(design.get("style_tags") or []) or "—"],
        ],
        [85, 175, 82, 167],
        font_size=8.2,
    )

    y = pdf.section(y, "Materials Bill of Materials (Planning Estimate — supplier_verified: false)")
    bom = (techpack or {}).get("materials_bom")
    if bom:
        bom_rows = [[b.get("component", ""), b.get("material", ""), f"{b.get('qty_estimate', 0)} {b.get('unit', '')}", b.get("placement", "")] for b in bom[:14]]
    else:
        bom_rows = [[m.get("name", ""), m.get("material", ""), f"{m.get('qty', 0)} {m.get('unit', '')}", m.get("notes", "")[:70]] for m in (design.get("materials") or [])[:14]]
    y = pdf.table(y, ["Component", "Material", "Est. Qty", "Placement / Notes"], bom_rows, [102, 165, 62, 180], font_size=8.0)

    m = design.get("measurements") or {}
    y = pdf.section(y, "Base Body / Drafting Measurements (cm — Unverified Template)")
    meas_rows = [[k.replace("_", " ").title(), f"{v:.1f} cm"] for k, v in m.items() if isinstance(v, (int, float))]
    if meas_rows:
        pairs = []
        for i in range(0, len(meas_rows), 2):
            left = meas_rows[i]
            right = meas_rows[i + 1] if i + 1 < len(meas_rows) else ["", ""]
            pairs.append(left + right)
        y = pdf.table(y, ["Measurement", "cm", "Measurement", "cm"], pairs, [140, 92, 140, 137], font_size=8.5)

    y = pdf.section(y, "Construction & Tech Notes")
    notes = [n for n in (design.get("tech_notes") or "").splitlines() if n.strip()][:8]
    if not notes and techpack:
        notes = [str(n) for n in (techpack.get("construction_notes") or [])[:6]]
    if notes:
        y = pdf.bullets(y, notes, size=8.8)
    if design.get("production_notes"):
        y = pdf.kv(y, "Production Notes", design["production_notes"][:450], label_w=95)

    y = pdf.ensure(60, y)
    pdf.page.text(pdf.margin, y + 4, "DISCLAIMERS", 9, bold=True, color="#7e2636")
    pdf.page.paragraph(pdf.margin, y + 16, f"• {DISCLAIMER_MEASUREMENTS}  • {DISCLAIMER_MATERIALS}", A4_W - 2 * pdf.margin, 8, color="#5a5249")
    return pdf.finish()


def techpack_pdf(design: dict[str, Any], tp: dict[str, Any]) -> bytes:
    name = design.get("name", "Design")
    pdf = PDFBuilder(f"{name} — Tech Pack {tp.get('version', '')}")

    y = pdf.start_page("Technical Package — Cover & Overview")
    y = pdf.kv(y, "Document Title", tp.get("title", name), label_w=110)
    y = pdf.kv(y, "Version / Updated", f"{tp.get('version', '0.1-draft')} · {tp.get('updated_at', '')}", label_w=110)
    y = pdf.kv(y, "Season / Occasion", f"{tp.get('season', '')} · {tp.get('occasion', '')}", label_w=110)
    y += 4
    y = pdf.section(y, "Front / Back / Side Technical Flats")
    y = _draw_three_flats(pdf, y, design.get("vector_doc"), box_h=225.0)
    y = pdf.section(y, "Design Brief & Garment Description")
    pdf.page.paragraph(pdf.margin, y, tp.get("design_brief", ""), A4_W - 2 * pdf.margin, 9.5)
    y += max(42, len(tp.get("design_brief", "")) // 85 * 13 + 14)
    pdf.page.paragraph(pdf.margin, y, tp.get("garment_description", ""), A4_W - 2 * pdf.margin, 9.5)
    y += max(42, len(tp.get("garment_description", "")) // 85 * 13 + 14)
    y = pdf.kv(y, "Target Audience", tp.get("target_audience", ""), label_w=100)
    y = pdf.kv(y, "Design ID", f"#{design.get('id')} (FashionForge AI — not supplier certified)", label_w=100)

    # BOM
    y = pdf.new_page_header("Bill of Materials (BOM)")
    y = pdf.bullets(y, ["All BOM items below are planning estimates (supplier_verified: false). Confirm composition and yardage with supplier mill certificates and a sample marker."], size=8.8)
    y += 4
    bom_rows = [
        [b.get("id", ""), b.get("component", ""), b.get("material", ""), f"{b.get('qty_estimate', 0)} {b.get('unit', '')}", b.get("placement", ""), "No"]
        for b in tp.get("materials_bom", [])
    ]
    y = pdf.table(y, ["ID", "Component", "Material", "Est. Qty", "Placement", "Verif."], bom_rows, [40, 88, 145, 58, 170, 34], font_size=8.0)

    # Measurements
    y = pdf.new_page_header("Measurement Specification — XS to XXL (cm)")
    ms = tp.get("measurement_spec") or {}
    sizes = ms.get("sizes") or ["XS", "S", "M", "L", "XL", "XXL"]
    y = pdf.kv(y, "Unit / Base Size", f"{ms.get('unit', 'cm')} / Base {ms.get('base_size', 'M')}", label_w=100)
    y = pdf.bullets(y, [DISCLAIMER_MEASUREMENTS], size=8.5)
    y += 4
    mrows = []
    for r in ms.get("rows", []):
        g = r.get("graded") or {}
        mrows.append([r.get("pom", ""), f"{r.get('base_cm', 0)} ±{r.get('tolerance_cm', 0.5)}"] + [str(g.get(s, r.get("base_cm", 0))) for s in sizes])
    headers = ["Point of Measure (POM)", "Base ± Tol"] + sizes
    widths = [158, 68] + [45.3] * len(sizes[:6])
    if len(sizes) != 6:
        rem = A4_W - 2 * pdf.margin - 226
        widths = [158, 68] + [rem / max(1, len(sizes))] * len(sizes)
    y = pdf.table(y, headers[:len(widths)], mrows, widths, font_size=7.8)

    # Stitching & construction
    y = pdf.new_page_header("Construction Sequence & Stitching Schedule")
    y = pdf.section(y, "Stitching & Seam Schedule")
    st_rows = [[s.get("area", ""), s.get("stitch", ""), s.get("seam", ""), str(s.get("spi", "")), s.get("notes", "")] for s in tp.get("stitching_and_seams", [])]
    y = pdf.table(y, ["Area", "Stitch", "Seam Class", "SPI", "Notes"], st_rows, [92, 104, 56, 28, 229], font_size=7.8)
    y = pdf.section(y, "Construction Sequence (Draft Steps — Verify on Sample)")
    y = pdf.bullets(y, tp.get("construction_notes") or [], size=9.0)

    # Care, labels, QC, costing, sign-off
    y = pdf.new_page_header("Care, Packaging, Quality Control & Sign-Off")
    y = pdf.section(y, "Care Instructions (Unverified Template)")
    y = pdf.bullets(y, tp.get("care_instructions") or [], size=8.8)
    y = pdf.section(y, "Label & Packaging")
    y = pdf.bullets(y, tp.get("label_packaging") or [], size=8.8)
    y = pdf.section(y, "Quality Checkpoints")
    y = pdf.bullets(y, tp.get("quality_checkpoints") or [], size=8.8)

    y = pdf.ensure(90, y)
    y = pdf.section(y, "Costing Worksheet (User-Quoted Inputs Only)")
    c = tp.get("costing") or {}
    def fmtc(v: Any) -> str:
        return "— (not entered)" if v is None else f"{v} {c.get('currency', 'USD')}"
    y = pdf.table(
        y,
        ["Component", "Value"],
        [
            ["Fabric cost / unit", fmtc(c.get("fabric_cost_per_unit"))],
            ["Trim cost / unit", fmtc(c.get("trim_cost_per_unit"))],
            ["Labor (CMT) / unit", fmtc(c.get("labor_cost_per_unit"))],
        ],
        [220, 289],
        font_size=8.8,
    )
    y = pdf.kv(y, "Costing Notes", c.get("notes", ""), label_w=90)

    y = pdf.ensure(85, y)
    y = pdf.section(y, "Disclaimers & Approval Sign-Off")
    y = pdf.bullets(y, tp.get("disclaimers") or [DISCLAIMER_MEASUREMENTS, DISCLAIMER_MATERIALS], size=8.2)
    y += 12
    y = pdf.ensure(50, y)
    p = pdf.page
    for i, role in enumerate(("Pattern Maker", "Technical Designer", "Production / QA")):
        bx = pdf.margin + i * 176
        p.line(bx, y + 20, bx + 152, y + 20, color="#5a5249", width=0.7)
        p.text(bx, y + 26, f"{role} — Signature / Date", 8, color="#5a5249")
    return pdf.finish()


def spec_json_bytes(design: dict[str, Any], tp: dict[str, Any]) -> bytes:
    from datetime import datetime, timezone
    payload = {
        **design,
        "techpack": tp,
        "exported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "generator": APP_NAME,
        "generator_version": APP_VERSION,
        "honesty_note": "Parametric vector technical design export. Patterns, measurements and BOM are unverified planning templates.",
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def spec_md(design: dict[str, Any], tp: dict[str, Any]) -> str:
    lines = [
        f"# {design.get('name', 'Design')} — FashionForge Design Specification",
        "",
        f"- **Design ID:** {design.get('id')}  |  **Tech Pack Version:** {tp.get('version', '')}",
        f"- **Category:** {design.get('category', '')}  |  **Status:** {design.get('status', '')}  |  **Season:** {design.get('season', '')}",
        f"- **Garment type:** {design.get('garment_type', '')}  |  **Source:** {design.get('source', '')}",
        f"- **Occasion:** {design.get('occasion', '')}  |  **Silhouette:** {design.get('silhouette', '')}",
        f"- **Neckline:** {design.get('neckline', '')}  |  **Sleeve:** {design.get('sleeve_design', '')}",
        f"- **Length:** {design.get('length', '')}  |  **Pattern direction:** {design.get('pattern_direction', '')}",
        f"- **Fabric:** {design.get('fabric_name', '')} (`{design.get('fabric_id')}`)  |  **Seam allowance:** {design.get('seam_allowance_mm', 10)} mm",
        f"- **Palette:** {' '.join(design.get('color_palette') or [])}",
        "",
        "## Design Brief",
        tp.get("design_brief", "") or design.get("description", ""),
        "",
        "## Garment Description",
        tp.get("garment_description", ""),
        "",
        "## Decorative Details & Style Tags",
        f"- Details: {', '.join(design.get('decorative_details') or []) or 'None'}",
        f"- Tags: {', '.join(design.get('style_tags') or []) or '—'}",
        "",
        "## Materials Bill of Materials (Estimated — supplier_verified: false)",
        "",
        "| ID | Component | Material | Est. Qty | Placement | Notes |",
        "|---|---|---|---|---|---|",
    ]
    for b in tp.get("materials_bom", []):
        lines.append(f"| {b.get('id', '')} | {b.get('component', '')} | {b.get('material', '')} | {b.get('qty_estimate', 0)} {b.get('unit', '')} | {b.get('placement', '')} | {b.get('notes', '')} |")

    ms = tp.get("measurement_spec") or {}
    sizes = ms.get("sizes") or ["XS", "S", "M", "L", "XL", "XXL"]
    lines += ["", f"## Measurement Spec (Unit: {ms.get('unit', 'cm')}, Base: {ms.get('base_size', 'M')}) — Unverified Template", ""]
    lines.append("| POM | Base ± Tol | " + " | ".join(sizes) + " |")
    lines.append("|---|---|" + "---|" * len(sizes))
    for r in ms.get("rows", []):
        g = r.get("graded") or {}
        lines.append(f"| {r.get('pom', '')} | {r.get('base_cm', 0)} ±{r.get('tolerance_cm', 0.5)} | " + " | ".join(str(g.get(s, r.get("base_cm", 0))) for s in sizes) + " |")

    lines += ["", "## Construction Notes", ""]
    for n in tp.get("construction_notes", []):
        lines.append(f"- {n}")
    lines += ["", "## Stitching & Seam Schedule", "", "| Area | Stitch | Seam | SPI | Notes |", "|---|---|---|---|---|"]
    for s in tp.get("stitching_and_seams", []):
        lines.append(f"| {s.get('area', '')} | {s.get('stitch', '')} | {s.get('seam', '')} | {s.get('spi', '')} | {s.get('notes', '')} |")

    lines += ["", "## Care Instructions (Unverified)"]
    for c in tp.get("care_instructions", []):
        lines.append(f"- {c}")
    lines += ["", "## Label & Packaging"]
    for c in tp.get("label_packaging", []):
        lines.append(f"- {c}")
    lines += ["", "## Quality Checkpoints"]
    for c in tp.get("quality_checkpoints", []):
        lines.append(f"- {c}")
    c = tp.get("costing") or {}
    lines += [
        "",
        "## Costing (Supplier Quotes Only)",
        f"- Fabric / unit: {c.get('fabric_cost_per_unit') if c.get('fabric_cost_per_unit') is not None else 'not entered (null)'}",
        f"- Trim / unit: {c.get('trim_cost_per_unit') if c.get('trim_cost_per_unit') is not None else 'not entered (null)'}",
        f"- Labor / unit: {c.get('labor_cost_per_unit') if c.get('labor_cost_per_unit') is not None else 'not entered (null)'}",
        f"- Notes: {c.get('notes', '')}",
        "",
        "## Production & Technical Notes",
        tp.get("production_notes", ""),
        "",
        tp.get("tech_notes", ""),
        "",
        "## Disclaimers",
    ]
    for d in tp.get("disclaimers") or [DISCLAIMER_MEASUREMENTS, DISCLAIMER_MATERIALS]:
        lines.append(f"- {d}")
    lines.append("- Illustrations are parametric vector flats, not photorealistic AI renders or 3D cloth simulations.")
    return "\n".join(lines) + "\n"


def bom_csv(tp: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "component", "material", "specification", "placement", "qty_estimate", "unit", "supplier_verified", "notes"])
    for b in tp.get("materials_bom", []):
        w.writerow([
            b.get("id", ""), b.get("component", ""), b.get("material", ""), b.get("specification", ""),
            b.get("placement", ""), b.get("qty_estimate", 0), b.get("unit", ""), "false", b.get("notes", ""),
        ])
    w.writerow(["# NOTE", DISCLAIMER_MATERIALS, "", "", "", "", "", "false", ""])
    return buf.getvalue()


def measurements_csv(tp: dict[str, Any]) -> str:
    ms = tp.get("measurement_spec") or {}
    sizes = ms.get("sizes") or ["XS", "S", "M", "L", "XL", "XXL"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["pom", "unit", "base_size", "base_cm", "tolerance_cm"] + sizes)
    for r in ms.get("rows", []):
        g = r.get("graded") or {}
        w.writerow([r.get("pom", ""), ms.get("unit", "cm"), ms.get("base_size", "M"), r.get("base_cm", 0), r.get("tolerance_cm", 0.5)] + [g.get(s, r.get("base_cm", 0)) for s in sizes])
    w.writerow(["# DISCLAIMER: " + DISCLAIMER_MEASUREMENTS])
    return buf.getvalue()


def pattern_svg_for(design: dict[str, Any]) -> str:
    p = pattern_for_design(design)
    return p.get("svg") or '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><text x="10" y="50">Pattern unavailable</text></svg>'


def techpack_zip(design: dict[str, Any], tp: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    vdoc = design.get("vector_doc") or {}
    front_svg = render_svg(vdoc, "front") if vdoc else render_illustrations({"version": "1.0", "views": {}}).get("front", "")
    back_svg = render_svg(vdoc, "back") if vdoc else ""
    side_svg = render_svg(vdoc, "side") if vdoc else ""
    readme = (
        f"{APP_NAME} — Complete Tech Pack Bundle\n"
        f"Design: {design.get('name')} (ID #{design.get('id')})\n"
        f"Version: {tp.get('version', '0.1-draft')}\n\n"
        "Contents:\n"
        "  README.txt          This guide and disclaimers\n"
        "  design-brief.pdf    Two-page illustrated design brief (vector flats)\n"
        "  techpack.pdf        Full multi-page technical package\n"
        "  spec.json           Structured machine-readable specification\n"
        "  spec.md             Human-readable Markdown specification\n"
        "  bom.csv             Bill of materials (estimated, supplier_verified=false)\n"
        "  measurements.csv    Graded measurement table (XS-XXL, unverified template)\n"
        "  pattern.svg         Parametric pattern drafting template (SVG)\n"
        "  front.svg, back.svg, side.svg   Standalone technical flat SVGs\n\n"
        f"DISCLAIMER: {DISCLAIMER_MEASUREMENTS}\n{DISCLAIMER_MATERIALS}\n"
        "Costing fields are intentionally null unless you entered supplier quotes yourself.\n"
        "No external photorealistic AI image model was used to create the flats.\n"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
        zf.writestr("design-brief.pdf", brief_pdf(design, tp))
        zf.writestr("techpack.pdf", techpack_pdf(design, tp))
        zf.writestr("spec.json", spec_json_bytes(design, tp))
        zf.writestr("spec.md", spec_md(design, tp).encode("utf-8"))
        zf.writestr("bom.csv", bom_csv(tp).encode("utf-8-sig"))
        zf.writestr("measurements.csv", measurements_csv(tp).encode("utf-8-sig"))
        zf.writestr("pattern.svg", pattern_svg_for(design).encode("utf-8"))
        zf.writestr("front.svg", (front_svg or "").encode("utf-8"))
        zf.writestr("back.svg", (back_svg or "").encode("utf-8"))
        zf.writestr("side.svg", (side_svg or "").encode("utf-8"))
    return buf.getvalue()


def _solidify_svg(svg: str) -> str:
    """Replace url(#...) paint references with solid hex stops so PDF draw_svg renders cleanly."""
    if not svg or "<svg" not in svg:
        return ""
    grad_fills: dict[str, str] = {}
    for gm in re.finditer(r'<(linearGradient|radialGradient|pattern)\b[^>]*id=["\']([^"\']+)["\'][^>]*>(.*?)</\1>', svg, flags=re.S | re.I):
        gid = gm.group(2)
        body = gm.group(3)
        sm = re.search(r'stop-color=["\']([^"\']+)["\']', body)
        if sm:
            grad_fills[gid] = _safe_hex(sm.group(1), "#c9b48f") or "#c9b48f"
    # Handle self-closing linearGradient too (rare)
    def repl(m: re.Match) -> str:
        gid = m.group(1)
        return f'fill="{grad_fills.get(gid, "#c9b48f")}"'
    out = re.sub(r'fill=["\']url\(#([^\)]+)\)["\']', repl, svg)
    out = re.sub(r'stroke=["\']url\(#([^\)]+)\)["\']', lambda m: f'stroke="{grad_fills.get(m.group(1), "#5a5249")}"', out)
    return out


def collection_pdf(coll: dict[str, Any], designs: list[dict[str, Any]], summary: dict[str, Any]) -> bytes:
    pdf = PDFBuilder(f"{coll.get('name', 'Collection')} — Collection Summary")
    y = pdf.start_page(f"Collection Summary — {coll.get('name', '')}")
    y = pdf.kv(y, "Season", coll.get("season", ""), label_w=100)
    y = pdf.kv(y, "Theme / Aesthetic", f"{coll.get('theme', '')} · {coll.get('aesthetic', '')}", label_w=100)
    y = pdf.kv(y, "Design Count", str(summary.get("design_count", len(designs))), label_w=100)
    if coll.get("description"):
        y = pdf.kv(y, "Description", coll["description"][:350], label_w=100)
    y = pdf.section(y, "Collection Color Palette")
    y = pdf.swatches(y, coll.get("palette") or (summary.get("palettes")[0] if summary.get("palettes") else []) or [], label="Collection Palette")

    y = pdf.section(y, f"Lineup Preview (Up to 8 Designs — Vector Technical Flats)")
    y = pdf.ensure(120, y)
    thumbs = designs[:8]
    margin = pdf.margin
    total_w = A4_W - 2 * margin
    cols = 4
    gap = 8.0
    cell_w = (total_w - (cols - 1) * gap) / cols
    cell_h = 135.0
    for idx, d in enumerate(thumbs):
        r, c = divmod(idx, cols)
        bx = margin + c * (cell_w + gap)
        by = y + r * (cell_h + 26)
        if by + cell_h > A4_H - 75:
            y = pdf.new_page_header("Collection Lineup Preview (continued)") - 12
            by = y + (r % 2) * (cell_h + 26) if r >= 4 else y
            if r == 4:
                by = y
        vdoc = d.get("vector_doc")
        if vdoc:
            draw_vector_doc_pdf(pdf.page, vdoc, "front", bx, by, cell_w, cell_h - 22)
        pdf.page.text(bx + cell_w / 2.0, by + cell_h - 6, d.get("name", "")[:24], 7.8, bold=True, align="center", color="#2b2623")
    rows_used = math.ceil(len(thumbs) / cols) if thumbs else 1
    y = y + rows_used * (cell_h + 26) + 8

    y = pdf.section(y, "Lineup Table")
    lrows = [[d.get("name", ""), d.get("category", ""), d.get("status", ""), d.get("fabric_name", ""), " ".join(d.get("color_palette") or [])] for d in designs]
    y = pdf.table(y, ["Design", "Category", "Status", "Fabric", "Palette Hex"], lrows, [130, 68, 78, 105, 128], font_size=7.6)

    y = pdf.section(y, "Fabric Direction Summary (Reference)")
    fabs = summary.get("fabrics") or []
    if fabs:
        y = pdf.bullets(y, [f"{f}" for f in fabs[:12]], size=8.8)
    else:
        y = pdf.bullets(y, [d.get("fabric_name", "") for d in designs if d.get("fabric_name")][:10] or ["No fabrics assigned yet."], size=8.8)
    pdf.page.paragraph(pdf.margin, max(y + 4, A4_H - 86), "Note: lineups and materials are design-studio planning references, not market-verified demand or certified supplier specs.", A4_W - 2 * margin, 8, color="#6d675f")
    return pdf.finish()


def collection_md(coll: dict[str, Any], designs: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    lines = [
        f"# Collection Summary — {coll.get('name', '')}",
        "",
        f"- **Season:** {coll.get('season', '')}",
        f"- **Theme:** {coll.get('theme', '')}",
        f"- **Aesthetic:** {coll.get('aesthetic', '')}",
        f"- **Design count:** {summary.get('design_count', len(designs))}",
        f"- **Palette:** {' '.join(coll.get('palette') or [])}",
        "",
        "## Description",
        coll.get("description", "") or "—",
        "",
        "## Lineups",
        "",
        "| ID | Name | Category | Status | Garment Type | Fabric | Palette |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in designs:
        lines.append(f"| {d.get('id')} | {d.get('name', '')} | {d.get('category', '')} | {d.get('status', '')} | {d.get('garment_type', '')} | {d.get('fabric_name', '')} | {' '.join(d.get('color_palette') or [])} |")
    lines += ["", "## Categories & Status Breakdown", ""]
    for k, v in (summary.get("categories") or {}).items():
        lines.append(f"- {k}: {v} designs")
    for k, v in (summary.get("statuses") or {}).items():
        lines.append(f"- {k}: {v} designs")
    lines += ["", f"_{summary.get('notes', '')}_", ""]
    return "\n".join(lines)


def moodboard_pdf(board: dict[str, Any]) -> bytes:
    pdf = PDFBuilder(f"{board.get('name', 'Moodboard')} — Moodboard Report")
    y = pdf.start_page(f"Moodboard — {board.get('name', '')}")
    y = pdf.kv(y, "Theme", board.get("theme", ""), label_w=100)
    y = pdf.kv(y, "Aesthetic / Occasion", f"{board.get('aesthetic', '')} · {board.get('occasion', '')}", label_w=100)
    y = pdf.kv(y, "Item Count", str(board.get("item_count", len(board.get("items") or []))), label_w=100)
    y = pdf.section(y, "Moodboard Color Palette")
    y = pdf.swatches(y, board.get("palette") or [], label="Curated Palette")

    items = board.get("items") or []
    margin = pdf.margin
    total_w = A4_W - 2 * pdf.margin

    # Visual collage panel rendering vector items via PDF vector paths + labeled placeholder frames for raster images
    y = pdf.section(y, "Board Preview (Vector Elements Rendered; Raster Frames Labeled)")
    panel_h = 260.0
    y = pdf.ensure(panel_h + 30, y)
    bx, by, bw, bh = margin, y, total_w, panel_h
    pdf.page.rect(bx, by, bw, bh, fill="#f5f2eb", stroke="#d8d1c4", line_width=0.8)

    # Logical board is 1200x820 — map proportionally into panel
    lw, lh = 1200.0, 820.0
    sc = min(bw / lw, bh / lh)
    ox = bx + (bw - lw * sc) / 2.0
    oy = by + (bh - lh * sc) / 2.0

    swatch_count = 0
    rendered_notes: list[str] = []
    image_labels: list[str] = []

    for it in items[:80]:
        if not isinstance(it, dict):
            continue
        try:
            ix = ox + float(it.get("x", 0)) * sc
            iy = oy + float(it.get("y", 0)) * sc
            iw = max(6.0, float(it.get("w", 100)) * sc)
            ih = max(6.0, float(it.get("h", 100)) * sc)
        except (TypeError, ValueError):
            continue
        if ix + iw < bx or ix > bx + bw or iy + ih < by or iy > by + bh:
            continue
        kind = str(it.get("kind") or "note")
        svg = it.get("svg")
        if isinstance(svg, str) and svg and kind != "note":
            pdf.page.draw_svg(_solidify_svg(svg), ix, iy, iw, ih)
        elif kind == "swatch" or kind == "palette":
            swatch_count += 1
            col = _safe_hex(it.get("color") or it.get("fill") or (board.get("palette") or ["#c9b48f"])[0], "#c9b48f") or "#c9b48f"
            pdf.page.rect(ix, iy, iw, ih, fill=col, stroke="#5a5249", line_width=0.4)
            if ih > 14:
                pdf.page.text(ix + iw / 2.0, iy + ih / 2.0 + 3, col, 6.5, align="center", color="#1e1c1a")
        elif kind == "fabric":
            col = _safe_hex(it.get("color") or "#b8a98e", "#b8a98e") or "#b8a98e"
            pdf.page.rect(ix, iy, iw, ih, fill=col, stroke="#5a5249", line_width=0.5)
            pdf.page.text(ix + 3, iy + 9, str(it.get("title") or it.get("fabric_name") or "Fabric")[:22], 6.5, bold=True)
        elif kind == "note":
            txt = str(it.get("text") or it.get("title") or "Note")
            rendered_notes.append(txt)
            pdf.page.rect(ix, iy, iw, ih, fill="#fbf5dc", stroke="#d9cfa8", line_width=0.5)
            pdf.page.paragraph(ix + 4, iy + 4, txt[:180], max(20, iw - 8), 7.0, color="#4d4638")
        else:
            # image / sketch without inline svg -> honest placeholder frame
            label = str(it.get("title") or it.get("original_name") or (it.get("src") or "Image reference").split("/")[-1])[:28]
            image_labels.append(label)
            pdf.page.rect(ix, iy, iw, ih, fill="#ece8df", stroke="#b8b0a2", line_width=0.7)
            pdf.page.line(ix, iy, ix + iw, iy + ih, color="#cfc8bc", width=0.5)
            pdf.page.line(ix + iw, iy, ix, iy + ih, color="#cfc8bc", width=0.5)
            pdf.page.text(ix + iw / 2.0, iy + ih / 2.0 - 4, "IMAGE REFERENCE", 6.5, bold=True, align="center", color="#6d675f")
            pdf.page.text(ix + iw / 2.0, iy + ih / 2.0 + 7, label, 6, align="center", color="#5a5249")

    y = by + bh + 14
    pdf.page.paragraph(
        pdf.margin, y,
        "Note: vector sketch, fabric and croquis items are drawn as real PDF vector art. Uploaded raster references remain viewable in the "
        "interactive studio board and full collage PNG export; here they are represented by labeled placeholder frames (no unverified raster re-encoding).",
        total_w, 8, color="#6d675f",
    )
    y += 30

    if board.get("styling_notes"):
        y = pdf.section(y, "Styling Notes")
        pdf.page.paragraph(pdf.margin, y, str(board["styling_notes"]), total_w, 9.0)
        y += max(40, len(str(board["styling_notes"])) // 90 * 12 + 12)

    y = pdf.section(y, "Item Inventory & Notes")
    inv_rows = []
    for i, it in enumerate(items[:80]):
        if not isinstance(it, dict):
            continue
        kind = it.get("kind", "")
        title = it.get("title") or it.get("fabric_name") or it.get("name") or ""
        txt = str(it.get("text") or "")[:110]
        inv_rows.append([str(i + 1), kind, str(title)[:38], txt])
    y = pdf.table(y, ["#", "Kind", "Label / Title", "Note Text"], inv_rows or [["—", "—", "Board has no items yet", ""]], [24, 58, 175, 252], font_size=7.8)
    return pdf.finish()


def _draw_local_poly(
    page: Any,
    pts: Any,
    piece_x_cm: float,
    piece_y_cm: float,
    origin_x: float,
    origin_y_top: float,
    pt_per_cm: float,
    *,
    close: bool = True,
) -> str:
    if not isinstance(pts, list) or len(pts) < 2:
        return ""
    coords: list[tuple[float, float]] = []
    for p in pts[:2000]:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            try:
                lx, ly = float(p[0]), float(p[1])
            except (TypeError, ValueError):
                continue
            sx = piece_x_cm + lx
            sy = piece_y_cm + ly
            coords.append((origin_x + sx * pt_per_cm, origin_y_top + sy * pt_per_cm))
    if len(coords) < 2:
        return ""
    d = "M " + " L ".join(f"{x:.3f} {y:.3f}" for x, y in coords) + (" Z" if close else "")
    tx = lambda v: float(v)
    ty = lambda v: page.height - float(v)
    return d, tx, ty


def pattern_pdf(pattern: dict[str, Any]) -> bytes:
    block_name = str(pattern.get("block_name") or pattern.get("block") or "Pattern")
    pdf = PDFBuilder(f"{block_name} — Pattern Sheet")
    y = pdf.start_page(f"Parametric Pattern Sheet — {block_name}")
    y = pdf.kv(y, "Units / Scale", f"{pattern.get('units', 'cm')} (drafting sheet scale {pattern.get('unit_scale', 10)} units/cm)", label_w=115)
    y = pdf.kv(y, "Sheet Size", f"{pattern.get('sheet_width_cm')} × {pattern.get('sheet_height_cm')} cm", label_w=115)
    y = pdf.kv(y, "Seam Allowance", f"{pattern.get('seam_allowance_mm')} mm (verify in settings)", label_w=115)
    y = pdf.kv(y, "Fit / Silhouette", f"{pattern.get('silhouette', '')} · neckline: {pattern.get('neckline', '')}", label_w=115)
    y = pdf.kv(y, "Factors", f"sleeve {pattern.get('sleeve_length_factor')} · length {pattern.get('length_factor')}", label_w=115)

    y = pdf.section(y, "Pattern Layout (Vector Draft — Pieces at Computed Positions)")
    margin = pdf.margin
    box_w = A4_W - 2 * margin
    box_h = 355.0
    sw_cm = max(1.0, float(pattern.get("sheet_width_cm") or 160))
    sh_cm = max(1.0, float(pattern.get("sheet_height_cm") or 120))
    sc = min(box_w / sw_cm, box_h / sh_cm)
    ox = margin + (box_w - sw_cm * sc) / 2.0
    oy = y + (box_h - sh_cm * sc) / 2.0
    p = pdf.page
    p.rect(ox, oy, sw_cm * sc, sh_cm * sc, fill="#fffdf8", stroke="#4d463e", line_width=0.8)

    # 10 cm grid + ruler marks
    for gx in range(0, int(sw_cm) + 1, 10):
        xx = ox + gx * sc
        p.line(xx, oy, xx, oy + sh_cm * sc, color="#e7e0d4", width=0.35)
        p.text(xx + 1, oy - 3, str(gx), 5.5, color="#7d756b")
    for gy in range(0, int(sh_cm) + 1, 10):
        yy = oy + gy * sc
        p.line(ox, yy, ox + sw_cm * sc, yy, color="#e7e0d4", width=0.35)
        p.text(ox - 13, yy + 2, str(gy), 5.5, color="#7d756b")

    pieces = pattern.get("pieces") or []
    for piece in pieces[:40]:
        if not isinstance(piece, dict):
            continue
        try:
            px_cm = float(piece.get("x", 0))
            py_cm = float(piece.get("y", 0))
        except (TypeError, ValueError):
            continue
        tx = lambda v: float(v)
        ty = lambda v: p.height - float(v)

        def local_d(pts: Any, close: bool = True) -> str:
            if not isinstance(pts, list) or len(pts) < 2:
                return ""
            out = []
            for pt in pts[:1500]:
                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    try:
                        lx, ly = float(pt[0]), float(pt[1])
                    except (TypeError, ValueError):
                        continue
                    out.append(f"{ox + (px_cm + lx) * sc:.3f} {oy + (py_cm + ly) * sc:.3f}")
            if len(out) < 2:
                return ""
            return "M " + " L ".join(out) + (" Z" if close else "")

        sa = piece.get("seam_allowance_outline")
        if pattern.get("include_seam_allowance", True) and isinstance(sa, list) and len(sa) >= 2:
            d_sa = local_d(sa, True)
            if d_sa:
                sa_ops = path_to_pdf_ops(d_sa, tx, ty, fill=None, stroke=_hex_color("#8c1d2f"), line_width=0.45)
                p.add("q", "[2 2] 0 d", *sa_ops, "[] 0 d", "Q")
        d_out = local_d(piece.get("outline"), True)
        if d_out:
            for op in path_to_pdf_ops(d_out, tx, ty, fill=None, stroke=_hex_color("#1e1c1a"), line_width=0.85):
                p.add(op)

        for dart in (piece.get("darts") or [])[:12]:
            if isinstance(dart, list) and len(dart) >= 3:
                dd = local_d(dart, True)
                if dd:
                    for op in path_to_pdf_ops(dd, tx, ty, fill=None, stroke=_hex_color("#5a5249"), line_width=0.45):
                        p.add(op)

        gl = piece.get("grainline") or {}
        g_from, g_to = gl.get("from"), gl.get("to")
        if isinstance(g_from, list) and isinstance(g_to, list) and len(g_from) >= 2 and len(g_to) >= 2:
            d_gl = local_d([g_from, g_to], False)
            if d_gl:
                for op in path_to_pdf_ops(d_gl, tx, ty, fill=None, stroke=_hex_color("#3b2f2a"), line_width=0.5):
                    p.add(op)

        # Piece label at piece centroid/bbox top-left
        outline = piece.get("outline") or []
        if outline and isinstance(outline[0], (list, tuple)):
            xs = [float(pt[0]) for pt in outline[:200] if isinstance(pt, (list, tuple)) and len(pt) >= 2]
            ys = [float(pt[1]) for pt in outline[:200] if isinstance(pt, (list, tuple)) and len(pt) >= 2]
            if xs and ys:
                lx_pdf = ox + (px_cm + min(xs)) * sc
                ly_pdf = oy + (py_cm + max(0.5, (max(ys) - min(ys)) * 0.25)) * sc
                p.text(lx_pdf, ly_pdf, str(piece.get("name") or piece.get("id") or "Piece")[:24], 6.2, bold=True, color="#1e1c1a")
                p.text(lx_pdf, ly_pdf + 8, f"Cut {piece.get('quantity', 1)}", 5.5, color="#5a5249")

    y = oy + box_h + 16
    y = pdf.ensure(50, y)
    y = pdf.bullets(y, [
        f"Piece count on sheet: {len(pieces)}. Dashed red = seam allowance outline; solid black = cut/stitch line; inner shapes = darts.",
        str(pattern.get("disclaimer") or "Unverified parametric drafting template."),
    ], size=8.4)

    y = pdf.new_page_header("Measurements, Ease & Sewing Order")
    mtable = pattern.get("measurement_table") or []
    mrows = [[r.get("label", ""), str(r.get("body_cm", "")), str(r.get("finished_cm", "")), str(r.get("ease_cm", ""))] for r in mtable if isinstance(r, dict)]
    y = pdf.section(y, "Body vs. Finished Garment Measurements (cm)")
    y = pdf.table(y, ["Measurement", "Body (cm)", "Finished (cm)", "Ease (cm)"], mrows or [["—", "—", "—", "—"]], [225, 95, 100, 89], font_size=8.5)
    y = pdf.section(y, "Sewing Order (Draft Sequence)")
    y = pdf.bullets(y, [str(s) for s in (pattern.get("sewing_order") or [])][:30], size=8.8)
    y = pdf.ensure(55, y)
    pdf.page.paragraph(pdf.margin, y + 4, f"DISCLAIMER: {pattern.get('disclaimer', '')}", A4_W - 2 * margin, 8.2, color="#7e2636")
    return pdf.finish()
