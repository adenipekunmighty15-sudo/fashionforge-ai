"""Educational textile reference library with matching and compatibility logic.

All entries are general textile knowledge, NOT verified supplier specifications.
"""

from __future__ import annotations

from html import escape
from typing import Any

from .config import FABRIC_DISCLAIMER
from .color_utils import darken, lighten, normalize_hex

FABRICS: list[dict[str, Any]] = [
    {
        "id": "cotton-gabardine",
        "name": "Cotton Gabardine",
        "category": "woven",
        "fiber_composition": "100% long-staple cotton (typical)",
        "weight": "medium",
        "weight_gsm_range": "260-340 gsm (typical reference range)",
        "drape": "structured",
        "stretch": "none",
        "texture": "fine tight twill diagonal",
        "sheen": "low",
        "characteristics": ["compact durable weave", "holds crisp creases", "water-resistant when tightly woven", "excellent stitch retention"],
        "typical_uses": ["trench coats", "tailored trousers", "structured jackets"],
        "care": ["dry clean recommended for coated versions", "cool iron on reverse", "test for shrinkage before cutting"],
        "compatible_with": ["outerwear", "jackets", "trousers", "suits", "tailored", "belted"],
        "avoid_for": ["bias slip dresses", "fluid evening gowns"],
        "seasons": ["SS", "AW", "Transition"],
        "sustainability_notes": "Cotton is renewable; seek certified organic or recycled fiber and verify mill dyeing practices.",
        "swatch": "#c9b48f",
    },
    {
        "id": "silk-satin-charmeuse",
        "name": "Silk Satin Charmeuse",
        "category": "woven",
        "fiber_composition": "100% mulberry silk (typical)",
        "weight": "lightweight",
        "weight_gsm_range": "75-130 gsm (typical reference range)",
        "drape": "fluid",
        "stretch": "none",
        "texture": "smooth lustrous face, matte reverse",
        "sheen": "high",
        "characteristics": ["liquid bias drape", "soft luminous surface", "delicate to pins and snags", "cuts on the bias for fluidity"],
        "typical_uses": ["slip dresses", "bias gowns", "lingerie", "soft blouses"],
        "care": ["specialist dry clean", "steam gently", "store flat or rolled to avoid creasing"],
        "compatible_with": ["dresses", "blouses", "bias", "fluid", "cowl", "evening"],
        "avoid_for": ["structured tailored jackets", "cargo pocket detailing", "heavy topstitching"],
        "seasons": ["SS", "Resort", "Evening"],
        "sustainability_notes": "Silk is a natural protein fiber; verify responsible sourcing and dye house certifications.",
        "swatch": "#d9c6ce",
    },
    {
        "id": "wool-twill-suiting",
        "name": "Wool Twill Suiting",
        "category": "woven",
        "fiber_composition": "100% virgin wool (typical)",
        "weight": "medium",
        "weight_gsm_range": "240-320 gsm (typical reference range)",
        "drape": "moderate",
        "stretch": "mechanical",
        "texture": "subtle 2/2 twill",
        "sheen": "low",
        "characteristics": ["natural crease recovery", "tailors cleanly with pressing", "breathable", "holds structured lapels"],
        "typical_uses": ["blazers", "tailored trousers", "suits"],
        "care": ["dry clean", "steam press with cloth", "air between wears"],
        "compatible_with": ["jackets", "trousers", "suits", "tailored", "peak lapel", "pleated"],
        "avoid_for": ["beachwear", "wash-and-wear activewear"],
        "seasons": ["AW", "Transition", "SS lightweight weights"],
        "sustainability_notes": "Wool is durable and recyclable; seek responsible wool standards documentation.",
        "swatch": "#4c4642",
    },
    {
        "id": "linen-blend-slub",
        "name": "Linen Blend Slub",
        "category": "woven",
        "fiber_composition": "55% linen / 45% viscose (typical)",
        "weight": "medium",
        "weight_gsm_range": "150-210 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "none",
        "texture": "irregular slub plain weave",
        "sheen": "matte",
        "characteristics": ["breathable and cool", "characteristic slub texture", "relaxed wrinkles", "viscose softens the hand"],
        "typical_uses": ["wrap skirts", "summer shirts", "relaxed trousers", "kaftans"],
        "care": ["machine wash cool gentle", "line dry", "press while slightly damp"],
        "compatible_with": ["skirts", "shirts", "trousers", "dresses", "wrap", "relaxed", "resort"],
        "avoid_for": ["high-gloss eveningwear", "athletic stretch garments"],
        "seasons": ["SS", "Resort"],
        "sustainability_notes": "Linen requires comparatively low irrigation; blend content affects end-of-life recyclability.",
        "swatch": "#e2d6c1",
    },
    {
        "id": "heavyweight-cotton-jersey",
        "name": "Heavyweight Cotton Jersey",
        "category": "knit",
        "fiber_composition": "100% combed cotton (typical)",
        "weight": "heavy",
        "weight_gsm_range": "280-400 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "knit",
        "texture": "smooth jersey knit face",
        "sheen": "matte",
        "characteristics": ["comfortable horizontal give", "boxy streetwear body", "stable ribbed trims", "print-friendly face"],
        "typical_uses": ["oversized hoodies", "heavy tees", "sweatshirts", "track sets"],
        "care": ["wash inside out cool", "dry flat to preserve shape", "avoid high tumble heat"],
        "compatible_with": ["streetwear", "sportswear", "oversized", "hoodie", "relaxed"],
        "avoid_for": ["sharp structured tailoring", "sharp knife pleats"],
        "seasons": ["AW", "SS", "Transition"],
        "sustainability_notes": "Choose organic or recycled cotton where available; knit garments can be mechanically recycled.",
        "swatch": "#3a3836",
    },
    {
        "id": "technical-poly-interlock",
        "name": "Technical Polyester Interlock",
        "category": "knit",
        "fiber_composition": "100% recycled polyester (typical)",
        "weight": "lightweight",
        "weight_gsm_range": "140-210 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "high",
        "texture": "smooth double-knit face",
        "sheen": "low",
        "characteristics": ["moisture-wicking", "shape retention", "supports contrast piping", "quick drying"],
        "typical_uses": ["track jackets", "leggings", "performance tees", "sports bras"],
        "care": ["machine wash cool", "line dry", "do not iron high"],
        "compatible_with": ["sportswear", "streetwear", "fitted", "piping", "raglan", "athletic"],
        "avoid_for": ["formal tailoring", "traditional hand-embroidered heirloom pieces"],
        "seasons": ["SS", "AW", "All"],
        "sustainability_notes": "Recycled polyester reduces virgin fossil feedstock but sheds microfibers; use a wash bag.",
        "swatch": "#2f4a58",
    },
    {
        "id": "cotton-poplin",
        "name": "Cotton Poplin",
        "category": "woven",
        "fiber_composition": "100% cotton (typical)",
        "weight": "lightweight",
        "weight_gsm_range": "100-140 gsm (typical reference range)",
        "drape": "moderate",
        "stretch": "none",
        "texture": "crisp high-count plain weave",
        "sheen": "low",
        "characteristics": ["crisp clean hand", "takes sharp collars and plackets", "smooth print surface", "breathable"],
        "typical_uses": ["shirts", "blouses", "crisp sleeves", "lining"],
        "care": ["machine wash warm", "press damp for crisp finish"],
        "compatible_with": ["shirts", "blouses", "tailored", "collar", "placket", "cuffs"],
        "avoid_for": ["fluid bias gowns", "heavy outerwear"],
        "seasons": ["SS", "All"],
        "sustainability_notes": "Look for organic cotton and low-impact reactive dyes.",
        "swatch": "#f0ede6",
    },
    {
        "id": "silk-georgette",
        "name": "Silk Georgette",
        "category": "woven",
        "fiber_composition": "100% silk (typical)",
        "weight": "lightweight",
        "weight_gsm_range": "60-100 gsm (typical reference range)",
        "drape": "fluid",
        "stretch": "none",
        "texture": "crepey matte grain",
        "sheen": "low",
        "characteristics": ["airy fluid fall", "soft grain hides minor creases", "semi-sheer in lighter weights", "beautiful for gathers"],
        "typical_uses": ["draped dresses", "boubou overlays", "scarves", "blouses"],
        "care": ["dry clean or gentle hand wash", "steam on low"],
        "compatible_with": ["dresses", "traditional", "fluid", "bohemian", "gathered"],
        "avoid_for": ["structured outerwear", "tight tailored trousers"],
        "seasons": ["SS", "Resort"],
        "sustainability_notes": "Natural protein fiber; verify responsible silk sourcing.",
        "swatch": "#b0937d",
    },
    {
        "id": "wool-melton",
        "name": "Wool Melton Coating",
        "category": "woven",
        "fiber_composition": "80% wool / 20% recycled polyester (typical)",
        "weight": "heavy",
        "weight_gsm_range": "420-620 gsm (typical reference range)",
        "drape": "structured",
        "stretch": "none",
        "texture": "dense felted surface",
        "sheen": "matte",
        "characteristics": ["wind-resistant", "warm without bulk", "clean edge finishing", "holds bold silhouettes"],
        "typical_uses": ["coats", "capes", "structured outerwear"],
        "care": ["dry clean only", "brush to remove surface dust"],
        "compatible_with": ["outerwear", "coat", "oversized", "structured", "AW"],
        "avoid_for": ["dresses", "lightweight summer shirts"],
        "seasons": ["AW"],
        "sustainability_notes": "Blend improves durability; check wool certification and recycled content claims.",
        "swatch": "#6d5b4e",
    },
    {
        "id": "denim-12oz",
        "name": "12 oz Cotton Denim",
        "category": "woven",
        "fiber_composition": "98% cotton / 2% elastane (typical)",
        "weight": "heavy",
        "weight_gsm_range": "380-440 gsm (typical reference range)",
        "drape": "structured",
        "stretch": "mechanical",
        "texture": "3x1 right-hand twill with indigo warp",
        "sheen": "matte",
        "characteristics": ["hardwearing", "breaks in with wear", "supports heavy topstitch", "holds utility pocket geometry"],
        "typical_uses": ["utility jackets", "jeans", "workwear skirts", "structured tote"],
        "care": ["wash infrequently cold inside out", "line dry", "expect indigo transfer initially"],
        "compatible_with": ["streetwear", "jackets", "trousers", "accessories", "utility", "workwear"],
        "avoid_for": ["fluid eveningwear", "delicate fine pleating"],
        "seasons": ["All"],
        "sustainability_notes": "Denim finishing can be water-intensive; seek low-impact wash and recycled cotton blends.",
        "swatch": "#3b5068",
    },
    {
        "id": "viscose-crepe",
        "name": "Viscose Crepe",
        "category": "woven",
        "fiber_composition": "100% viscose (typical)",
        "weight": "medium",
        "weight_gsm_range": "130-180 gsm (typical reference range)",
        "drape": "fluid",
        "stretch": "none",
        "texture": "pebbled crepe surface",
        "sheen": "low",
        "characteristics": ["soft weighty drape", "less slippery than satin", "good for pleats and wraps", "cool against skin"],
        "typical_uses": ["wrap skirts", "midi dresses", "pleated trousers", "wide-leg styles"],
        "care": ["gentle cool wash or dry clean", "steam", "support when wet"],
        "compatible_with": ["skirts", "dresses", "trousers", "wrap", "pleated", "fluid"],
        "avoid_for": ["high-abrasion workwear"],
        "seasons": ["SS", "Transition"],
        "sustainability_notes": "Viscose is regenerated cellulose; check FOREST certification and closed-loop pulping.",
        "swatch": "#8c1d2f",
    },
    {
        "id": "rib-knit-cotton",
        "name": "Cotton 2x2 Rib Knit",
        "category": "knit",
        "fiber_composition": "95% cotton / 5% elastane (typical)",
        "weight": "medium",
        "weight_gsm_range": "220-300 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "high",
        "texture": "vertical raised ribs",
        "sheen": "matte",
        "characteristics": ["excellent recovery", "clings softly", "ideal for cuffs, hems and collars", "stretch comfort"],
        "typical_uses": ["cuffs", "waistbands", "fitted tops", "track trims"],
        "care": ["cool gentle wash", "dry flat", "low iron"],
        "compatible_with": ["sportswear", "streetwear", "fitted", "ribbed", "cuffs"],
        "avoid_for": ["crisp tailored lapels"],
        "seasons": ["All"],
        "sustainability_notes": "Cotton/elastane blends are harder to recycle mechanically; prioritize long-life garments.",
        "swatch": "#765c52",
    },
    {
        "id": "handloom-cotton-ikat",
        "name": "Handloom Cotton (Geometric)",
        "category": "woven",
        "fiber_composition": "100% handloom cotton (typical)",
        "weight": "medium",
        "weight_gsm_range": "150-220 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "none",
        "texture": "slubby plain weave with woven geometric motifs",
        "sheen": "matte",
        "characteristics": ["breathable handwoven character", "original geometric motifs", "softens with washing", "supports wide silhouettes"],
        "typical_uses": ["boubou", "kaftan", "tunics", "heritage-inspired separates"],
        "care": ["gentle hand wash cool separately", "line dry in shade", "warm iron"],
        "compatible_with": ["traditional", "dresses", "bohemian", "relaxed", "wide"],
        "avoid_for": ["high-sheen formal eveningwear", "precision athletic wear"],
        "seasons": ["SS", "Resort"],
        "sustainability_notes": "Handloom production can support artisan livelihoods; verify authentic maker attribution and fair pay.",
        "swatch": "#b8763e",
    },
    {
        "id": "sequin-mesh",
        "name": "Embroidered Sequin Tulle",
        "category": "embellished",
        "fiber_composition": "polyester tulle with glass/pet sequins (typical)",
        "weight": "medium",
        "weight_gsm_range": "180-260 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "mechanical",
        "texture": "mesh ground with reflective embellishment",
        "sheen": "high",
        "characteristics": ["statement surface texture", "sheer overlay option", "requires careful seam finishing", "can snag"],
        "typical_uses": ["evening overlays", "statement collars", "festive accessories"],
        "care": ["specialist dry clean only", "store flat", "avoid steam on sequins"],
        "compatible_with": ["dresses", "evening", "luxury", "statement"],
        "avoid_for": ["everyday workwear", "sportswear", "childrenswear"],
        "seasons": ["Evening", "AW"],
        "sustainability_notes": "Mixed synthetic/glass construction complicates recycling; choose timeless wear-many-times designs.",
        "swatch": "#b08d57",
    },
    {
        "id": "leather-nappa",
        "name": "Supple Nappa Leather",
        "category": "leather",
        "fiber_composition": "animal hide with protective finish (typical)",
        "weight": "heavy",
        "weight_gsm_range": "350-550 gsm equivalent (typical reference range)",
        "drape": "moderate",
        "stretch": "mechanical",
        "texture": "fine smooth grain",
        "sheen": "low",
        "characteristics": ["develops patina", "structured yet supple", "edge finishing required", "strong hardware anchor"],
        "typical_uses": ["boots", "structured totes", "belts", "jacket trims"],
        "care": ["wipe with damp cloth", "condition periodically", "store with shape inserted"],
        "compatible_with": ["footwear", "accessories", "jackets", "belted", "structured"],
        "avoid_for": ["washable activewear", "lightweight summer dresses"],
        "seasons": ["AW", "All"],
        "sustainability_notes": "Traceability and tanning chemistry vary widely; request supplier certification and consider plant-based alternatives.",
        "swatch": "#5a3b2e",
    },
    {
        "id": "rubber-lug-sole",
        "name": "Vulcanized Rubber Sole",
        "category": "sole",
        "fiber_composition": "natural/synthetic rubber compound (typical)",
        "weight": "heavy",
        "weight_gsm_range": "not applicable (sheet/sole unit)",
        "drape": "structured",
        "stretch": "none",
        "texture": "molded lug tread",
        "sheen": "matte",
        "characteristics": ["grip and cushioning", "watertight sole unit", "weld/welt attachment", "abrasions resist wear"],
        "typical_uses": ["boot soles", "sneaker outsoles", "heel lifts"],
        "care": ["brush off grit", "avoid prolonged solvent exposure"],
        "compatible_with": ["footwear", "boots", "chelsea", "utility"],
        "avoid_for": ["apparel shells"],
        "seasons": ["All"],
        "sustainability_notes": "Natural rubber is renewable; recycled rubber compounds reduce waste.",
        "swatch": "#2a2725",
    },
    {
        "id": "canvas-coated",
        "name": "Waxed Cotton Canvas",
        "category": "woven",
        "fiber_composition": "100% cotton with paraffin-based finish (typical)",
        "weight": "heavy",
        "weight_gsm_range": "340-480 gsm (typical reference range)",
        "drape": "structured",
        "stretch": "none",
        "texture": "heavy plain weave with waxed hand",
        "sheen": "low",
        "characteristics": ["weather resistant", "creases develop character", "strong for straps and bags", "re-waxable"],
        "typical_uses": ["totes", "utility jackets", "workwear", "boot uppers"],
        "care": ["spot clean cool water", "re-wax annually", "do not machine wash hot"],
        "compatible_with": ["accessories", "streetwear", "jackets", "utility", "structured"],
        "avoid_for": ["fluid eveningwear", "fine tailoring"],
        "seasons": ["AW", "Transition"],
        "sustainability_notes": "Long-wearing and repairable; check wax finish chemistry for animal-free options.",
        "swatch": "#8d7558",
    },
    {
        "id": "cashmere-brush",
        "name": "Brushed Cashmere Knit",
        "category": "knit",
        "fiber_composition": "100% cashmere (typical)",
        "weight": "medium",
        "weight_gsm_range": "180-280 gsm (typical reference range)",
        "drape": "soft",
        "stretch": "knit",
        "texture": "soft brushed halo",
        "sheen": "low",
        "characteristics": ["exceptional softness", "light warmth", "delicate to pilling", "luxurious drape"],
        "typical_uses": ["luxury knitwear", "soft coats", "scarves"],
        "care": ["hand wash cool with wool detergent", "dry flat", "store folded"],
        "compatible_with": ["luxury", "soft", "relaxed", "outerwear"],
        "avoid_for": ["structured tailored suiting", "sportswear"],
        "seasons": ["AW"],
        "sustainability_notes": "Cashmere fiber is finite per animal; buy durable classics and verify responsible sourcing.",
        "swatch": "#c6b7a6",
    },
    {
        "id": "organza-silk",
        "name": "Silk Organza",
        "category": "woven",
        "fiber_composition": "100% silk (typical)",
        "weight": "lightweight",
        "weight_gsm_range": "35-60 gsm (typical reference range)",
        "drape": "structured",
        "stretch": "none",
        "texture": "sheer crisp plain weave",
        "sheen": "medium",
        "characteristics": ["translucent crispness", "holds sculptural volume", "requires French seams", "delicate edges"],
        "typical_uses": ["statement sleeves", "bridal overlays", "collar accents"],
        "care": ["dry clean", "cool iron between cloth"],
        "compatible_with": ["dresses", "luxury", "bridal", "statement", "avant-garde"],
        "avoid_for": ["workwear trousers", "heavy outerwear"],
        "seasons": ["SS", "Evening", "Bridal"],
        "sustainability_notes": "Natural silk; sheer construction typically requires careful layering for longevity.",
        "swatch": "#e8d8c3",
    },
]


