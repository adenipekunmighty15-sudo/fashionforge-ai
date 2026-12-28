"""Pure-Python PDF 1.4 writer with Helvetica fonts and SVG vector path support.

Coordinates in the high-level API use a TOP-LEFT origin (x right, y down) in
PDF points; the writer converts to PDF's bottom-up coordinate system. Embedded
SVG geometry uses ``y_pdf = page_h - (offset_y + y_svg * scale)``.
"""

from __future__ import annotations

import math
import re
from typing import Any

A4_W = 595.28
A4_H = 841.89
MARGIN = 42.0

HELVETICA_WIDTHS: dict[str, float] = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191,
    "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278,
    "0": 556, "1": 556, "2": 556, "3": 556, "4": 556, "5": 556, "6": 556, "7": 556,
    "8": 556, "9": 556, ":": 278, ";": 278, "<": 584, "=": 584, ">": 584, "?": 556,
    "@": 1015, "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611,
    "G": 778, "H": 722, "I": 278, "J": 500, "K": 667, "L": 556, "M": 833,
    "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611,
    "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611, "[": 278,
    "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333, "a": 556, "b": 556,
    "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222,
    "j": 222, "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556,
    "q": 556, "r": 333, "s": 500, "t": 278, "u": 556, "v": 500, "w": 722,
    "x": 500, "y": 500, "z": 500, "{": 334, "|": 260, "}": 334, "~": 584,
}


def _safe_text(s: Any) -> str:
    raw = str(s if s is not None else "")
    # Normalize typography to cp1252-representable characters.
    repl = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2022": "-", "\u00a0": " ",
        "\u2026": "...",
    }
    for k, v in repl.items():
        raw = raw.replace(k, v)
    out = []
    for ch in raw:
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            out.append("?")
    return "".join(out)


