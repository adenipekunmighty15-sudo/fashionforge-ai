"""Styling Studio engine: 9-head fashion croquis SVGs and outfit formulas.

Produces clean inline vector SVGs (viewBox 0 0 260 620) with no external assets,
no scripts, and hex-validated colors. Croquis figures are stylized fashion
illustration references, not anatomical medical drawings.
"""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

from .color_utils import (
    color_temperature_note,
    contrast_ratio,
    generate_harmonies,
    normalize_hex,
    palette_contrast_note,
    palette_lightness_note,
)
from .config import DEFAULT_PALETTE
from .fabric_library import recommend_fabrics

AESTHETICS = [
    "Luxury", "Streetwear", "Minimalist", "Avant-Garde", "Bohemian", "Vintage",
    "Traditional Fusion", "Sportswear", "Bridal", "Resort", "Workwear",
]

CROQUIS_NOTE = "Stylized fashion croquis illustration (9-head proportion reference)"

# Aesthetic lookbooks: tuples of (top, bottom, outerwear, footwear, accessories, fabric_hint)
LOOKBOOKS: dict[str, list[tuple]] = {
    "Luxury": [
        ("Bias-cut silk camisole with draped cowl neckline", "High-waisted wide-leg satin trousers", "Sculpted single-breasted cashmere blazer", "Pointed-toe leather slingback heels", ["Structured top-handle bag", "Sculptural gold cuff", "Silk square scarf"], "Silk charmeuse"),
        ("Draped jersey bodysuit with asymmetric shoulder", "Fluid floor-length column skirt", "Belted double-faced wool coat", "Sleek leather knee boots", ["Minimal drop earrings", "Slim leather belt"], "Silk charmeuse"),
        ("Silk organza puff-sleeve blouse with tucked waist", "Tailored high-rise cigarette trousers", "Longline collarless evening vest", "Satin heeled mules", ["Pearl drop earrings", "Box clutch"], "Silk charmeuse"),
        ("Fine-gauge merino mock-neck knit", "Pleated satin midi skirt", "Cocoon-shoulder wool cape jacket", "Polished pointed ankle boots", ["Enamel bangle", "Structured mini bag"], "Silk charmeuse"),
    ],
    "Streetwear": [
        ("Boxy heavyweight graphic-free jersey tee", "Wide-leg utility cargo trousers with patch pockets", "Oversized washed canvas chore jacket", "Chunky rubber-sole sneakers", ["Crossbody nylon sling bag", "Ribbed beanie", "Carabiner key clip"], "Cotton canvas"),
        ("Cropped boxy rugby-knit top with contrast collar", "Baggy pleated parachute pants with drawcord hem", "Cropped technical bomber with storm flap", "High-top leather sneakers", ["Belt bag", "Sporty socks"], "Cotton twill"),
        ("Layered long-sleeve waffle tee under short-sleeve overshirt", "Relaxed straight-leg denim-style trousers", "Boxy workwear trucker jacket", "Lug-sole derby shoes", ["Canvas tote", "Silver curb chain"], "Cotton denim"),
    ],
    "Minimalist": [
        ("Clean crew-neck fine merino shell", "High-rise straight-leg wool twill trousers", "Single-breasted notch-collar wool coat", "Unadorned leather loafers", ["Structured calfskin tote"], "Wool twill"),
        ("Sleeveless boat-neck column top", "Fluid ankle-length A-line midi skirt", "Edge-to-edge collarless cardigan jacket", "Square-toe block-heel mules", ["Sculptural cuff"], "Crepe"),
        ("Crisp poplin band-collar shirt", "Pressed-crease wide trousers", "Relaxed linen-blend single-layer blazer", "Minimal leather sandals", ["Thin leather watch strap"], "Cotton poplin"),
    ],
    "Avant-Garde": [
        ("Sculptural pleated tunic with exaggerated stand collar", "Asymmetric draped harem trousers", "Deconstructed off-shoulder cocoon coat", "Architectural wedge boots", ["Sculpted resin cuff"], "Wool twill"),
        ("Origami-fold asymmetric jersey top", "Layered wrap-over split skirt", "Architectural funnel-neck cape", "Angular platform boots", ["Geometric metal ear cuff"], "Cotton twill"),
        ("Twisted-seam bias drape top", "Panelled curved-seam wide trousers", "High-low hem sculptural jacket", "Sculpted heel ankle boots", ["Abstract sculptural brooch"], "Crepe"),
    ],
    "Bohemian": [
        ("Embroidered cotton-voile peasant blouse", "Tiered flowing maxi skirt", "Open-front fringed kimono duster", "Braided leather ankle sandals", ["Layered beaded necklaces", "Woven crossbody bag"], "Cotton voile"),
        ("Soft smocked-crepe poet-sleeve top", "Wide-leg palazzo trousers with tassel tie", "Patchwork-inspired textured shawl jacket", "Suede slouch boots", ["Wide-brim felt hat", "Bangle stack"], "Linen blend"),
        ("Handloom-look geometric woven tunic", "Fluid drawstring culottes", "Long textured knit duster", "Woven leather flats", ["Woven belt bag", "Turquoise-tone bead strand"], "Cotton ikat"),
    ],
    "Vintage": [
        ("Peter-pan collar crepe blouse with self-fabric bow", "High-waisted pleated A-line midi skirt", "Nipped-waist cropped boucle jacket", "Two-tone heeled Mary Janes", ["Structured top-handle bag", "Silk neck scarf"], "Crepe"),
        ("Sweetheart-neck fitted bodice top", "Full circle midi skirt with deep hem", "Cropped bolero cardigan jacket", "Suede block-heel pumps", ["Pearl strand", "Cat-eye frame sunglasses"], "Crepe"),
        ("Ruffle-front poet shirt", "High-rise wide-cuff tailored trousers", "Double-breasted vintage-cut trench jacket", "Polished brogue shoes", ["Silk pocket square", "Leather satchel"], "Cotton gabardine"),
    ],
    "Traditional Fusion": [
        ("Geometric-neckline embroidered tunic with side slits", "Wide-leg pleated palazzo trousers", "Lightweight open-front heritage weave jacket", "Embroidered leather slip-on mules", ["Handwoven wrap scarf", "Brass cuff"], "Handloom cotton"),
        ("Draped asymmetric wrap tunic with kimono sleeves", "Tailored straight-leg crepe trousers", "Collarless woven-texture longline vest", "Minimal leather loafers", ["Beaded shoulder bag", "Woven sash belt"], "Handloom cotton"),
        ("High-neck jacquard-look structured bodice top", "Fluid floor-length wrap skirt", "Architectural open-sleeve overlay cape", "Embellished pointed flats", ["Metallic thread earrings"], "Jacquard weave"),
    ],
    "Sportswear": [
        ("Cropped raglan-sleeve track top with contrast piping", "High-waisted tapered track trousers with ankle zip", "Color-blocked lightweight shell jacket", "Responsive knit running sneakers", ["Crossbody belt pack", "Sports cap"], "Technical knit"),
        ("Seamless-look ribbed mock-neck training top", "Pleated performance skort with inner shorts", "Cropped bomber windbreaker", "Court-style leather sneakers", ["Wrist sweatband set", "Nylon sling bag"], "Jersey knit"),
        ("Half-zip funnel-neck thermal midlayer", "Straight-leg softshell utility pants", "Packable hooded anorak", "Trail-sole hybrid trainers", ["Technical crossbody pouch"], "Technical weave"),
    ],
    "Bridal": [
        ("Draped silk-satin cowl bodice with delicate straps", "Bias-cut floor-sweeping satin skirt", "Sheer silk organza wrap stole", "Pearl-trimmed satin heeled sandals", ["Crystal hair comb", "Pearl drop earrings"], "Silk satin"),
        ("Lace-inspired embroidered high-neck bodice", "Full A-line mikado-style midi skirt", "Cropped embroidered bolero jacket", "Ivory satin pointed pumps", ["Satin clutch", "Fine drop earrings"], "Silk organza"),
        ("Structured strapless-look sweetheart bodice", "Flowing chiffon wide-leg bridal palazzo pants", "Floor-length sheer chiffon cape", "Satin block-heel sandals", ["Crystal cuff", "Small pearl earrings"], "Silk chiffon"),
    ],
    "Resort": [
        ("Breezy linen-blend relaxed camp-collar shirt", "High-rise drawstring wide-leg linen trousers", "Open weave relaxed cardigan jacket", "Woven leather espadrille flats", ["Woven straw tote", "Wide-brim sun hat"], "Linen blend"),
        ("Smocked square-neck sun top", "Tiered flowing midi skirt", "Lightweight linen kimono wrap", "Flat braided leather sandals", ["Shell-bead bracelet", "Canvas beach bag"], "Linen blend"),
        ("Sleeveless draped jersey wrap top", "Cropped wide-leg palazzo pants", "Unlined cotton poplin overshirt", "Suede slide sandals", ["Structured raffia clutch"], "Cotton voile"),
    ],
    "Workwear": [
        ("Crisp cotton poplin spread-collar shirt", "High-waisted tapered pleated trousers", "Unstructured single-breasted blazer", "Polished leather derby shoes", ["Leather laptop tote", "Slim leather belt"], "Cotton poplin"),
        ("Fine rib-knit crew-neck top", "Pressed straight-leg wool-blend trousers", "Belted utility shirt-jacket", "Block-heel leather ankle boots", ["Structured work tote", "Minimal stud earrings"], "Wool twill"),
        ("Band-collar chambray-look shirt", "Wide-leg cropped culottes", "Collarless linen-blend blazer", "Leather pointed loafers", ["Slim cardholder pouch"], "Cotton twill"),
    ],
}

