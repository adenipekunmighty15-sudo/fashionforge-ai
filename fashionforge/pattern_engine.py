"""Parametric 2D garment pattern drafting engine.

All geometry is in centimetres; ``unit_scale = 10`` means 1 cm = 10 SVG units.
Piece outlines are local to their piece origin (0,0) with all coordinates >= 0.
Every output is an educational drafting template, NOT a verified production
pattern — see ``disclaimer``.
"""

from __future__ import annotations

import math
from html import escape
from typing import Any

from .config import PATTERN_DISCLAIMER, normalize_category


def _fmt(v: Any) -> str:
    try:
        n = float(v)
    except (TypeError, ValueError):
        n = 0.0
    if not math.isfinite(n):
        n = 0.0
    if abs(n - round(n)) < 1e-6:
        return str(int(round(n)))
    return f"{n:.2f}".rstrip("0").rstrip(".")


DEFAULT_MEASUREMENTS: dict[str, float] = {
    "bust": 92.0,
    "waist": 74.0,
    "hip": 98.0,
    "shoulder_width": 39.0,
    "back_length": 40.0,
    "sleeve_length": 58.0,
    "armhole_depth": 22.0,
    "neck_circ": 37.0,
    "bicep": 32.0,
    "wrist": 16.0,
    "torso_length": 60.0,
    "inseam": 76.0,
    "outseam": 102.0,
    "thigh": 58.0,
    "knee": 40.0,
    "skirt_length": 65.0,
    "hem_circ": 104.0,
    "height": 168.0,
}

MEASUREMENT_FIELDS: list[dict[str, Any]] = [
    {"key": "bust", "label": "Bust circumference", "unit": "cm", "min": 60, "max": 160},
    {"key": "waist", "label": "Waist circumference", "unit": "cm", "min": 50, "max": 150},
    {"key": "hip", "label": "Hip circumference", "unit": "cm", "min": 65, "max": 170},
    {"key": "shoulder_width", "label": "Shoulder width", "unit": "cm", "min": 28, "max": 60},
    {"key": "back_length", "label": "Back neck to waist", "unit": "cm", "min": 30, "max": 55},
    {"key": "sleeve_length", "label": "Sleeve length", "unit": "cm", "min": 10, "max": 80},
    {"key": "armhole_depth", "label": "Armhole depth", "unit": "cm", "min": 15, "max": 32},
    {"key": "neck_circ", "label": "Neck circumference", "unit": "cm", "min": 28, "max": 52},
    {"key": "bicep", "label": "Bicep circumference", "unit": "cm", "min": 20, "max": 52},
    {"key": "wrist", "label": "Wrist circumference", "unit": "cm", "min": 12, "max": 26},
    {"key": "torso_length", "label": "Torso length", "unit": "cm", "min": 45, "max": 85},
    {"key": "inseam", "label": "Inseam", "unit": "cm", "min": 55, "max": 100},
    {"key": "outseam", "label": "Outseam", "unit": "cm", "min": 80, "max": 125},
    {"key": "thigh", "label": "Thigh circumference", "unit": "cm", "min": 38, "max": 90},
    {"key": "knee", "label": "Knee circumference", "unit": "cm", "min": 28, "max": 62},
    {"key": "skirt_length", "label": "Skirt length", "unit": "cm", "min": 30, "max": 110},
    {"key": "hem_circ", "label": "Desired hem circumference", "unit": "cm", "min": 70, "max": 300},
    {"key": "height", "label": "Body height", "unit": "cm", "min": 140, "max": 205},
]

FIELD_BOUNDS = {f["key"]: (float(f["min"]), float(f["max"])) for f in MEASUREMENT_FIELDS}

SIZE_PRESETS: dict[str, dict[str, float]] = {
    "XS": {"bust": 84, "waist": 66, "hip": 90, "shoulder_width": 36, "bicep": 28, "thigh": 54, "knee": 37},
    "S": {"bust": 88, "waist": 70, "hip": 94, "shoulder_width": 37.5, "bicep": 30, "thigh": 56, "knee": 38.5},
    "M": {"bust": 92, "waist": 74, "hip": 98, "shoulder_width": 39, "bicep": 32, "thigh": 58, "knee": 40},
    "L": {"bust": 98, "waist": 80, "hip": 104, "shoulder_width": 41, "bicep": 34, "thigh": 62, "knee": 42},
    "XL": {"bust": 104, "waist": 86, "hip": 110, "shoulder_width": 43, "bicep": 36, "thigh": 66, "knee": 44},
    "XXL": {"bust": 112, "waist": 94, "hip": 118, "shoulder_width": 45, "bicep": 39, "thigh": 70, "knee": 46},
}

BLOCKS: list[dict[str, Any]] = [
    {"id": "dress_bodice_skirt", "name": "Dress (Bodice + Skirt)", "category": "dresses",
     "description": "Fitted bodice front/back with bust and waist darts, drafted skirt panels, sleeve and collar options."},
    {"id": "shirt", "name": "Shirt / Blouse", "category": "shirts",
     "description": "Shirt front with button placket, back yoke, tapered sleeve, collar band and cuff."},
    {"id": "jacket_blazer", "name": "Jacket / Blazer", "category": "jackets",
     "description": "Tailored front with lapel extension, back with center seam, two-piece sleeve and pocket flap."},
    {"id": "trousers", "name": "Trousers", "category": "trousers",
     "description": "Front with fly and pleats, back with seat darts and welt pocket, waistband and pocket bag."},
    {"id": "skirt", "name": "Skirt", "category": "skirts",
     "description": "Front and back skirt panels with waist darts and contour waistband."},
    {"id": "coat", "name": "Coat / Outerwear", "category": "outerwear",
     "description": "Relaxed outerwear front/back with storm yoke, full sleeve, collar and belt."},
]