def swatch_svg(fabric: dict[str, Any]) -> str:
    """Small SVG weave swatch of a fabric (inline-safe, no external refs)."""
    base = normalize_hex(fabric.get("swatch"), "#c9b48f")
    dark = darken(base, 0.22)
    light = lighten(base, 0.18)
    kind = fabric.get("category", "woven")
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" role="img" aria-label="{escape(fabric["name"])} swatch">',
        f'<rect width="120" height="120" fill="{base}"/>',
    ]
    if kind == "knit":
        for y in range(0, 120, 10):
            lines.append(f'<path d="M 0 {y} Q 5 {y+7} 10 {y} T 20 {y} T 30 {y} T 40 {y} T 50 {y} T 60 {y} T 70 {y} T 80 {y} T 90 {y} T 100 {y} T 110 {y} T 120 {y}" fill="none" stroke="{dark}" stroke-width="1.4" opacity="0.5"/>')
    elif kind == "leather" or kind == "sole":
        for i in range(18):
            lines.append(f'<circle cx="{(i*37)%114+3}" cy="{(i*53)%114+3}" r="{(i%3)+1}" fill="{dark}" opacity="0.22"/>')
        lines.append(f'<path d="M 12 100 Q 60 88 108 104" fill="none" stroke="{light}" stroke-width="2" opacity="0.35"/>')
    elif kind == "embellished":
        for y in range(10, 120, 18):
            for x in range(10, 120, 18):
                lines.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{light}" stroke="{dark}" stroke-width="0.6"/>')
    elif fabric.get("id") == "handloom-cotton-ikat":
        for y in range(8, 120, 24):
            for x in range(8, 120, 24):
                lines.append(f'<path d="M {x} {y-7} L {x+7} {y} L {x} {y+7} L {x-7} {y} Z" fill="none" stroke="{dark}" stroke-width="1.4"/>')
    else:
        step = 8 if "twill" in fabric.get("texture", "").lower() else 10
        for i in range(-120, 240, step):
            lines.append(f'<line x1="{i}" y1="0" x2="{i+120}" y2="120" stroke="{dark}" stroke-width="1" opacity="0.28"/>')
        for y in range(0, 120, 14):
            lines.append(f'<line x1="0" y1="{y}" x2="120" y2="{y}" stroke="{light}" stroke-width="0.8" opacity="0.3"/>')
    lines.append(f'<rect x="0.5" y="0.5" width="119" height="119" fill="none" stroke="{dark}" stroke-width="1"/>')
    lines.append("</svg>")
    return "".join(lines)


