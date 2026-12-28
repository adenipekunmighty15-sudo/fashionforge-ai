"""AI Fashion Generation Engine — deterministic parametric concept studio.

Parses a free-text design prompt (and optional reference palette / style controls)
into a structured fashion brief, then produces distinct, editable concept packages:
technical flat vector_doc + front/back/side illustrations, curated colorways,
ranked fabric suggestions, construction notes, and a full outfit croquis.

Image-generation service: none is configured in this local environment. This is
reported honestly in every response (`image_service.available == False`); all
visuals are original parametric vector illustrations, never photoreal renders.
"""

from __future__ import annotations

import re
from typing import Any

from .color_utils import (
    blend,
    color_temperature_note,
    darken,
    generate_harmonies,
    lighten,
    normalize_hex,
    palette_contrast_note,
    palette_lightness_note,
)
from .config import DEFAULT_PALETTE
from .design_ops import clean_str, clean_str_list, parse_category, parse_hex_list
from .fabric_library import get_fabric, recommend_fabrics
from .styling_engine import AESTHETICS, croquis, outfit_svg
from .vector_engine import build_vector_doc, render_illustrations

IMAGE_SERVICE_UNAVAILABLE_REASON = (
    "No authorized image-generation service is configured. Visuals below are editable "
    "parametric vector technical flats (front/back/side), not photorealistic AI renders."
)

HONESTY_REF_NOTE = (
    "Palette and temperature/contrast statistics are computed directly from the extracted colors "
    "you supplied. No computer-vision object recognition or external image model was run; describe "
    "garment details in text or use the style controls for structural interpretation."
)

COLOR_WORDS: list[tuple[str, str]] = [
    ("camel", "#c19a6b"), ("espresso", "#3b2b25"), ("oxblood", "#5c1a26"),
    ("burgundy", "#6b2233"), ("wine", "#6e2235"), ("bordeaux", "#5d1d2c"),
    ("navy", "#1f2c46"), ("midnight", "#1b2338"), ("ink", "#232730"),
    ("black", "#1c1b1b"), ("jet black", "#151515"), ("ivory", "#f2ede2"),
    ("cream", "#f1eadb"), ("ecru", "#dfd3bd"), ("off-white", "#f4f1ea"),
    ("white", "#f7f5f0"), ("sage", "#9aa88e"), ("olive", "#6c6f45"),
    ("khaki", "#9c8c64"), ("moss", "#586548"), ("forest", "#274234"),
    ("emerald", "#1d6b4f"), ("teal", "#23696b"), ("jade", "#3f8c74"),
    ("terracotta", "#b85f43"), ("rust", "#a44a2e"), ("burnt sienna", "#8f4328"),
    ("ochre", "#c49134"), ("mustard", "#c39b2b"), ("amber", "#c88a2b"),
    ("cognac", "#8f4e2c"), ("caramel", "#b07943"), ("honey", "#c7943e"),
    ("chocolate", "#4b2f23"), ("mocha", "#6f4f3a"), ("taupe", "#8c7f72"),
    ("beige", "#d5c7b0"), ("sand", "#d7c6a5"), ("stone", "#b8b0a2"),
    ("charcoal", "#34363b"), ("graphite", "#3f4248"), ("slate", "#5b6672"),
    ("grey", "#8d8e91"), ("gray", "#8d8e91"), ("silver", "#c3c6ca"),
    ("cobalt", "#244ba6"), ("ultramarine", "#2a3f9e"), ("royal blue", "#234ca8"),
    ("indigo", "#2b355e"), ("denim", "#46658a"), ("cerulean", "#3d7ea6"),
    ("sky blue", "#8fb8d6"), ("powder blue", "#b4cde0"), ("baby blue", "#a9cde3"),
    ("crimson", "#a61e2d"), ("scarlet", "#c0282c"), ("red", "#b3202a"),
    ("coral", "#d86c57"), ("salmon", "#de8b78"), ("peach", "#e9b393"),
    ("blush", "#e5bfc0"), ("rose", "#c98391"), ("dusty rose", "#b9848c"),
    ("pink", "#d999ad"), ("fuchsia", "#b5387c"), ("magenta", "#a12c68"),
    ("plum", "#5f3553"), ("aubergine", "#43253c"), ("purple", "#623f7d"),
    ("lilac", "#b79bc9"), ("lavender", "#b5a3cc"), ("mint", "#a3ccb5"),
    ("butter", "#e8d99b"), ("lemon", "#e4d262"), ("yellow", "#d9b838"),
    ("gold", "#b99248"), ("bronze", "#8c6a3f"), ("copper", "#a96b44"),
    ("pearl", "#ece8df"), ("cinnamon", "#9c5f3c"), ("sienna", "#8f5135"),
    ("umber", "#5a4334"), ("truffle", "#5b4a3e"), ("hazelnut", "#8a6448"),
]