PALETTE_HARMONIES = ["analogous", "triadic", "complementary", "monochrome", "split_complementary", "auto"]


def _hex(v: Any, default: str) -> str:
    return normalize_hex(v, default).lower()


def _mix_palette(base: list[str] | None, harmony: str, idx: int) -> list[str]:
    seeds = base if base else DEFAULT_PALETTE
    res = generate_harmonies(seeds, count=6, harmony=harmony if harmony != "auto" else PALETTE_HARMONIES[idx % len(PALETTE_HARMONIES)])
    cws = res.get("colorways") or []
    if cws:
        chosen = cws[idx % len(cws)]["palette"]
    else:
        chosen = list(seeds)
    return [_hex(c, "#c9b48f") for c in chosen[:5]]


def _pose_landmarks(pose: str) -> dict[str, Any]:
    """Coordinates on 260x620 canvas; 9-head proportion (head unit ~56px)."""
    if pose == "front":
        return {
            "pose": "front",
            "cx": 130.0,
            "head_cx": 130.0, "head_cy": 62.0, "head_tilt": 0.0,
            "sh_l": (88.0, 119.0), "sh_r": (172.0, 119.0),
            "neck_l": (120.0, 95.0), "neck_r": (140.0, 95.0),
            "waist_l": (107.0, 205.0), "waist_r": (153.0, 205.0),
            "hip_l": (93.0, 263.0), "hip_r": (167.0, 263.0),
            "crotch": (130.0, 277.0),
            # legs as polylines of (hip_joint, knee, ankle, foot_tip, outer_offset)
            "leg_l": [(113.0, 264.0), (112.0, 378.0), (111.0, 496.0), (96.0, 524.0)],
            "leg_r": [(147.0, 264.0), (148.0, 378.0), (149.0, 496.0), (164.0, 524.0)],
            "arm_l": [(88.0, 119.0), (73.0, 196.0), (69.0, 274.0), (68.0, 294.0)],
            "arm_r": [(172.0, 119.0), (187.0, 196.0), (191.0, 274.0), (192.0, 294.0)],
            "bust_c": (130.0, 154.0),
        }
    if pose == "profile":
        return {
            "pose": "profile",
            "cx": 132.0,
            "head_cx": 128.0, "head_cy": 62.0, "head_tilt": -6.0,
            "sh_l": (116.0, 120.0), "sh_r": (147.0, 121.0),
            "neck_l": (122.0, 95.0), "neck_r": (141.0, 95.0),
            "waist_l": (113.0, 205.0), "waist_r": (147.0, 205.0),
            "hip_l": (106.0, 263.0), "hip_r": (158.0, 263.0),
            "crotch": (131.0, 277.0),
            "leg_l": [(121.0, 264.0), (117.0, 378.0), (114.0, 496.0), (95.0, 524.0)],
            "leg_r": [(141.0, 264.0), (139.0, 378.0), (137.0, 496.0), (119.0, 524.0)],
            "arm_l": [(120.0, 120.0), (111.0, 196.0), (105.0, 272.0), (100.0, 292.0)],
            "arm_r": [(146.0, 121.0), (138.0, 196.0), (133.0, 272.0), (128.0, 292.0)],
            "bust_c": (118.0, 155.0),
        }
    if pose == "walking":
        return {
            "pose": "walking",
            "cx": 130.0,
            "head_cx": 126.0, "head_cy": 62.0, "head_tilt": -3.0,
            "sh_l": (88.0, 120.0), "sh_r": (171.0, 117.0),
            "neck_l": (117.0, 95.0), "neck_r": (137.0, 95.0),
            "waist_l": (104.0, 205.0), "waist_r": (149.0, 203.0),
            "hip_l": (93.0, 262.0), "hip_r": (165.0, 265.0),
            "crotch": (129.0, 276.0),
            "leg_l": [(113.0, 264.0), (93.0, 374.0), (76.0, 494.0), (55.0, 517.0)],
            "leg_r": [(146.0, 264.0), (166.0, 373.0), (186.0, 489.0), (203.0, 520.0)],
            "arm_l": [(88.0, 120.0), (101.0, 192.0), (122.0, 252.0), (130.0, 270.0)],
            "arm_r": [(171.0, 117.0), (186.0, 190.0), (178.0, 264.0), (175.0, 285.0)],
            "bust_c": (126.0, 153.0),
        }
    # contrapposto (default): S-curve counterbalance
    return {
        "pose": "contrapposto",
        "cx": 130.0,
        "head_cx": 132.0, "head_cy": 61.0, "head_tilt": 5.0,
        "sh_l": (87.0, 116.0), "sh_r": (173.0, 123.0),
        "neck_l": (121.0, 94.0), "neck_r": (141.0, 94.0),
        "waist_l": (105.0, 205.0), "waist_r": (153.0, 208.0),
        "hip_l": (90.0, 258.0), "hip_r": (168.0, 268.0),
        "crotch": (130.0, 278.0),
        "leg_l": [(111.0, 264.0), (108.0, 378.0), (106.0, 496.0), (90.0, 524.0)],
        "leg_r": [(149.0, 266.0), (161.0, 380.0), (145.0, 495.0), (136.0, 525.0)],
        "arm_l": [(87.0, 116.0), (67.0, 188.0), (82.0, 252.0), (94.0, 264.0)],
        "arm_r": [(173.0, 123.0), (191.0, 196.0), (189.0, 274.0), (188.0, 295.0)],
        "bust_c": (129.0, 153.0),
    }