EASE_PROFILES: dict[str, dict[str, float]] = {
    "fitted": {"bust": 2.0, "waist": 2.0, "hip": 2.0, "bicep": 3.0},
    "standard": {"bust": 6.0, "waist": 6.0, "hip": 6.0, "bicep": 5.0},
    "relaxed": {"bust": 12.0, "waist": 12.0, "hip": 12.0, "bicep": 8.0},
    "oversized": {"bust": 22.0, "waist": 22.0, "hip": 24.0, "bicep": 12.0},
}

SILHOUETTE_FLARE = {
    "fitted": 4.0, "pencil": 4.0, "tailored": 10.0, "straight": 12.0,
    "A-line": 26.0, "a-line": 26.0, "flared": 36.0, "oversized": 42.0, "fluid": 30.0,
}


def blocks_metadata() -> dict[str, Any]:
    return {
        "blocks": BLOCKS,
        "default_measurements": dict(DEFAULT_MEASUREMENTS),
        "measurement_fields": MEASUREMENT_FIELDS,
        "size_presets": SIZE_PRESETS,
        "unit_scale": 10,
        "disclaimer": PATTERN_DISCLAIMER,
    }


def resolve_measurements(partial: dict[str, Any] | None = None) -> dict[str, float]:
    out = dict(DEFAULT_MEASUREMENTS)
    if partial:
        for k, v in partial.items():
            if k in FIELD_BOUNDS:
                try:
                    val = float(v)
                except (TypeError, ValueError):
                    raise ValueError(f"Measurement {k!r} must be numeric")
                if not math.isfinite(val):
                    raise ValueError(f"Measurement {k!r} must be finite")
                lo, hi = FIELD_BOUNDS[k]
                if val < lo or val > hi:
                    raise ValueError(f"Measurement {k!r} must be between {lo} and {hi} cm")
                out[k] = round(val, 2)
    return out


def _r(v: float) -> float:
    return round(float(v), 2)


def _quad(p0: tuple[float, float], pc: tuple[float, float], p1: tuple[float, float], n: int = 8) -> list[tuple[float, float]]:
    pts = []
    for i in range(1, n):
        t = i / n
        u = 1 - t
        x = u * u * p0[0] + 2 * u * t * pc[0] + t * t * p1[0]
        y = u * u * p0[1] + 2 * u * t * pc[1] + t * t * p1[1]
        pts.append((_r(x), _r(y)))
    return pts


def _poly_signed_area(poly: list[tuple[float, float]]) -> float:
    return 0.5 * sum(
        poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
        for i in range(len(poly))
    )


def offset_polygon(poly: list[tuple[float, float]], dist: float) -> list[tuple[float, float]]:
    """Outward polygon offset via averaged normals with clamped miter joins."""
    if dist <= 0 or len(poly) < 3:
        return [(round(x, 2), round(y, 2)) for x, y in poly]
    n = len(poly)
    sign = 1.0 if _poly_signed_area(poly) > 0 else -1.0
    normals: list[tuple[float, float]] = []
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-9:
            normals.append((0.0, 0.0))
        else:
            normals.append((sign * dy / length, -sign * dx / length))
    out: list[tuple[float, float]] = []
    for i in range(n):
        n0 = normals[(i - 1) % n]
        n1 = normals[i]
        bx, by = n0[0] + n1[0], n0[1] + n1[1]
        blen = math.hypot(bx, by)
        if blen < 1e-9:
            bx, by = n1
            blen = 1.0
        bx, by = bx / blen, by / blen
        denom = max(0.42, bx * n1[0] + by * n1[1])
        scale = min(dist / denom, dist * 2.2)
        out.append((_r(poly[i][0] + bx * scale), _r(poly[i][1] + by * scale)))
    return out


