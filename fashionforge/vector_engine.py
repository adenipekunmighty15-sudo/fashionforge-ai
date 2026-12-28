"""Parametric vector technical-flat engine.

``vector_doc`` structure (binding contract with frontend VectorStudio)::

    {
      "version": "1.0",
      "canvas": {"width": 600, "height": 760, "viewBox": "0 0 600 760"},
      "active_view": "front",                 # one of front | back | side
      "palette": ["#rrggbb", ...],            # primary, secondary, accent (+ extras)
      "meta": {"category": ..., "garment_type": ..., "silhouette": ..., ...},
      "views": {
        "front": {
          "label": "Front",
          "layers": [
            {"id": "front-base", "name": "Body / Base", "visible": true,
             "opacity": 1.0, "locked": false, "role": "base", "elements": [...]},
            ... "shading", "construction", "trim", "detail"
          ]
        },
        "back": {...}, "side": {...}
      }
    }

Every element has ``id``, ``type`` (``path`` | ``rect`` | ``circle`` | ``ellipse``
| ``line`` | ``polyline``), ``name``, ``role``, ``fill``, ``stroke``,
``stroke-width``, ``stroke-dasharray``, ``opacity``, ``pattern`` plus the
geometry attributes required by its type:

* ``path``: ``d`` (absolute M/L/C/Q/Z)
* ``rect``: ``x``, ``y``, ``width``, ``height``, ``rx``
* ``circle``: ``cx``, ``cy``, ``r``
* ``ellipse``: ``cx``, ``cy``, ``rx``, ``ry``
* ``line``: ``x1``, ``y1``, ``x2``, ``y2``
* ``polyline``: ``points`` (``"x,y x,y ..."``)

All numerals are finite and clamped to [-2000, 5000]; colors are validated
``#RRGGBB`` or ``"none"``. Rendering is pure, dependency-free SVG 1.1.
"""

from __future__ import annotations

import math
import re
from html import escape
from typing import Any

from .color_utils import darken, lighten, normalize_hex, normalize_palette
from .config import CATEGORIES, normalize_category

CANVAS_W = 600
CANVAS_H = 760
MAX_ELEMENTS_PER_VIEW = 600
COORD_MIN = -2000.0
COORD_MAX = 5000.0

PATH_D_RE = re.compile(r"^[0-9eE.,\-\sMmLlCcQqZzHhVvAaSsTt]*$")
HEX_OR_NONE_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

LAYER_DEFS = (
    ("base", "Body / Base"),
    ("shading", "Shading & Folds"),
    ("construction", "Seams & Stitching"),
    ("trim", "Trims & Hardware"),
    ("detail", "Details & Motifs"),
)

PATTERN_MAP = {
    "stripe": "stripe",
    "vertical stripe": "stripe",
    "pinstripe": "stripe",
    "plaid": "plaid",
    "check": "plaid",
    "tartan": "plaid",
    "dot": "dot",
    "polka dot": "dot",
    "herringbone": "herringbone",
    "floral": "floral",
    "houndstooth": "houndstooth",
    "geometric": "houndstooth",
}


def _num(v: Any, default: float = 0.0) -> float:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(n):
        return default
    return max(COORD_MIN, min(COORD_MAX, n))


def _fmt(v: Any) -> str:
    n = _num(v)
    if abs(n - round(n)) < 1e-6:
        return str(int(round(n)))
    return f"{n:.2f}".rstrip("0").rstrip(".")


def safe_color(value: Any, default: str = "#2b2623") -> str:
    if isinstance(value, str) and HEX_OR_NONE_RE.match(value.strip()):
        return value.strip().lower()
    return default