def _limb_path(pts: list[tuple[float, float]], w_top: float, w_mid: float, w_bot: float) -> str:
    """Build a tapered limb polygon around a 3- or 4-point polyline (upper, mid, lower, end)."""
    import math

    if len(pts) < 3:
        return ""
    widths = [w_top, w_mid, w_bot] + ([w_bot * 0.78] if len(pts) == 4 else [])
    left_side: list[tuple[float, float]] = []
    right_side: list[tuple[float, float]] = []
    n = len(pts)
    for i, (px, py) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - px, pts[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts[i - 1][0], py - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        w = widths[i] / 2.0
        left_side.append((round(px + nx * w, 2), round(py + ny * w, 2)))
        right_side.append((round(px - nx * w, 2), round(py - ny * w, 2)))
    parts = [f"M {left_side[0][0]:.1f} {left_side[0][1]:.1f}"]
    for pt in left_side[1:]:
        parts.append(f"L {pt[0]:.1f} {pt[1]:.1f}")
    for pt in reversed(right_side):
        parts.append(f"L {pt[0]:.1f} {pt[1]:.1f}")
    parts.append("Z")
    return " ".join(parts)


def croquis(body: dict[str, Any] | None = None) -> dict[str, Any]:
    b = body or {}
    pose_name = str(b.get("pose") or "contrapposto").lower().strip()
    if pose_name not in ("front", "contrapposto", "profile", "walking"):
        pose_name = "contrapposto"
    L = _pose_landmarks(pose_name)

    skin = _hex(b.get("skin_tone"), "#c68e6b")
    hair = _hex(b.get("hair_color"), "#2b211c")
    pal = b.get("palette") if isinstance(b.get("palette"), list) else []
    top_c = _hex(b.get("top_color") or (pal[0] if pal else None), "#7e2636")
    bot_c = _hex(b.get("bottom_color") or (pal[1] if len(pal) > 1 else None), "#2f2a28")
    acc_c = _hex(b.get("accent_color") or (pal[2] if len(pal) > 2 else None), "#c9b48f")

    with_outfit = b.get("with_outfit", b.get("include_garments", True))
    with_outfit = True if with_outfit is None else bool(with_outfit)
    gstyle = str(b.get("garment_style") or "").lower()

    contour = "#4d3c33"
    skin_shade = "#a87356"
    parts: list[str] = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 620" width="260" height="620" role="img" aria-label="Fashion croquis illustration">')
    parts.append("<defs>")
    parts.append(f'<linearGradient id="skinGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="{skin}"/><stop offset="82%" stop-color="{skin}"/><stop offset="100%" stop-color="{skin_shade}" stop-opacity="0.45"/></linearGradient>')
    parts.append(f'<linearGradient id="topGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="{top_c}"/><stop offset="100%" stop-color="{top_c}" stop-opacity="0.88"/></linearGradient>')
    parts.append("</defs>")
    parts.append('<rect x="0" y="0" width="260" height="620" fill="#fbf9f4"/>')
    parts.append('<rect x="8" y="8" width="244" height="604" rx="6" fill="none" stroke="#e6dfd3" stroke-width="1"/>')

    # Subtle 9-head reference ticks along left edge
    ticks = []
    for i in range(10):
        yy = 34 + i * 56
        ticks.append(f'<line x1="18" y1="{yy}" x2="{26 if i % 3 == 0 else 23}" y2="{yy}" stroke="#c9c0b2" stroke-width="0.8"/>')
    parts.append('<g opacity="0.75">' + "".join(ticks) + "</g>")

    # Ground shadow
    parts.append('<ellipse cx="130" cy="531" rx="62" ry="7" fill="#d9d1c4" opacity="0.55"/>')

    # Hair back silhouette (behind neck and shoulders)
    hcx, hcy = L["head_cx"], L["head_cy"]
    parts.append(
        f'<path d="M {hcx-22:.1f} {hcy-16:.1f} C {hcx-30:.1f} {hcy+10:.1f}, {hcx-25:.1f} {hcy+44:.1f}, {hcx-20:.1f} {hcy+56:.1f} '
        f'L {hcx+21:.1f} {hcy+56:.1f} C {hcx+27:.1f} {hcy+38:.1f}, {hcx+29:.1f} {hcy+8:.1f}, {hcx+21:.1f} {hcy-16:.1f} Z" '
        f'fill="{hair}" opacity="0.95"/>'
    )

    # Legs (back/right leg first, then front/left leg for natural overlap)
    for leg in (L["leg_r"], L["leg_l"]):
        d = _limb_path(leg[:3], 30.0, 19.0, 11.5)
        parts.append(f'<path d="{d}" fill="url(#skinGrad)" stroke="{contour}" stroke-width="1.05" stroke-linejoin="round"/>')
        # foot & pointed fashion shoe
        ax, ay = leg[2]
        fx, fy = leg[3]
        parts.append(
            f'<path d="M {ax-5.5:.1f} {ay-2:.1f} L {ax+5.5:.1f} {ay-2:.1f} L {fx+4:.1f} {fy-1:.1f} '
            f'Q {fx:.1f} {fy+4:.1f} {fx-8:.1f} {fy+2:.1f} L {ax-6:.1f} {ay+6:.1f} Z" '
            f'fill="#2b2522" stroke="{contour}" stroke-width="0.9"/>'
        )

    # Back arm (right arm)
    for arm in (L["arm_r"],):
        d = _limb_path(arm, 17.0, 12.5, 8.0)
        parts.append(f'<path d="{d}" fill="url(#skinGrad)" stroke="{contour}" stroke-width="1.0" stroke-linejoin="round"/>')
        hx, hy = arm[3]
        parts.append(f'<ellipse cx="{hx:.1f}" cy="{hy+4:.1f}" rx="4.4" ry="7.5" fill="{skin}" stroke="{contour}" stroke-width="0.9"/>')

    # Torso + neck hourglass silhouette
    nl, nr = L["neck_l"], L["neck_r"]
    shl, shr = L["sh_l"], L["sh_r"]
    wl, wr = L["waist_l"], L["waist_r"]
    hl, hr = L["hip_l"], L["hip_r"]
    cc = L["crotch"]
    torso_d = (
        f"M {nl[0]:.1f} {nl[1]-10:.1f} L {nr[0]:.1f} {nr[1]-10:.1f} "
        f"C {nr[0]+3:.1f} {nr[1]+8:.1f}, {shr[0]-8:.1f} {shr[1]-8:.1f}, {shr[0]:.1f} {shr[1]:.1f} "
        f"C {shr[0]+2:.1f} {shr[1]+26:.1f}, {wr[0]+8:.1f} {wr[1]-22:.1f}, {wr[0]:.1f} {wr[1]:.1f} "
        f"C {wr[0]+4:.1f} {wr[1]+22:.1f}, {hr[0]+4:.1f} {hr[1]-22:.1f}, {hr[0]:.1f} {hr[1]:.1f} "
        f"Q {hr[0]-12:.1f} {cc[1]-4:.1f}, {cc[0]:.1f} {cc[1]:.1f} "
        f"Q {hl[0]+12:.1f} {cc[1]-4:.1f}, {hl[0]:.1f} {hl[1]:.1f} "
        f"C {hl[0]-4:.1f} {hl[1]-22:.1f}, {wl[0]-4:.1f} {wl[1]+22:.1f}, {wl[0]:.1f} {wl[1]:.1f} "
        f"C {wl[0]-8:.1f} {wl[1]-22:.1f}, {shl[0]-2:.1f} {shl[1]+26:.1f}, {shl[0]:.1f} {shl[1]:.1f} "
        f"C {shl[0]+8:.1f} {shl[1]-8:.1f}, {nl[0]-3:.1f} {nl[1]+8:.1f}, {nl[0]:.1f} {nl[1]-10:.1f} Z"
    )
    parts.append(f'<path d="{torso_d}" fill="url(#skinGrad)" stroke="{contour}" stroke-width="1.1" stroke-linejoin="round"/>')

    # Garment blocks on body
    if with_outfit:
        is_dress = any(k in gstyle for k in ("dress", "gown", "boubou", "kaftan", "slip"))
        is_jacket = any(k in gstyle for k in ("jacket", "blazer", "trench", "coat", "outerwear", "bomber", "track"))
        is_skirt_only = any(k in gstyle for k in ("skirt",)) and not is_dress
        is_trouser_style = any(k in gstyle for k in ("trouser", "pant", "wide-leg", "cargo", "pleat"))

        # Neckline style
        neck_d = ""
        if "cowl" in gstyle or "drape" in gstyle:
            neck_d = f"M {shl[0]+14:.1f} {shl[1]+3:.1f} Q {L['cx']:.1f} {L['bust_c'][1]-2:.1f} {shr[0]-14:.1f} {shr[1]+5:.1f} L {wr[0]-2:.1f} {wr[1]:.1f} L {wl[0]+2:.1f} {wl[1]:.1f} Z"
        elif "v-neck" in gstyle or "wrap" in gstyle or "lapel" in gstyle:
            neck_d = f"M {shl[0]+8:.1f} {shl[1]+2:.1f} L {nl[0]+4:.1f} {nl[1]+6:.1f} L {L['cx']:.1f} {L['bust_c'][1]+8:.1f} L {nr[0]-4:.1f} {nr[1]+6:.1f} L {shr[0]-8:.1f} {shr[1]+4:.1f} L {wr[0]-2:.1f} {wr[1]:.1f} L {wl[0]+2:.1f} {wl[1]:.1f} Z"
        else:
            neck_d = f"M {shl[0]+9:.1f} {shl[1]+4:.1f} Q {nl[0]+1:.1f} {nl[1]+16:.1f} {L['cx']:.1f} {nl[1]+18:.1f} Q {nr[0]-1:.1f} {nl[1]+16:.1f} {shr[0]-9:.1f} {shr[1]+4:.1f} L {wr[0]-1:.1f} {wr[1]:.1f} L {wl[0]+1:.1f} {wl[1]:.1f} Z"

        # Sleeves on torso (cap or long depending on hint)
        sleeve_len = "long" if not any(k in gstyle for k in ("sleeveless", "strap", "camisole", "bodysuit", "strapless", "short sleeve")) else ("short" if "short sleeve" in gstyle else "none")
        if sleeve_len == "long":
            for arm in (L["arm_l"], L["arm_r"]):
                sd = _limb_path(arm[:2] + [(arm[1][0] + (arm[2][0] - arm[1][0]) * 0.9, arm[1][1] + (arm[2][1] - arm[1][1]) * 0.9)], 22.0, 16.0, 11.5)
                parts.append(f'<path d="{sd}" fill="{top_c}" stroke="{contour}" stroke-width="1.0" stroke-linejoin="round"/>')
        elif sleeve_len == "short":
            for arm in (L["arm_l"], L["arm_r"]):
                sd = _limb_path(arm[:2], 23.0, 18.0, 16.5)
                parts.append(f'<path d="{sd}" fill="{top_c}" stroke="{contour}" stroke-width="1.0"/>')

        if is_dress:
            # Flowing dress silhouette from neckline over hips to midi/maxi hem
            hem_y = 448.0 if "maxi" not in gstyle else 495.0
            flare = 52.0 if any(k in gstyle for k in ("boubou", "kaftan", "fluid", "a-line", "wrap", "flare")) else 34.0
            dress_d = (
                neck_d[:-2] +
                f" C {wr[0]+3:.1f} {wr[1]+20:.1f}, {hl[0]-4:.1f} {hl[1]+10:.1f}, {L['cx']-flare:.1f} {hem_y:.1f} "
                f"Q {L['cx']:.1f} {hem_y+12:.1f} {L['cx']+flare:.1f} {hem_y:.1f} "
                f"C {hr[0]+4:.1f} {hr[1]+10:.1f}, {wr[0]-3:.1f} {wr[1]+20:.1f}, {wr[0]-1:.1f} {wr[1]:.1f} Z"
            )
            parts.append(f'<path d="{dress_d}" fill="url(#topGrad)" stroke="{contour}" stroke-width="1.15" stroke-linejoin="round"/>')
            parts.append(f'<path d="M {L["cx"]-10:.1f} {hl[1]+10:.1f} L {L["cx"]-18:.1f} {hem_y-4:.1f} M {L["cx"]+12:.1f} {hl[1]+10:.1f} L {L["cx"]+22:.1f} {hem_y-4:.1f}" fill="none" stroke="{contour}" stroke-width="0.65" opacity="0.45"/>')
        else:
            parts.append(f'<path d="{neck_d}" fill="url(#topGrad)" stroke="{contour}" stroke-width="1.1" stroke-linejoin="round"/>')
            if is_jacket:
                # Open-front jacket lapel edges + collar notches
                parts.append(
                    f'<path d="M {nl[0]-4:.1f} {nl[1]+8:.1f} L {L["cx"]-6:.1f} {L["bust_c"][1]+14:.1f} L {L["cx"]-8:.1f} {wr[1]-4:.1f}" fill="none" stroke="{acc_c}" stroke-width="2.0" stroke-linecap="round"/>'
                    f'<path d="M {nr[0]+4:.1f} {nr[1]+8:.1f} L {L["cx"]+6:.1f} {L["bust_c"][1]+14:.1f} L {L["cx"]+8:.1f} {wr[1]-4:.1f}" fill="none" stroke="{acc_c}" stroke-width="2.0" stroke-linecap="round"/>'
                )
            # Belt accent at waist
            parts.append(f'<path d="M {wl[0]+1:.1f} {wl[1]-2:.1f} L {wr[0]-1:.1f} {wr[1]-2:.1f}" stroke="{acc_c}" stroke-width="3.2" stroke-linecap="round"/>')

            # Bottom: trousers or skirt
            if is_skirt_only or not is_trouser_style:
                skirt_len = 368.0
                sw = 44.0
                sk_d = (
                    f"M {hl[0]+2:.1f} {hl[1]-14:.1f} L {hr[0]-2:.1f} {hr[1]-14:.1f} "
                    f"L {L['cx']+sw:.1f} {skirt_len:.1f} Q {L['cx']:.1f} {skirt_len+8:.1f} {L['cx']-sw:.1f} {skirt_len:.1f} Z"
                )
                parts.append(f'<path d="{sk_d}" fill="{bot_c}" stroke="{contour}" stroke-width="1.1" stroke-linejoin="round"/>')
            else:
                for leg in (L["leg_l"], L["leg_r"]):
                    # Tapered trouser leg down to ankle
                    hip_pt, knee_pt, ankle_pt = leg[0], leg[1], leg[2]
                    tpts = [(hip_pt[0], hip_pt[1] - 12), (knee_pt[0], knee_pt[1]), (ankle_pt[0], ankle_pt[1] - 6)]
                    td = _limb_path(tpts, 32.0, 23.0, 16.5)
                    parts.append(f'<path d="{td}" fill="{bot_c}" stroke="{contour}" stroke-width="1.05" stroke-linejoin="round"/>')
                # Waistband bridge
                parts.append(f'<path d="M {hl[0]+1:.1f} {hl[1]-14:.1f} Q {L["cx"]:.1f} {cc[1]+14:.1f} {hr[0]-1:.1f} {hr[1]-14:.1f} L {hr[0]-2:.1f} {hr[1]+4:.1f} L {hl[0]+2:.1f} {hl[1]+4:.1f} Z" fill="{bot_c}"/>')

    # Front arm (left arm)
    d = _limb_path(L["arm_l"], 17.0, 12.5, 8.0)
    parts.append(f'<path d="{d}" fill="url(#skinGrad)" stroke="{contour}" stroke-width="1.0" stroke-linejoin="round"/>')
    hx, hy = L["arm_l"][3]
    parts.append(f'<ellipse cx="{hx:.1f}" cy="{hy+4:.1f}" rx="4.4" ry="7.5" fill="{skin}" stroke="{contour}" stroke-width="0.9"/>')

    # Neck shading & head with tilt
    parts.append(
        f'<g transform="rotate({L["head_tilt"]:.1f} {hcx:.1f} {hcy:.1f})">'
        f'<ellipse cx="{hcx}" cy="{hcy+2:.1f}" rx="18.5" ry="25.5" fill="{skin}" stroke="{contour}" stroke-width="1.1"/>'
        # Hair crown & side-swept fringe
        f'<path d="M {hcx-19.5:.1f} {hcy+4:.1f} C {hcx-22:.1f} {hcy-28:.1f}, {hcx+20:.1f} {hcy-31:.1f}, {hcx+19.5:.1f} {hcy+2:.1f} '
        f'C {hcx+14:.1f} {hcy-12:.1f}, {hcx-2:.1f} {hcy-16:.1f}, {hcx-12:.1f} {hcy-4:.1f} '
        f'C {hcx-14:.1f} {hcy+4:.1f}, {hcx-17:.1f} {hcy+8:.1f}, {hcx-19.5:.1f} {hcy+4:.1f} Z" fill="{hair}"/>'
        # Eyes, brows, nose, lips (delicate fashion-illustration lines)
        f'<path d="M {hcx-11:.1f} {hcy+1:.1f} Q {hcx-7:.1f} {hcy-1.5:.1f} {hcx-4:.1f} {hcy+1:.1f}" fill="none" stroke="{hair}" stroke-width="1.2" stroke-linecap="round"/>'
        f'<path d="M {hcx+4:.1f} {hcy+1:.1f} Q {hcx+7:.1f} {hcy-1.5:.1f} {hcx+11:.1f} {hcy+1:.1f}" fill="none" stroke="{hair}" stroke-width="1.2" stroke-linecap="round"/>'
        f'<path d="M {hcx-10:.1f} {hcy+4:.1f} Q {hcx-7:.1f} {hcy+6:.1f} {hcx-4.5:.1f} {hcy+4:.1f} M {hcx+4.5:.1f} {hcy+4:.1f} Q {hcx+7:.1f} {hcy+6:.1f} {hcx+10:.1f} {hcy+4:.1f}" fill="none" stroke="{contour}" stroke-width="0.85"/>'
        f'<path d="M {hcx:.1f} {hcy+5:.1f} L {hcx-1.2:.1f} {hcy+11:.1f} L {hcx+1.2:.1f} {hcy+11.5:.1f}" fill="none" stroke="{contour}" stroke-width="0.75" stroke-linecap="round"/>'
        f'<path d="M {hcx-4:.1f} {hcy+16.5:.1f} Q {hcx:.1f} {hcy+14.5:.1f} {hcx+4:.1f} {hcy+16.5:.1f} Q {hcx:.1f} {hcy+19.2:.1f} {hcx-4:.1f} {hcy+16.5:.1f} Z" fill="#a85d5a" opacity="0.85"/>'
        "</g>"
    )

    parts.append(f'<text x="130" y="592" text-anchor="middle" font-family="Georgia, serif" font-size="9.5" fill="#7d7468" letter-spacing="1.4">FASHIONFORGE · 9-HEAD CROQUIS · {escape(pose_name.upper())}</text>')
    parts.append('<text x="130" y="604" text-anchor="middle" font-family="sans-serif" font-size="7.5" fill="#a0988c">Illustrative proportion reference — not a fit or sizing standard</text>')
    parts.append("</svg>")
    return {"svg": "".join(parts), "pose": pose_name, "note": CROQUIS_NOTE}


def outfit_svg(
    outfit: dict[str, Any] | None = None,
    palette: list[str] | None = None,
    title: str = "",
    pose: str = "contrapposto",
) -> str:
    """Render a complete outfit formula on the croquis figure."""
    o = outfit or {}
    pal = palette or o.get("palette") or DEFAULT_PALETTE
    items = o.get("items") if isinstance(o.get("items"), dict) else o
    top_txt = str(items.get("top") or o.get("garment_style") or "tailored top")
    bottom_txt = str(items.get("bottom") or "wide-leg trousers")
    outer_txt = str(items.get("outerwear") or "")
    foot_txt = str(items.get("footwear") or "leather shoes")

    style_hint = f"{top_txt} {bottom_txt} {outer_txt}".lower()
    body = {
        "pose": pose,
        "top_color": pal[0] if pal else "#7e2636",
        "bottom_color": pal[1] if len(pal) > 1 else "#2f2a28",
        "accent_color": pal[2] if len(pal) > 2 else "#c9b48f",
        "garment_style": style_hint,
        "with_outfit": True,
    }
    svg = croquis(body)["svg"]

    # Inject outerwear overlay + shoe color before closing </svg>
    extra: list[str] = []
    shoe_c = pal[3] if len(pal) > 3 else "#2b2522"
    # Tint existing shoe paths? Simpler: overlay outerwear layer in mid-ground (after base garments is not trivially separable via string,
    # so draw outerwear over lower torso with semi-opaque open front panels that leave top visible).
    if outer_txt and outer_txt.lower() not in ("none", "—", "no outerwear", "optional"):
        L = _pose_landmarks(pose if pose in ("front", "contrapposto", "profile", "walking") else "contrapposto")
        shl, shr = L["sh_l"], L["sh_r"]
        wl, wr = L["waist_l"], L["waist_r"]
        hl, hr = L["hip_l"], L["hip_r"]
        oc = pal[2] if len(pal) > 2 else "#3b2f2a"
        overlay_c = oc if oc.lower() != (pal[0] if pal else "").lower() else (pal[3] if len(pal) > 3 else "#3b2f2a")
        hem_y = 356.0 if "coat" in outer_txt.lower() or "trench" in outer_txt.lower() or "long" in outer_txt.lower() else 292.0
        left_panel = (
            f"M {shl[0]-2:.1f} {shl[1]-1:.1f} L {L['cx']-10:.1f} {L['bust_c'][1]+10:.1f} L {L['cx']-14:.1f} {hem_y:.1f} "
            f"L {hl[0]-8:.1f} {hem_y:.1f} Q {hl[0]-10:.1f} {hl[1]:.1f} {shl[0]-4:.1f} {shl[1]+12:.1f} Z"
        )
        right_panel = (
            f"M {shr[0]+2:.1f} {shr[1]-1:.1f} L {L['cx']+10:.1f} {L['bust_c'][1]+10:.1f} L {L['cx']+14:.1f} {hem_y:.1f} "
            f"L {hr[0]+8:.1f} {hem_y:.1f} Q {hr[0]+10:.1f} {hr[1]:.1f} {shr[0]+4:.1f} {shr[1]+12:.1f} Z"
        )
        extra.append(f'<path d="{left_panel}" fill="{overlay_c}" fill-opacity="0.94" stroke="#3b322c" stroke-width="1.05" stroke-linejoin="round"/>')
        extra.append(f'<path d="{right_panel}" fill="{overlay_c}" fill-opacity="0.94" stroke="#3b322c" stroke-width="1.05" stroke-linejoin="round"/>')

    # Caption bar at bottom (replace existing two footer texts)
    label = escape((title or o.get("name") or "Styled Look")[:42])
    foot_label = escape(foot_txt[:34])
    extra.append(f'<rect x="10" y="556" width="240" height="52" rx="5" fill="#f3efe7" stroke="#e2dbcf" stroke-width="0.8"/>')
    extra.append(f'<text x="130" y="574" text-anchor="middle" font-family="Georgia, serif" font-size="10" font-weight="bold" fill="#2b2522">{label}</text>')
    extra.append(f'<text x="130" y="588" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#5f574d">Footwear: {foot_label}</text>')
    extra.append(f'<text x="130" y="600" text-anchor="middle" font-family="sans-serif" font-size="7" fill="#8c8378">Stylized outfit illustration · 9-head croquis</text>')

    # Strip default croquis footer texts (y=592 and y=604) to avoid overlap
    import re
    svg = re.sub(r'<text x="130" y="59[24]"[^>]*>.*?</text>', "", svg)
    svg = svg.replace("</svg>", "".join(extra) + "</svg>")
    return svg


def _pick_lookbook(aesthetic: str) -> list[tuple]:
    a = (aesthetic or "").strip().lower()
    for k, v in LOOKBOOKS.items():
        if k.lower() == a:
            return v
    # fuzzy containment
    for k, v in LOOKBOOKS.items():
        if a and (a in k.lower() or k.lower() in a):
            return v
    return LOOKBOOKS["Minimalist"]


def outfits(body: dict[str, Any] | None = None) -> dict[str, Any]:
    b = body or {}
    aesthetic = str(b.get("aesthetic") or "Luxury").strip()
    occasion = str(b.get("occasion") or "Day to evening").strip()
    season = str(b.get("season") or "SS27").strip()
    garment_cat = b.get("garment_category")
    try:
        count = int(b.get("count", 3))
    except (TypeError, ValueError):
        count = 3
    count = max(1, min(6, count))
    base_palette = b.get("base_palette") if isinstance(b.get("base_palette"), list) else None
    if base_palette:
        base_palette = [_hex(c, "#c9b48f") for c in base_palette[:6]]

    book = _pick_lookbook(aesthetic)
    results = []
    used_names: set[str] = set()
    for i in range(count):
        top, bottom, outerwear, footwear, acc, fab_hint = book[i % len(book)]
        cycle = i // len(book)
        variant_label = ["Signature", "Layered Remix", "Elevated Evening", "Relaxed Edit", "Statement Direction", "Travel Capsule"][i % 6]
        name = f"{aesthetic} — {variant_label}" if cycle == 0 else f"{aesthetic} — {variant_label} {cycle + 1}"
        if name in used_names:
            name = f"{name} ({i + 1})"
        used_names.add(name)

        if garment_cat and i == 0:
            cat_l = str(garment_cat).lower()
            if "dress" in cat_l:
                top = f"{aesthetic.lower()}-inspired statement dress bodice"
                bottom = "integrated flowing skirt"
            elif "jacket" in cat_l or "outerwear" in cat_l:
                outerwear = f"{aesthetic} statement jacket in seasonal weight"

        pal = _mix_palette(base_palette, PALETTE_HARMONIES[i % len(PALETTE_HARMONIES)], i)
        o_items = {
            "top": top, "bottom": bottom, "outerwear": outerwear, "footwear": footwear,
            "accessories": list(acc),
        }

        rec = recommend_fabrics({"garment_type": top, "category": garment_cat, "season": season, "occasion": occasion, "prompt": aesthetic}, limit=3)
        fabric_notes = []
        for r in rec.get("recommendations", [])[:3]:
            f = r.get("fabric", {})
            fabric_notes.append(f"{f.get('name', fab_hint)} — {r.get('reasons', ['versatile reference textile'])[0]}")
        if not fabric_notes:
            fabric_notes.append(f"{fab_hint} — suggested starting textile (confirm weight and drape with a swatch).")
        fabric_notes.append(f"Season context ({season}): choose fabric weight and lining weight appropriate to climate and occasion.")

        styling_tips = [
            f"Anchor the {aesthetic.lower()} direction with one focal piece ({top.split(' with ')[0]}) and keep supporting lines clean.",
            f"Repeat {pal[0].upper()} in one accessory and {pal[1].upper()} in the lower silhouette for visual rhythm.",
            "Check proportion in front and side mirrors; adjust hem length by 2–4 cm on a toile before final finishing.",
        ]
        harmony_note = f"{palette_contrast_note(pal)} {color_temperature_note(pal)}"

        svg = outfit_svg({"items": o_items, "palette": pal, "name": name}, pal, title=name, pose=["contrapposto", "walking", "front", "profile"][i % 4])

        results.append({
            "name": name,
            "aesthetic": aesthetic,
            "occasion": occasion,
            "season": season,
            "palette": pal,
            "items": o_items,
            "fabric_notes": fabric_notes,
            "styling_tips": styling_tips,
            "color_harmony_note": harmony_note,
            "outfit_svg": svg,
        })
    return {"outfits": results}
