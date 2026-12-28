"""Shared configuration, constants, and path helpers for FashionForge AI."""

from __future__ import annotations

import os
from pathlib import Path

APP_VERSION = "1.0.0-mvp"
APP_NAME = "FashionForge AI"

APP_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = APP_ROOT / "frontend"
DATA_DIR = APP_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "fashionforge.db"

CATEGORIES = (
    "dresses",
    "shirts",
    "trousers",
    "skirts",
    "jackets",
    "outerwear",
    "traditional",
    "streetwear",
    "sportswear",
    "accessories",
    "footwear",
    "blouses",
    "suits",
)

CATEGORY_ALIASES = {
    "dress": "dresses",
    "dresses": "dresses",
    "shirt": "shirts",
    "shirts": "shirts",
    "blouse": "blouses",
    "blouses": "blouses",
    "trouser": "trousers",
    "trousers": "trousers",
    "pants": "trousers",
    "skirt": "skirts",
    "skirts": "skirts",
    "jacket": "jackets",
    "jackets": "jackets",
    "blazer": "jackets",
    "outerwear": "outerwear",
    "coat": "outerwear",
    "coats": "outerwear",
    "traditional": "traditional",
    "traditional & heritage": "traditional",
    "heritage": "traditional",
    "streetwear": "streetwear",
    "sportswear": "sportswear",
    "athleisure": "sportswear",
    "accessories": "accessories",
    "accessory": "accessories",
    "footwear": "footwear",
    "shoes": "footwear",
    "suits": "suits",
    "suit": "suits",
    "formal wear": "suits",
    "formalwear": "suits",
    "casual wear": "shirts",
    "casualwear": "shirts",
    "luxury": "dresses",
}

STATUSES = (
    "Concept",
    "Researching",
    "Designed",
    "In development",
    "Testing",
    "Release candidate",
    "Approved for line",
)

DEFAULT_PALETTE = ["#c9b48f", "#3b2f2a", "#8c1d2f"]

ALLOWED_IMAGE_TYPES = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/webp": b"RIFF",
}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

MOODBOARD_ITEM_KINDS = (
    "image",
    "swatch",
    "fabric",
    "sketch",
    "croquis",
    "outfit",
    "note",
    "palette",
)

PATTERN_DISCLAIMER = (
    "Parametric drafting template computed from the supplied/base measurements. "
    "NOT a professionally verified garment pattern. Test with a toile/muslin and "
    "adjust ease, balance and fit before cutting production fabric."
)

FABRIC_DISCLAIMER = (
    "Educational material reference library. Characteristics are general textile "
    "knowledge, not verified supplier specifications."
)

IMAGE_SERVICE_UNAVAILABLE = (
    "No authorized image-generation service is configured. Visuals below are "
    "editable parametric vector technical flats (front/back/side), not "
    "photorealistic AI renders."
)


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the SQLite path from an explicit argument or FASHIONFORGE_DB env."""
    if db_path is not None:
        return Path(db_path).expanduser().resolve()
    env = os.environ.get("FASHIONFORGE_DB")
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_DB_PATH.resolve()


def normalize_category(value: str | None, default: str = "dresses") -> str:
    if not value:
        return default
    key = str(value).strip().lower()
    if key in CATEGORIES:
        return key
    return CATEGORY_ALIASES.get(key, default)


def normalize_status(value: str | None, default: str = "Concept") -> str:
    if not value:
        return default
    for status in STATUSES:
        if status.lower() == str(value).strip().lower():
            return status
    raise ValueError(f"Invalid status {value!r}; expected one of: {', '.join(STATUSES)}")


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))