GARMENT_LEXICON: list[tuple[str, str, str]] = [
    # (keyword phrase, category, canonical garment_type)
    ("trench", "outerwear", "belted trench coat"),
    ("overcoat", "outerwear", "long tailored overcoat"),
    ("topcoat", "outerwear", "tailored wool topcoat"),
    ("parka", "outerwear", "utility hooded parka"),
    ("anorak", "outerwear", "technical pullover anorak"),
    ("puffer", "outerwear", "quilted puffer jacket"),
    ("duffle", "outerwear", "toggle duffle coat"),
    ("raincoat", "outerwear", "minimalist raincoat"),
    ("cape", "outerwear", "draped cape coat"),
    ("kaftan", "traditional", "wide-sleeve kaftan"),
    ("boubou", "traditional", "embroidered boubou"),
    ("agbada", "traditional", "flowing embroidered agbada tunic"),
    ("kimono", "traditional", "wrap-front kimono jacket"),
    ("cheongsam", "traditional", "mandarin-collar qipao dress"),
    ("qipao", "traditional", "mandarin-collar qipao dress"),
    ("sari", "traditional", "draped sari-inspired gown"),
    ("saree", "traditional", "draped sari-inspired gown"),
    ("kurta", "traditional", "straight-cut embroidered kurta"),
    ("dashiki", "traditional", "geometric yoke dashiki tunic"),
    ("senator", "traditional", "tailored senator tunic set"),
    ("slip dress", "dresses", "bias-cut slip dress"),
    ("wrap dress", "dresses", "wrap-front midi dress"),
    ("shirt dress", "dresses", "belted shirt dress"),
    ("shift dress", "dresses", "clean-lined shift dress"),
    ("maxi dress", "dresses", "fluid maxi dress"),
    ("midi dress", "dresses", "tailored midi dress"),
    ("gown", "dresses", "evening column gown"),
    ("dress", "dresses", "sculpted midi dress"),
    ("blazer", "jackets", "single-breasted tailored blazer"),
    ("bomber", "jackets", "rib-trim bomber jacket"),
    ("biker", "jackets", "asymmetric moto jacket"),
    ("moto", "jackets", "asymmetric moto jacket"),
    ("trucker", "jackets", "panelled trucker jacket"),
    ("denim jacket", "jackets", "boxy denim jacket"),
    ("utility jacket", "jackets", "multi-pocket utility jacket"),
    ("field jacket", "jackets", "four-pocket field jacket"),
    ("track jacket", "sportswear", "contrast-piping track jacket"),
    ("windbreaker", "sportswear", "color-block windbreaker jacket"),
    ("anorak top", "sportswear", "half-zip training top"),
    ("leggings", "sportswear", "high-rise compression leggings"),
    ("joggers", "sportswear", "tapered technical joggers"),
    ("sports bra", "sportswear", "sculpted training bra top"),
    ("track", "sportswear", "contrast-piping track jacket"),
    ("jacket", "jackets", "structured jacket"),
    ("overshirt", "shirts", "heavyweight shirt-jacket overshirt"),
    ("blouse", "blouses", "draped silk blouse"),
    ("shirt", "shirts", "crisp tailored shirt"),
    ("tunic", "shirts", "longline side-slit tunic"),
    ("polo", "shirts", "knit collar polo shirt"),
    ("sweater", "shirts", "relaxed crew-neck knit sweater"),
    ("sweatshirt", "streetwear", "heavyweight crewneck sweatshirt"),
    ("hoodie", "streetwear", "oversized pullover hoodie"),
    ("tee", "streetwear", "boxy heavyweight t-shirt"),
    ("t-shirt", "streetwear", "boxy heavyweight t-shirt"),
    ("cargo", "trousers", "wide-leg cargo trousers"),
    ("chinos", "trousers", "tapered chino trousers"),
    ("palazzo", "trousers", "fluid palazzo trousers"),
    ("culottes", "trousers", "cropped wide-leg culottes"),
    ("wide-leg", "trousers", "high-waisted wide-leg trousers"),
    ("pleated trouser", "trousers", "double-pleat tailored trousers"),
    ("pants", "trousers", "tailored trousers"),
    ("trousers", "trousers", "tailored trousers"),
    ("jeans", "trousers", "straight-leg five-pocket jeans"),
    ("skirt", "skirts", "high-waisted midi skirt"),
    ("suit", "suits", "two-piece tailored suit"),
    ("boot", "footwear", "chelsea ankle boot"),
    ("chelsea", "footwear", "chelsea ankle boot"),
    ("loafer", "footwear", "penny loafer"),
    ("sneaker", "footwear", "panelled leather sneaker"),
    ("heel", "footwear", "sculpted-heel pump"),
    ("pump", "footwear", "pointed-toe pump"),
    ("mule", "footwear", "square-toe mule"),
    ("sandal", "footwear", "strappy leather sandal"),
    ("derby", "footwear", "polished derby shoe"),
    ("oxford", "footwear", "cap-toe oxford shoe"),
    ("shoe", "footwear", "tailored leather shoe"),
    ("tote", "accessories", "structured leather tote bag"),
    ("bag", "accessories", "structured shoulder bag"),
    ("clutch", "accessories", "envelope evening clutch"),
    ("crossbody", "accessories", "compact crossbody bag"),
    ("backpack", "accessories", "minimalist day backpack"),
    ("belt", "accessories", "wide sculpted waist belt"),
    ("scarf", "accessories", "printed silk square scarf"),
    ("hat", "accessories", "wide-brim felt hat"),
    ("cap", "accessories", "six-panel structured cap"),
]

SILHOUETTES = {
    "oversized": "oversized", "oversize": "oversized", "boxy": "boxy",
    "relaxed": "relaxed", "baggy": "relaxed", "loose": "relaxed",
    "fitted": "fitted", "slim": "slim", "skinny": "slim", "tailored": "tailored",
    "structured": "structured", "sculpted": "sculpted", "cocoon": "cocoon",
    "a-line": "a-line", "aline": "a-line", "flared": "flared", "flare": "flared",
    "fluid": "fluid", "flowing": "fluid", "draped": "draped", "bias": "bias",
    "wide-leg": "wide-leg", "straight": "straight", "cropped": "cropped",
    "tapered": "tapered", "volume": "voluminous", "voluminous": "voluminous",
}

NECKLINES = {
    "cowl": "soft draped cowl neckline",
    "v-neck": "deep V-neckline", "v neck": "deep V-neckline", "vneck": "deep V-neckline",
    "sweetheart": "sweetheart neckline",
    "boat": "wide boat neckline", "bateau": "bateau neckline",
    "square": "clean square neckline", "square neck": "clean square neckline",
    "mandarin": "mandarin stand collar", "band collar": "minimal band collar",
    "stand collar": "sculpted stand collar", "funnel": "funnel neck collar",
    "mock neck": "mock neck collar", "turtleneck": "fold-over turtleneck",
    "polo": "rib-knit polo collar", "camp collar": "open camp collar",
    "lapel": "notched lapel collar", "notched": "notched lapel collar",
    "peak lapel": "peak lapel collar", "shawl": "shawl collar",
    "halter": "halter neckline", "off-shoulder": "off-shoulder neckline",
    "off shoulder": "off-shoulder neckline", "strapless": "clean strapless neckline",
    "one-shoulder": "asymmetric one-shoulder neckline",
    "asymmetric neck": "asymmetric neckline", "asymmetrical neck": "asymmetric neckline",
    "round neck": "round jewel neckline", "crew": "clean crew neckline",
    "scoop": "scoop neckline", "keyhole": "keyhole cutout neckline",
    "embroidered neckline": "geometric embroidered neckline",
}

