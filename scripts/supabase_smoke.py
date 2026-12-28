"""Live end-to-end verification of FashionForge AI's HTTP API against Supabase Postgres.

Loads environment variables from process env or local .env (gitignored). Exercises
real HTTP endpoints backed by the Supabase database, verifies direct PostgREST
access is blocked, and cleans up all temporary records. Never prints secrets.

Usage:
    python scripts/supabase_smoke.py
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_local_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


load_local_env()

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fashionforge.api import create_app  # noqa: E402


def main() -> int:
    app = create_app(seed=False)
    store = app.state.store
    if not store.is_postgres:
        print("ERROR: Supabase/Postgres backend is not active. Set FASHIONFORGE_* vars in .env")
        return 2
    print("Backend:", store.backend)

    client = TestClient(app)
    before = client.get("/api/health").json()
    print("Health before:", {"status": before["status"], "db_ok": before["db_ok"], "backend": before["database_backend"], "counts": before["counts"]})
    assert before["status"] == "ok" and before["db_ok"] is True

    pid = cid = did = bid = aid = None
    try:
        r = client.post("/api/projects", json={"name": "Live Smoke Project", "season": "SS27", "description": "temporary"})
        assert r.status_code == 201, r.text
        pid = r.json()["id"]

        r = client.post("/api/collections", json={"name": "Live Smoke Collection", "season": "SS27"})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]

        r = client.post("/api/designs", json={
            "name": "Smoke O'Reilly Dress",
            "category": "dresses",
            "project_id": pid,
            "collection_id": cid,
            "description": "quote test ' OR 1=1 -- and unicode café",
            "color_palette": ["#112233", "#445566", "#778899"],
        })
        assert r.status_code == 201, r.text
        did = r.json()["id"]

        r = client.get(f"/api/designs/{did}")
        assert r.status_code == 200 and r.json()["name"] == "Smoke O'Reilly Dress"
        assert r.json()["color_palette"] == ["#112233", "#445566", "#778899"], r.json()["color_palette"]

        r = client.put(f"/api/designs/{did}", json={"status": "Designed", "tech_notes": "updated over https"})
        assert r.status_code == 200 and r.json()["status"] == "Designed", r.text

        r = client.get(f"/api/designs/{did}/techpack")
        assert r.status_code == 200, r.text

        r = client.post("/api/moodboards", json={"name": "Smoke Board", "palette": ["#112233"], "items": []})
        assert r.status_code == 201, r.text
        bid = r.json()["id"]

        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        r = client.post("/api/assets/base64", json={
            "filename": f"smoke_{os.getpid()}.png",
            "content_type": "image/png",
            "data": base64.b64encode(png).decode("ascii"),
        })
        if r.status_code != 201:
            # Try multipart upload endpoint
            r = client.post("/api/assets/upload", files={"file": ("smoke.png", png, "image/png")})
        assert r.status_code == 201, r.text
        aid = r.json().get("asset", r.json()).get("id")
        r = client.get(f"/api/assets/{aid}/file")
        assert r.status_code == 200 and r.content == png, (r.status_code, len(r.content))
        print("Asset upload + retrieval from Postgres BYTEA verified:", len(r.content), "bytes")

        # Verify direct PostgREST table access with anon key is denied
        sb_url = os.environ["FASHIONFORGE_SUPABASE_URL"].rstrip("/")
        anon = os.environ["FASHIONFORGE_SUPABASE_ANON_KEY"]
        r2 = httpx.get(
            f"{sb_url}/rest/v1/designs?select=id",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}"},
            timeout=20,
        )
        assert r2.status_code in (401, 403), f"anon should NOT read designs directly, got {r2.status_code}"
        print(f"Direct anon PostgREST table access blocked as expected (HTTP {r2.status_code})")

        print("ALL SUPABASE BACKED HTTP API CHECKS PASSED")
        return 0
    finally:
        for path in [
            f"/api/assets/{aid}" if aid else None,
            f"/api/designs/{did}" if did else None,
            f"/api/moodboards/{bid}" if bid else None,
            f"/api/collections/{cid}" if cid else None,
            f"/api/projects/{pid}" if pid else None,
        ]:
            if path:
                resp = client.delete(path)
                if resp.status_code != 200:
                    print("cleanup warning:", path, resp.status_code)
        after = client.get("/api/health").json()
        print("Health after cleanup:", {"counts": after["counts"]})
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