_BY_ID = {f["id"]: f for f in FABRICS}


def get_fabric(fabric_id: str) -> dict[str, Any] | None:
    f = _BY_ID.get(str(fabric_id or "").strip().lower())
    if not f:
        return None
    out = dict(f)
    out["supplier_verified"] = False
    out["source_type"] = "educational_reference"
    out["swatch_svg"] = swatch_svg(f)
    return out


def all_fabrics() -> list[dict[str, Any]]:
    return [get_fabric(f["id"]) for f in FABRICS]  # type: ignore[misc]


def filter_fabrics(q: str = "", weight: str = "", drape: str = "", stretch: str = "") -> list[dict[str, Any]]:
    out = all_fabrics()
    q_l = (q or "").strip().lower()
    if q_l:
        out = [
            f for f in out
            if q_l in f["name"].lower() or q_l in f["category"].lower()
            or q_l in f["fiber_composition"].lower() or q_l in " ".join(f["typical_uses"]).lower()
            or q_l in " ".join(f["compatible_with"]).lower()
        ]
    if weight:
        out = [f for f in out if f["weight"] == weight.strip().lower()]
    if drape:
        out = [f for f in out if f["drape"] == drape.strip().lower()]
    if stretch:
        out = [f for f in out if f["stretch"] == stretch.strip().lower()]
    return out