SLEEVES = {
    "spaghetti": "spaghetti shoulder straps", "strapless": "strapless (no sleeve)",
    "sleeveless": "sleeveless cut-in armhole", "cap sleeve": "cap sleeve",
    "short sleeve": "short set-in sleeve with turnback cuff",
    "elbow": "elbow-length sleeve with cuff",
    "bishop": "bishop sleeve with gathered cuff", "poet": "poet sleeve with gathered cuff",
    "puff": "voluminous puff sleeve with gathered cuff", "lantern": "lantern sleeve",
    "bell": "flared bell sleeve", "kimono sleeve": "wide kimono sleeve",
    "dolman": "dolman batwing sleeve", "raglan": "raglan sleeve with contrast piping",
    "wide sleeve": "dramatic wide flared sleeve", "flared sleeve": "flared sleeve",
    "balloon": "balloon sleeve with button cuff",
    "cuff strap": "long set-in sleeve with adjustable cuff strap",
    "long sleeve": "long set-in sleeve with shaped cuff",
    "long": "long set-in sleeve with shaped cuff",
}

LENGTHS = {
    "micro": "micro length", "mini": "mini length", "above knee": "above-knee length",
    "knee length": "knee length", "knee-length": "knee length",
    "midi": "midi length", "tea length": "tea length", "maxi": "maxi length",
    "floor": "floor-sweeping length", "floor length": "floor-sweeping length",
    "ankle": "ankle-grazing length", "cropped": "cropped length", "hip length": "hip-length",
    "tunic length": "tunic length", "longline": "longline length", "full length": "full length",
}

PATTERN_DIRECTIONS = [
    ("stripe", "pinstripe"), ("pinstripe", "pinstripe"), ("plaid", "plaid check"),
    ("check", "windowpane check"), ("gingham", "gingham check"),
    ("houndstooth", "houndstooth weave"), ("tartan", "tartan plaid"),
    ("floral", "botanical jacquard motif"), ("geometric", "geometric woven motif"),
    ("ikat", "ikat-inspired weave"), ("tie-dye", "tonal dip-dye wash"),
    ("tiedye", "tonal dip-dye wash"), ("ombre", "gradient ombré finish"),
    ("gradient", "gradient ombré finish"), ("color block", "color-block panels"),
    ("colour block", "color-block panels"), ("colorblock", "color-block panels"),
    ("paisley", "paisley jacquard motif"), ("jacquard", "tonal jacquard weave"),
    ("monogram", "geometric all-over grid"), ("polka", "micro dot motif"),
]

DETAIL_LEXICON = [
    ("cargo pocket", "bellows cargo pockets"), ("patch pocket", "oversized patch pockets"),
    ("pocket", "welted hip pockets"), ("storm flap", "storm flap"), ("gun flap", "storm flap"),
    ("belt", "self-fabric waist belt with sculpted buckle"), ("belted", "self-fabric waist belt"),
    ("tie waist", "self-tie waist sash"), ("sash", "wrapped waist sash"),
    ("epaulette", "shoulder epaulettes"), ("epaulet", "shoulder epaulettes"),
    ("tab", "adjustable side tabs"), ("cuff strap", "adjustable cuff straps"),
    ("drawstring", "internal drawstring channel"), ("drawcord", "toggle drawcord hem"),
    ("ruffle", "tiered ruffle trim"), ("ruffles", "tiered ruffle trim"),
    ("pleat", "deep knife pleats"), ("pleated", "deep knife pleats"),
    ("drape", "asymmetric front drape"), ("draped", "asymmetric front drape"),
    ("asymmetric", "asymmetric hemline"), ("asymmetrical", "asymmetric hemline"),
    ("zip", "two-way metal zip closure"), ("zipper", "two-way metal zip closure"),
    ("button", "corozo button front"), ("double-breasted", "double-breasted button stance"),
    ("double breasted", "double-breasted button stance"),
    ("embroidery", "geometric neckline embroidery"), ("embroidered", "geometric neckline embroidery"),
    ("quilted", "channel-quilted panels"), ("quilting", "channel-quilted panels"),
    ("piping", "contrast piped seams"), ("contrast", "contrast seam piping"),
    ("panel", "contour panel seams"), ("panelled", "contour panel seams"),
    ("seam", "exposed topstitched seams"), ("topstitch", "statement topstitching"),
    ("hood", "three-panel storm hood"), ("hooded", "three-panel storm hood"),
    ("collar", "sculpted collar"), ("cutout", "sculptural side cutouts"),
    ("cut-out", "sculptural side cutouts"), ("corset", "corseted seam bodice"),
    ("peplum", "sculpted peplum hem"), ("fringe", "fringe hem trim"),
    ("frayed", "raw-edge frayed hem"), ("raw hem", "raw-edge hem finish"),
    ("strap", "adjustable shoulder strap hardware"), ("buckle", "brushed metal buckle accent"),
    ("pintuck", "pintucked front panels"), ("gather", "softly gathered yoke"),
    ("gathered", "softly gathered yoke"), ("smock", "smocked yoke panel"),
]

FABRIC_HINT_WORDS = [
    "silk satin", "silk charmeuse", "silk", "organza", "chiffon", "crepe", "velvet",
    "cotton gabardine", "gabardine", "cotton poplin", "poplin", "canvas", "denim", "twill",
    "wool twill", "wool", "cashmere", "merino", "linen", "linen blend", "leather", "suede",
    "jersey", "french terry", "fleece", "rib knit", "knit", "jacquard", "lace", "mesh",
    "corduroy", "tweed", "boucle", "taffeta", "satin", "chambray", "oxford cloth", "flannel",
    "technical nylon", "nylon", "ripstop", "scuba", "neoprene", "handloom cotton",
]

