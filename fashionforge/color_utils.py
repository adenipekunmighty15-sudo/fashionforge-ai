"""Color validation, color science, harmony generation and colorway naming."""

from __future__ import annotations

import colorsys
import re
from typing import Iterable

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

FALLBACK_PALETTE = ["#c9b48f", "#3b2f2a", "#8c1d2f", "#e8dfd1", "#6f7c66"]

HARMONIES = (
    "auto",
    "analogous",
    "complementary",
    "triadic",
    "split_complementary",
    "monochrome",
    "atelier_neutral",
)


def is_hex(value: object) -> bool:
    return isinstance(value, str) and bool(HEX_RE.match(value.strip()))


def normalize_hex(value: object, default: str = "#888888") -> str:
    if is_hex(value):
        return str(value).strip().lower()
    return default


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    h = normalize_hex(value).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: Iterable[float]) -> str:
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_to_hsl(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    h, l, s = colorsys.rgb_to_hls(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return h * 360.0, s, l


def hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def shift_lightness(value: str, delta: float) -> str:
    """Darken (negative) or lighten (positive) a hex color in HSL space."""
    h, s, l = rgb_to_hsl(hex_to_rgb(value))
    return rgb_to_hex(hsl_to_rgb(h, s, l + delta))


def darken(value: str, amount: float = 0.18) -> str:
    return shift_lightness(value, -amount)


def lighten(value: str, amount: float = 0.18) -> str:
    return shift_lightness(value, amount)


def blend(a: str, b: str, t: float) -> str:
    """Linear interpolate from a to b (t in 0..1)."""
    t = max(0.0, min(1.0, t))
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    return rgb_to_hex((ar + (br - ar) * t, ag + (bg - ag) * t, ab + (bb - ab) * t))


def relative_luminance(value: str) -> float:
    def chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(value)
    return 0.2126 * chan(r) + 0.7152 * chan(g) + 0.0722 * chan(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def max_palette_contrast(palette: list[str]) -> float:
    if len(palette) < 2:
        return 1.0
    return max(contrast_ratio(a, b) for i, a in enumerate(palette) for b in palette[i + 1 :])


def normalize_palette(colors: object | None, default: list[str] | None = None) -> list[str]:
    """Validate hex strings, normalize to lowercase, accept 3..8 colors."""
    base = default if default is not None else FALLBACK_PALETTE
    out: list[str] = []
    if colors:
        if isinstance(colors, str):
            colors = [c.strip() for c in colors.split(",")]
        if isinstance(colors, (list, tuple)):
            for c in colors:
                if is_hex(c):
                    h = str(c).strip().lower()
                    if h not in out:
                        out.append(h)
    for c in base:
        if len(out) >= 3:
            break
        if is_hex(c) and c not in out:
            out.append(str(c).lower())
    while len(out) < 3:
        for c in FALLBACK_PALETTE:
            if c not in out:
                out.append(c)
                break
    return out[:8]


def color_temperature_note(palette: list[str]) -> str:
    """Compute warm vs cool pixel/color proportions directly from RGB values."""
    if not palette:
        return "Neutral temperature (no colors supplied)."
    warm = cool = neutral = 0
    for h in palette:
        r, g, b = hex_to_rgb(h)
        _, s, _ = rgb_to_hsl((r, g, b))
        if s < 0.10:
            neutral += 1
        elif r >= b + 12 and (r >= g or g >= b):
            warm += 1
        elif b >= r + 12:
            cool += 1
        else:
            neutral += 1
    n = len(palette)
    pct = lambda k: round(100.0 * k / n)
    if pct(warm) >= 60:
        mood = "warm, earthy dominance"
    elif pct(cool) >= 60:
        mood = "cool, crisp dominance"
    else:
        mood = "balanced warm/cool tension"
    return (
        f"Computed from supplied hex values: {pct(warm)}% warm, {pct(cool)}% cool, "
        f"{pct(neutral)}% near-neutral — {mood}."
    )


def palette_contrast_note(palette: list[str]) -> str:
    ratio = max_palette_contrast(palette)
    if ratio >= 7:
        desc = "high (strong graphic separation, >= 7:1)"
    elif ratio >= 4.5:
        desc = "clear (AAA/AA text contrast, >= 4.5:1)"
    elif ratio >= 3:
        desc = "moderate (subtle tonal layering, >= 3:1)"
    else:
        desc = "low (close tonal values; add a dark ink or light ground for legibility)"
    return f"Maximum WCAG contrast between supplied colors: {ratio:.2f}:1 — {desc}."


def palette_lightness_note(palette: list[str]) -> str:
    if not palette:
        return "No luminance data."
    avg = sum(relative_luminance(c) for c in palette) / len(palette)
    if avg > 0.55:
        desc = "light, high-key overall"
    elif avg > 0.22:
        desc = "mid-key with balanced depth"
    else:
        desc = "deep, low-key overall"
    return f"Average relative luminance {avg:.3f} — {desc}."


def _color_name(h: str) -> str:
    hue, s, l = rgb_to_hsl(hex_to_rgb(h))
    if s < 0.12:
        if l > 0.85:
            return "Chalk"
        if l > 0.62:
            return "Stone"
        if l > 0.34:
            return "Slate"
        return "Ink"
    if l < 0.22:
        return "Espresso"
    if hue < 18 or hue >= 340:
        return "Oxblood" if l < 0.45 else "Terracotta"
    if hue < 42:
        return "Camel" if l > 0.5 else "Sienna"
    if hue < 68:
        return "Ochre" if l < 0.55 else "Sand"
    if hue < 155:
        return "Sage" if s < 0.4 else "Moss"
    if hue < 205:
        return " Teal".strip()
    if hue < 255:
        return "Indigo"
    if hue < 300:
        return "Plum"
    return "Mauve"


def generate_harmonies(
    base_colors: list[str] | None = None, count: int = 5, harmony: str = "auto"
) -> dict:
    """Generate distinct named 3-5 color colorways from base colors."""
    base = normalize_palette(base_colors)
    count = max(1, min(12, int(count)))
    harmony = harmony if harmony in HARMONIES else "auto"
    hue, sat, light = rgb_to_hsl(hex_to_rgb(base[0]))
    primary = base[0]
    secondary = base[1] if len(base) > 1 else darken(primary, 0.28)
    accent = base[2] if len(base) > 2 else lighten(primary, 0.28)

    strategies: list[tuple[str, list[str]]] = [
        ("Analogous", [primary, hsl_to_rgb((hue + 28) % 360, sat * 0.85, max(0.18, light - 0.08)),
                       hsl_to_rgb((hue - 30) % 360, sat * 0.72, min(0.88, light + 0.16)), accent]),
        ("Complementary", [primary, secondary, hsl_to_rgb((hue + 180) % 360, sat * 0.85, 0.38),
                           lighten(primary, 0.35), darken(primary, 0.30)]),
        ("Triadic", [primary, hsl_to_rgb((hue + 120) % 360, sat * 0.8, 0.40),
                     hsl_to_rgb((hue + 240) % 360, sat * 0.75, 0.46), lighten(primary, 0.32)]),
        ("Split Complementary", [primary, secondary,
                                 hsl_to_rgb((hue + 150) % 360, sat * 0.78, 0.40),
                                 hsl_to_rgb((hue + 210) % 360, sat * 0.72, 0.52), accent]),
        ("Monochrome", [darken(primary, 0.30), darken(primary, 0.14), primary,
                        lighten(primary, 0.16), lighten(primary, 0.32)]),
        ("Atelier Neutral", [primary, "#efe9de", "#2e2724", "#9c8e7c", accent]),
    ]
    if harmony != "auto":
        chosen = [s for s in strategies if s[0] == harmony]
        order = chosen + [s for s in strategies if s[0] != harmony]
    else:
        order = strategies
    used: set[str] = set()
    colorways = []
    idx = 0
    while len(colorways) < count:
        name, raw = order[idx % len(order)]
        idx += 1
        palette = [normalize_hex(c) for c in raw[:5]]
        # Inject the user's exact supplied colors into the first colorway.
        if idx == 1:
            palette = list(base[:5])
            while len(palette) < 4:
                palette.append(lighten(primary, 0.2 * len(palette)))
        signature = tuple(palette)
        if signature in used and idx < len(order) * 2:
            continue
        used.add(signature)
        label = f"{name} — {_color_name(palette[0])} & {_color_name(palette[2] if len(palette) > 2 else palette[1])}"
        if len(colorways) > 0 and name == "Atelier Neutral":
            label = f"Atelier Neutral — {_color_name(palette[0])} Study {len(colorways)}"
        colorways.append({"name": label, "palette": palette[:5]})
    return {
        "colorways": colorways[:count],
        "harmonies_used": [c["name"].split(" — ")[0] for c in colorways[:count]],
    }