def score_fabric(
    fabric: dict[str, Any],
    garment_type: str = "",
    category: str = "",
    silhouette: str = "",
    season: str = "",
    occasion: str = "",
    prompt: str = "",
    structure_needed: bool | None = None,
    stretch_needed: bool | None = None,
) -> tuple[int, list[str], list[str]]:
    """Return (score 0..100, reasons, cautions) using transparent keyword matching."""
    blob = " ".join(
        str(x or "").lower()
        for x in (garment_type, category, silhouette, season, occasion, prompt)
    )
    words = set(w.strip(".,;:()") for w in blob.split() if len(w.strip(".,;:()")) > 2)
    score = 38
    reasons: list[str] = []
    cautions: list[str] = []

    compat_hits = [c for c in fabric["compatible_with"] if c.lower() in blob or c.lower() in words]
    if compat_hits:
        score += min(24, 9 * len(compat_hits))
        reasons.append(f"Listed as compatible for {', '.join(compat_hits[:3])}.")
    avoid_hits = [a for a in fabric["avoid_for"] if a.lower() in blob]
    if avoid_hits:
        score -= min(30, 12 * len(avoid_hits))
        cautions.append(f"Generally avoided for {', '.join(avoid_hits[:2])}; verify with a test swatch.")

    # Fiber-name hints from prompt / garment type.
    for token, fid in (
        ("silk", "silk-satin-charmeuse"), ("satin", "silk-satin-charmeuse"),
        ("linen", "linen-blend-slub"), ("wool", "wool-twill-suiting"),
        ("denim", "denim-12oz"), ("leather", "leather-nappa"),
        ("cashmere", "cashmere-brush"), ("organza", "organza-silk"),
        ("canvas", "canvas-coated"), ("rib", "rib-knit-cotton"),
        ("jersey", "heavyweight-cotton-jersey"), ("georgette", "silk-georgette"),
        ("crepe", "viscose-crepe"), ("gabardine", "cotton-gabardine"),
        ("poplin", "cotton-poplin"), ("handloom", "handloom-cotton-ikat"),
    ):
        if token in blob and fabric["id"] == fid:
            score += 22
            reasons.append(f"Directly matches the '{token}' material cue in your brief.")
        elif token in blob and fabric["id"] != fid and fabric["category"] != "sole":
            score -= 4

    if "fluid" in blob or "bias" in blob or "draped" in blob or "cowl" in blob:
        if fabric["drape"] == "fluid":
            score += 14
            reasons.append("Fluid drape supports bias cuts, cowls and soft gathers.")
        elif fabric["drape"] == "structured":
            score -= 12
            cautions.append("Structured hand will resist fluid/bias draping.")
    if "structured" in blob or "tailored" in blob or "sharp" in blob or "peak lapel" in blob:
        if fabric["drape"] == "structured":
            score += 12
            reasons.append("Structured body holds crisp tailoring and clean edges.")
        elif fabric["drape"] == "fluid":
            score -= 10
            cautions.append("Soft drape may need interfacing to hold tailored structure.")
    if "stretch" in blob or "athletic" in blob or "fitted" in blob or "legging" in blob:
        if fabric["stretch"] in ("high", "knit", "mechanical"):
            score += 10
            reasons.append(f"{fabric['stretch'].capitalize()} stretch supports close-fitting movement.")
        elif fabric["stretch"] == "none":
            score -= 10
            cautions.append("No inherent stretch; add ease or a stretch blend for close fit.")
    if season.strip():
        seas = season.strip().lower()
        if any(seas in s.lower() or s.lower() in seas for s in fabric["seasons"]):
            score += 6
            reasons.append(f"Appropriate weight for the {season} season reference.")
    if structure_needed is True:
        if fabric["drape"] == "structured":
            score += 12
            reasons.append("Structured hand matches your stated structure requirement.")
        else:
            score -= 10
            cautions.append("May lack the body requested for structured construction.")
    if stretch_needed is True:
        if fabric["stretch"] != "none":
            score += 12
            reasons.append("Stretch matches your stated comfort/mobility requirement.")
        else:
            score -= 14
            cautions.append("No inherent stretch; consider a knit or elastane blend.")
    if not reasons:
        reasons.append(f"{fabric['weight'].capitalize()} {fabric['category']} with {fabric['drape']} drape; general-purpose reference pairing.")
    score = max(5, min(99, int(score)))
    return score, reasons[:4], cautions[:3]