OCCASION_WORDS = [
    ("red carpet", "evening red-carpet"), ("evening", "evening / occasion"),
    ("black tie", "black-tie formal"), ("formal", "formal occasion"),
    ("office", "professional workwear"), ("workwear", "workwear / atelier"),
    ("work", "professional workwear"), ("business", "business tailored"),
    ("street", "everyday streetwear"), ("casual", "casual weekend"),
    ("weekend", "casual weekend"), ("resort", "resort / vacation"),
    ("vacation", "resort / vacation"), ("holiday", "resort / vacation"),
    ("wedding", "wedding guest / bridal"), ("bridal", "bridal"),
    ("bride", "bridal"), ("party", "evening party"), ("cocktail", "cocktail"),
    ("gala", "gala evening"), ("runway", "runway editorial"),
    ("sport", "active / sport"), ("gym", "training / active"), ("training", "training / active"),
    ("athleisure", "athleisure"), ("lounge", "elevated loungewear"), ("travel", "travel capsule"),
    ("ceremony", "ceremonial occasion"), ("traditional", "cultural / ceremonial"),
]


def image_service_status() -> dict[str, Any]:
    """Report image-generation availability truthfully."""
    # No external photorealistic image-generation provider is wired or credentialed locally.
    return {"available": False, "reason": IMAGE_SERVICE_UNAVAILABLE_REASON}


def _find_hex_colors(text: str) -> list[str]:
    out: list[str] = []
    for m in re.finditer(r"#[0-9a-fA-F]{6}\b", text):
        h = m.group(0).lower()
        if h not in out:
            out.append(h)
    return out


def _word_colors(text: str) -> tuple[list[str], list[str]]:
    lower = text.lower()
    hexes: list[str] = []
    names: list[str] = []
    # Longest phrases first so "sky blue" wins over "blue"
    for word, hexv in sorted(COLOR_WORDS, key=lambda kv: -len(kv[0])):
        if re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", lower):
            if hexv not in hexes:
                hexes.append(hexv)
                names.append(word.title())
    return hexes, names