def safe_path_d(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    d = value.strip()
    if len(d) > 12000 or not PATH_D_RE.match(d):
        return ""
    return d


def _points_str(pts: list[tuple[float, float]] | list[list[float]]) -> str:
    return " ".join(f"{_fmt(p[0])},{_fmt(p[1])}" for p in pts)


class Colors:
    """Derived palette roles used by all flat builders."""

    def __init__(self, palette: list[str]):
        self.p0 = normalize_hex(palette[0]) if palette else "#c9b48f"
        self.p1 = normalize_hex(palette[1]) if len(palette) > 1 else darken(self.p0, 0.30)
        self.p2 = normalize_hex(palette[2]) if len(palette) > 2 else lighten(self.p0, 0.22)
        self.p3 = normalize_hex(palette[3]) if len(palette) > 3 else lighten(self.p0, 0.30)
        self.shade = darken(self.p0, 0.17)
        self.deep = darken(self.p0, 0.30)
        self.light = lighten(self.p0, 0.15)
        self.ink = "#2b2623"
        self.stitch = darken(self.p0, 0.44)
        self.lining = lighten(self.p1, 0.18)
        self.metal = "#b08d57"


class FlatBuilder:
    """Collects sanitized elements per semantic layer for one view."""

    def __init__(self, view: str, colors: Colors, spec: dict[str, Any]):
        self.view = view
        self.c = colors
        self.spec = spec
        self.layers: dict[str, dict[str, Any]] = {
            role: {
                "id": f"{view}-{role}",
                "name": label,
                "visible": True,
                "opacity": 1.0,
                "locked": False,
                "role": role,
                "elements": [],
            }
            for role, label in LAYER_DEFS
        }
        self._counts = {role: 0 for role, _ in LAYER_DEFS}
        self.pattern = PATTERN_MAP.get(
            str(spec.get("pattern_direction") or "solid").strip().lower(), "none"
        )

    def add(self, role: str, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        self._counts[role] += 1
        eid = f"{self.view}-{role}-{self._counts[role]:03d}"
        sw = max(0.0, min(40.0, _num(attrs.get("stroke-width", attrs.get("stroke_width", 1.6)), 1.6)))
        sd = re.sub(r"[^0-9.\s]", "", str(attrs.get("stroke-dasharray", attrs.get("stroke_dash", "")) or ""))[:40]
        base: dict[str, Any] = {
            "id": eid,
            "type": el_type,
            "name": name[:80],
            "role": role,
            "visible": True,
            "locked": False,
            "fill": safe_color(attrs.get("fill", "none"), "none"),
            "fill_opacity": max(0.0, min(1.0, _num(attrs.get("fill_opacity", 1.0), 1.0))),
            "stroke": safe_color(attrs.get("stroke", "none"), "none"),
            "stroke-width": sw,
            "stroke_width": sw,
            "stroke-dasharray": sd,
            "stroke_dash": sd,
            "opacity": max(0.0, min(1.0, _num(attrs.get("opacity", 1.0), 1.0))),
            "pattern": attrs.get("pattern", "none"),
        }
        if el_type == "path":
            base["d"] = safe_path_d(attrs.get("d"))
        elif el_type == "rect":
            base.update(
                x=_num(attrs.get("x")), y=_num(attrs.get("y")),
                width=max(0.0, _num(attrs.get("width"))),
                height=max(0.0, _num(attrs.get("height"))),
                rx=max(0.0, _num(attrs.get("rx", 0))),
            )
        elif el_type == "circle":
            base.update(cx=_num(attrs.get("cx")), cy=_num(attrs.get("cy")), r=max(0.0, _num(attrs.get("r"))))
        elif el_type == "ellipse":
            base.update(
                cx=_num(attrs.get("cx")), cy=_num(attrs.get("cy")),
                rx=max(0.0, _num(attrs.get("rx"))), ry=max(0.0, _num(attrs.get("ry"))),
            )
        elif el_type == "line":
            base.update(
                x1=_num(attrs.get("x1")), y1=_num(attrs.get("y1")),
                x2=_num(attrs.get("x2")), y2=_num(attrs.get("y2")),
            )
        elif el_type == "polyline":
            pts = attrs.get("points") or []
            if isinstance(pts, str):
                pairs = []
                for chunk in pts.replace(",", " ").split():
                    pairs.append(chunk)
                clean = " ".join(f"{_num(p):.2f}" for p in pairs)
                base["points"] = clean
            else:
                base["points"] = _points_str(pts)
        else:
            return {}
        if base["pattern"] not in ("none", "stripe", "plaid", "dot", "herringbone", "floral", "houndstooth"):
            base["pattern"] = "none"
        self.layers[role]["elements"].append(base)
        return base

    def body(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", self.c.p0)
        attrs.setdefault("stroke", self.c.ink)
        attrs.setdefault("stroke-width", 2.0)
        if self.pattern != "none" and attrs["fill"] == self.c.p0:
            attrs["pattern"] = self.pattern
        return self.add("base", el_type, name, **attrs)

    def shade(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", "none")
        attrs.setdefault("stroke", self.c.shade)
        attrs.setdefault("stroke-width", 1.2)
        attrs.setdefault("opacity", 0.75)
        return self.add("shading", el_type, name, **attrs)

    def seam(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", "none")
        attrs.setdefault("stroke", self.c.stitch)
        attrs.setdefault("stroke-width", 1.0)
        return self.add("construction", el_type, name, **attrs)

    def stitch(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", "none")
        attrs.setdefault("stroke", self.c.stitch)
        attrs.setdefault("stroke-width", 0.9)
        attrs.setdefault("stroke-dasharray", "5 3")
        return self.add("construction", el_type, name, **attrs)

    def trim(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", self.c.p1)
        attrs.setdefault("stroke", self.c.ink)
        attrs.setdefault("stroke-width", 1.4)
        return self.add("trim", el_type, name, **attrs)

    def detail(self, el_type: str, name: str, **attrs: Any) -> dict[str, Any]:
        attrs.setdefault("fill", "none")
        attrs.setdefault("stroke", self.c.p2)
        attrs.setdefault("stroke-width", 1.3)
        return self.add("detail", el_type, name, **attrs)

    def result(self, label: str) -> dict[str, Any]:
        return {"label": label, "layers": [self.layers[role] for role, _ in LAYER_DEFS]}


def _mirror_path_x(pts: list[tuple[float, float]], axis: float = 300.0) -> list[tuple[float, float]]:
    return [(2 * axis - x, y) for x, y in pts]


def _poly(pts: list[tuple[float, float]]) -> str:
    return "M " + " L ".join(f"{_fmt(x)} {_fmt(y)}" for x, y in pts) + " Z"


def _round_button(b: FlatBuilder, cx: float, cy: float, r: float = 5.0, name: str = "Horn button") -> None:
    b.trim("circle", name, cx=cx, cy=cy, r=r, fill=b.c.deep, stroke=b.c.ink, **{"stroke-width": 1.0})
    b.detail("circle", "Button thread hole", cx=cx - 1.4, cy=cy - 1.2, r=0.8, fill=b.c.light, stroke="none")
    b.detail("circle", "Button thread hole", cx=cx + 1.4, cy=cy - 1.2, r=0.8, fill=b.c.light, stroke="none")
    b.detail("circle", "Button thread hole", cx=cx - 1.4, cy=cy + 1.2, r=0.8, fill=b.c.light, stroke="none")
    b.detail("circle", "Button thread hole", cx=cx + 1.4, cy=cy + 1.2, r=0.8, fill=b.c.light, stroke="none")


def _belt_buckle(b: FlatBuilder, x: float, y: float, w: float = 34, h: float = 22) -> None:
    b.trim("rect", "Belt buckle frame", x=x, y=y, width=w, height=h, rx=3, fill="none", stroke=b.c.metal, **{"stroke-width": 3.0})
    b.trim("line", "Belt buckle prong", x1=x + 2, y1=y + h / 2, x2=x + w * 0.65, y2=y + h / 2, stroke=b.c.metal, **{"stroke-width": 2.0})


def _add_sleeve_pair(
    b: FlatBuilder,
    shoulder: tuple[float, float] = (196, 142),
    cuff: tuple[float, float] = (104, 404),
    underarm: tuple[float, float] = (194, 268),
    cuff_strap: bool = False,
) -> None:
    sx, sy = shoulder
    cx, cy = cuff
    ux, uy = underarm
    left = [
        (sx, sy), (sx - 54, sy + 28), (cx, cy), (cx + 50, cy + 14), (ux, uy),
    ]
    right = _mirror_path_x(left)
    b.body("path", "Left sleeve shell", d=_poly(left))
    b.body("path", "Right sleeve shell", d=_poly(right))
    b.seam("path", "Left armhole seam", d=f"M {_fmt(sx)} {_fmt(sy)} Q {_fmt(sx+12)} {_fmt(sy+64)} {_fmt(ux)} {_fmt(uy)}")
    b.seam("path", "Right armhole seam", d=f"M {_fmt(600-sx)} {_fmt(sy)} Q {_fmt(600-sx-12)} {_fmt(sy+64)} {_fmt(600-ux)} {_fmt(uy)}")
    b.stitch("line", "Left sleeve hem topstitch", x1=cx + 4, y1=cy - 4, x2=cx + 50, y2=cy + 10)
    b.stitch("line", "Right sleeve hem topstitch", x1=600 - cx - 4, y1=cy - 4, x2=600 - cx - 50, y2=cy + 10)
    if cuff_strap:
        b.trim("path", "Left cuff strap", d=_poly([(cx + 2, cy - 26), (cx + 48, cy - 12), (cx + 50, cy + 2), (cx + 4, cy - 12)]), fill=b.c.p1)
        b.trim("path", "Right cuff strap", d=_poly([(600 - cx - 2, cy - 26), (600 - cx - 48, cy - 12), (600 - cx - 50, cy + 2), (600 - cx - 4, cy - 12)]), fill=b.c.p1)
        _belt_buckle(b, cx + 14, cy - 24, 18, 12)
        _belt_buckle(b, 600 - cx - 32, cy - 24, 18, 12)


# ---------------------------------------------------------------------------
# Archetype builders: each creates distinct front / back / side flats.
# ---------------------------------------------------------------------------

def _build_trench(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Belted double-breasted trench coat (also used for long coats)."""
    view = b.view
    if view == "front":
        body_d = (
            "M 242 126 C 262 140 338 140 358 126 L 404 142 C 414 160 414 202 406 244 "
            "L 400 320 L 432 616 C 384 630 342 636 300 636 C 258 636 216 630 168 616 "
            "L 200 320 L 194 244 C 186 202 186 160 196 142 Z"
        )
        b.body("path", "Trench body front", d=body_d)
        _add_sleeve_pair(b, cuff_strap=True)
        # Notched lapels + collar stand
        b.trim("path", "Left notched lapel", d="M 242 126 L 294 318 L 262 258 L 278 238 L 226 152 Z", fill=c.light)
        b.trim("path", "Right notched lapel", d="M 358 126 L 306 318 L 338 258 L 322 238 L 374 152 Z", fill=c.light)
        b.trim("path", "Collar stand back", d="M 242 126 C 262 112 338 112 358 126 L 348 140 C 326 132 274 132 252 140 Z", fill=c.p1)
        # Asymmetric storm flap
        b.trim("path", "Chest storm flap", d="M 196 142 L 266 162 L 252 234 L 194 222 Z", fill=c.light)
        b.stitch("path", "Storm flap edge stitch", d="M 202 150 L 260 168 L 248 227 L 200 216")
        # Double-breasted placket & buttons
        b.trim("path", "Center front overlap", d="M 292 146 L 308 146 L 308 636 L 292 636 Z", fill=c.shade)
        b.seam("line", "Center front edge", x1=308, y1=146, x2=308, y2=636)
        for y in (326, 384, 442, 500):
            _round_button(b, 274, y, 5.2, "Double-breasted horn button")
            _round_button(b, 326, y, 5.2, "Double-breasted horn button")
        # Belt & buckle
        b.trim("rect", "Self-fabric waist belt", x=194, y=350, width=212, height=26, rx=2, fill=c.deep)
        b.seam("line", "Belt topstitch", x1=196, y1=354, x2=404, y2=354, **{"stroke-dasharray": "4 3"})
        b.seam("line", "Belt topstitch", x1=196, y1=372, x2=404, y2=372, **{"stroke-dasharray": "4 3"})
        _belt_buckle(b, 280, 351, 40, 24)
        for lx in (214, 258, 342, 386):
            b.trim("rect", "Belt loop", x=lx, y=346, width=7, height=34, rx=1, fill=c.p1)
        # Welt flap pockets
        for px in (212, 344):
            b.trim("path", "Flap pocket", d=f"M {px} 428 L {px+48} 428 L {px+44} 456 L {px+4} 456 Z", fill=c.light)
            b.stitch("line", "Pocket flap stitch", x1=px + 4, y1=433, x2=px + 44, y2=433)
            b.seam("line", "Welt opening", x1=px + 4, y1=456, x2=px + 44, y2=456)
        # Hem & drape shading
        b.shade("path", "Left hem fold", d="M 216 400 Q 204 520 184 612", stroke=c.shade)
        b.shade("path", "Right hem fold", d="M 384 400 Q 396 520 416 612", stroke=c.shade)
        b.stitch("path", "Hem topstitch", d="M 170 606 Q 300 622 430 606")
        b.detail("path", "Lapel buttonhole", d="M 258 258 L 266 264", stroke=c.ink)
    elif view == "back":
        body_d = (
            "M 242 126 C 264 136 336 136 358 126 L 404 142 C 414 160 414 202 406 244 "
            "L 400 320 L 432 616 C 384 630 342 636 300 636 C 258 636 216 630 168 616 "
            "L 200 320 L 194 244 C 186 202 186 160 196 142 Z"
        )
        b.body("path", "Trench body back", d=body_d)
        _add_sleeve_pair(b, cuff_strap=True)
        b.trim("path", "Back storm shield", d="M 196 142 Q 300 178 404 142 L 400 222 Q 300 250 200 222 Z", fill=c.light)
        b.stitch("path", "Storm shield lower stitch", d="M 204 216 Q 300 244 396 216")
        b.seam("path", "Center back seam", d="M 300 222 L 300 448")
        b.seam("path", "Back vent left", d="M 300 448 L 292 632")
        b.seam("path", "Back vent right", d="M 300 448 L 308 632")
        b.trim("rect", "Back waist belt", x=194, y=350, width=212, height=26, rx=2, fill=c.deep)
        for lx in (214, 258, 342, 386):
            b.trim("rect", "Back belt loop", x=lx, y=346, width=7, height=34, rx=1, fill=c.p1)
        b.trim("path", "Left half-belt tab", d="M 216 354 L 264 354 L 264 372 L 216 372 Z", fill=c.p1)
        b.trim("path", "Right half-belt tab", d="M 336 354 L 384 354 L 384 372 L 336 372 Z", fill=c.p1)
        b.shade("path", "Back center pleat fold", d="M 286 236 Q 282 400 278 610", stroke=c.shade)
        b.shade("path", "Back side drape", d="M 216 320 Q 202 470 182 612", stroke=c.shade)
        b.stitch("path", "Back hem topstitch", d="M 170 606 Q 300 622 430 606")
    else:
        b.body("path", "Trench side profile", d=(
            "M 264 128 Q 300 138 334 130 L 356 154 C 366 200 366 260 358 318 "
            "L 380 616 Q 300 630 222 616 L 246 318 C 238 260 238 196 250 154 Z"
        ))
        b.body("path", "Visible sleeve side", d="M 286 146 L 352 164 L 388 404 L 332 418 L 288 266 Z")
        b.trim("path", "Lapel profile projection", d="M 252 132 L 228 186 L 264 312 L 272 224 Z", fill=c.light)
        b.trim("path", "Storm flap side", d="M 250 154 L 290 168 L 282 232 L 246 220 Z", fill=c.light)
        b.trim("rect", "Belt wrap side", x=240, y=350, width=124, height=26, rx=2, fill=c.deep)
        _belt_buckle(b, 236, 351, 26, 24)
        b.trim("path", "Side flap pocket depth", d="M 256 428 L 306 432 L 306 460 L 252 456 Z", fill=c.light)
        b.seam("path", "Side armhole seam", d="M 286 146 Q 312 202 288 266")
        b.seam("path", "Side vent", d="M 300 452 L 300 622")
        b.shade("path", "Hem drape fold", d="M 262 420 Q 246 520 232 608")
        b.stitch("path", "Side hem topstitch", d="M 224 606 Q 300 620 378 606")


def _build_utility_jacket(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Boxy oversized utility / cargo streetwear jacket."""
    view = b.view
    details = [str(d).lower() for d in spec.get("decorative_details") or []]
    if view == "front":
        b.body("path", "Boxy utility jacket body", d=(
            "M 238 124 L 362 124 L 412 142 L 418 480 L 404 534 "
            "Q 300 550 196 534 L 182 480 L 188 142 Z"
        ))
        _add_sleeve_pair(b, shoulder=(188, 142), cuff=(84, 434), underarm=(192, 274))
        b.trim("path", "Stand collar", d="M 238 124 Q 300 106 362 124 L 356 152 Q 300 140 244 152 Z", fill=c.p1)
        b.trim("path", "Center zip placket", d="M 292 140 L 308 140 L 308 540 L 292 540 Z", fill=c.deep)
        b.seam("line", "Zipper teeth", x1=300, y1=144, x2=300, y2=536, **{"stroke-dasharray": "2 2"})
        b.trim("rect", "Zip pull tab", x=296, y=192, width=8, height=18, rx=2, fill=c.metal)
        b.seam("path", "Drop shoulder seam left", d="M 188 142 Q 206 212 192 274")
        b.seam("path", "Drop shoulder seam right", d="M 412 142 Q 394 212 408 274")
        # Four patch/cargo pockets with flaps
        for (px, py, pw, ph) in ((204, 266, 74, 86), (322, 266, 74, 86), (206, 392, 78, 98), (316, 392, 78, 98)):
            b.trim("rect", "Cargo patch pocket", x=px, y=py, width=pw, height=ph, rx=2, fill=c.light)
            b.trim("path", "Pocket flap", d=f"M {px-2} {py} L {px+pw+2} {py} L {px+pw-2} {py+24} L {px+2} {py+24} Z", fill=c.p1)
            b.stitch("rect", "Pocket topstitch", x=px + 5, y=py + 30, width=pw - 10, height=ph - 36, rx=1)
            b.detail("line", "Bartack reinforcement", x1=px + 4, y1=py + 2, x2=px + 10, y2=py + 2, stroke=c.p2)
            b.detail("line", "Bartack reinforcement", x1=px + pw - 10, y1=py + 2, x2=px + pw - 4, y2=py + 2, stroke=c.p2)
        b.trim("path", "Left epaulette", d="M 196 140 L 250 152 L 246 164 L 192 152 Z", fill=c.p1)
        b.trim("path", "Right epaulette", d="M 404 140 L 350 152 L 354 164 L 408 152 Z", fill=c.p1)
        b.trim("rect", "Hem drawcord casing", x=188, y=518, width=224, height=18, rx=2, fill=c.p1)
        b.detail("line", "Left drawcord", x1=276, y1=536, x2=272, y2=568, stroke=c.p2, **{"stroke-width": 2.2})
        b.detail("line", "Right drawcord", x1=324, y1=536, x2=328, y2=568, stroke=c.p2, **{"stroke-width": 2.2})
        b.detail("circle", "Drawcord toggle", cx=272, cy=564, r=3, fill=c.metal, stroke="none")
        b.detail("circle", "Drawcord toggle", cx=328, cy=564, r=3, fill=c.metal, stroke="none")
        if any("hood" in d for d in details):
            b.trim("path", "Hood fold at neck", d="M 238 124 Q 300 92 362 124 Q 300 112 238 124 Z", fill=c.shade)
    elif view == "back":
        b.body("path", "Utility jacket back", d=(
            "M 238 124 L 362 124 L 412 142 L 418 480 L 404 534 "
            "Q 300 550 196 534 L 182 480 L 188 142 Z"
        ))
        _add_sleeve_pair(b, shoulder=(188, 142), cuff=(84, 434), underarm=(192, 274))
        b.trim("path", "Back collar", d="M 238 124 Q 300 110 362 124 L 366 150 Q 300 138 234 150 Z", fill=c.p1)
        b.trim("path", "Back shoulder yoke", d="M 188 142 L 412 142 L 408 214 Q 300 230 192 214 Z", fill=c.light)
        b.stitch("path", "Yoke topstitch", d="M 194 206 Q 300 222 406 206")
        b.trim("rect", "Large back utility pocket", x=240, y=290, width=120, height=110, rx=2, fill=c.light)
        b.trim("path", "Back pocket flap", d="M 236 290 L 364 290 L 358 318 L 242 318 Z", fill=c.p1)
        b.stitch("rect", "Back pocket stitch", x=246, y=324, width=108, height=70, rx=1)
        b.seam("path", "Back vertical panel seam", d="M 300 214 L 300 290")
        b.trim("rect", "Back hem casing", x=188, y=518, width=224, height=18, rx=2, fill=c.p1)
        b.shade("path", "Oversized drape left", d="M 214 250 Q 206 400 198 516")
        b.shade("path", "Oversized drape right", d="M 386 250 Q 394 400 402 516")
    else:
        b.body("path", "Utility jacket side profile", d=(
            "M 260 126 L 336 126 L 372 152 L 372 510 L 356 538 Q 300 546 244 534 "
            "L 232 502 L 236 152 Z"
        ))
        b.body("path", "Side sleeve", d="M 276 148 L 356 166 L 400 428 L 340 442 L 284 272 Z")
        b.trim("path", "Stand collar side", d="M 260 126 Q 300 112 336 126 L 338 152 Q 300 140 258 152 Z", fill=c.p1)
        b.trim("path", "Bellows cargo pocket", d="M 250 356 L 304 362 L 304 468 L 246 458 Z", fill=c.light)
        b.trim("path", "Cargo pocket flap", d="M 246 356 L 306 360 L 304 384 L 246 380 Z", fill=c.p1)
        b.trim("rect", "Side hem casing", x=236, y=518, width=132, height=18, rx=1, fill=c.p1)
        b.seam("path", "Side armhole", d="M 276 148 Q 306 204 284 272")
        b.shade("path", "Side drape crease", d="M 328 260 Q 336 400 328 514")


def _build_slip_dress(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Bias-cut silk satin slip dress with cowl neckline and spaghetti straps."""
    view = b.view
    if view == "front":
        b.body("path", "Bias slip dress front", d=(
            "M 254 150 C 266 186 334 186 346 150 L 376 164 C 384 240 380 318 372 386 "
            "C 394 470 412 560 420 636 Q 300 656 180 636 C 188 560 206 470 228 386 "
            "C 220 318 216 240 224 164 Z"
        ))
        # Cowl drape folds
        b.shade("path", "Cowl drape fold 1", d="M 254 150 Q 276 206 300 212 Q 324 206 346 150", stroke=c.deep, **{"stroke-width": 1.6})
        b.shade("path", "Cowl drape fold 2", d="M 262 160 Q 280 192 300 196 Q 320 192 338 160", stroke=c.shade)
        b.shade("path", "Bias fall left", d="M 244 300 Q 226 470 200 632", stroke=c.shade)
        b.shade("path", "Bias fall right", d="M 356 300 Q 374 470 400 632", stroke=c.shade)
        b.shade("path", "Center bias ripple", d="M 300 376 Q 292 500 306 634", stroke=c.shade, opacity=0.45)
        # Spaghetti straps
        b.trim("path", "Left spaghetti strap", d="M 252 150 L 238 110 L 246 108 L 262 148 Z", fill=c.p1)
        b.trim("path", "Right spaghetti strap", d="M 348 150 L 362 110 L 354 108 L 338 148 Z", fill=c.p1)
        b.seam("path", "Left bias side seam", d="M 224 164 C 220 250 222 320 228 386 C 206 470 188 560 180 636")
        b.seam("path", "Right bias side seam", d="M 376 164 C 380 250 378 320 372 386 C 394 470 412 560 420 636")
        b.stitch("path", "Rolled baby hem", d="M 182 628 Q 300 648 418 628")
        b.detail("path", "Subtle waist seam hint", d="M 230 382 Q 300 396 370 382", stroke=c.light, **{"stroke-dasharray": "3 4"})
    elif view == "back":
        b.body("path", "Bias slip dress back", d=(
            "M 254 150 C 268 172 332 172 346 150 L 376 164 C 384 240 380 318 372 386 "
            "C 394 470 412 560 420 636 Q 300 656 180 636 C 188 560 206 470 228 386 "
            "C 220 318 216 240 224 164 Z"
        ))
        b.trim("path", "Left back strap", d="M 252 150 L 240 110 L 248 108 L 260 150 Z", fill=c.p1)
        b.trim("path", "Right back strap", d="M 348 150 L 360 110 L 352 108 L 340 150 Z", fill=c.p1)
        b.seam("path", "Low scoop back neckline", d="M 254 150 C 268 172 332 172 346 150")
        b.stitch("path", "Bias back seam", d="M 300 172 C 306 320 294 480 302 636")
        b.shade("path", "Back left fluid fold", d="M 254 260 Q 234 460 206 632")
        b.shade("path", "Back right fluid fold", d="M 346 260 Q 366 460 394 632")
        b.stitch("path", "Rolled baby hem", d="M 182 628 Q 300 648 418 628")
    else:
        b.body("path", "Bias slip dress side profile", d=(
            "M 276 152 C 288 168 312 168 324 152 L 340 166 C 336 260 330 340 336 402 "
            "C 360 486 378 566 384 636 Q 300 650 224 636 C 234 566 248 486 268 402 "
            "C 262 340 260 260 262 166 Z"
        ))
        b.trim("path", "Side shoulder strap", d="M 292 152 L 288 110 L 296 110 L 302 152 Z", fill=c.p1)
        b.shade("path", "Side bias ripple", d="M 300 380 Q 288 510 302 634")
        b.seam("path", "Side seam", d="M 262 166 C 260 260 262 340 268 402 C 248 486 234 566 224 636")
        b.stitch("path", "Side baby hem", d="M 226 628 Q 300 642 382 628")


def _build_boubou(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Flowing wide-sleeve embroidered boubou / kaftan with original geometric motifs."""
    view = b.view
    if view == "front":
        b.body("path", "Boubou flowing front body", d=(
            "M 256 122 Q 300 140 344 122 L 442 162 C 470 258 486 392 492 628 "
            "Q 300 650 108 628 C 114 392 130 258 158 162 Z"
        ))
        # Dramatic wide kimono sleeves
        b.body("path", "Left wide sleeve wing", d="M 158 162 L 76 244 L 60 466 L 150 444 L 178 300 Z")
        b.body("path", "Right wide sleeve wing", d="M 442 162 L 524 244 L 540 466 L 450 444 L 422 300 Z")
        b.seam("path", "Left underarm seam", d="M 158 162 Q 164 236 150 444")
        b.seam("path", "Right underarm seam", d="M 442 162 Q 436 236 450 444")
        # Original geometric neckline embroidery (repeating diamonds + triangles)
        b.trim("path", "Embroidered neckline band", d="M 252 122 Q 300 160 348 122 L 360 142 Q 300 190 240 142 Z", fill=c.p2)
        b.detail("path", "Neckline geometric border", d="M 246 132 Q 300 174 354 132", stroke=c.p1, **{"stroke-width": 2.0})
        for x in range(258, 350, 16):
            y = 140 + 18 * math.sin(math.pi * (x - 246) / 108)
            b.detail("path", "Diamond embroidery motif", d=f"M {x} {y-7:.1f} L {x+6} {y:.1f} L {x} {y+7:.1f} L {x-6} {y:.1f} Z", stroke=c.metal)
        # Center front panel with vertical geometric stitchwork
        b.trim("path", "Center embroidered placket", d="M 290 158 L 310 158 L 316 628 L 284 628 Z", fill=c.light)
        for y in range(200, 610, 42):
            b.detail("path", "Chevron embroidery motif", d=f"M 286 {y} L 300 {y+14} L 314 {y}", stroke=c.p2)
        # Hem & cuff embroidered bands
        b.trim("path", "Hem embroidery band", d="M 110 592 Q 300 616 490 592 L 492 626 Q 300 648 108 626 Z", fill=c.p2)
        b.stitch("path", "Hem band stitch", d="M 112 598 Q 300 622 488 598")
        for x in range(132, 480, 28):
            b.detail("path", "Hem triangle motif", d=f"M {x-7} 612 L {x} 600 L {x+7} 612 Z", stroke=c.p1)
        b.trim("path", "Left cuff band", d="M 60 442 L 150 420 L 150 444 L 60 466 Z", fill=c.p2)
        b.trim("path", "Right cuff band", d="M 540 442 L 450 420 L 450 444 L 540 466 Z", fill=c.p2)
        b.shade("path", "Boubou fold left", d="M 214 240 Q 188 430 156 616")
        b.shade("path", "Boubou fold right", d="M 386 240 Q 412 430 444 616")
    elif view == "back":
        b.body("path", "Boubou flowing back", d=(
            "M 256 122 Q 300 134 344 122 L 442 162 C 470 258 486 392 492 628 "
            "Q 300 650 108 628 C 114 392 130 258 158 162 Z"
        ))
        b.body("path", "Left back sleeve wing", d="M 158 162 L 76 244 L 60 466 L 150 444 L 178 300 Z")
        b.body("path", "Right back sleeve wing", d="M 442 162 L 524 244 L 540 466 L 450 444 L 422 300 Z")
        b.trim("path", "Back neck embroidery band", d="M 252 122 Q 300 144 348 122 L 354 140 Q 300 166 246 140 Z", fill=c.p2)
        b.trim("path", "Center back embroidered panel", d="M 284 158 L 316 158 L 322 614 L 278 614 Z", fill=c.light)
        for y in range(190, 590, 36):
            b.detail("path", "Back diamond motif", d=f"M 300 {y-10} L 310 {y} L 300 {y+10} L 290 {y} Z", stroke=c.p2)
        b.trim("path", "Back hem embroidery band", d="M 110 592 Q 300 616 490 592 L 492 626 Q 300 648 108 626 Z", fill=c.p2)
        b.shade("path", "Back drape fold 1", d="M 232 260 Q 212 440 190 616")
        b.shade("path", "Back drape fold 2", d="M 368 260 Q 388 440 410 616")
    else:
        b.body("path", "Boubou side profile", d=(
            "M 272 124 Q 300 138 328 124 L 376 164 C 400 270 412 440 418 628 "
            "Q 300 650 186 628 C 192 440 204 270 226 164 Z"
        ))
        b.body("path", "Wide sleeve profile", d="M 292 148 L 398 224 L 422 452 L 334 430 L 306 292 Z")
        b.trim("path", "Side hem embroidery band", d="M 188 592 Q 300 614 416 592 L 418 626 Q 300 648 186 626 Z", fill=c.p2)
        b.trim("path", "Side cuff embroidery", d="M 334 408 L 422 428 L 422 452 L 334 432 Z", fill=c.p2)
        b.seam("path", "Side sleeve underarm", d="M 292 148 Q 312 220 306 292")
        b.shade("path", "Side drape fold", d="M 250 280 Q 232 460 218 614")


def _build_pleat_trouser(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """High-waisted pleated wide-leg tailored trousers."""
    view = b.view
    wide = "wide" in str(spec.get("silhouette") or "").lower()
    inner_hem = 272 if wide else 286
    outer_hem = 170 if wide else 202
    if view == "front":
        b.body("path", "Left trouser leg front", d=(
            "M 214 128 L 298 128 L 296 326 L " + f"{inner_hem} 638 L {outer_hem} 638 " +
            "L 196 326 Z"
        ))
        b.body("path", "Right trouser leg front", d=(
            "M 302 128 L 386 128 L 404 326 L " + f"{600-outer_hem} 638 L {600-inner_hem} 638 " +
            "L 304 326 Z"
        ))
        b.trim("rect", "High-rise waistband", x=212, y=114, width=176, height=32, rx=2, fill=c.p1)
        b.seam("line", "Center front fly top", x1=300, y1=146, x2=300, y2=240)
        b.stitch("path", "J-stitch fly", d="M 300 146 L 300 228 Q 300 242 286 242")
        b.trim("rect", "Hook-and-bar closure", x=292, y=118, width=16, height=8, rx=1, fill=c.metal)
        for lx in (226, 264, 336, 374):
            b.trim("rect", "Belt loop", x=lx, y=110, width=8, height=40, rx=1, fill=c.deep)
        # Knife pleats originating at waist
        for px in (244, 264, 336, 356):
            target = px - 12 if px < 300 else px + 12
            b.seam("path", "Knife pleat", d=f"M {px} 146 L {target} 292")
            b.stitch("path", "Pleat topstitch", d=f"M {px+3} 146 L {target+3} 276")
        b.seam("path", "Left side slash pocket", d="M 214 148 Q 200 196 196 236")
        b.seam("path", "Right side slash pocket", d="M 386 148 Q 400 196 404 236")
        b.shade("line", "Left front crease", x1=256, y1=290, x2=(outer_hem + inner_hem) / 2, y2=634, stroke=c.shade)
        b.shade("line", "Right front crease", x1=344, y1=290, x2=600 - (outer_hem + inner_hem) / 2, y2=634, stroke=c.shade)
        b.stitch("line", "Left hem blind stitch", x1=outer_hem + 2, y1=628, x2=inner_hem - 2, y2=628)
        b.stitch("line", "Right hem blind stitch", x1=600 - inner_hem + 2, y1=628, x2=600 - outer_hem - 2, y2=628)
    elif view == "back":
        b.body("path", "Left back leg", d=(
            "M 214 128 L 298 128 L 296 326 L " + f"{inner_hem} 638 L {outer_hem} 638 " +
            "L 196 326 Z"
        ))
        b.body("path", "Right back leg", d=(
            "M 302 128 L 386 128 L 404 326 L " + f"{600-outer_hem} 638 L {600-inner_hem} 638 " +
            "L 304 326 Z"
        ))
        b.trim("rect", "Back waistband", x=212, y=114, width=176, height=32, rx=2, fill=c.p1)
        b.seam("path", "Center back seam", d="M 300 146 L 300 326")
        for dx in (236, 364):
            b.seam("path", "Back waist dart", d=f"M {dx} 146 L {dx + (8 if dx < 300 else -8)} 236")
        for px in (214, 252, 348, 386):
            b.trim("rect", "Back belt loop", x=px, y=110, width=8, height=40, rx=1, fill=c.deep)
        b.trim("path", "Left back welt pocket", d="M 228 186 L 272 186 L 272 196 L 228 196 Z", fill=c.light)
        b.trim("path", "Right back welt pocket", d="M 328 186 L 372 186 L 372 196 L 328 196 Z", fill=c.light)
        _round_button(b, 250, 191, 3.0, "Welt pocket button")
        b.shade("line", "Left back crease", x1=256, y1=290, x2=(outer_hem + inner_hem) / 2, y2=634, stroke=c.shade)
        b.shade("line", "Right back crease", x1=344, y1=290, x2=600 - (outer_hem + inner_hem) / 2, y2=634, stroke=c.shade)
        b.stitch("line", "Back hem stitch", x1=outer_hem + 2, y1=628, x2=inner_hem - 2, y2=628)
    else:
        b.body("path", "Trouser leg side profile", d=(
            "M 262 116 L 338 116 L 350 326 L " + f"{outer_hem+48} 638 L {outer_hem} 638 L 254 326 Z"
        ))
        b.trim("rect", "Side waistband", x=260, y=112, width=80, height=32, rx=2, fill=c.p1)
        b.trim("rect", "Side belt loop", x=294, y=110, width=8, height=38, rx=1, fill=c.deep)
        b.seam("path", "Side slash pocket", d="M 262 148 Q 248 196 254 250")
        b.shade("line", "Side pressed crease", x1=306, y1=300, x2=outer_hem + 24, y2=632, stroke=c.shade)
        b.stitch("line", "Side hem stitch", x1=outer_hem + 3, y1=628, x2=outer_hem + 45, y2=628)


def _build_blazer(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Single-breasted peak-lapel tailored blazer."""
    view = b.view
    if view == "front":
        b.body("path", "Blazer body front", d=(
            "M 238 126 L 362 126 L 404 144 C 412 200 408 274 400 330 L 408 574 "
            "Q 300 590 192 574 L 200 330 C 192 274 188 200 196 144 Z"
        ))
        _add_sleeve_pair(b, shoulder=(196, 144), cuff=(112, 438), underarm=(198, 272))
        b.trim("path", "Left peak lapel", d="M 238 126 L 296 330 L 264 262 L 282 248 L 236 216 L 256 182 L 224 148 Z", fill=c.light)
        b.trim("path", "Right peak lapel", d="M 362 126 L 304 330 L 336 262 L 318 248 L 364 216 L 344 182 L 376 148 Z", fill=c.light)
        b.seam("path", "Front closure edge", d="M 296 330 L 300 582")
        b.seam("path", "Left princess seam", d="M 236 216 Q 222 360 232 576")
        b.seam("path", "Right princess seam", d="M 364 216 Q 378 360 368 576")
        b.trim("path", "Left welt breast pocket", d="M 224 246 L 272 236 L 272 246 L 224 256 Z", fill=c.p1)
        b.trim("path", "Pocket square accent", d="M 236 234 L 244 222 L 252 232 L 260 225 L 264 238 Z", fill=c.p2)
        for px in (212, 344):
            b.trim("path", "Hip flap pocket", d=f"M {px} 404 L {px+48} 404 L {px+46} 428 L {px+2} 428 Z", fill=c.light)
            b.seam("line", "Pocket opening", x1=px + 2, y1=428, x2=px + 46, y2=428)
        _round_button(b, 306, 344, 5.5, "Two-button closure")
        _round_button(b, 306, 402, 5.5, "Two-button closure")
        b.detail("path", "Left lapel buttonhole", d="M 262 262 L 272 266", stroke=c.ink)
        for i in range(4):
            _round_button(b, 116 + i * 10, 426 - i * 3, 2.8, "Cuff button")
            _round_button(b, 484 - i * 10, 426 - i * 3, 2.8, "Cuff button")
        b.seam("path", "Left front side vent", d="M 200 520 L 194 578")
        b.seam("path", "Right front side vent", d="M 400 520 L 406 578")
        b.stitch("path", "Hem topstitch", d="M 194 566 Q 300 582 406 566")
    elif view == "back":
        b.body("path", "Blazer back", d=(
            "M 238 126 L 362 126 L 404 144 C 412 200 408 274 400 330 L 408 574 "
            "Q 300 590 192 574 L 200 330 C 192 274 188 200 196 144 Z"
        ))
        _add_sleeve_pair(b, shoulder=(196, 144), cuff=(112, 438), underarm=(198, 272))
        b.trim("path", "Collar stand back", d="M 238 126 Q 300 108 362 126 L 360 148 Q 300 138 240 148 Z", fill=c.light)
        b.trim("path", "Back shoulder yoke", d="M 196 144 Q 300 160 404 144 L 400 196 Q 300 210 200 196 Z", fill=c.shade)
        b.seam("path", "Center back seam", d="M 300 148 L 300 578")
        b.seam("path", "Left back side vent", d="M 212 512 L 196 576")
        b.seam("path", "Right back side vent", d="M 388 512 L 404 576")
        b.shade("path", "Back waist suppression left", d="M 248 240 Q 240 380 254 560")
        b.shade("path", "Back waist suppression right", d="M 352 240 Q 360 380 346 560")
        for i in range(4):
            _round_button(b, 116 + i * 10, 426 - i * 3, 2.8, "Cuff button")
            _round_button(b, 484 - i * 10, 426 - i * 3, 2.8, "Cuff button")
        b.stitch("path", "Back hem stitch", d="M 194 566 Q 300 582 406 566")
    else:
        b.body("path", "Blazer side profile", d=(
            "M 262 128 L 336 128 L 368 148 C 372 220 366 290 358 340 L 368 572 "
            "Q 300 586 232 572 L 242 340 C 234 290 228 220 232 148 Z"
        ))
        b.body("path", "Tailored sleeve side", d="M 278 148 L 356 166 L 398 432 L 344 444 L 286 272 Z")
        b.trim("path", "Lapel roll profile", d="M 262 128 L 232 194 L 266 330 L 272 240 Z", fill=c.light)
        b.seam("path", "Side armhole", d="M 278 148 Q 302 208 286 272")
        b.seam("path", "Side waist seam", d="M 240 344 L 360 344")
        b.seam("path", "Side vent", d="M 244 516 L 234 574")
        b.shade("path", "Side drape", d="M 268 350 Q 256 460 244 564")


def _build_track_jacket(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Retro-modern cropped track jacket with raglan sleeves and contrast piping."""
    view = b.view
    if view == "front":
        b.body("path", "Cropped track jacket front", d=(
            "M 242 126 L 358 126 L 414 156 L 406 424 L 396 486 "
            "Q 300 504 204 486 L 194 424 L 186 156 Z"
        ))
        # Raglan sleeves
        b.body("path", "Left raglan sleeve", d="M 242 126 L 186 156 L 106 388 L 160 408 L 220 250 Z")
        b.body("path", "Right raglan sleeve", d="M 358 126 L 414 156 L 494 388 L 440 408 L 380 250 Z")
        b.trim("path", "Stand funnel collar", d="M 242 126 Q 300 104 358 126 L 354 158 Q 300 144 246 158 Z", fill=c.p1)
        b.trim("path", "Center zip placket", d="M 294 142 L 306 142 L 306 494 L 294 494 Z", fill=c.p1)
        b.seam("line", "Zipper teeth", x1=300, y1=146, x2=300, y2=490, **{"stroke-dasharray": "2 2"})
        b.trim("rect", "Zip pull", x=296, y=176, width=8, height=16, rx=2, fill=c.metal)
        # Contrast piping along raglan lines
        b.detail("path", "Left raglan piping", d="M 242 126 Q 218 200 220 250 L 160 408", stroke=c.p2, **{"stroke-width": 3.0})
        b.detail("path", "Right raglan piping", d="M 358 126 Q 382 200 380 250 L 440 408", stroke=c.p2, **{"stroke-width": 3.0})
        # Retro chevron color block
        b.trim("path", "Chest chevron stripe", d="M 206 256 L 300 292 L 394 256 L 394 282 L 300 318 L 206 282 Z", fill=c.p2)
        b.trim("rect", "Ribbed hem band", x=196, y=468, width=208, height=24, rx=2, fill=c.p1)
        b.trim("path", "Left rib cuff", d="M 106 376 L 160 396 L 160 414 L 106 394 Z", fill=c.p1)
        b.trim("path", "Right rib cuff", d="M 494 376 L 440 396 L 440 414 L 494 394 Z", fill=c.p1)
        for px in (224, 332):
            b.trim("path", "Zip welt pocket", d=f"M {px} 386 L {px+44} 398 L {px+42} 406 L {px-2} 394 Z", fill=c.p1)
            b.seam("line", "Pocket zip", x1=px, y1=390, x2=px + 42, y2=402, **{"stroke-dasharray": "2 2"})
        b.stitch("path", "Hem rib stitch", d="M 198 474 Q 300 492 402 474")
    elif view == "back":
        b.body("path", "Track jacket back", d=(
            "M 242 126 L 358 126 L 414 156 L 406 424 L 396 486 "
            "Q 300 504 204 486 L 194 424 L 186 156 Z"
        ))
        b.body("path", "Left back raglan sleeve", d="M 242 126 L 186 156 L 106 388 L 160 408 L 220 250 Z")
        b.body("path", "Right back raglan sleeve", d="M 358 126 L 414 156 L 494 388 L 440 408 L 380 250 Z")
        b.trim("path", "Funnel collar back", d="M 242 126 Q 300 108 358 126 L 356 156 Q 300 142 244 156 Z", fill=c.p1)
        b.detail("path", "Back raglan piping left", d="M 242 126 Q 214 200 220 250 L 160 408", stroke=c.p2, **{"stroke-width": 3.0})
        b.detail("path", "Back raglan piping right", d="M 358 126 Q 386 200 380 250 L 440 408", stroke=c.p2, **{"stroke-width": 3.0})
        b.trim("path", "Back shoulder stripe band", d="M 186 204 Q 300 236 414 204 L 410 232 Q 300 264 190 232 Z", fill=c.p2)
        b.trim("rect", "Back ribbed hem", x=196, y=468, width=208, height=24, rx=2, fill=c.p1)
        b.seam("path", "Center back seam", d="M 300 148 L 300 468")
        b.shade("path", "Back fold left", d="M 236 270 Q 224 380 220 466")
        b.shade("path", "Back fold right", d="M 364 270 Q 376 380 380 466")
    else:
        b.body("path", "Track jacket side profile", d=(
            "M 260 126 L 340 126 L 370 158 L 364 472 L 344 494 Q 300 504 256 494 "
            "L 236 472 L 230 158 Z"
        ))
        b.body("path", "Side raglan sleeve", d="M 276 132 L 356 160 L 404 388 L 348 404 L 290 256 Z")
        b.trim("path", "Funnel collar side", d="M 260 126 Q 300 110 340 126 L 340 156 Q 300 142 260 156 Z", fill=c.p1)
        b.detail("path", "Side sleeve piping", d="M 276 132 Q 290 200 290 256 L 348 404", stroke=c.p2, **{"stroke-width": 3.0})
        b.trim("rect", "Side ribbed hem", x=238, y=468, width=124, height=24, rx=2, fill=c.p1)
        b.trim("path", "Side rib cuff", d="M 348 376 L 404 388 L 404 408 L 348 396 Z", fill=c.p1)


def _build_wrap_skirt(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Asymmetric wrap midi skirt with overlapping diagonal panel."""
    view = b.view
    if view == "front":
        b.body("path", "Skirt under panel", d=(
            "M 218 152 L 382 152 L 430 576 Q 300 604 170 576 Z"
        ))
        b.body("path", "Asymmetric wrap overlap panel", d=(
            "M 218 152 L 382 152 L 438 528 Q 354 566 224 616 L 170 576 Z"
        ))
        b.trim("rect", "Contour waistband", x=216, y=126, width=168, height=30, rx=2, fill=c.p1)
        b.seam("path", "Diagonal wrap edge", d="M 382 152 Q 370 360 438 528")
        b.stitch("path", "Wrap edge topstitch", d="M 374 156 Q 362 358 430 526")
        for px in (238, 278, 322, 362):
            b.seam("path", "Waist dart", d=f"M {px} 156 L {px + (4 if px < 300 else -4)} 226")
        b.trim("path", "Side tie bow", d="M 382 164 Q 424 148 440 178 Q 412 198 382 178 Z", fill=c.p2)
        b.detail("path", "Tie tail left", d="M 392 180 Q 404 240 390 288", stroke=c.p2, **{"stroke-width": 2.6})
        b.detail("path", "Tie tail right", d="M 404 180 Q 434 236 426 284", stroke=c.p2, **{"stroke-width": 2.6})
        b.shade("path", "Wrap overlap shadow", d="M 376 180 Q 368 360 428 522", stroke=c.deep)
        b.shade("path", "Soft pleat fold", d="M 266 240 Q 250 420 232 594")
        b.stitch("path", "Hem topstitch", d="M 174 568 Q 226 604 224 608 Q 344 558 432 520")
    elif view == "back":
        b.body("path", "Skirt back panel", d=(
            "M 218 152 L 382 152 L 430 576 Q 300 604 170 576 Z"
        ))
        b.trim("rect", "Back waistband", x=216, y=126, width=168, height=30, rx=2, fill=c.p1)
        b.seam("path", "Center back seam", d="M 300 156 L 300 596")
        for px in (240, 274, 326, 360):
            b.seam("path", "Back waist dart", d=f"M {px} 156 L {px + (6 if px < 300 else -6)} 236")
        b.shade("path", "Back drape left", d="M 250 246 Q 232 420 208 578")
        b.shade("path", "Back drape right", d="M 350 246 Q 368 420 392 578")
        b.stitch("path", "Back hem topstitch", d="M 174 568 Q 300 596 426 568")
    else:
        b.body("path", "Wrap skirt side profile", d=(
            "M 262 152 L 338 152 L 376 576 Q 300 604 224 576 Z"
        ))
        b.trim("rect", "Side waistband", x=260, y=126, width=80, height=30, rx=2, fill=c.p1)
        b.seam("path", "Side wrap overlap", d="M 338 156 Q 346 360 376 548")
        b.shade("path", "Side hem fold", d="M 280 250 Q 270 420 248 574")
        b.stitch("path", "Side hem topstitch", d="M 226 568 Q 300 596 374 568")


def _build_chelsea_boot(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Chelsea ankle boot with elastic gore, pull tab and lug sole."""
    view = b.view
    if view == "front":
        b.body("path", "Boot front shaft and vamp", d=(
            "M 248 184 L 352 184 L 358 444 Q 360 510 392 556 L 396 596 "
            "L 204 596 L 208 556 Q 240 510 242 444 Z"
        ))
        b.trim("path", "Left elastic gore panel", d="M 248 208 L 272 208 L 272 428 L 246 428 Z", fill=c.p1)
        b.trim("path", "Right elastic gore panel", d="M 328 208 L 352 208 L 354 428 L 328 428 Z", fill=c.p1)
        for gx in (252, 260, 268, 332, 340, 348):
            b.stitch("line", "Elastic gore rib", x1=gx, y1=214, x2=gx, y2=422)
        b.trim("rect", "Pull tab", x=288, y=160, width=24, height=30, rx=4, fill=c.p2)
        b.trim("path", "Welt strip", d="M 204 578 L 396 578 L 396 598 L 204 598 Z", fill=c.deep)
        b.trim("path", "Outsole", d="M 198 598 L 402 598 L 402 626 Q 300 636 198 626 Z", fill=c.ink)
        b.seam("path", "Vamp center seam", d="M 300 300 L 300 574")
        b.stitch("path", "Welt stitch", d="M 208 586 L 392 586")
    elif view == "back":
        b.body("path", "Boot back shaft", d=(
            "M 246 184 L 354 184 L 356 446 Q 356 510 372 560 L 372 596 L 228 596 "
            "L 228 560 Q 244 510 244 446 Z"
        ))
        b.seam("path", "Center back counter seam", d="M 300 186 L 300 574")
        b.trim("path", "Back pull tab", d="M 290 160 L 310 160 L 310 192 L 290 192 Z", fill=c.p2)
        b.trim("path", "Heel counter overlay", d="M 248 446 Q 300 470 352 446 L 356 566 Q 300 586 244 566 Z", fill=c.light)
        b.trim("path", "Stacked heel block", d="M 234 598 L 366 598 L 362 638 L 238 638 Z", fill=c.deep)
        b.stitch("path", "Heel counter topstitch", d="M 252 452 Q 300 474 348 452")
        b.seam("line", "Heel seam", x1=248, y1=596, x2=356, y2=596)
    else:
        b.body("path", "Chelsea boot side profile", d=(
            "M 210 190 L 334 190 L 340 414 C 342 468 372 498 432 526 "
            "Q 460 540 458 572 L 458 598 L 182 598 L 182 568 Q 196 500 204 414 Z"
        ))
        b.trim("path", "Elastic side gore", d="M 258 216 L 326 216 L 330 426 L 254 426 Z", fill=c.p1)
        for gx in (268, 282, 296, 310, 322):
            b.stitch("line", "Gore rib", x1=gx, y1=220, x2=gx, y2=422)
        b.trim("path", "Rear pull tab", d="M 198 166 L 218 166 L 220 196 L 200 196 Z", fill=c.p2)
        b.trim("path", "Welt strip", d="M 182 574 L 458 574 L 458 598 L 182 598 Z", fill=c.deep)
        b.trim("path", "Lug outsole", d="M 180 598 L 460 598 L 460 624 Q 320 634 180 624 Z", fill=c.ink)
        b.trim("path", "Stacked heel", d="M 182 622 L 268 622 L 266 646 L 184 646 Z", fill=c.deep)
        b.seam("path", "Vamp curve seam", d="M 334 414 Q 386 460 438 522")
        b.stitch("path", "Welt topstitch", d="M 188 582 L 452 582")
        for lx in range(196, 452, 26):
            b.stitch("line", "Lug tread notch", x1=lx, y1=624, x2=lx + 8, y2=624, stroke=c.light)


def _build_tote(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Structured crescent / trapezoid tote bag with rolled handles and piping."""
    view = b.view
    if view == "front":
        b.body("path", "Structured tote body", d=(
            "M 178 286 Q 300 264 422 286 L 452 582 Q 300 616 148 582 Z"
        ))
        b.trim("path", "Top piping", d="M 178 286 Q 300 264 422 286", fill="none", stroke=c.p1, **{"stroke-width": 4.0})
        b.trim("path", "Left rolled handle", d="M 216 288 C 216 186 260 154 300 154 C 340 154 384 186 384 288", fill="none", stroke=c.p1, **{"stroke-width": 12.0})
        b.trim("path", "Right handle inner stitch", d="M 224 286 C 224 196 264 166 300 166 C 336 166 376 196 376 286", fill="none", stroke=c.deep, **{"stroke-width": 1.2})
        b.trim("rect", "Left handle anchor", x=206, y=278, width=22, height=34, rx=3, fill=c.p1)
        b.trim("rect", "Right handle anchor", x=372, y=278, width=22, height=34, rx=3, fill=c.p1)
        b.detail("circle", "Anchor rivet", cx=217, cy=295, r=3, fill=c.metal, stroke="none")
        b.detail("circle", "Anchor rivet", cx=383, cy=295, r=3, fill=c.metal, stroke="none")
        b.seam("path", "Left side gusset seam", d="M 178 286 L 148 582")
        b.seam("path", "Right side gusset seam", d="M 422 286 L 452 582")
        b.detail("path", "Original embossed geometric emblem", d="M 300 404 L 330 440 L 300 476 L 270 440 Z", stroke=c.p2, **{"stroke-width": 2.2})
        b.detail("path", "Emblem inner diamond", d="M 300 420 L 316 440 L 300 460 L 284 440 Z", stroke=c.metal)
        b.trim("rect", "Base piping", x=148, y=564, width=304, height=18, rx=4, fill=c.deep)
        b.stitch("path", "Top edge stitch", d="M 184 300 Q 300 280 416 300")
    elif view == "back":
        b.body("path", "Tote back panel", d=(
            "M 178 286 Q 300 264 422 286 L 452 582 Q 300 616 148 582 Z"
        ))
        b.trim("path", "Back rolled handle", d="M 216 288 C 216 186 260 154 300 154 C 340 154 384 186 384 288", fill="none", stroke=c.p1, **{"stroke-width": 12.0})
        b.trim("rect", "Back slip pocket", x=214, y=378, width=172, height=140, rx=4, fill=c.light)
        b.stitch("rect", "Slip pocket topstitch", x=220, y=384, width=160, height=128, rx=2)
        b.trim("rect", "Back handle anchor left", x=206, y=278, width=22, height=34, rx=3, fill=c.p1)
        b.trim("rect", "Back handle anchor right", x=372, y=278, width=22, height=34, rx=3, fill=c.p1)
        b.seam("path", "Back gusset left", d="M 178 286 L 148 582")
        b.seam("path", "Back gusset right", d="M 422 286 L 452 582")
        b.trim("rect", "Base piping back", x=148, y=564, width=304, height=18, rx=4, fill=c.deep)
    else:
        b.body("path", "Tote gusset side", d=(
            "M 262 282 L 338 282 L 354 582 Q 300 596 246 582 Z"
        ))
        b.trim("path", "Side handle arc", d="M 286 284 C 286 188 314 188 314 284", fill="none", stroke=c.p1, **{"stroke-width": 11.0})
        b.seam("path", "Gusset fold left", d="M 262 282 L 246 582")
        b.seam("path", "Gusset fold right", d="M 338 282 L 354 582")
        b.trim("rect", "Side base piping", x=246, y=564, width=108, height=18, rx=4, fill=c.deep)
        b.stitch("line", "Gusset center stitch", x1=300, y1=290, x2=300, y2=562)


def _build_generic_top(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Fallback shirt/blouse/suit top builder with collar, placket, darts and pockets."""
    view = b.view
    if view == "front":
        b.body("path", "Shirt body front", d=(
            "M 240 126 L 360 126 L 404 148 L 408 486 Q 300 508 192 486 L 196 148 Z"
        ))
        _add_sleeve_pair(b, shoulder=(196, 148), cuff=(112, 422), underarm=(198, 272))
        b.trim("path", "Shirt collar left", d="M 240 126 L 296 196 L 260 164 L 232 146 Z", fill=c.light)
        b.trim("path", "Shirt collar right", d="M 360 126 L 304 196 L 340 164 L 368 146 Z", fill=c.light)
        b.trim("rect", "Front button placket", x=292, y=150, width=16, height=350, fill=c.light)
        b.stitch("line", "Placket topstitch", x1=296, y1=154, x2=296, y2=498)
        for y in (186, 236, 286, 336, 386, 436):
            _round_button(b, 300, y, 3.4, "Shirt button")
        b.trim("path", "Left chest patch pocket", d="M 218 236 L 272 236 L 272 296 Q 245 306 218 296 Z", fill=c.light)
        b.stitch("path", "Chest pocket topstitch", d="M 223 242 L 267 242 L 267 291 Q 245 300 223 291 Z")
        b.seam("path", "Left waist dart", d="M 242 360 L 248 446")
        b.seam("path", "Right waist dart", d="M 358 360 L 352 446")
        b.seam("path", "Left shoulder seam", d="M 240 126 L 196 148")
        b.seam("path", "Right shoulder seam", d="M 360 126 L 404 148")
        b.stitch("path", "Curved hem stitch", d="M 194 478 Q 300 500 406 478")
        b.trim("path", "Left sleeve cuff", d="M 112 400 L 162 414 L 162 438 L 112 424 Z", fill=c.p1)
        b.trim("path", "Right sleeve cuff", d="M 488 400 L 438 414 L 438 438 L 488 424 Z", fill=c.p1)
    elif view == "back":
        b.body("path", "Shirt body back", d=(
            "M 240 126 L 360 126 L 404 148 L 408 486 Q 300 508 192 486 L 196 148 Z"
        ))
        _add_sleeve_pair(b, shoulder=(196, 148), cuff=(112, 422), underarm=(198, 272))
        b.trim("path", "Back collar band", d="M 240 126 Q 300 112 360 126 L 364 150 Q 300 138 236 150 Z", fill=c.light)
        b.trim("path", "Back shoulder yoke", d="M 196 148 Q 300 168 404 148 L 404 208 Q 300 226 196 208 Z", fill=c.shade)
        b.stitch("path", "Yoke seam stitch", d="M 200 204 Q 300 222 400 204")
        b.seam("path", "Left back dart", d="M 244 226 L 250 344")
        b.seam("path", "Right back dart", d="M 356 226 L 350 344")
        b.stitch("path", "Curved back hem", d="M 194 478 Q 300 500 406 478")
        b.trim("path", "Left back cuff", d="M 112 400 L 162 414 L 162 438 L 112 424 Z", fill=c.p1)
        b.trim("path", "Right back cuff", d="M 488 400 L 438 414 L 438 438 L 488 424 Z", fill=c.p1)
    else:
        b.body("path", "Shirt side profile", d=(
            "M 262 128 L 338 128 L 368 150 L 368 480 Q 300 500 232 480 L 232 150 Z"
        ))
        b.body("path", "Side sleeve", d="M 278 150 L 356 168 L 400 416 L 344 430 L 288 272 Z")
        b.trim("path", "Collar side", d="M 262 128 Q 300 114 338 128 L 338 152 Q 300 140 262 152 Z", fill=c.light)
        b.seam("path", "Side armhole", d="M 278 150 Q 304 208 288 272")
        b.shade("path", "Side drape", d="M 258 280 Q 248 390 242 474")
        b.stitch("path", "Side hem stitch", d="M 234 472 Q 300 492 366 472")


def _build_generic_dress(b: FlatBuilder, c: Colors, spec: dict[str, Any]) -> None:
    """Fitted or A-line dress fallback with waist seam, darts and skirt flare."""
    view = b.view
    flare = 56 if "a-line" in str(spec.get("silhouette") or "").lower() else 20
    if view == "front":
        b.body("path", "Dress front bodice and skirt", d=(
            "M 246 126 L 354 126 L 394 150 L 386 326 L " + f"{300+flare+90} 628 " +
            f"Q 300 650 {300-flare-90} 628 L 214 326 L 206 150 Z"
        ))
        _add_sleeve_pair(b, shoulder=(206, 150), cuff=(124, 388), underarm=(208, 270))
        b.trim("path", "Neckline facing", d="M 246 126 Q 300 162 354 126 L 362 142 Q 300 182 238 142 Z", fill=c.light)
        b.seam("path", "Front waist seam", d="M 214 326 Q 300 342 386 326")
        b.trim("rect", "Self-fabric waist belt", x=212, y=320, width=176, height=22, rx=2, fill=c.p1)
        _belt_buckle(b, 286, 320, 28, 22)
        b.seam("path", "Left bust dart", d="M 240 224 L 262 256")
        b.seam("path", "Right bust dart", d="M 360 224 L 338 256")
        b.seam("path", "Left waist dart", d="M 244 340 L 250 408")
        b.seam("path", "Right waist dart", d="M 356 340 L 350 408")
        b.shade("path", "Left skirt fold", d="M 248 360 Q 226 490 202 620")
        b.shade("path", "Right skirt fold", d="M 352 360 Q 374 490 398 620")
        b.stitch("path", "Hem topstitch", d=f"M {300-flare-86} 618 Q 300 640 {300+flare+86} 618")
    elif view == "back":
        b.body("path", "Dress back", d=(
            "M 246 126 L 354 126 L 394 150 L 386 326 L " + f"{300+flare+90} 628 " +
            f"Q 300 650 {300-flare-90} 628 L 214 326 L 206 150 Z"
        ))
        _add_sleeve_pair(b, shoulder=(206, 150), cuff=(124, 388), underarm=(208, 270))
        b.trim("path", "Back neckline facing", d="M 246 126 Q 300 146 354 126 L 360 142 Q 300 162 240 142 Z", fill=c.light)
        b.seam("path", "Center back zipper", d="M 300 140 L 300 326", **{"stroke-dasharray": "2 2"})
        b.seam("path", "Back waist seam", d="M 214 326 Q 300 342 386 326")
        for px in (244, 356):
            b.seam("path", "Back waist dart", d=f"M {px} 340 L {px + (8 if px < 300 else -8)} 408")
        b.shade("path", "Back left fold", d="M 254 360 Q 232 490 208 620")
        b.shade("path", "Back right fold", d="M 346 360 Q 368 490 392 620")
        b.stitch("path", "Hem topstitch", d=f"M {300-flare-86} 618 Q 300 640 {300+flare+86} 618")
    else:
        b.body("path", "Dress side profile", d=(
            "M 266 128 L 334 128 L 360 152 L 352 326 L " + f"{300+flare+22} 628 " +
            f"Q 300 646 {300-flare-22} 628 L 248 326 L 240 152 Z"
        ))
        b.body("path", "Side sleeve", d="M 276 152 L 352 174 L 394 384 L 340 400 L 288 270 Z")
        b.trim("rect", "Side belt", x=246, y=320, width=108, height=22, rx=2, fill=c.p1)
        b.seam("path", "Side armhole", d="M 276 152 Q 302 210 288 270")
        b.shade("path", "Side skirt fold", d="M 300 356 Q 288 490 278 622")
        b.stitch("path", "Side hem stitch", d=f"M {300-flare-20} 618 Q 300 638 {300+flare+20} 618")


def select_archetype(spec: dict[str, Any]) -> str:
    cat = normalize_category(spec.get("category"))
    gtype = " ".join(str(x or "").lower() for x in (
        spec.get("garment_type"), spec.get("name"), spec.get("concept_name")
    ))
    details = " ".join(str(d or "").lower() for d in spec.get("decorative_details") or [])
    blob = f"{cat} {gtype} {details}"
    if cat == "footwear" or any(k in blob for k in ("boot", "chelsea", "sneaker", "loafer", "shoe")):
        return "chelsea_boot"
    if cat == "accessories" or any(k in blob for k in ("tote", "bag", "handbag", "crescent")):
        return "tote"
    if cat == "traditional" or any(k in blob for k in ("boubou", "kaftan", "embroid", "heritage", "sari")):
        return "boubou"
    if cat == "sportswear" or any(k in blob for k in ("track", "piping", "raglan", "tracksuit", "athletic")):
        return "track_jacket"
    if "trench" in blob or "storm flap" in blob or (cat == "outerwear" and "belt" in blob):
        return "trench"
    if any(k in blob for k in ("utility", "cargo", "oversized jacket")) or (cat == "streetwear" and "jacket" in blob):
        return "utility_jacket"
    if "slip" in blob or "cowl" in blob or "bias" in blob:
        return "slip_dress"
    if "wrap" in blob or cat == "skirts":
        return "wrap_skirt"
    if cat == "trousers" or any(k in blob for k in ("trouser", "pant", "pleated wide", "jeans")):
        return "pleat_trouser"
    if "blazer" in blob or "lapel" in blob or cat == "suits":
        return "blazer"
    if cat == "dresses":
        return "generic_dress"
    if cat == "outerwear":
        return "trench"
    return "generic_top"


_BUILDERS = {
    "trench": _build_trench,
    "utility_jacket": _build_utility_jacket,
    "slip_dress": _build_slip_dress,
    "boubou": _build_boubou,
    "pleat_trouser": _build_pleat_trouser,
    "blazer": _build_blazer,
    "track_jacket": _build_track_jacket,
    "wrap_skirt": _build_wrap_skirt,
    "chelsea_boot": _build_chelsea_boot,
    "tote": _build_tote,
    "generic_top": _build_generic_top,
    "generic_dress": _build_generic_dress,
}


def build_vector_doc(spec: dict[str, Any]) -> dict[str, Any]:
    """Create a complete, original 3-view technical flat vector document."""
    palette = normalize_palette(spec.get("color_palette"))
    c = Colors(palette)
    archetype = select_archetype(spec)
    builder_fn = _BUILDERS[archetype]
    views: dict[str, Any] = {}
    for view, label in (("front", "Front"), ("back", "Back"), ("side", "Side")):
        b = FlatBuilder(view, c, spec)
        builder_fn(b, c, spec)
        views[view] = b.result(label)
    return {
        "version": "1.0",
        "canvas": {"width": CANVAS_W, "height": CANVAS_H, "viewBox": f"0 0 {CANVAS_W} {CANVAS_H}"},
        "active_view": "front",
        "palette": palette,
        "meta": {
            "category": normalize_category(spec.get("category")),
            "garment_type": str(spec.get("garment_type") or ""),
            "silhouette": str(spec.get("silhouette") or ""),
            "neckline": str(spec.get("neckline") or ""),
            "sleeve_design": str(spec.get("sleeve_design") or ""),
            "pattern_direction": str(spec.get("pattern_direction") or "solid"),
            "decorative_details": list(spec.get("decorative_details") or []),
            "archetype": archetype,
        },
        "views": views,
    }


def validate_vector_doc(doc: Any) -> dict[str, Any]:
    """Validate and sanitize a user-supplied vector_doc without destroying custom paths."""
    if not isinstance(doc, dict):
        raise ValueError("vector_doc must be an object")
    views_in = doc.get("views")
    if not isinstance(views_in, dict):
        raise ValueError("vector_doc.views must be an object with front/back/side")
    out_views: dict[str, Any] = {}
    for view in ("front", "back", "side"):
        v = views_in.get(view)
        if not isinstance(v, dict):
            raise ValueError(f"vector_doc.views.{view} is required")
        raw_layers = v.get("layers")
        if not isinstance(raw_layers, list):
            raise ValueError(f"vector_doc.views.{view}.layers must be a list")
        layers = []
        total = 0
        for li, layer in enumerate(raw_layers[:12]):
            if not isinstance(layer, dict):
                continue
            elements = []
            raw_els = layer.get("elements") or []
            if not isinstance(raw_els, list):
                raw_els = []
            remaining_cap = max(0, MAX_ELEMENTS_PER_VIEW - total)
            for el in raw_els[:remaining_cap]:
                if not isinstance(el, dict):
                    continue
                etype = str(el.get("type") or "")
                if etype not in ("path", "rect", "circle", "ellipse", "line", "polyline"):
                    continue
                sw = max(0.0, min(40.0, _num(el.get("stroke_width", el.get("stroke-width", 1.5)), 1.5)))
                sd = re.sub(r"[^0-9.\s]", "", str(el.get("stroke_dash", el.get("stroke-dasharray")) or ""))[:40]
                clean = {
                    "id": re.sub(r"[^A-Za-z0-9_-]", "", str(el.get("id") or f"{view}-el-{li}-{len(elements)}"))[:64]
                    or f"{view}-el-{li}-{len(elements)}",
                    "type": etype,
                    "name": str(el.get("name") or etype)[:80],
                    "role": str(el.get("role") or layer.get("role") or "custom")[:32],
                    "visible": bool(el.get("visible", True)),
                    "locked": bool(el.get("locked", False)),
                    "fill": safe_color(el.get("fill"), "none"),
                    "fill_opacity": max(0.0, min(1.0, _num(el.get("fill_opacity", 1.0), 1.0))),
                    "stroke": safe_color(el.get("stroke"), "none"),
                    "stroke-width": sw,
                    "stroke_width": sw,
                    "stroke-dasharray": sd,
                    "stroke_dash": sd,
                    "opacity": max(0.0, min(1.0, _num(el.get("opacity", 1.0), 1.0))),
                    "pattern": str(el.get("pattern") or "none")
                    if str(el.get("pattern") or "none") in ("none", *PATTERN_MAP.values())
                    else "none",
                }
                if etype == "path":
                    clean["d"] = safe_path_d(el.get("d"))
                    if not clean["d"]:
                        continue
                elif etype == "rect":
                    clean.update(
                        x=_num(el.get("x")), y=_num(el.get("y")),
                        width=max(0.0, _num(el.get("width"))),
                        height=max(0.0, _num(el.get("height"))),
                        rx=max(0.0, _num(el.get("rx", 0))),
                    )
                elif etype == "circle":
                    clean.update(cx=_num(el.get("cx")), cy=_num(el.get("cy")), r=max(0.0, _num(el.get("r"))))
                elif etype == "ellipse":
                    clean.update(
                        cx=_num(el.get("cx")), cy=_num(el.get("cy")),
                        rx=max(0.0, _num(el.get("rx"))), ry=max(0.0, _num(el.get("ry"))),
                    )
                elif etype == "line":
                    clean.update(
                        x1=_num(el.get("x1")), y1=_num(el.get("y1")),
                        x2=_num(el.get("x2")), y2=_num(el.get("y2")),
                    )
                else:
                    pts = el.get("points") or []
                    if isinstance(pts, str):
                        nums = []
                        for tok in pts.replace(",", " ").split():
                            try:
                                nums.append(_num(float(tok)))
                            except ValueError:
                                pass
                        clean["points"] = " ".join(f"{_fmt(v)}" for v in nums)
                    else:
                        clean["points"] = _points_str(pts)
                elements.append(clean)
                total += 1
                if total >= MAX_ELEMENTS_PER_VIEW:
                    break
            layers.append({
                "id": re.sub(r"[^A-Za-z0-9_-]", "", str(layer.get("id") or f"{view}-layer-{li}"))[:64],
                "name": str(layer.get("name") or f"Layer {li+1}")[:80],
                "visible": bool(layer.get("visible", True)),
                "opacity": max(0.0, min(1.0, _num(layer.get("opacity", 1.0), 1.0))),
                "locked": bool(layer.get("locked", False)),
                "role": str(layer.get("role") or "custom")[:32],
                "elements": elements,
            })
        if not layers:
            layers = [{
                "id": f"{view}-base", "name": "Body / Base", "visible": True,
                "opacity": 1.0, "locked": False, "role": "base", "elements": [],
            }]
        out_views[view] = {"label": str(v.get("label") or view.title())[:40], "layers": layers}
    active = doc.get("active_view", "front")
    return {
        "version": "1.0",
        "canvas": {
            "width": CANVAS_W, "height": CANVAS_H,
            "viewBox": f"0 0 {CANVAS_W} {CANVAS_H}",
        },
        "active_view": active if active in out_views else "front",
        "palette": normalize_palette(doc.get("palette")),
        "meta": doc.get("meta") if isinstance(doc.get("meta"), dict) else {},
        "views": out_views,
    }


def recolor_vector_doc(doc: dict[str, Any], palette: list[str]) -> dict[str, Any]:
    """Recolor body/shading/trim fills in place, preserving custom geometry."""
    import copy

    out = copy.deepcopy(doc)
    pal = normalize_palette(palette)
    c = Colors(pal)
    out["palette"] = pal
    replacements = {
        "base": {k: c.p0 for k in _used_colors(doc, "base")},
        "shading": {k: c.shade for k in _used_colors(doc, "shading")},
        "trim": {k: c.p1 for k in _used_colors(doc, "trim")},
        "detail": {k: c.p2 for k in _used_colors(doc, "detail")},
    }
    # Body base elements may have had a light variant (lapels / panels); map
    # exact prior palette colors rather than flattening every fill uniformly.
    old_pal = normalize_palette(doc.get("palette"))
    if len(old_pal) >= 3:
        old_c = Colors(old_pal)
        color_map = {
            old_c.p0: c.p0,
            old_c.shade: c.shade,
            old_c.deep: darken(c.p0, 0.30),
            old_c.light: c.light,
            old_c.p1: c.p1,
            old_c.p2: c.p2,
            old_c.lining: c.lining,
            old_c.stitch: c.stitch,
            old_c.metal: c.metal,
        }
    else:
        color_map = {}
    for view in out.get("views", {}).values():
        for layer in view.get("layers", []):
            role = layer.get("role", "")
            for el in layer.get("elements", []):
                for field in ("fill", "stroke"):
                    val = el.get(field)
                    if val in color_map:
                        el[field] = color_map[val]
                    elif field == "fill" and val not in ("none",) and val in replacements.get(role, {}):
                        el[field] = replacements[role][val]
                if role == "construction" and el.get("stroke") not in ("none",):
                    el["stroke"] = c.stitch
                if role == "shading" and el.get("stroke") not in ("none",):
                    el["stroke"] = c.shade
    return out


def _used_colors(doc: dict[str, Any], role: str) -> set[str]:
    found: set[str] = set()
    for view in doc.get("views", {}).values():
        for layer in view.get("layers", []):
            if layer.get("role") == role:
                for el in layer.get("elements", []):
                    for k in ("fill", "stroke"):
                        v = el.get(k)
                        if isinstance(v, str) and HEX_OR_NONE_RE.match(v) and v != "none":
                            found.add(v)
    return found


def _pattern_defs(palette: list[str]) -> str:
    c = Colors(palette)
    defs = ["<defs>"]
    patterns = {
        "stripe": f'<path d="M 0 0 L 0 12" stroke="{c.p1}" stroke-width="4" opacity="0.32"/>',
        "plaid": f'<path d="M 0 0 L 0 14 M 0 0 L 14 0" stroke="{c.p1}" stroke-width="2" opacity="0.30"/>',
        "dot": f'<circle cx="5" cy="5" r="1.8" fill="{c.p1}" opacity="0.45"/>',
        "herringbone": f'<path d="M 0 8 L 6 2 L 6 8 L 12 2" fill="none" stroke="{c.p1}" stroke-width="1.3" opacity="0.36"/>',
        "floral": f'<circle cx="7" cy="7" r="2.4" fill="none" stroke="{c.p2}" stroke-width="1"/><circle cx="7" cy="7" r="0.9" fill="{c.p2}"/>',
        "houndstooth": f'<path d="M 0 0 L 7 0 L 7 7 L 14 7 L 14 14 L 7 14 L 7 7 L 0 7 Z" fill="{c.p1}" opacity="0.22"/>',
    }
    for name, body in patterns.items():
        size = 12 if name in ("stripe", "dot") else 14
        defs.append(
            f'<pattern id="ff-pat-{name}" width="{size}" height="{size}" patternUnits="userSpaceOnUse">{body}</pattern>'
        )
    defs.append("</defs>")
    return "".join(defs)


def _element_svg(el: dict[str, Any], pat_id: str = "") -> str:
    t = el.get("type")
    attrs = [
        f'fill="{escape(str(el.get("fill", "none")))}"',
        f'stroke="{escape(str(el.get("stroke", "none")))}"',
        f'stroke-width="{_fmt(el.get("stroke_width", el.get("stroke-width", 1.5)))}"',
        'stroke-linejoin="round"',
        'stroke-linecap="round"',
    ]
    dash = str(el.get("stroke_dash", el.get("stroke-dasharray")) or "").strip()
    if dash:
        attrs.append(f'stroke-dasharray="{escape(dash)}"')
    op = _num(el.get("opacity", 1.0), 1.0)
    if op < 0.999:
        attrs.append(f'opacity="{_fmt(op)}"')
    fop = _num(el.get("fill_opacity", 1.0), 1.0)
    if fop < 0.999 and el.get("fill") != "none":
        attrs.append(f'fill-opacity="{_fmt(fop)}"')
    common = " ".join(attrs)
    name = escape(str(el.get("name") or t))
    pieces: list[str] = []
    if t == "path":
        d = safe_path_d(el.get("d"))
        pieces.append(f'<path d="{escape(d)}" {common}/>')
    elif t == "rect":
        pieces.append(
            f'<rect x="{_fmt(el.get("x"))}" y="{_fmt(el.get("y"))}" width="{_fmt(el.get("width"))}" '
            f'height="{_fmt(el.get("height"))}" rx="{_fmt(el.get("rx", 0))}" {common}/>'
        )
    elif t == "circle":
        pieces.append(f'<circle cx="{_fmt(el.get("cx"))}" cy="{_fmt(el.get("cy"))}" r="{_fmt(el.get("r"))}" {common}/>')
    elif t == "ellipse":
        pieces.append(
            f'<ellipse cx="{_fmt(el.get("cx"))}" cy="{_fmt(el.get("cy"))}" '
            f'rx="{_fmt(el.get("rx"))}" ry="{_fmt(el.get("ry"))}" {common}/>'
        )
    elif t == "line":
        pieces.append(
            f'<line x1="{_fmt(el.get("x1"))}" y1="{_fmt(el.get("y1"))}" '
            f'x2="{_fmt(el.get("x2"))}" y2="{_fmt(el.get("y2"))}" {common}/>'
        )
    elif t == "polyline":
        pts = re.sub(r"[^0-9.,\-\s]", "", str(el.get("points") or ""))
        pieces.append(f'<polyline points="{escape(pts)}" {common}/>')
    if pat_id and el.get("pattern") not in (None, "", "none") and t in ("path", "rect", "circle", "ellipse"):
        overlay = common.replace(f'fill="{escape(str(el.get("fill", "none")))}"', f'fill="url(#{pat_id})"', 1)
        overlay = re.sub(r'stroke="[^"]*"', 'stroke="none"', overlay)
        if t == "path":
            pieces.append(f'<path d="{escape(safe_path_d(el.get("d")))}" {overlay}/>')
        elif t == "rect":
            pieces.append(
                f'<rect x="{_fmt(el.get("x"))}" y="{_fmt(el.get("y"))}" width="{_fmt(el.get("width"))}" '
                f'height="{_fmt(el.get("height"))}" rx="{_fmt(el.get("rx", 0))}" {overlay}/>'
            )
        elif t == "circle":
            pieces.append(f'<circle cx="{_fmt(el.get("cx"))}" cy="{_fmt(el.get("cy"))}" r="{_fmt(el.get("r"))}" {overlay}/>')
        elif t == "ellipse":
            pieces.append(
                f'<ellipse cx="{_fmt(el.get("cx"))}" cy="{_fmt(el.get("cy"))}" '
                f'rx="{_fmt(el.get("rx"))}" ry="{_fmt(el.get("ry"))}" {overlay}/>'
            )
    return f'<g data-element="{escape(str(el.get("id") or ""))}" data-name="{name}">' + "".join(pieces) + "</g>"


def render_svg(doc: dict[str, Any], view: str | None = None, *, title: str = "Fashion technical flat") -> str:
    """Render one view of a vector_doc into a standalone sanitized SVG string."""
    vname = view or doc.get("active_view", "front")
    if vname not in ("front", "back", "side"):
        vname = "front"
    canvas = doc.get("canvas") or {}
    w = _num(canvas.get("width"), CANVAS_W)
    h = _num(canvas.get("height"), CANVAS_H)
    viewbox = re.sub(r"[^0-9.\s-]", "", str(canvas.get("viewBox") or f"0 0 {_fmt(w)} {_fmt(h)}"))
    palette = normalize_palette(doc.get("palette"))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{escape(viewbox.strip())}" '
        f'width="{_fmt(w)}" height="{_fmt(h)}" role="img" aria-label="{escape(title)} {vname} view" '
        f'data-view="{vname}">',
        f"<title>{escape(title)} — {vname.title()}</title>",
        _pattern_defs(palette),
    ]
    v = (doc.get("views") or {}).get(vname) or {}
    for layer in v.get("layers", []):
        if not isinstance(layer, dict) or not layer.get("visible", True):
            continue
        lop = _num(layer.get("opacity", 1.0), 1.0)
        lid = escape(str(layer.get("id") or "layer"))
        parts.append(f'<g data-layer="{lid}" opacity="{_fmt(lop)}">')
        for el in layer.get("elements", [])[:MAX_ELEMENTS_PER_VIEW]:
            if not isinstance(el, dict) or el.get("visible", True) is False:
                continue
            pat = el.get("pattern")
            pat_id = f"ff-pat-{pat}" if pat and pat != "none" else ""
            parts.append(_element_svg(el, pat_id))
        parts.append("</g>")
    parts.append("</svg>")
    return "".join(parts)


def render_illustrations(doc: dict[str, Any]) -> dict[str, str]:
    return {
        "front": render_svg(doc, "front"),
        "back": render_svg(doc, "back"),
        "side": render_svg(doc, "side"),
    }


def view_element_count(doc: dict[str, Any], view: str) -> int:
    v = (doc.get("views") or {}).get(view) or {}
    return sum(len(layer.get("elements") or []) for layer in v.get("layers", []) if isinstance(layer, dict))
