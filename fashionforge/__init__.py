"""FASHIONFORGE AI — parametric fashion design studio backend.

Public entry point: ``create_app(db_path=None, llm_callback=None, seed=True)``.
All generated specifications, patterns, BOM quantities and care notes are
educational/planning estimates, not verified production specs.
"""

from __future__ import annotations

__version__ = "1.0.0-mvp"
__all__ = ["create_app", "__version__"]


def create_app(db_path=None, llm_callback=None, seed: bool = True):
    """Lazily build the FastAPI application (avoids circular import at package load)."""
    from .api import create_app as _create_app

    return _create_app(db_path=db_path, llm_callback=llm_callback, seed=seed)