def _piece(
    pid: str,
    name: str,
    quantity: int,
    outline: list[tuple[float, float]],
    darts: list[list[tuple[float, float]]] | None = None,
    notches: list[tuple[float, float]] | None = None,
    grainline: tuple[tuple[float, float], tuple[float, float]] | None = None,
    fold_edge: str = "none",
    label_lines: list[str] | None = None,
    dimensions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pts = [(round(x, 2), round(y, 2)) for x, y in outline]
    # Normalize local origin so every coordinate including seam allowance is >= 0.
    min_x = min(p[0] for p in pts)
    min_y = min(p[1] for p in pts)
    shift = lambda p: (_r(p[0] - min_x), _r(p[1] - min_y))
    out_pts = [shift(p) for p in pts]
    xs = [p[0] for p in out_pts]
    ys = [p[1] for p in out_pts]
    gl = grainline or ((min(out_pts, key=lambda p: p[1])[0], _r(min(ys) + 0.15 * (max(ys) - min(ys)))),
                       (min(out_pts, key=lambda p: p[1])[0], _r(min(ys) + 0.85 * (max(ys) - min(ys)))))
    return {
        "id": pid,
        "name": name,
        "quantity": quantity,
        "x": 0.0,
        "y": 0.0,
        "outline": [[x, y] for x, y in out_pts],
        "seam_allowance_outline": [],
        "darts": [[[p[0], p[1]] for p in (shift(d) for d in dart)] for dart in (darts or [])],
        "notches": [[x, y] for x, y in (shift(p) for p in (notches or []))],
        "grainline": {"from": list(shift(gl[0])), "to": list(shift(gl[1]))},
        "fold_edge": fold_edge,
        "label_lines": label_lines or [name, "Cut 1"],
        "dimensions": dimensions or [],
        "_width": _r(max(xs) - min(xs)),
        "_height": _r(max(ys) - min(ys)),
    }


def _quad_pts(p0: tuple[float, float], pc: tuple[float, float], p1: tuple[float, float], n: int = 8) -> list[tuple[float, float]]:
    return [p0] + _quad(p0, pc, p1, n) + [p1]


def _bodice_front(m: dict[str, float], ease: dict[str, float], neckline: str, bodice_len: float) -> dict[str, Any]:
    center_x = 0.0
    shoulder_x = m["shoulder_width"] / 2.0
    neck_w = m["neck_circ"] / 5.0
    side_x = (m["bust"] + ease["bust"]) / 4.0 + 0.5
    neck_drop = {"v-neck": 15.0, "scoop": 9.0, "cowl": 10.0, "boat": 3.5, "crew": 6.0, "square": 8.0}.get(
        str(neckline).lower().strip(), 7.0
    )
    arm_y = m["armhole_depth"]
    # Neckline curve
    outline = _quad_pts((center_x, neck_drop), (neck_w * 0.55, neck_drop * 0.5 + 2.0), (neck_w, 1.2), 6)
    outline.append((shoulder_x, 3.8))
    # Armhole curve sampled into polygon points
    outline += _quad_pts((shoulder_x, 3.8), (side_x + 2.4, arm_y * 0.55), (side_x, arm_y), 9)[1:]
    outline += [(side_x, bodice_len), (center_x, bodice_len)]
    darts = [
        [(side_x, arm_y + 5.0), (side_x - 1.2, arm_y + 7.0), (side_x - 7.5, arm_y + 9.5)],
        [(side_x * 0.52 - 1.5, bodice_len), (side_x * 0.52, bodice_len), (side_x * 0.52, bodice_len - 10.0)],
    ]
    notches = [(side_x, arm_y + 1.0), (side_x, bodice_len - 12.0), (0.0, bodice_len * 0.5)]
    grain = ((side_x * 0.5, 8.0), (side_x * 0.5, bodice_len - 4.0))
    return _piece(
        "bodice_front", "Bodice Front", 1, outline, darts=darts, notches=notches,
        grainline=grain, fold_edge="left",
        label_lines=["Bodice Front", "Grainline on CF fold", "Cut 1"],
        dimensions=[{"label": "Bust 1/4", "value_cm": _r(side_x)}, {"label": "Length", "value_cm": _r(bodice_len)}],
    )


def _bodice_back(m: dict[str, float], ease: dict[str, float], bodice_len: float) -> dict[str, Any]:
    shoulder_x = m["shoulder_width"] / 2.0
    neck_w = m["neck_circ"] / 5.0
    side_x = (m["bust"] + ease["bust"]) / 4.0 + 0.5
    arm_y = m["armhole_depth"]
    outline = _quad_pts((0.0, 2.4), (neck_w * 0.5, 1.2), (neck_w, 0.0), 5)
    outline.append((shoulder_x, 3.8))
    outline += _quad_pts((shoulder_x, 3.8), (side_x + 2.0, arm_y * 0.55), (side_x, arm_y), 9)[1:]
    outline += [(side_x, bodice_len), (0.0, bodice_len)]
    darts = [[(side_x * 0.55 - 1.4, bodice_len), (side_x * 0.55 + 1.4, bodice_len), (side_x * 0.55, bodice_len - 11.0)]]
    notches = [(side_x, arm_y + 1.0), (0.0, bodice_len * 0.55)]
    return _piece(
        "bodice_back", "Bodice Back", 1, outline, darts=darts, notches=notches,
        grainline=((side_x * 0.5, 8.0), (side_x * 0.5, bodice_len - 4.0)), fold_edge="none",
        label_lines=["Bodice Back", "Cut 1"],
        dimensions=[{"label": "Back length", "value_cm": _r(bodice_len)}],
    )


def _skirt_panel(
    pid: str, name: str, m: dict[str, float], ease: dict[str, float],
    length: float, flare: float, fold_edge: str, waist_w: float, hem_w: float,
) -> dict[str, Any]:
    outline = _quad_pts((0.0, 0.0), (waist_w * 0.5, -0.5), (waist_w, 0.0), 5)
    outline += _quad_pts((waist_w, 0.0), (hem_w + 0.8, length * 0.55), (hem_w, length), 8)[1:]
    outline += _quad_pts((hem_w, length), (hem_w * 0.5, length + 1.2), (0.0, length), 6)[1:]
    darts = [
        [(waist_w * 0.30 - 1.0, 0.0), (waist_w * 0.30 + 1.0, 0.0), (waist_w * 0.30, 11.0)],
        [(waist_w * 0.70 - 1.0, 0.0), (waist_w * 0.70 + 1.0, 0.0), (waist_w * 0.70, 11.0)],
    ]
    notches = [(waist_w * 0.5, 0.0), (hem_w * 0.5, length), (hem_w, length * 0.62)]
    return _piece(
        pid, name, 1, outline, darts=darts, notches=notches,
        grainline=((waist_w * 0.5 + flare * 0.12, 4.0), (hem_w * 0.5, length - 4.0)),
        fold_edge=fold_edge, label_lines=[name, f"Flare +{_r(flare)} cm", "Cut 1"],
        dimensions=[{"label": "Waist 1/4", "value_cm": _r(waist_w)}, {"label": "Length", "value_cm": _r(length)}],
    )


def _sleeve_piece(m: dict[str, float], ease: dict[str, float], factor: float, name: str = "Sleeve") -> dict[str, Any]:
    length = max(8.0, m["sleeve_length"] * factor)
    cap_w = (m["bicep"] + ease["bicep"]) / 2.0 + 0.8
    wrist_w = m["wrist"] / 2.0 + 2.2
    cap_h = 6.5
    outline = _quad_pts((0.0, cap_h), (cap_w * 0.5, -cap_h * 0.55), (cap_w, cap_h), 10)
    outline += _quad_pts((cap_w, cap_h), (cap_w - 0.8, length * 0.5), (wrist_w, length), 7)[1:]
    outline += [(0.0, length)]
    notches = [(cap_w * 0.5, 0.0), (cap_w * 0.9, cap_h + 1.0), (wrist_w * 0.5 + 1.0, length - 1.0)]
    return _piece(
        "sleeve", name, 2, outline, notches=notches,
        grainline=((cap_w * 0.5, 4.0), (wrist_w * 0.5, length - 3.0)),
        label_lines=[name, "Cut 2 (mirror)", f"Length {_r(length)} cm"],
        dimensions=[{"label": "Sleeve length", "value_cm": _r(length)}, {"label": "Bicep 1/2", "value_cm": _r(cap_w)}],
    )


def _collar_piece(m: dict[str, float], name: str = "Collar & Stand") -> dict[str, Any]:
    w = m["neck_circ"] / 2.0 + 2.5
    outline = [(0.0, 0.0), (w * 0.5, -1.0), (w, 0.0), (w, 4.0), (w * 0.5, 4.8), (0.0, 4.0)]
    return _piece(
        "collar", name, 1, outline,
        notches=[(w * 0.25, 0.0), (w * 0.75, 0.0)],
        grainline=((w * 0.5, 0.5), (w * 0.5, 4.5)),
        label_lines=[name, "Cut 1 on bias / interfaced"],
        dimensions=[{"label": "Neck 1/2", "value_cm": _r(w)}],
    )


def _waistband_piece(m: dict[str, float], ease: dict[str, float], name: str = "Waistband") -> dict[str, Any]:
    w = (m["waist"] + ease["waist"]) / 2.0 + 3.0
    outline = [(0.0, 0.0), (w * 0.5, -0.4), (w, 0.0), (w, 5.0), (w * 0.5, 5.4), (0.0, 5.0)]
    return _piece(
        "waistband", name, 1, outline,
        notches=[(w * 0.25, 0.0), (w * 0.75, 0.0)],
        grainline=((w * 0.5, 0.6), (w * 0.5, 4.6)),
        label_lines=[name, "Cut 1 with interfacing"],
        dimensions=[{"label": "Waist 1/2 + closure", "value_cm": _r(w)}],
    )


def _trouser_front(m: dict[str, float], ease: dict[str, float], silhouette: str) -> dict[str, Any]:
    rise = max(20.0, m["outseam"] - m["inseam"])
    waist_w = (m["waist"] + ease["waist"]) / 4.0
    hip_w = (m["hip"] + ease["hip"]) / 4.0 + 0.6
    knee_w = (m["knee"] + ease["hip"] * 0.5) / 4.0
    factor = {"skinny": 0.85, "fitted": 0.92, "straight": 1.05, "wide": 1.5, "wide-leg": 1.5, "oversized": 1.65}.get(
        str(silhouette).lower(), 1.15
    )
    hem_w = max(knee_w * 0.96, knee_w * factor)
    length = m["outseam"]
    outline = [
        (0.0, 0.0), (waist_w, 0.0), (hip_w, rise),
        (knee_w, rise + (length - rise) * 0.55), (hem_w, length), (0.0, length),
    ]
    darts = [[(waist_w * 0.65 - 1.0, 0.0), (waist_w * 0.65 + 1.0, 0.0), (waist_w * 0.65, 11.0)]]
    notches = [(hip_w, rise), (knee_w, rise + (length - rise) * 0.55), (0.0, rise)]
    return _piece(
        "trouser_front", "Trouser Front", 2, outline, darts=darts, notches=notches,
        grainline=((hip_w * 0.5, 6.0), (hem_w * 0.5, length - 6.0)),
        label_lines=["Trouser Front", "Cut 2", "Press center crease"],
        dimensions=[{"label": "Outseam", "value_cm": _r(length)}, {"label": "Rise", "value_cm": _r(rise)}],
    )


def _trouser_back(m: dict[str, float], ease: dict[str, float], silhouette: str) -> dict[str, Any]:
    rise = max(22.0, m["outseam"] - m["inseam"] + 2.0)
    waist_w = (m["waist"] + ease["waist"]) / 4.0
    hip_w = (m["hip"] + ease["hip"]) / 4.0 + 1.8
    knee_w = (m["knee"] + ease["hip"] * 0.5) / 4.0 + 0.5
    factor = {"skinny": 0.85, "fitted": 0.92, "straight": 1.05, "wide": 1.5, "wide-leg": 1.5, "oversized": 1.65}.get(
        str(silhouette).lower(), 1.15
    )
    hem_w = max(knee_w, knee_w * factor)
    length = m["outseam"]
    outline = [
        (0.0, 0.0), (waist_w, 0.0), (hip_w, rise),
        (knee_w, rise + (length - rise) * 0.55), (hem_w, length), (0.0, length),
    ]
    darts = [
        [(waist_w * 0.35, 0.0), (waist_w * 0.35 + 1.6, 0.0), (waist_w * 0.35 + 0.8, 12.0)],
        [(waist_w * 0.72, 0.0), (waist_w * 0.72 + 1.6, 0.0), (waist_w * 0.72 + 0.8, 12.0)],
    ]
    return _piece(
        "trouser_back", "Trouser Back", 2, outline, darts=darts,
        notches=[(hip_w, rise), (0.0, rise - 2.0)],
        grainline=((hip_w * 0.5, 6.0), (hem_w * 0.5, length - 6.0)),
        label_lines=["Trouser Back", "Cut 2", "Welt pocket at waist"],
        dimensions=[{"label": "Back rise", "value_cm": _r(rise)}],
    )


def _lapel_piece(m: dict[str, float]) -> dict[str, Any]:
    w = m["bust"] * 0.16
    h = m["back_length"] * 0.58
    outline = [(0.0, 0.0), (w, h * 0.18), (w * 0.65, h * 0.42), (w * 0.9, h * 0.55), (0.0, h)]
    return _piece(
        "lapel", "Peak Lapel Facing", 2, outline,
        notches=[(w * 0.65, h * 0.42)],
        grainline=((2.0, 2.0), (2.0, h - 2.0)),
        label_lines=["Lapel Facing", "Cut 2 on bias", "Understitch"],
    )


def _pocket_piece(name: str = "Pocket Flap", pid: str = "pocket_flap", w: float = 15.0) -> dict[str, Any]:
    outline = [(0.0, 0.0), (w, 0.0), (w - 1.2, 5.5), (1.2, 5.5)]
    return _piece(
        pid, name, 2, outline,
        grainline=((w * 0.5, 0.8), (w * 0.5, 4.8)),
        label_lines=[name, "Cut 2", "Interface lightly"],
        dimensions=[{"label": "Width", "value_cm": _r(w)}],
    )


def _shirt_front(m: dict[str, float], ease: dict[str, float], length: float) -> dict[str, Any]:
    shoulder = m["shoulder_width"] / 2.0
    neck_w = m["neck_circ"] / 5.0
    side_x = (m["bust"] + ease["bust"]) / 4.0 + 0.5
    arm_y = m["armhole_depth"]
    outline = [(0.0, 4.0), (neck_w, 0.0), (shoulder, 3.2)]
    outline += _quad_pts((shoulder, 3.2), (side_x + 2.0, arm_y * 0.55), (side_x, arm_y), 8)[1:]
    outline += [(side_x, length), (0.0, length), (0.0, 4.0)]
    return _piece(
        "shirt_front", "Shirt Front", 1, outline,
        darts=[[(side_x * 0.56 - 1.0, length), (side_x * 0.56 + 1.0, length), (side_x * 0.56, length - 9.0)]],
        notches=[(side_x, arm_y + 1.0)],
        grainline=((side_x * 0.5, 10.0), (side_x * 0.5, length - 5.0)),
        fold_edge="left", label_lines=["Shirt Front", "2 cm button placket", "Cut 1 on CF fold"],
        dimensions=[{"label": "Length", "value_cm": _r(length)}],
    )


def _shirt_back(m: dict[str, float], ease: dict[str, float], length: float) -> dict[str, Any]:
    shoulder = m["shoulder_width"] / 2.0
    neck_w = m["neck_circ"] / 5.0
    side_x = (m["bust"] + ease["bust"]) / 4.0 + 0.5
    arm_y = m["armhole_depth"]
    outline = [(0.0, 2.0), (neck_w, 0.0), (shoulder, 3.2)]
    outline += _quad_pts((shoulder, 3.2), (side_x + 1.8, arm_y * 0.55), (side_x, arm_y), 8)[1:]
    outline += [(side_x, length), (0.0, length)]
    return _piece(
        "shirt_back", "Shirt Back", 1, outline,
        notches=[(side_x, arm_y + 1.0), (side_x * 0.5, 9.0)],
        grainline=((side_x * 0.5, 10.0), (side_x * 0.5, length - 5.0)),
        label_lines=["Shirt Back", "Yoke seam at 9 cm", "Cut 1 on CB fold"],
        fold_edge="left",
    )


def _cuff_piece(m: dict[str, float]) -> dict[str, Any]:
    w = m["wrist"] + 3.0
    return _piece(
        "cuff", "Shirt Cuff", 2, [(0.0, 0.0), (w, 0.0), (w, 7.0), (0.0, 7.0)],
        grainline=((2.0, 1.0), (2.0, 6.0)),
        label_lines=["Cuff", "Cut 2 interfaced"],
    )


def build_pattern(body: dict[str, Any]) -> dict[str, Any]:
    """Compute a complete parametric pattern sheet response."""
    block = str(body.get("block") or _block_from_category(body.get("category"), body.get("garment_type")))
    valid_blocks = {b["id"] for b in BLOCKS}
    if block not in valid_blocks:
        raise ValueError(f"Unknown pattern block {block!r}; expected one of {', '.join(sorted(valid_blocks))}")
    m = resolve_measurements(body.get("measurements"))
    ease_profile = str(body.get("ease_profile") or "standard").lower()
    if ease_profile not in EASE_PROFILES:
        raise ValueError(f"Invalid ease_profile {ease_profile!r}")
    ease = EASE_PROFILES[ease_profile]
    try:
        sleeve_factor = float(body.get("sleeve_length_factor", 1.0))
        length_factor = float(body.get("length_factor", 1.0))
        seam_mm = float(body.get("seam_allowance_mm", 10.0))
    except (TypeError, ValueError):
        raise ValueError("Numeric parameters sleeve_length_factor, length_factor and seam_allowance_mm are required")
    if not (0.0 <= sleeve_factor <= 1.2):
        raise ValueError("sleeve_length_factor must be between 0 and 1.2")
    if not (0.5 <= length_factor <= 1.4):
        raise ValueError("length_factor must be between 0.5 and 1.4")
    if not (0.0 <= seam_mm <= 40.0):
        raise ValueError("seam_allowance_mm must be between 0 and 40")
    silhouette = str(body.get("silhouette") or "tailored")
    neckline = str(body.get("neckline") or "crew")
    include_sa = bool(body.get("include_seam_allowance", True))
    sa = seam_mm / 10.0 if include_sa else 0.0

    bodice_len = m["back_length"]
    skirt_len = max(28.0, m["skirt_length"] * length_factor)
    shirt_len = max(45.0, m["torso_length"] * length_factor)
    waist_w = (m["waist"] + ease["waist"]) / 4.0
    flare = SILHOUETTE_FLARE.get(str(silhouette).lower(), SILHOUETTE_FLARE.get(silhouette, 12.0))
    hem_w = max((m["hem_circ"] + ease["hip"]) / 4.0, (m["hip"] + ease["hip"]) / 4.0 + flare * 0.35)
    hem_w = min(hem_w, 75.0)

    pieces: list[dict[str, Any]] = []
    if block == "dress_bodice_skirt":
        pieces = [
            _bodice_front(m, ease, neckline, bodice_len),
            _bodice_back(m, ease, bodice_len),
            _skirt_panel("skirt_front", "Skirt Front", m, ease, skirt_len, flare, "left", waist_w, hem_w),
            _skirt_panel("skirt_back", "Skirt Back", m, ease, skirt_len, flare, "left", waist_w, hem_w),
        ]
        if sleeve_factor > 0.02:
            pieces.append(_sleeve_piece(m, ease, sleeve_factor))
        if "collar" in neckline.lower() or "lapel" in neckline.lower():
            pieces.append(_collar_piece(m))
        sewing = [
            "Staystitch neckline and armholes; interface facings.",
            "Sew bust darts and waist darts on bodice front and back; press toward center.",
            "Join shoulder seams and side seams, matching waist darts and notches.",
            "Set sleeve into armhole, matching shoulder notch and underarm seam.",
            "Join skirt side seams; attach skirt to bodice matching side seams and center marks.",
            "Finish neckline with facing or collar; insert zipper at center back.",
            "Press seams, hem sleeves and skirt, then try on a toile for fit adjustments.",
        ]
    elif block == "shirt":
        pieces = [_shirt_front(m, ease, shirt_len), _shirt_back(m, ease, shirt_len)]
        if sleeve_factor > 0.02:
            pieces.append(_sleeve_piece(m, ease, sleeve_factor, "Shirt Sleeve"))
            pieces.append(_cuff_piece(m))
        pieces.append(_collar_piece(m, "Shirt Collar & Stand"))
        sewing = [
            "Sew front and back waist darts; press toward center.",
            "Attach back yoke and topstitch the yoke seam.",
            "Join shoulder seams; set collar and collar stand.",
            "Set sleeves into armholes, matching notches; sew sleeve seams.",
            "Sew cuff to wrist opening and insert button placket on front.",
            "Finish side seams and curved hem with a narrow double turn.",
            "Press and topstitch collar, placket and cuffs.",
        ]
    elif block == "jacket_blazer":
        body_len = m["torso_length"] * length_factor
        front = _shirt_front(m, ease, body_len)
        front["id"] = "jacket_front"
        front["name"] = "Jacket Front"
        front["label_lines"] = ["Jacket Front", "Lapel roll line", "Cut 1"]
        back = _shirt_back(m, ease, body_len)
        back["id"] = "jacket_back"
        back["name"] = "Jacket Back"
        back["label_lines"] = ["Jacket Back", "Center back seam", "Cut 2"]
        back["fold_edge"] = "none"
        pieces = [front, back, _lapel_piece(m), _pocket_piece("Welt Pocket Flap", "pocket_flap", 14.0)]
        if sleeve_factor > 0.02:
            pieces.append(_sleeve_piece(m, ease, sleeve_factor, "Two-Piece Sleeve"))
        sewing = [
            "Fuse canvas/interfacing to front panels and lapel facings.",
            "Sew front darts and back darts; press open or toward center.",
            "Join shoulder seams and side seams; press open.",
            "Construct and attach peaked lapels; understitch facing.",
            "Sew two-piece sleeves and set into armholes with sleeve head easing.",
            "Insert welt/flap pockets and shoulder pads; tack lining.",
            "Finish hem and sleeve vents; press with tailored press cloth.",
        ]
    elif block == "trousers":
        pieces = [
            _trouser_front(m, ease, silhouette),
            _trouser_back(m, ease, silhouette),
            _waistband_piece(m, ease),
            _pocket_piece("Back Welt Pocket", "pocket_bag", 13.0),
        ]
        sewing = [
            "Sew front pleats/darts and back darts; press as planned.",
            "Insert front slash pockets and back welt pockets.",
            "Join center front fly and center back seat seams.",
            "Join inseams and outseams; match knee and hem notches.",
            "Attach waistband with interfacing and belt loops; insert closure.",
            "Press center creases, finish hems and check balance on a toile.",
        ]
    elif block == "skirt":
        pieces = [
            _skirt_panel("skirt_front", "Skirt Front", m, ease, skirt_len, flare, "left", waist_w, hem_w),
            _skirt_panel("skirt_back", "Skirt Back", m, ease, skirt_len, flare, "left", waist_w, hem_w),
            _waistband_piece(m, ease),
        ]
        sewing = [
            "Sew waist darts on front and back panels; press toward center.",
            "Join side seams, matching hip notches; leave zipper opening at left side.",
            "Attach contour waistband with interfacing and hook/bar or invisible zipper.",
            "Finish waist seams and press hem; try on a toile to check flare and rise.",
        ]
    else:  # coat
        coat_len = max(80.0, m["torso_length"] * length_factor * 1.65)
        front = _shirt_front(m, ease, coat_len)
        front["id"] = "coat_front"
        front["name"] = "Coat Front"
        front["label_lines"] = ["Coat Front", "Double-breasted overlap", "Cut 1"]
        back = _shirt_back(m, ease, coat_len)
        back["id"] = "coat_back"
        back["name"] = "Coat Back"
        back["label_lines"] = ["Coat Back", "Center back vent", "Cut 2"]
        back["fold_edge"] = "none"
        pieces = [front, back, _collar_piece(m, "Coat Collar"), _pocket_piece("Storm Flap", "storm_flap", 20.0)]
        if sleeve_factor > 0.02:
            pieces.append(_sleeve_piece(m, ease, sleeve_factor, "Coat Sleeve"))
        pieces.append(_waistband_piece(m, ease, "Belt"))
        sewing = [
            "Interface front facing, collar and storm flap.",
            "Sew shoulder seams and attach back storm shield/yoke.",
            "Join side seams; press open and topstitch.",
            "Set sleeves with cuff straps and topstitch armholes.",
            "Attach collar, storm flap, welt pockets and belt loops.",
            "Finish hem and vent with facing; press carefully on wool setting.",
        ]

    # Apply outward seam allowance and normalize all local coordinates >= 0.
    for p in pieces:
        outline = [tuple(pt) for pt in p["outline"]]
        sa_outline = offset_polygon(outline, sa) if sa > 0 else outline
        shift_x = -min(x for x, _ in sa_outline)
        shift_y = -min(y for _, y in sa_outline)
        shift = lambda pt: (_r(pt[0] + shift_x), _r(pt[1] + shift_y))
        p["outline"] = [[x, y] for x, y in (shift(pt) for pt in outline)]
        p["seam_allowance_outline"] = [[x, y] for x, y in (shift(pt) for pt in sa_outline)]
        p["darts"] = [[[x, y] for x, y in (shift(pt) for pt in dart)] for dart in p["darts"]]
        p["notches"] = [[x, y] for x, y in (shift(pt) for pt in p["notches"])]
        p["grainline"] = {
            "from": list(shift(p["grainline"]["from"])),
            "to": list(shift(p["grainline"]["to"])),
        }
        p["_width"] = _r(max(x for x, _ in p["seam_allowance_outline"]))
        p["_height"] = _r(max(y for _, y in p["seam_allowance_outline"]))

    gap = 3.0
    max_w = max(p["_width"] for p in pieces)
    sheet_w = max(160.0, _r(max_w + 8.0))
    # Shelf-pack pieces into non-overlapping rows with generous gutters.
    cursor_x, cursor_y, row_h = 4.0, 4.0, 0.0
    for p in pieces:
        if cursor_x > 4.0 and cursor_x + p["_width"] + gap > sheet_w - 4.0:
            cursor_x = 4.0
            cursor_y += row_h + gap
            row_h = 0.0
        p["x"] = _r(cursor_x)
        p["y"] = _r(cursor_y)
        cursor_x += p["_width"] + gap
        row_h = max(row_h, p["_height"])
    sheet_h = _r(max(120.0, cursor_y + row_h + 8.0))

    overrides = body.get("piece_positions")
    if isinstance(overrides, dict):
        for p in pieces:
            ov = overrides.get(p["id"])
            if isinstance(ov, dict):
                try:
                    p["x"] = _r(max(0.0, min(sheet_w - 2.0, float(ov.get("x", p["x"])))))
                    p["y"] = _r(max(0.0, min(sheet_h - 2.0, float(ov.get("y", p["y"])))))
                except (TypeError, ValueError):
                    pass

    for p in pieces:
        p.pop("_width", None)
        p.pop("_height", None)

    ease_applied = {k: ease.get(k, 0.0) for k in ("bust", "waist", "hip", "bicep")}
    table = [
        {"label": "Bust", "body_cm": m["bust"], "finished_cm": _r(m["bust"] + ease["bust"]), "ease_cm": ease["bust"]},
        {"label": "Waist", "body_cm": m["waist"], "finished_cm": _r(m["waist"] + ease["waist"]), "ease_cm": ease["waist"]},
        {"label": "Hip", "body_cm": m["hip"], "finished_cm": _r(m["hip"] + ease["hip"]), "ease_cm": ease["hip"]},
        {"label": "Bicep", "body_cm": m["bicep"], "finished_cm": _r(m["bicep"] + ease["bicep"]), "ease_cm": ease["bicep"]},
        {"label": "Wrist", "body_cm": m["wrist"], "finished_cm": _r(m["wrist"] + 4.4), "ease_cm": 4.4},
        {"label": "Back length", "body_cm": m["back_length"], "finished_cm": _r(bodice_len), "ease_cm": 0.0},
        {"label": "Sleeve length", "body_cm": m["sleeve_length"], "finished_cm": _r(m["sleeve_length"] * sleeve_factor), "ease_cm": 0.0},
        {"label": "Skirt length", "body_cm": m["skirt_length"], "finished_cm": _r(skirt_len), "ease_cm": 0.0},
    ]
    block_name = next((b["name"] for b in BLOCKS if b["id"] == block), block)
    result: dict[str, Any] = {
        "block": block,
        "block_name": block_name,
        "units": "cm",
        "unit_scale": 10,
        "sheet_width_cm": sheet_w,
        "sheet_height_cm": sheet_h,
        "measurements": m,
        "ease_applied_cm": ease_applied,
        "sleeve_length_factor": sleeve_factor,
        "length_factor": length_factor,
        "silhouette": silhouette,
        "neckline": neckline,
        "ease_profile": ease_profile,
        "pieces": pieces,
        "seam_allowance_mm": seam_mm,
        "show_grainlines": bool(body.get("show_grainlines", True)),
        "show_measurements": bool(body.get("show_measurements", True)),
        "measurement_table": table,
        "sewing_order": sewing,
        "disclaimer": PATTERN_DISCLAIMER,
    }
    result["svg"] = render_pattern_svg(result)
    return result


def _block_from_category(category: Any, garment_type: Any = "") -> str:
    c = normalize_category(category)
    gt = str(garment_type or "").lower()
    if "trouser" in gt or "pant" in gt or c == "trousers":
        return "trousers"
    if "skirt" in gt or c == "skirts":
        return "skirt"
    if "coat" in gt or "trench" in gt or c == "outerwear":
        return "coat"
    if "blazer" in gt or "jacket" in gt or c == "jackets" or c == "suits":
        return "jacket_blazer"
    if "shirt" in gt or "blouse" in gt or c in ("shirts", "blouses"):
        return "shirt"
    if "dress" in gt or c == "dresses" or c == "traditional":
        return "dress_bodice_skirt"
    return "dress_bodice_skirt"


def _pts_attr(pts: list[list[float]], scale: float = 10.0) -> str:
    return " ".join(f"{_r(x*scale)},{_r(y*scale)}" for x, y in pts)


def render_pattern_svg(pattern: dict[str, Any]) -> str:
    """Standalone pattern sheet SVG with cm ruler ticks and all piece annotations."""
    s = float(pattern.get("unit_scale", 10))
    w = float(pattern["sheet_width_cm"]) * s
    h = float(pattern["sheet_height_cm"]) * s
    ink = "#25211e"
    accent = "#7e2636"
    soft = "#b08d57"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_fmt(w)} {_fmt(h)}" '
        f'width="{_fmt(w)}" height="{_fmt(h)}" data-pattern-block="{escape(str(pattern.get("block","")))}">',
        f'<title>{escape(str(pattern.get("block_name","Pattern Sheet")))} — Parametric Pattern</title>',
        f'<rect x="0" y="0" width="{_fmt(w)}" height="{_fmt(h)}" fill="#fffdf8"/>',
        f'<rect x="6" y="6" width="{_fmt(w-12)}" height="{_fmt(h-12)}" fill="none" stroke="{ink}" stroke-width="2"/>',
    ]
    # cm ruler ticks
    for cm in range(0, int(pattern["sheet_width_cm"]) + 1):
        x = cm * s
        major = cm % 10 == 0
        parts.append(f'<line x1="{_fmt(x)}" y1="6" x2="{_fmt(x)}" y2="{16 if major else 11}" stroke="{ink}" stroke-width="1"/>')
        if major:
            parts.append(f'<text x="{_fmt(x+3)}" y="24" font-family="Helvetica,Arial,sans-serif" font-size="16" fill="{soft}">{cm}cm</text>')
    for cm in range(0, int(pattern["sheet_height_cm"]) + 1):
        y = cm * s
        major = cm % 10 == 0
        parts.append(f'<line x1="6" y1="{_fmt(y)}" x2="{16 if major else 11}" y2="{_fmt(y)}" stroke="{ink}" stroke-width="1"/>')
        if major:
            parts.append(f'<text x="18" y="{_fmt(y+15)}" font-family="Helvetica,Arial,sans-serif" font-size="16" fill="{soft}">{cm}</text>')
    show_grain = pattern.get("show_grainlines", True)
    for p in pattern.get("pieces", []):
        ox, oy = float(p["x"]) * s, float(p["y"]) * s
        parts.append(f'<g data-piece="{escape(str(p["id"]))}" transform="translate({_fmt(ox)},{_fmt(oy)})">')
        sa_pts = p.get("seam_allowance_outline") or []
        if sa_pts:
            parts.append(
                f'<polygon points="{_pts_attr(sa_pts, s)}" fill="#f4ece4" stroke="{soft}" '
                f'stroke-width="1.3" stroke-dasharray="5 4"/>'
            )
        outline = p.get("outline") or []
        parts.append(
            f'<polygon points="{_pts_attr(outline, s)}" fill="#fffdf8" stroke="{ink}" stroke-width="1.8"/>'
        )
        for dart in p.get("darts") or []:
            if len(dart) >= 3:
                parts.append(
                    f'<polyline points="{_pts_attr(dart, s)}" fill="none" stroke="{accent}" stroke-width="1.5"/>'
                )
        for nx, ny in p.get("notches") or []:
            parts.append(
                f'<line x1="{_fmt(nx*s-4)}" y1="{_fmt(ny*s)}" x2="{_fmt(nx*s+4)}" y2="{_fmt(ny*s)}" '
                f'stroke="{ink}" stroke-width="1.6"/>'
            )
        if show_grain and p.get("grainline"):
            g = p["grainline"]
            x1, y1 = float(g["from"][0]) * s, float(g["from"][1]) * s
            x2, y2 = float(g["to"][0]) * s, float(g["to"][1]) * s
            parts.append(f'<line x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}" stroke="{accent}" stroke-width="1.4" stroke-dasharray="8 4"/>')
            parts.append(f'<path d="M {_fmt(x2-6)} {_fmt(y2+10)} L {_fmt(x2)} {_fmt(y2)} L {_fmt(x2+6)} {_fmt(y2+10)}" fill="none" stroke="{accent}" stroke-width="1.5"/>')
        if p.get("fold_edge") == "left":
            parts.append(f'<line x1="0" y1="0" x2="0" y2="{_fmt(max(y for _, y in outline)*s)}" stroke="{soft}" stroke-width="2.2" stroke-dasharray="10 6"/>')
        cx = sum(x for x, _ in outline) / max(1, len(outline)) * s
        cy = sum(y for _, y in outline) / max(1, len(outline)) * s
        for i, line in enumerate(p.get("label_lines") or []):
            parts.append(
                f'<text x="{_fmt(cx)}" y="{_fmt(cy + i*22)}" text-anchor="middle" '
                f'font-family="Helvetica,Arial,sans-serif" font-size="20" font-weight="bold" fill="{ink}">{escape(str(line)[:48])}</text>'
            )
        parts.append("</g>")
    parts.append(
        f'<text x="{_fmt(w/2)}" y="{_fmt(h-14)}" text-anchor="middle" '
        f'font-family="Helvetica,Arial,sans-serif" font-size="14" fill="{accent}">'
        f'Parametric educational template — verify fit with a toile before production</text>'
    )
    parts.append("</svg>")
    return "".join(parts)