def _pdf_string(s: Any) -> bytes:
    txt = _safe_text(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    try:
        return txt.encode("cp1252")
    except UnicodeEncodeError:
        return txt.encode("latin-1", "replace")


def text_width(text: str, size: float = 10.0, bold: bool = False) -> float:
    scale = 1.04 if bold else 1.0
    return sum(HELVETICA_WIDTHS.get(ch, 556) for ch in _safe_text(text)) / 1000.0 * size * scale


def wrap_text(text: str, max_width: float, size: float = 10.0, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for paragraph in _safe_text(text).split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if cur and text_width(trial, size, bold) > max_width:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            lines.append(cur)
    return lines or [""]


def _hex_color(value: Any, default: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> tuple[float, float, float]:
    if not isinstance(value, str):
        return default
    v = value.strip()
    if not re.match(r"^#[0-9A-Fa-f]{6}$", v):
        return default
    return tuple(int(v[i : i + 2], 16) / 255.0 for i in (1, 3, 5))  # type: ignore[return-value]


def _blend(c: tuple[float, float, float], alpha: float, bg: tuple[float, float, float] = (1.0, 1.0, 1.0)) -> tuple[float, float, float]:
    a = max(0.0, min(1.0, alpha))
    return tuple(c[i] * a + bg[i] * (1 - a) for i in range(3))  # type: ignore[return-value]


def _n(v: float) -> str:
    return f"{float(v):.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# SVG path tokenizer & converter
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"[+-]?(?:\d*\.\d+|\d+\.?)(?:[eE][+-]?\d+)?")
_CMD_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")


def parse_svg_path(d: str) -> list[tuple[str, list[float]]]:
    """Tokenize an SVG ``d`` string into (command, numeric args) pairs."""
    tokens: list[tuple[str, list[float]]] = []
    i = 0
    n = len(d or "")
    cmd = ""
    while i < n:
        while i < n and d[i] in " ,;\t\r\n":
            i += 1
        if i >= n:
            break
        if d[i] in "MmLlHhVvCcSsQqTtAaZz":
            cmd = d[i]
            i += 1
            if cmd in "Zz":
                tokens.append((cmd, []))
                cmd = ""
                continue
        elif not cmd:
            i += 1
            continue
        m = _NUM_RE.match(d, i)
        if not m:
            i += 1
            continue
        nums = [float(m.group())]
        i = m.end()
        # Gather repeated argument groups for the current command.
        sizes = {
            "M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4,
            "Q": 4, "T": 2, "A": 7,
        }
        upper = cmd.upper()
        if upper in sizes:
            step = sizes[upper]
            while len(nums) < step:
                while i < n and d[i] in " ,;\t\r\n":
                    i += 1
                m2 = _NUM_RE.match(d, i)
                if not m2:
                    break
                nums.append(float(m2.group()))
                i = m2.end()
            tokens.append((cmd, nums[:step]))
            # Implicit repetition of M becomes L.
            if upper == "M":
                cmd = "l" if cmd == "m" else "L"
            else:
                # consume more groups in the same loop iteration
                while True:
                    while i < n and d[i] in " ,;\t\r\n":
                        i += 1
                    if i >= n or d[i] in "MmLlHhVvCcSsQqTtAaZz":
                        break
                    m3 = _NUM_RE.match(d, i)
                    if not m3:
                        break
                    extra = [float(m3.group())]
                    i = m3.end()
                    while len(extra) < step:
                        while i < n and d[i] in " ,;\t\r\n":
                            i += 1
                        m4 = _NUM_RE.match(d, i)
                        if not m4:
                            break
                        extra.append(float(m4.group()))
                        i = m4.end()
                    if len(extra) < step:
                        break
                    tokens.append((cmd, extra[:step]))
                cmd = ""
        else:
            i += 1
    return tokens


def path_to_pdf_ops(
    d: str, tx, ty, *, fill: tuple[float, float, float] | None = None,
    stroke: tuple[float, float, float] | None = None, line_width: float = 1.0,
) -> list[str]:
    """Convert SVG path commands into PDF vector operators with y-flip."""
    ops: list[str] = []
    cx, cy, sx, sy = 0.0, 0.0, 0.0, 0.0
    prev_ctrl: tuple[float, float] | None = None
    started = False
    if fill is not None:
        ops.append(f"{_n(fill[0])} {_n(fill[1])} {_n(fill[2])} rg")
    if stroke is not None:
        ops.append(f"{_n(stroke[0])} {_n(stroke[1])} {_n(stroke[2])} RG")
        ops.append(f"{_n(line_width)} w")
    for cmd, a in parse_svg_path(d):
        rel = cmd.islower()
        u = cmd.upper()
        if u == "Z":
            if started:
                ops.append("h")
            cx, cy = sx, sy
            prev_ctrl = None
            continue
        if u == "M":
            x, y = (cx + a[0], cy + a[1]) if rel else (a[0], a[1])
            ops.append(f"{_n(tx(x))} {_n(ty(y))} m")
            cx, cy, sx, sy = x, y, x, y
            prev_ctrl = None
            started = True
        elif u == "L":
            x, y = (cx + a[0], cy + a[1]) if rel else (a[0], a[1])
            ops.append(f"{_n(tx(x))} {_n(ty(y))} l")
            cx, cy = x, y
            prev_ctrl = None
        elif u == "H":
            x = cx + a[0] if rel else a[0]
            ops.append(f"{_n(tx(x))} {_n(ty(cy))} l")
            cx = x
            prev_ctrl = None
        elif u == "V":
            y = cy + a[0] if rel else a[0]
            ops.append(f"{_n(tx(cx))} {_n(ty(y))} l")
            cy = y
            prev_ctrl = None
        elif u in ("C", "S"):
            if u == "C":
                x1, y1, x2, y2, x, y = a[:6]
                if rel:
                    x1, y1, x2, y2, x, y = cx + x1, cy + y1, cx + x2, cy + y2, cx + x, cy + y
                ctrl2 = (x2, y2)
            else:
                x2, y2, x, y = a[:4]
                if rel:
                    x2, y2, x, y = cx + x2, cy + y2, cx + x, cy + y
                if prev_ctrl is not None:
                    x1, y1 = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
                else:
                    x1, y1 = cx, cy
                ctrl2 = (x2, y2)
            ops.append(
                f"{_n(tx(x1))} {_n(ty(y1))} {_n(tx(x2))} {_n(ty(y2))} {_n(tx(x))} {_n(ty(y))} c"
            )
            cx, cy = x, y
            prev_ctrl = ctrl2
        elif u in ("Q", "T"):
            if u == "Q":
                qx, qy, x, y = a[:4]
                if rel:
                    qx, qy, x, y = cx + qx, cy + qy, cx + x, cy + y
            else:
                x, y = (cx + a[0], cy + a[1]) if rel else (a[0], a[1])
                if prev_ctrl is not None:
                    qx, qy = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
                else:
                    qx, qy = cx, cy
            x1 = cx + (2.0 / 3.0) * (qx - cx)
            y1 = cy + (2.0 / 3.0) * (qy - cy)
            x2 = x + (2.0 / 3.0) * (qx - x)
            y2 = y + (2.0 / 3.0) * (qy - y)
            ops.append(
                f"{_n(tx(x1))} {_n(ty(y1))} {_n(tx(x2))} {_n(ty(y2))} {_n(tx(x))} {_n(ty(y))} c"
            )
            cx, cy = x, y
            prev_ctrl = (qx, qy)
        elif u == "A":
            rx, ry, rot, large, sweep, x, y = a[:7]
            if rel:
                x, y = cx + x, cy + y
            # Approximate elliptical arc with subdivided cubic/line segments.
            x0, y0 = cx, cy
            chord = math.hypot(x - x0, y - y0)
            steps = max(4, min(20, int(chord / 8.0) + 4))
            phi = math.radians(rot)
            cp, sp = math.cos(phi), math.sin(phi)
            for k in range(1, steps + 1):
                t = k / steps
                if large == sweep:
                    ang = math.pi * t
                else:
                    ang = -math.pi * t
                ex = (x0 + x) / 2.0 + cp * rx * math.cos(ang) * (1 if sweep else -1) - sp * ry * math.sin(ang) * (1 if sweep else -1)
                ey = (y0 + y) / 2.0 + sp * rx * math.cos(ang) * (1 if sweep else -1) + cp * ry * math.sin(ang) * (1 if sweep else -1)
                ops.append(f"{_n(tx(ex))} {_n(ty(ey))} l")
            cx, cy = x, y
            prev_ctrl = None
    if fill is not None and stroke is not None:
        ops.append("B")
    elif fill is not None:
        ops.append("f")
    elif stroke is not None:
        ops.append("S")
    return ops


# ---------------------------------------------------------------------------
# Page & Document
# ---------------------------------------------------------------------------

class PDFPage:
    def __init__(self, width: float = A4_W, height: float = A4_H):
        self.width = width
        self.height = height
        self.ops: list[str] = []

    def y(self, top_y: float) -> float:
        return self.height - top_y

    def add(self, *ops: str) -> None:
        self.ops.extend(ops)

    def set_fill(self, color: Any, alpha: float = 1.0) -> None:
        c = _blend(_hex_color(color, (0, 0, 0)), alpha)
        self.add(f"{_n(c[0])} {_n(c[1])} {_n(c[2])} rg")

    def set_stroke(self, color: Any, alpha: float = 1.0, width: float = 1.0) -> None:
        c = _blend(_hex_color(color, (0, 0, 0)), alpha)
        self.add(f"{_n(c[0])} {_n(c[1])} {_n(c[2])} RG", f"{_n(width)} w")

    def text(
        self, x: float, y: float, text: Any, size: float = 10.0,
        *, bold: bool = False, color: Any = "#1e1c1a", align: str = "left",
    ) -> float:
        txt = _safe_text(text)
        w = text_width(txt, size, bold)
        if align == "center":
            x -= w / 2.0
        elif align == "right":
            x -= w
        font = "/F2" if bold else "/F1"
        self.set_fill(color)
        self.add(
            "BT",
            f"{font} {_n(size)} Tf",
            f"1 0 0 1 {_n(x)} {_n(self.y(y + size))} Tm",
            f"({_pdf_string(txt).decode('cp1252', 'replace').replace('(', '\\(').replace(')', '\\)')}) Tj",
            "ET",
        )
        return w

    def paragraph(
        self, x: float, y: float, text: Any, width: float, size: float = 10.0,
        *, bold: bool = False, color: Any = "#1e1c1a", leading: float | None = None,
    ) -> float:
        lead = leading or size * 1.4
        lines = wrap_text(text, width, size, bold)
        for i, line in enumerate(lines):
            self.text(x, y + i * lead, line, size, bold=bold, color=color)
        return y + len(lines) * lead

    def rect(
        self, x: float, y: float, w: float, h: float,
        *, fill: Any = None, stroke: Any = None, line_width: float = 1.0,
        alpha: float = 1.0,
    ) -> None:
        if w <= 0 or h <= 0:
            return
        if fill is not None:
            self.set_fill(fill, alpha)
        if stroke is not None:
            self.set_stroke(stroke, 1.0, line_width)
        self.add(f"{_n(x)} {_n(self.y(y + h))} {_n(w)} {_n(h)} re")
        if fill is not None and stroke is not None:
            self.add("B")
        elif fill is not None:
            self.add("f")
        elif stroke is not None:
            self.add("S")

    def line(self, x1: float, y1: float, x2: float, y2: float, *, color: Any = "#1e1c1a", width: float = 0.8) -> None:
        self.set_stroke(color, 1.0, width)
        self.add(f"{_n(x1)} {_n(self.y(y1))} m", f"{_n(x2)} {_n(self.y(y2))} l", "S")

    def draw_svg(self, svg: str, x: float, y: float, w: float, h: float) -> None:
        """Render sanitized FashionForge SVG geometry as real PDF vector paths."""
        if not svg or "<svg" not in svg:
            return
        vb = re.search(r'viewBox=["\']([^"\']+)["\']', svg)
        if vb:
            nums = [float(v) for v in re.findall(r"[+-]?(?:\d*\.\d+|\d+)", vb.group(1))]
            vb_w, vb_h = (nums[2], nums[3]) if len(nums) >= 4 else (600.0, 760.0)
        else:
            vb_w, vb_h = 600.0, 760.0
        if vb_w <= 0 or vb_h <= 0:
            return
        scale = min(w / vb_w, h / vb_h)
        off_x = x + (w - vb_w * scale) / 2.0
        off_y = y + (h - vb_h * scale) / 2.0
        tx = lambda sx: off_x + sx * scale
        ty = lambda sy: self.height - (off_y + sy * scale)  # required y-flip

        body = re.sub(r"<defs\b.*?</defs>", "", svg, flags=re.S | re.I)
        group_alpha = [1.0]
        for match in re.finditer(r"<(/?)(g|path|rect|circle|ellipse|line|polyline|polygon)\b([^>]*)>", body, flags=re.I):
            closing, tag, attrs_raw = match.group(1), match.group(2).lower(), match.group(3)
            attrs = dict(re.findall(r'([A-Za-z0-9_:-]+)\s*=\s*["\']([^"\']*)["\']', attrs_raw))
            if closing:
                if tag == "g" and len(group_alpha) > 1:
                    group_alpha.pop()
                continue
            if tag == "g":
                try:
                    a = float(attrs.get("opacity", "1"))
                except ValueError:
                    a = 1.0
                group_alpha.append(group_alpha[-1] * max(0.0, min(1.0, a)))
                continue
            alpha = group_alpha[-1]
            try:
                alpha *= max(0.0, min(1.0, float(attrs.get("opacity", "1"))))
            except ValueError:
                pass
            fill_raw = attrs.get("fill", "none").strip()
            stroke_raw = attrs.get("stroke", "none").strip()
            if fill_raw.startswith("url("):
                fill_raw = "none"
            fill = _hex_color(fill_raw, (0.22, 0.20, 0.18)) if fill_raw not in ("none", "") else None
            stroke = _hex_color(stroke_raw, (0.15, 0.13, 0.12)) if stroke_raw not in ("none", "") else None
            if alpha < 0.999:
                if fill is not None:
                    fill = _blend(fill, alpha)
                if stroke is not None:
                    stroke = _blend(stroke, alpha)
            try:
                lw = max(0.2, min(20.0, float(attrs.get("stroke-width", "1.5")))) * max(0.6, scale * 0.85)
            except ValueError:
                lw = 1.0
            if tag == "path":
                d = attrs.get("d", "")
                if d:
                    self.ops.extend(path_to_pdf_ops(d, tx, ty, fill=fill, stroke=stroke, line_width=lw))
            elif tag == "rect":
                try:
                    rx, ry = float(attrs.get("x", 0)), float(attrs.get("y", 0))
                    rw, rh = float(attrs.get("width", 0)), float(attrs.get("height", 0))
                except ValueError:
                    continue
                if rw > 0 and rh > 0:
                    if fill is not None:
                        self.set_fill(fill)
                    if stroke is not None:
                        self.set_stroke(stroke, 1.0, lw)
                    self.add(f"{_n(tx(rx))} {_n(ty(ry + rh))} {_n(rw*scale)} {_n(rh*scale)} re")
                    self.add("B" if fill is not None and stroke is not None else ("f" if fill is not None else "S"))
            elif tag == "circle":
                try:
                    cx, cy, r = float(attrs.get("cx", 0)), float(attrs.get("cy", 0)), float(attrs.get("r", 0))
                except ValueError:
                    continue
                if r > 0:
                    k = 0.55228475 * r * scale
                    px, py = tx(cx), ty(cy)
                    rs = r * scale
                    self.add(f"{_n(px-rs)} {_n(py)} m")
                    self.add(f"{_n(px-rs)} {_n(py+k)} {_n(px-k)} {_n(py+rs)} {_n(px)} {_n(py+rs)} c")
                    self.add(f"{_n(px+k)} {_n(py+rs)} {_n(px+rs)} {_n(py+k)} {_n(px+rs)} {_n(py)} c")
                    self.add(f"{_n(px+rs)} {_n(py-k)} {_n(px+k)} {_n(py-rs)} {_n(px)} {_n(py-rs)} c")
                    self.add(f"{_n(px-k)} {_n(py-rs)} {_n(px-rs)} {_n(py-k)} {_n(px-rs)} {_n(py)} c")
                    self.add("B" if fill is not None and stroke is not None else ("f" if fill is not None else "S"))
            elif tag == "ellipse":
                try:
                    cx, cy, rx, ry = float(attrs.get("cx", 0)), float(attrs.get("cy", 0)), float(attrs.get("rx", 0)), float(attrs.get("ry", 0))
                except ValueError:
                    continue
                if rx > 0 and ry > 0:
                    kx, ky = 0.55228475 * rx * scale, 0.55228475 * ry * scale
                    px, py, rsx, rsy = tx(cx), ty(cy), rx * scale, ry * scale
                    self.add(f"{_n(px-rsx)} {_n(py)} m")
                    self.add(f"{_n(px-rsx)} {_n(py+ky)} {_n(px-kx)} {_n(py+rsy)} {_n(px)} {_n(py+rsy)} c")
                    self.add(f"{_n(px+kx)} {_n(py+rsy)} {_n(px+rsx)} {_n(py+ky)} {_n(px+rsx)} {_n(py)} c")
                    self.add(f"{_n(px+rsx)} {_n(py-ky)} {_n(px+kx)} {_n(py-rsy)} {_n(px)} {_n(py-rsy)} c")
                    self.add(f"{_n(px-kx)} {_n(py-rsy)} {_n(px-rsx)} {_n(py-ky)} {_n(px-rsx)} {_n(py)} c")
                    self.add("B" if fill is not None and stroke is not None else ("f" if fill is not None else "S"))
            elif tag == "line":
                try:
                    x1, y1, x2, y2 = (float(attrs.get(k, 0)) for k in ("x1", "y1", "x2", "y2"))
                except ValueError:
                    continue
                if stroke is not None:
                    self.set_stroke(stroke, 1.0, lw)
                    self.add(f"{_n(tx(x1))} {_n(ty(y1))} m", f"{_n(tx(x2))} {_n(ty(y2))} l", "S")
            elif tag in ("polyline", "polygon"):
                nums = [float(v) for v in re.findall(r"[+-]?(?:\d*\.\d+|\d+)", attrs.get("points", ""))]
                if len(nums) < 4:
                    continue
                for i in range(0, len(nums) - 1, 2):
                    op = "m" if i == 0 else "l"
                    self.add(f"{_n(tx(nums[i]))} {_n(ty(nums[i+1]))} {op}")
                if tag == "polygon":
                    self.add("h")
                self.add("B" if fill is not None and stroke is not None else ("f" if fill is not None else "S"))


class PDFDocument:
    """Multi-page PDF 1.4 builder with precise xref offsets."""

    def __init__(self, title: str = "FashionForge AI Document", author: str = "FashionForge AI"):
        self.title = title
        self.author = author
        self.pages: list[PDFPage] = []

    def new_page(self, width: float = A4_W, height: float = A4_H) -> PDFPage:
        p = PDFPage(width, height)
        self.pages.append(p)
        return p

    def build(self) -> bytes:
        if not self.pages:
            self.new_page()
        # Pre-reserve object 1 = Catalog, object 2 = Pages tree so all references stay exact.
        objects: list[bytes] = [b"", b""]

        def add_obj(payload: bytes) -> int:
            objects.append(payload)
            return len(objects)

        catalog_num = 1
        pages_num = 2
        font_reg_num = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        font_bold_num = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        info_num = add_obj(
            b"<< /Title (" + _pdf_string(self.title) + b") /Author (" + _pdf_string(self.author)
            + b") /Creator (FashionForge AI pure-Python PDF 1.4) >>"
        )
        page_nums: list[int] = []
        for page in self.pages:
            content = ("\n".join(page.ops) + "\n").encode("cp1252", "replace")
            stream_num = add_obj(
                b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n"
                + content + b"endstream"
            )
            resources = (
                f"<< /Font << /F1 {font_reg_num} 0 R /F2 {font_bold_num} 0 R >> >>"
            ).encode("ascii")
            page_num = add_obj(
                f"<< /Type /Page /Parent {pages_num} 0 R /MediaBox [0 0 {_n(page.width)} {_n(page.height)}] "
                f"/Resources {resources.decode('ascii')} /Contents {stream_num} 0 R >>".encode("ascii")
            )
            page_nums.append(page_num)
        kids = " ".join(f"{n} 0 R" for n in page_nums)
        objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_nums)} >>".encode("ascii")
        objects[0] = f"<< /Type /Catalog /Pages {pages_num} 0 R >>".encode("ascii")
        buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, payload in enumerate(objects, start=1):
            offsets.append(len(buf))
            buf += f"{idx} 0 obj\n".encode("ascii") + payload + b"\nendobj\n"
        xref_pos = len(buf)
        count = len(objects) + 1
        buf += f"xref\n0 {count}\n".encode("ascii")
        buf += b"0000000000 65535 f \n"
        for off in offsets[1:]:
            buf += f"{off:010d} 00000 n \n".encode("ascii")
        buf += (
            f"trailer\n<< /Size {count} /Root {catalog_num} 0 R /Info {info_num} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
        return bytes(buf)


class PDFBuilder:
    """Convenience layout helper (headers, footers, paragraphs, tables)."""

    def __init__(self, title: str = "FashionForge AI Document", doc: PDFDocument | None = None):
        self.doc = doc or PDFDocument(title=title)
        self.title = title
        self.margin = MARGIN

    @property
    def page(self) -> PDFPage:
        return self.doc.pages[-1] if self.doc.pages else self.doc.new_page()

    def ensure(self, needed: float, top: float) -> float:
        if top + needed > A4_H - 48:
            return self.new_page_header()
        return top

    def new_page_header(self, heading: str | None = None) -> float:
        p = self.doc.new_page()
        p.text(self.margin, 30, self.title, 8.5, color="#6d675f", bold=True)
        p.line(self.margin, 44, A4_W - self.margin, 44, color="#d9d3c7", width=0.7)
        y = 58.0
        if heading:
            p.text(self.margin, y, heading, 15, bold=True, color="#7e2636")
            y += 26
        return y

    def start_page(self, heading: str | None = None, page_num: bool = True) -> float:
        p = self.doc.new_page()
        p.rect(0, 0, A4_W, 8, fill="#7e2636")
        p.text(self.margin, 26, self.title, 8.5, color="#6d675f", bold=True)
        p.line(self.margin, 40, A4_W - self.margin, 40, color="#d9d3c7", width=0.7)
        y = 54.0
        if heading:
            p.text(self.margin, y, heading, 16, bold=True, color="#1e1c1a")
            y += 28
        return y

    def finish(self) -> bytes:
        total = len(self.doc.pages)
        for i, p in enumerate(self.doc.pages, start=1):
            p.line(self.margin, A4_H - 42, A4_W - self.margin, A4_H - 42, color="#d9d3c7", width=0.6)
            p.text(self.margin, A4_H - 34, "FashionForge AI — parametric educational documentation. Not verified production specifications.", 7.5, color="#6d675f")
            p.text(A4_W - self.margin, A4_H - 34, f"Page {i} / {total}", 7.5, color="#6d675f", align="right")
        return self.doc.build()

    def section(self, y: float, title: str) -> float:
        y = self.ensure(38, y)
        p = self.page
        p.rect(self.margin, y, 4, 15, fill="#7e2636")
        p.text(self.margin + 10, y - 1, title, 11.5, bold=True, color="#7e2636")
        return y + 22

    def kv(self, y: float, label: str, value: Any, label_w: float = 130.0) -> float:
        width = A4_W - 2 * self.margin - label_w
        lines = wrap_text(value, width, 9.5)
        h = max(14.0, len(lines) * 13.5 + 4)
        y = self.ensure(h + 4, y)
        p = self.page
        p.text(self.margin, y, label, 9.5, bold=True, color="#6d675f")
        for i, line in enumerate(lines):
            p.text(self.margin + label_w, y + i * 13.5, line, 9.5, color="#1e1c1a")
        return y + h

    def bullets(self, y: float, items: list[Any], size: float = 9.5) -> float:
        for item in items:
            lines = wrap_text(item, A4_W - 2 * self.margin - 16, size)
            h = len(lines) * (size * 1.35) + 5
            y = self.ensure(h + 2, y)
            p = self.page
            p.text(self.margin + 2, y, "-", size, bold=True, color="#7e2636")
            for i, line in enumerate(lines):
                p.text(self.margin + 14, y + i * size * 1.35, line, size)
            y += h
        return y + 4

    def table(
        self, y: float, headers: list[str], rows: list[list[Any]],
        col_widths: list[float], font_size: float = 8.5,
    ) -> float:
        total_w = sum(col_widths)
        p = self.page
        header_lines = [wrap_text(h, col_widths[i] - 10, font_size, True) for i, h in enumerate(headers)]
        header_h = max(len(l) for l in header_lines) * (font_size * 1.3) + 10
        y = self.ensure(header_h + 20, y)
        p.rect(self.margin, y, total_w, header_h, fill="#efece5", stroke="#d9d3c7", line_width=0.6)
        cx = self.margin
        for i, lines in enumerate(header_lines):
            for j, line in enumerate(lines):
                p.text(cx + 5, y + 5 + j * font_size * 1.3, line, font_size, bold=True)
            cx += col_widths[i]
        y += header_h
        for ri, row in enumerate(rows):
            cell_lines = [wrap_text(row[i] if i < len(row) else "", col_widths[i] - 10, font_size) for i in range(len(headers))]
            cell_h = max(max(len(l) for l in cell_lines) * (font_size * 1.3) + 8, 18)
            if y + cell_h > A4_H - 52:
                y = self.new_page_header()
                p = self.page
                p.rect(self.margin, y, total_w, header_h, fill="#efece5", stroke="#d9d3c7", line_width=0.6)
                cx = self.margin
                for i, lines in enumerate(header_lines):
                    for j, line in enumerate(lines):
                        p.text(cx + 5, y + 5 + j * font_size * 1.3, line, font_size, bold=True)
                    cx += col_widths[i]
                y += header_h
            if ri % 2 == 1:
                p.rect(self.margin, y, total_w, cell_h, fill="#faf8f4")
            p.rect(self.margin, y, total_w, cell_h, stroke="#d9d3c7", line_width=0.4)
            cx = self.margin
            for i, lines in enumerate(cell_lines):
                for j, line in enumerate(lines):
                    p.text(cx + 5, y + 4 + j * font_size * 1.3, line, font_size)
                cx += col_widths[i]
            y += cell_h
        return y + 10

    def swatches(self, y: float, palette: list[str], label: str = "Color Palette") -> float:
        y = self.ensure(58, y)
        p = self.page
        p.text(self.margin, y, label, 10, bold=True, color="#7e2636")
        y += 16
        box = 34.0
        gap = 10.0
        x = self.margin
        for color in palette[:8]:
            p.rect(x, y, box, box, fill=color, stroke="#d9d3c7", line_width=0.8)
            p.text(x + box / 2, y + box + 3, str(color).upper(), 7.5, align="center", color="#6d675f")
            x += box + gap
        return y + box + 22
