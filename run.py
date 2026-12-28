"""Standalone launcher for FashionForge AI (127.0.0.1 only — never 0.0.0.0).

Usage:
    python run.py [--port 8781] [--db path/to/fashionforge.db] [--no-seed]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import uvicorn  # noqa: E402

from fashionforge.api import create_app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="FashionForge AI local atelier studio (127.0.0.1 only)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT") or os.environ.get("FASHIONFORGE_PORT") or 8781))
    parser.add_argument("--db", type=str, default=None, help="SQLite database path (overrides FASHIONFORGE_DB)")
    parser.add_argument("--no-seed", action="store_true", help="Do not seed starter capsule when designs table is empty")
    args = parser.parse_args()

    if not (1 <= args.port <= 65535):
        raise SystemExit("Port must be between 1 and 65535")

    seed = not args.no_seed
    app = create_app(db_path=args.db, seed=seed)
    # Hard-bound to loopback only for local-first security
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