def recommend_fabrics(body: dict[str, Any], limit: int = 5) -> dict[str, Any]:
    scored = []
    for fabric in all_fabrics():
        score, reasons, cautions = score_fabric(
            fabric,
            garment_type=str(body.get("garment_type") or ""),
            category=str(body.get("category") or ""),
            silhouette=str(body.get("silhouette") or ""),
            season=str(body.get("season") or ""),
            occasion=str(body.get("occasion") or ""),
            prompt=str(body.get("prompt") or ""),
            structure_needed=body.get("structure_needed"),
            stretch_needed=body.get("stretch_needed"),
        )
        scored.append({"fabric": fabric, "score": score, "reasons": reasons, "cautions": cautions})
    scored.sort(key=lambda r: (-r["score"], r["fabric"]["name"]))
    return {"recommendations": scored[:limit], "disclaimer": FABRIC_DISCLAIMER}


def compatibility(body: dict[str, Any]) -> dict[str, Any]:
    fabric_id = str(body.get("fabric_id") or "").strip().lower()
    fabric = get_fabric(fabric_id)
    if not fabric:
        raise ValueError(f"Unknown fabric_id {fabric_id!r}")
    score, reasons, cautions = score_fabric(
        fabric,
        garment_type=str(body.get("garment_type") or ""),
        category=str(body.get("category") or ""),
        silhouette=str(body.get("silhouette") or ""),
        occasion=str(body.get("occasion") or ""),
        prompt=str(body.get("prompt") or ""),
    )
    if score >= 78:
        verdict = "excellent"
    elif score >= 60:
        verdict = "good"
    elif score >= 42:
        verdict = "use-with-care"
    else:
        verdict = "poor"
    recs = recommend_fabrics(body, limit=12)["recommendations"]
    alternatives = [
        {"fabric_id": r["fabric"]["id"], "name": r["fabric"]["name"], "reason": r["reasons"][0]}
        for r in recs if r["fabric"]["id"] != fabric_id
    ][:3]
    return {
        "fabric_id": fabric["id"],
        "fabric_name": fabric["name"],
        "compatible": verdict in ("excellent", "good"),
        "score": score,
        "verdict": verdict,
        "reasons": reasons,
        "cautions": cautions,
        "alternatives": alternatives,
        "disclaimer": FABRIC_DISCLAIMER,
    }