def parse_prompt(prompt: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    b = body or {}
    text = (prompt or "").strip()
    lower = text.lower()
    notes: list[str] = []

    # Category + garment type
    detected_cat = None
    detected_gt = None
    for phrase, cat, gt in GARMENT_LEXICON:
        if phrase in lower:
            detected_cat = cat
            detected_gt = gt
            break

    category_raw = b.get("category")
    if category_raw:
        try:
            category = parse_category(category_raw, "dresses")
        except ValueError:
            category = detected_cat or "dresses"
            notes.append(f"Unrecognized category {category_raw!r}; using {category}.")
    elif detected_cat:
        category = detected_cat
    else:
        # keyword hints for category when garment phrase not matched
        if any(k in lower for k in ("gown", "bride", "cocktail dress")):
            category = "dresses"
        elif "heritage" in lower or "ankara" in lower or "adire" in lower:
            category = "traditional"
        elif "athletic" in lower or "performance" in lower:
            category = "sportswear"
        else:
            category = "dresses"
            notes.append("No explicit garment category detected; defaulted to dresses (override with category or garment_type).")

    if b.get("garment_type"):
        garment_type = clean_str(b["garment_type"], 160)
    else:
        garment_type = detected_gt or clean_str(text.split(".")[0], 120) or f"{category} studio piece"

    # Silhouette
    silhouette = clean_str(b.get("silhouette"), 60)
    if not silhouette:
        for k, v in sorted(SILHOUETTES.items(), key=lambda kv: -len(kv[0])):
            if k in lower:
                silhouette = v
                break
        silhouette = silhouette or "tailored"

    # Neckline
    neckline = clean_str(b.get("neckline"), 120)
    if not neckline:
        for k, v in sorted(NECKLINES.items(), key=lambda kv: -len(kv[0])):
            if k in lower:
                neckline = v
                break
        neckline = neckline or ("notched lapel collar" if category in ("jackets", "outerwear", "suits") else "round jewel neckline")

    # Sleeve
    sleeve_design = clean_str(b.get("sleeve_design"), 120)
    if not sleeve_design:
        for k, v in sorted(SLEEVES.items(), key=lambda kv: -len(kv[0])):
            if k in lower:
                sleeve_design = v
                break
        sleeve_design = sleeve_design or (
            "spaghetti shoulder straps" if category == "dresses" and "slip" in garment_type.lower() else "long set-in sleeve with shaped cuff"
        )

    # Length
    length = clean_str(b.get("length"), 60)
    if not length:
        for k, v in sorted(LENGTHS.items(), key=lambda kv: -len(kv[0])):
            if k in lower:
                length = v
                break
        length = length or {
            "skirts": "midi length", "dresses": "midi length", "trousers": "full length",
            "outerwear": "longline length", "jackets": "hip-length", "shorts": "mid-thigh length",
        }.get(category, "hip-length")

    # Pattern direction
    pattern_direction = clean_str(b.get("pattern_direction"), 40)
    if not pattern_direction:
        for k, v in PATTERN_DIRECTIONS:
            if k in lower:
                pattern_direction = v
                break
        pattern_direction = pattern_direction or "solid"

    # Details
    details: list[str] = []
    for k, label in DETAIL_LEXICON:
        if k in lower and label not in details:
            details.append(label)
    if isinstance(b.get("decorative_details"), list):
        for d in clean_str_list(b["decorative_details"], 20, 120):
            if d not in details:
                details.append(d)
    details = details[:10]

    # Fabric hints
    fabric_hints: list[str] = []
    for fw in sorted(FABRIC_HINT_WORDS, key=len, reverse=True):
        if fw in lower:
            fabric_hints.append(fw.title())
        if len(fabric_hints) >= 6:
            break

    # Colors
    hex_in_text = _find_hex_colors(text)
    word_hexes, color_names = _word_colors(text)
    colors: list[str] = []
    for h in hex_in_text + word_hexes:
        if h not in colors:
            colors.append(h)
    colors = colors[:8]

    # Occasion
    occasion = clean_str(b.get("occasion"), 120)
    if not occasion:
        for k, v in OCCASION_WORDS:
            if k in lower:
                occasion = v
                break
        occasion = occasion or "atelier capsule / day-to-evening"

    # Aesthetic
    aesthetic = clean_str(b.get("aesthetic"), 60)
    if not aesthetic:
        for a in AESTHETICS:
            if a.lower() in lower:
                aesthetic = a
                break
        if not aesthetic:
            for k, a in [
                ("minimal", "Minimalist"), ("avant-garde", "Avant-Garde"), ("avant garde", "Avant-Garde"),
                ("boho", "Bohemian"), ("bohemian", "Bohemian"), ("vintage", "Vintage"), ("retro", "Vintage"),
                ("heritage", "Traditional Fusion"), ("cultural", "Traditional Fusion"), ("bridal", "Bridal"),
                ("resort", "Resort"), ("utility", "Workwear"), ("luxury", "Luxury"), ("couture", "Luxury"),
            ]:
                if k in lower:
                    aesthetic = a
                    break
        if not aesthetic:
            aesthetic = {
                "streetwear": "Streetwear", "sportswear": "Sportswear", "traditional": "Traditional Fusion",
                "outerwear": "Minimalist", "jackets": "Streetwear" if "utility" in garment_type.lower() else "Minimalist",
                "dresses": "Luxury" if ("silk" in lower or "slip" in garment_type.lower() or "satin" in lower) else "Bohemian",
            }.get(category, "Minimalist")

    # Season
    season = clean_str(b.get("season"), 40) or "SS27"
    m_season = re.search(r"\b(ss|aw|fw|pre-fall|resort)\s*(\d{2,4})\b", lower)
    if m_season and not b.get("season"):
        prefix = m_season.group(1).upper().replace("FW", "AW").replace("PRE-FALL", "PF")
        yr = m_season.group(2)[-2:]
        season = f"{prefix}{yr}"

    if not text:
        notes.append("No free-text prompt supplied; built from structured garment controls.")

    return {
        "garment_type": garment_type,
        "category": category,
        "silhouette": silhouette,
        "neckline": neckline,
        "sleeve_design": sleeve_design,
        "length": length,
        "fabric_hints": fabric_hints,
        "colors": colors,
        "color_names": color_names[:8],
        "details": details,
        "occasion": occasion,
        "aesthetic": aesthetic,
        "pattern_direction": pattern_direction,
        "season": season,
        "notes": " ".join(notes) if notes else "Extracted deterministically by local fashion vocabulary parser.",
    }


def analyze_reference(
    store: Any = None,
    asset_ids: list[int] | None = None,
    palette: list[str] | None = None,
    prompt: str = "",
    aesthetic: str = "",
) -> dict[str, Any]:
    pal: list[str] = []
    if palette:
        for c in palette[:8]:
            try:
                h = normalize_hex(c, "").lower()
            except Exception:
                h = ""
            if h and h not in pal:
                pal.append(h)
    if store is not None and asset_ids:
        for aid in asset_ids[:12]:
            try:
                a = store.get_asset(int(aid))
            except Exception:
                continue
            for c in a.get("palette") or []:
                h = normalize_hex(c, "").lower()
                if h and h not in pal:
                    pal.append(h)
                if len(pal) >= 8:
                    break
    pal = pal[:8]

    lower = f"{prompt or ''} {aesthetic or ''}".lower()
    style_notes: list[str] = []
    if any(w in lower for w in ("minimal", "clean", "quiet", "understated", "scandi")):
        style_notes.append("Minimalist directional cue: favor long unbroken seams, hidden closures and controlled ease over ornament.")
    if any(w in lower for w in ("street", "utility", "cargo", "workwear", "oversized")):
        style_notes.append("Utility/street direction cue: patch or bellows pockets, sturdy topstitching, reinforced stress points and functional tabs read strongly.")
    if any(w in lower for w in ("heritage", "traditional", "kora", "boubou", "adire", "african", "woven", "ikat")):
        style_notes.append("Heritage-textile cue: let a geometric woven or embroidered neckline motif carry the story against calm body panels.")
    if any(w in lower for w in ("brutalist", "sculpt", "avant", "architectural", "cocoon")):
        style_notes.append("Sculptural cue: consider cocoon or architectural volume with clean geometric hems and structured interfacing.")
    if any(w in lower for w in ("evening", "silk", "satin", "draped", "fluid", "slip")):
        style_notes.append("Fluid evening cue: bias cuts and cowl drapes favor lightweight high-drape fabrics and French seams inside.")
    if not style_notes:
        style_notes.append("Balanced atelier direction: establish one dominant silhouette line and repeat a single accent color at neckline and accessory.")
    if aesthetic:
        style_notes.insert(0, f"Styling lens: {aesthetic}.")

    contrast_ratio_val = None
    from .color_utils import max_palette_contrast
    if len(pal) >= 2:
        try:
            contrast_ratio_val = round(float(max_palette_contrast(pal)), 2)
        except Exception:
            contrast_ratio_val = None

    return {
        "palette": pal,
        "temperature_note": color_temperature_note(pal) if pal else "No reference palette supplied; palette temperature computed from prompt/defaults instead.",
        "contrast_note": (f"Maximum WCAG contrast ratio in reference palette is {contrast_ratio_val}:1. " + palette_contrast_note(pal)) if pal else palette_contrast_note([]),
        "lightness_note": palette_lightness_note(pal) if pal else "Reference lightness not computed (no reference colors).",
        "harmony_note": "Anchor the base color at ~60% visual area, secondary at ~30%, accent at ~10% to keep multi-piece looks cohesive.",
        "style_notes": style_notes[:5],
        "honesty_note": HONESTY_REF_NOTE,
    }


# Variation axes per concept slot (deterministic distinct directions)
SIL_VARIANTS = ["tailored", "relaxed", "sculpted", "fluid", "oversized"]
NECK_VARIANTS = {
    "outerwear": ["notched lapel collar", "storm collar with throat latch", "band collar with funnel stand"],
    "jackets": ["notched lapel collar", "clean stand collar", "crew neckline with rib binding"],
    "suits": ["peak lapel collar", "shawl collar", "collarless round neckline"],
    "dresses": ["soft draped cowl neckline", "clean square neckline", "deep V-neckline", "round jewel neckline"],
    "skirts": ["clean contoured waistband", "high-rise paperbag waistband", "asymmetric crossover waistband"],
    "trousers": ["clean contoured waistband", "high-rise waistband with double darts", "drawcord elasticized waistband"],
    "traditional": ["geometric embroidered neckline", "mandarin stand collar with keyhole", "deep V placket neckline"],
    "shirts": ["pointed classic collar", "mandarin band collar", "open camp collar"],
    "blouses": ["soft tie-neck bow", "scoop neckline with pintuck yoke", "deep V-neckline"],
    "streetwear": ["rib-bound crew neckline", "boxy drop-shoulder collar", "mock neck collar"],
    "sportswear": ["stand collar with half-zip placket", "mock neck collar", "crew neckline with contrast binding"],
    "footwear": ["classic almond toe vamp", "elongated square toe vamp", "pointed almond vamp"],
    "accessories": ["structured top-line opening", "fold-over flap closure", "curved gusset frame"],
}
SLEEVE_VARIANTS = {
    "outerwear": ["long set-in sleeve with adjustable cuff strap", "raglan sleeve with button tab cuff", "long sleeve with storm cuff"],
    "jackets": ["long set-in sleeve with four-button vent", "long sleeve with adjustable cuff strap", "raglan sleeve with contrast piping"],
    "dresses": ["spaghetti shoulder straps", "flutter cap sleeve", "bishop sleeve with gathered cuff", "long set-in sleeve with slit cuff"],
    "traditional": ["dramatic wide flared sleeve", "wide kimono sleeve with deep cuff", "relaxed long tunic sleeve"],
    "shirts": ["long set-in sleeve with shaped cuff", "elbow-length roll-tab sleeve", "short set-in sleeve with turnback cuff"],
    "blouses": ["poet sleeve with gathered cuff", "lantern sleeve with narrow cuff", "flutter cap sleeve"],
    "sportswear": ["raglan sleeve with contrast piping", "long set-in sleeve with thumbhole cuff", "short raglan sleeve"],
    "streetwear": ["drop-shoulder long sleeve with rib cuff", "boxy short sleeve", "drop-shoulder sleeve with elastic hem"],
}
DETAIL_POOL = [
    ["topstitched princess seams", "welt pockets"],
    ["asymmetric front placket", "buttoned tab detail"],
    ["paneled shoulder yoke", "slanted welt pockets"],
    ["self-fabric waist tie", "topstitched hem finish"],
    ["contrast edge piping", "clean patch pocket"],
]


def _pick_fabrics(parsed: dict[str, Any], base_palette: list[str], idx: int) -> list[dict[str, Any]]:
    hints = " ".join(parsed.get("fabric_hints") or [])
    prompt_for_fab = f"{hints} {parsed.get('garment_type', '')} {parsed.get('silhouette', '')}".strip()
    rec = recommend_fabrics({
        "garment_type": parsed.get("garment_type"),
        "category": parsed.get("category"),
        "silhouette": parsed.get("silhouette"),
        "season": parsed.get("season"),
        "occasion": parsed.get("occasion"),
        "prompt": prompt_for_fab,
    }, limit=6)
    raw = rec.get("recommendations", [])
    out: list[dict[str, Any]] = []
    # Rotate slightly per concept so different concepts feature different viable textiles
    if len(raw) > 3:
        shift = idx % min(3, len(raw))
        raw = raw[shift:] + raw[:shift]
    for r in raw[:5]:
        f = r.get("fabric", {})
        if not f:
            continue
        out.append({
            "fabric_id": f["id"],
            "name": f["name"],
            "match_score": r.get("score", 70),
            "reasons": r.get("reasons", [])[:3],
            "cautions": r.get("cautions", [])[:3],
            "swatch_svg": f.get("swatch_svg", ""),
        })
    while len(out) < 3 and raw:
        r = raw[len(out) % len(raw)]
        f = r.get("fabric", {})
        out.append({
            "fabric_id": f.get("id"), "name": f.get("name", "Suggested textile"),
            "match_score": r.get("score", 70), "reasons": r.get("reasons", [])[:2],
            "cautions": r.get("cautions", [])[:2], "swatch_svg": f.get("swatch_svg", ""),
        })
    return out


def _colorways_for(base_palette: list[str], parsed: dict[str, Any], ref_palette: list[str], count: int = 5) -> list[dict[str, Any]]:
    h = generate_harmonies(base_palette, count=max(5, count), harmony="auto")
    colorways = list(h.get("colorways") or [])
    # Add a refined neutral-grounded atelier colorway and (if present) a reference-driven colorway
    accent = base_palette[2] if len(base_palette) > 2 else base_palette[0]
    main = base_palette[0]
    extra: list[dict[str, Any]] = [
        {
            "name": "Atelier Ground — Stone, Main & Accent",
            "palette": [lighten(main, 0.28), "#e8e1d4", accent, "#2b2724", "#f7f4ee"][:5],
        },
        {
            "name": "Tonal Depth — Monochrome Study",
            "palette": [darken(main, 0.22), main, lighten(main, 0.25), "#efe9df", accent],
        },
    ]
    if ref_palette:
        extra.insert(0, {"name": "Reference Echo — Extracted Palette", "palette": ref_palette[:5]})
    combined: list[dict[str, Any]] = []
    seen = set()
    for cw in colorways + extra:
        pal = []
        for c in cw.get("palette", [])[:5]:
            try:
                pal.append(normalize_hex(c, main).lower())
            except Exception:
                continue
        while len(pal) < 3:
            pal.append(main)
        key = tuple(pal[:3])
        if key not in seen:
            seen.add(key)
            combined.append({"name": cw.get("name", "Studio Colorway"), "palette": pal})
        if len(combined) >= count:
            break
    return combined[:count]


def _build_construction_notes(spec: dict[str, Any], fabric_name: str, parsed: dict[str, Any]) -> list[str]:
    cat = spec["category"]
    notes = [
        f"Draft from the parametric block for {cat} in size M base; compare body ease against a fitted muslin/toile before cutting {fabric_name}.",
        f"Cut {spec['silhouette']} silhouette with {spec['pattern_direction']} pattern placement planned on a full-scale paper marker; align pattern repeat at center front and side seams.",
        f"Construct neckline ({spec['neckline']}) using stay-tape or lightweight fusible interfacing to prevent stretching on bias or curved edges.",
    ]
    if "cowl" in spec["neckline"].lower():
        notes.append("Stabilize cowl neckline facing with narrow seam allowance grading and understitching so the roll line hangs cleanly without pulling.")
    if spec["sleeve_design"] and "strap" not in spec["sleeve_design"].lower() and "sleeveless" not in spec["sleeve_design"].lower():
        notes.append(f"Set sleeves ({spec['sleeve_design']}) into stay-basted armholes; ease cap distribution evenly and finish with twin-needle or overlocked inside seam.")
    if cat in ("jackets", "outerwear", "suits"):
        notes.append("Pad-stitch collar and lapel roll lines using lightweight hair canvas or tailor's tacking stitches; bag out lining with 10 cm in-seam opening for turning.")
        notes.append("Insert shoulder pads (10–14 mm thickness as design proportion requires) by hand-basting along armhole seamline after fitting check.")
    elif cat in ("dresses", "skirts"):
        notes.append("Insert invisible zipper at center back or side seam after fitting darts, pressing seam allowances open over a tailor's ham.")
        notes.append("Hem finish: narrow rolled hem for fluid silk, blind-stitch catch hem for structured wool, or clean bias-bound facing for curved A-line hems.")
    elif cat in ("trousers", "skirts"):
        notes.append("Stabilize waistband inner face with petersham ribbon or grosgrain stay tape to resist waistline stretch during wear.")
    else:
        notes.append("Topstitch collars, cuffs and pocket openings at 2.5 mm from edge with a matched-color 30/3 topstitching thread.")
    notes.append("Pre-shrink or steam-press all fabrics prior to cutting; finish interior seams appropriate to fabric fray (French seam for sheers/silks, overlock 4-thread for knits, flat-felled or bound seam for utility).")
    return notes[:8]


def _outfit_for(spec: dict[str, Any], parsed: dict[str, Any], aesthetics_key: str) -> dict[str, Any]:
    from .styling_engine import _pick_lookbook

    book = _pick_lookbook(aesthetics_key)
    top_b, bot_b, outer_b, shoe_b, acc_b, _ = book[0]
    cat = spec["category"]
    gt = spec["garment_type"]
    is_onepiece = cat in ("dresses", "traditional") and "dress" in gt.lower() or "boubou" in gt.lower() or "kaftan" in gt.lower()

    if is_onepiece:
        top = gt
        bottom = "— (one-piece silhouette)" if "dress" in gt.lower() or "boubou" in gt.lower() or "kaftan" in gt.lower() else bot_b
        outer = outer_b if cat != "traditional" else "Lightweight unstructured shawl or tailored coat (optional layering)"
    elif cat in ("shirts", "blouses", "streetwear", "sportswear") and any(k in gt.lower() for k in ("jacket", "hoodie", "bomber", "sweatshirt", "track")):
        top = f"Fine-gauge crew-neck base layer under {gt}"
        bottom = bot_b if "trouser" not in gt.lower() else "clean straight-leg tailored trousers"
        outer = gt if "jacket" in gt.lower() else outer_b
    elif cat == "footwear":
        top, bottom, outer, shoe_b = top_b, bot_b, outer_b, gt
    elif cat == "accessories":
        top, bottom, outer = top_b, bot_b, outer_b
    elif cat == "trousers" or cat == "skirts":
        top = top_b
        bottom = gt
        outer = outer_b
    elif cat in ("jackets", "outerwear", "suits"):
        top = f"Silk-blend crew-neck shell or crisp poplin shirt under {gt}"
        bottom = bot_b
        outer = gt if cat != "suits" else f"{gt} matching tailored jacket"
    else:
        top, bottom, outer = gt, bot_b, outer_b

    return {
        "top": top,
        "bottom": bottom,
        "outerwear": outer,
        "footwear": shoe_b,
        "accessories": list(acc_b)[:3],
        "styling_notes": f"Styled in the {aesthetics_key} direction for {spec['occasion']}; repeat palette accents across bag, footwear and small hardware.",
    }


def generate_concepts(
    store: Any,
    body: dict[str, Any],
) -> dict[str, Any]:
    prompt = str(body.get("prompt") or "").strip()
    if not prompt and not body.get("garment_type"):
        raise ValueError("prompt is required unless garment_type is supplied")
    prompt = prompt[:4000]

    try:
        count = int(body.get("count", 3))
    except (TypeError, ValueError):
        count = 3
    count = max(1, min(5, count))

    parsed = parse_prompt(prompt, body)

    # Reference palette merge
    ref_palette_in = body.get("reference_palette") if isinstance(body.get("reference_palette"), list) else None
    asset_ids = body.get("reference_asset_ids") if isinstance(body.get("reference_asset_ids"), list) else None
    ref_analysis = analyze_reference(store, asset_ids, ref_palette_in, prompt, parsed["aesthetic"])
    ref_pal = ref_analysis["palette"]

    explicit_palette = body.get("palette") if isinstance(body.get("palette"), list) else None
    if explicit_palette:
        base_palette = parse_hex_list(explicit_palette, 3, 8)
    elif parsed["colors"]:
        base_palette = parse_hex_list(parsed["colors"], 3, 8)
    elif ref_pal and body.get("use_ref_palette", True):
        base_palette = parse_hex_list(ref_pal, 3, 8)
    else:
        pal_h = generate_harmonies(DEFAULT_PALETTE if parsed["category"] not in ("streetwear", "sportswear") else ["#232730", "#d86c57", "#8d8e91"], count=5, harmony="auto")
        base_palette = (pal_h.get("colorways") or [{"palette": DEFAULT_PALETTE}])[0]["palette"]
        base_palette = parse_hex_list(base_palette, 3, 6)

    season = clean_str(body.get("season"), 40) or parsed["season"] or "SS27"
    occasion = clean_str(body.get("occasion"), 120) or parsed["occasion"]
    aesthetic = clean_str(body.get("aesthetic"), 60) or parsed["aesthetic"]

    concepts: list[dict[str, Any]] = []
    names_seen: set[str] = set()

    # Name mood words for concept names
    name_prefixes = ["Atelier", "Nocturne", "Monolith", "Solstice", "Meridian", "Kora", "Contour"]

    for i in range(count):
        pal = list(base_palette)
        if i > 0:
            # Rotate hue emphasis via harmony shifts while keeping first concept anchored to user palette
            h = generate_harmonies(base_palette, count=count + 1, harmony=["auto", "analogous", "triadic", "monochrome", "complementary"][i % 5])
            cws = h.get("colorways") or []
            if cws:
                pal = parse_hex_list(cws[(i % len(cws))]["palette"], 3, 5, fill_from=base_palette)

        sil = parsed["silhouette"] if i == 0 else SIL_VARIANTS[i % len(SIL_VARIANTS)]
        cat = parsed["category"]
        neck_pool = NECK_VARIANTS.get(cat, ["round jewel neckline", "V-neckline", "band collar"])
        neckline = parsed["neckline"] if i == 0 else neck_pool[i % len(neck_pool)]

        sl_pool = SLEEVE_VARIANTS.get(cat, ["long set-in sleeve with shaped cuff", "three-quarter cuff sleeve", "flutter short sleeve"])
        if cat in ("footwear", "accessories", "skirts", "trousers"):
            sleeve_design = parsed["sleeve_design"]
        else:
            sleeve_design = parsed["sleeve_design"] if i == 0 else sl_pool[i % len(sl_pool)]

        length = parsed["length"] if i == 0 else (["midi length", "longline length", "cropped length", "maxi length"][(i - 1) % 4] if cat in ("dresses", "skirts", "outerwear", "traditional") else parsed["length"])

        details = list(parsed["details"])
        extra_details = DETAIL_POOL[i % len(DETAIL_POOL)]
        for d in extra_details:
            if d not in details:
                details.append(d)
        details = details[:6]

        pdir = parsed["pattern_direction"] if i == 0 else (parsed["pattern_direction"] if i == 1 else "solid")

        spec_cat_for_fab = cat
        fab_recs = _pick_fabrics(parsed, pal, i)
        fid = fab_recs[0]["fabric_id"] if fab_recs else None
        fname = fab_recs[0]["name"] if fab_recs else "Cotton Gabardine"

        garment_type = parsed["garment_type"]
        if i > 0:
            prefix_mod = ["", "Reimagined ", "Sculpted ", "Deconstructed ", "Soft-tailored "][i % 5]
            garment_type = (prefix_mod + garment_type).strip()

        tagline = [
            f"{aesthetic} study in {sil} proportion and controlled {spec_cat_for_fab} detailing.",
            f"A second reading of {parsed['garment_type']}: softened lines, shifted closures and new tonal depth.",
            f"Architectural exploration — {sil} volume balanced against refined surface detail.",
            f"Evening-leaning interpretation pairing {fname.lower()} with understated hardware.",
            f"Editorial capsule variant exploring {neckline} as the focal point.",
        ][i % 5]

        concept_name = f"{name_prefixes[i % len(name_prefixes)]} {parsed['garment_type'].split()[0].title()}" if i > 0 else f"{name_prefixes[0]} — {parsed['garment_type'].title()}"
        concept_name = concept_name[:70]
        if concept_name in names_seen:
            concept_name = f"{concept_name} {i + 1:02d}"
        names_seen.add(concept_name)

        measurements = {
            "bust": 92, "waist": 74, "hip": 98, "shoulder_width": 39,
            "back_length": 40, "sleeve_length": 58, "skirt_length": 68,
        }
        if sil in ("oversized", "relaxed", "voluminous"):
            measurements["bust"] = 104
        if sil in ("fitted", "slim", "sculpted"):
            measurements["bust"] = 88
            measurements["waist"] = 70

        spec = {
            "category": cat,
            "garment_type": garment_type,
            "silhouette": sil,
            "neckline": neckline,
            "sleeve_design": sleeve_design,
            "length": length,
            "fabric_id": fid,
            "fabric_name": fname,
            "color_palette": pal,
            "pattern_direction": pdir,
            "decorative_details": details,
            "occasion": occasion,
            "design_inspiration": prompt or f"{aesthetic} studio exploration in {garment_type}",
            "season": season,
            "style_tags": list(dict.fromkeys([aesthetic.lower(), cat, sil, occasion.split()[0].lower()]))[:6],
            "measurements": measurements,
        }

        vdoc = build_vector_doc({
            **spec,
            "name": concept_name,
            "aesthetic": aesthetic,
        })
        ill = render_illustrations(vdoc)
        illustrations = {"front": ill.get("front", ""), "back": ill.get("back", ""), "side": ill.get("side", "")}

        outfit_d = _outfit_for(spec, parsed, aesthetic)
        outfit_croquis = outfit_svg(outfit_d, pal, title=concept_name, pose=["contrapposto", "walking", "front"][i % 3])

        cws = _colorways_for(base_palette, parsed, ref_pal, count=5)

        rationale = (
            f"Built around a {sil} {parsed['garment_type']} silhouette with {neckline} and {sleeve_design}, "
            f"translated into {fname} for {occasion}. The palette leads with {pal[0].upper()} anchored by {pal[1].upper() if len(pal)>1 else pal[0].upper()}, "
            f"with {aesthetic.lower()} styling notes. Original parametric flat drafts are fully editable in the 2D Vector Studio."
        )

        construction = _build_construction_notes(spec, fname, parsed)
        details_and_acc = details + [a for a in outfit_d["accessories"][:2] if a not in details]

        concepts.append({
            "concept_name": concept_name,
            "tagline": tagline,
            "rationale": rationale,
            "spec": spec,
            "colorways": cws,
            "fabric_suggestions": fab_recs[:5] if len(fab_recs) >= 3 else fab_recs,
            "details_and_accessories": details_and_acc,
            "outfit": outfit_d,
            "vector_doc": vdoc,
            "illustrations": illustrations,
            "construction_notes": construction,
            "outfit_svg": outfit_croquis,
        })

    saved_design_ids: list[int] = []
    if body.get("save"):
        from .design_ops import create_design_fields
        for c in concepts:
            payload = {
                **c["spec"],
                "name": c["concept_name"],
                "description": c["rationale"],
                "inspiration": c["spec"]["design_inspiration"],
                "tech_notes": "\n".join(c["construction_notes"]),
                "vector_doc": c["vector_doc"],
                "illustrations": c["illustrations"],
                "source": "generator",
                "status": "Concept",
                "project_id": body.get("project_id"),
                "collection_id": body.get("collection_id"),
            }
            fields = create_design_fields(payload, default_source="generator")
            d = store.create_design(fields)
            saved_design_ids.append(d["id"])

    return {
        "prompt": prompt,
        "parsed": parsed,
        "reference_analysis": ref_analysis,
        "image_service": image_service_status(),
        "concepts": concepts,
        "saved_design_ids": saved_design_ids,
        "honesty_note": "Concepts are original parametric vector fashion designs generated locally from your brief; no external photorealistic image model was called.",
    }
