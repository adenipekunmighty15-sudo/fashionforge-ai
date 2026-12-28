"""Vercel / ASGI entrypoint for FashionForge AI.

Local development:
    uvicorn main:app --reload --port 8781
or:
    python run.py --port 8781
"""

from fashionforge.api import create_app

app = create_app()
