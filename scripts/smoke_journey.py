#!/usr/bin/env python3
"""Live HTTP smoke journey for FashionForge AI (standalone or mounted at /forge).

Usage:
    python scripts/smoke_journey.py --base-url http://127.0.0.1:8781
    python scripts/smoke_journey.py --base-url http://127.0.0.1:8765 --prefix /forge

Uses only Python standard library (urllib.request, json, zipfile, io).
Prints a single JSON summary {"ok": bool, "checks": [...]} to stdout and exits
with code 0 only when every check passes (non-zero otherwise).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class SmokeRunner:
    def __init__(self, base_url: str, prefix: str = "") -> None:
        self.base = base_url.rstrip("/") + prefix.rstrip("/")
        self.api = self.base + "/api"
        self.checks: list[dict] = []
        self.cleanup: list[tuple[str, str]] = []

    def _request(self, method: str, url: str, body: object = None, headers: dict | None = None, timeout: float = 60.0):
        data = None
        hdrs = dict(headers or {})
        hdrs.setdefault("User-Agent", "FashionForge-SmokeJourney/1.0")
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                data = bytes(body)
            else:
                data = json.dumps(body).encode("utf-8")
                hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def check(self, name: str, fn) -> object:
        started = time.monotonic()
        try:
            detail = fn()
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            self.checks.append({"name": name, "ok": True, "ms": elapsed_ms, "detail": detail if isinstance(detail, (str, int, float, dict, list)) else "ok"})
            return detail
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            self.checks.append({"name": name, "ok": False, "ms": elapsed_ms, "error": f"{type(exc).__name__}: {exc}"})
            return None

    def expect_status(self, method: str, url: str, expected: int | tuple[int, ...], body: object = None, headers: dict | None = None):
        status, resp_headers, data = self._request(method, url, body, headers)
        allowed = (expected,) if isinstance(expected, int) else expected
        if status not in allowed:
            raise AssertionError(f"{method} {url} -> {status} (expected {allowed}): {data[:240]!r}")
        return resp_headers, data

    def get_json(self, path: str):
        _, data = self.expect_status("GET", self.api + path, 200)
        return json.loads(data.decode("utf-8"))

    def send_json(self, method: str, path: str, payload: object, expected: int | tuple[int, ...] = (200, 201)):
        _, data = self.expect_status(method, self.api + path, expected, body=payload)
        return json.loads(data.decode("utf-8"))

    def multipart_post(self, path: str, field: str, filename: str, content: bytes, content_type: str):
        boundary = "----FFSmokeBoundary" + uuid.uuid4().hex
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
        hdrs = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        return self.expect_status("POST", self.api + path, (200, 201), body=head + content + tail, headers=hdrs)

    def run(self) -> dict:
        tag = uuid.uuid4().hex[:8]

        def c_shell():
            hdrs, html = self.expect_status("GET", self.base + "/", 200)
            text = html.decode("utf-8")
            assert "static/js/app.js" in text and "static/css/studio.css" in text, "index.html missing relative static tags"
            assert "no-store" in hdrs.get("Cache-Control", hdrs.get("cache-control", "")), "missing no-store cache header"
            self.expect_status("GET", self.base + "/static/js/app.js", 200)
            self.expect_status("GET", self.base + "/static/js/three-lite.js", 200)
            self.expect_status("GET", self.base + "/static/css/studio.css", 200)
            return "HTML shell + JS/CSS static assets 200 (relative paths)"

        def c_health():
            h = self.get_json("/health")
            assert h["status"] == "ok" and h["image_service"]["available"] is False
            assert h["counts"]["fabrics"] == 19
            m = self.get_json("/modules")
            assert len(m["modules"]) == 7 and m["image_service"]["available"] is False
            d = self.get_json("/dashboard")
            assert "counts" in d and "by_status" in d and isinstance(d["collections"], list)
            return h["counts"]

        self.check("shell_and_static_assets", c_shell)
        self.check("health_modules_dashboard", c_health)

        def c_projects():
            p = self.send_json("POST", "/projects", {"name": f"Smoke Project {tag}", "season": "SS27", "description": "smoke"})
            pid = p["id"]
            self.cleanup.append(("DELETE", f"/projects/{pid}"))
            got = self.get_json(f"/projects/{pid}")
            assert got["name"] == f"Smoke Project {tag}" and "designs" in got
            up = self.send_json("PUT", f"/projects/{pid}", {"description": "updated by smoke"})
            assert up["description"] == "updated by smoke"
            st, _, _ = self._request("POST", self.api + "/projects", {"name": ""})
            assert st == 400
            return pid

        def c_collections():
            col = self.send_json("POST", "/collections", {"name": f"Smoke Collection {tag}", "season": "SS27", "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"]})
            cid = col["id"]
            self.cleanup.append(("DELETE", f"/collections/{cid}"))
            s = self.get_json(f"/collections/{cid}/summary")
            assert "lineup" in s and "categories" in s and isinstance(s["fabrics"], list)
            lst = self.get_json("/collections")
            assert isinstance(lst, list)
            return cid

        proj_res = self.check("projects_crud_and_validation", c_projects)
        col_res = self.check("collections_crud_and_summary", c_collections)
        pid = proj_res if isinstance(proj_res, int) else None
        cid = col_res if isinstance(col_res, int) else None

        did_holder = {}

        def c_designs():
            d = self.send_json("POST", "/designs", {
                "name": f"Smoke Trench {tag}", "category": "outerwear", "garment_type": "belted cotton trench coat",
                "fabric_id": "cotton-gabardine", "color_palette": ["#c9b48f", "#3b2f2a", "#8c1d2f"],
                "project_id": pid, "collection_id": cid,
            })
            did = d["id"]
            did_holder["did"] = did
            self.cleanup.append(("DELETE", f"/designs/{did}"))
            assert d["vector_doc"] and d["illustrations"]["front"].startswith("<svg")
            assert d["project_id"] == pid and d["collection_id"] == cid

            got = self.get_json(f"/designs/{did}")
            assert got["name"] == f"Smoke Trench {tag}"

            up = self.send_json("PUT", f"/designs/{did}", {"color_palette": ["#1f3a5f", "#f4f1ea", "#d94f3d"]})
            assert up["color_palette"][0] == "#1f3a5f"

            if cid:
                self.send_json("PUT", f"/collections/{cid}", {"assign_design_ids": [did]})
                full_c = self.get_json(f"/collections/{cid}")
                assert any(x["id"] == did for x in full_c["designs"])

            dup = self.send_json("POST", f"/designs/{did}/duplicate", {"name": f"Smoke Variation {tag}"})
            self.cleanup.append(("DELETE", f"/designs/{dup['id']}"))
            assert dup["source"] == "variation"

            cmp_res = self.send_json("POST", "/designs/compare", {"ids": [did, dup["id"]]})
            assert len(cmp_res["rows"]) >= 10
            st, _, _ = self._request("POST", self.api + "/designs/compare", {"ids": [did]})
            assert st == 400

            fc = self.send_json("POST", "/designs/from-concept", {
                "concept": {"concept_name": "Concept Smoke", "spec": {"category": "skirts", "garment_type": "wrap skirt", "color_palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"]}},
                "overrides": {"name": f"From Concept {tag}"},
            })
            self.cleanup.append(("DELETE", f"/designs/{fc['id']}"))
            assert fc["source"] == "generator" and fc["name"] == f"From Concept {tag}"

            lst = self.get_json("/designs")
            assert isinstance(lst, list) and len(lst) >= 1
            brief = self.get_json("/designs?brief=1")
            assert "vector_doc" not in brief[0]
            st, _, _ = self._request("GET", self.api + "/designs/999999999")
            assert st == 404
            return did

        self.check("designs_crud_duplicate_compare_from_concept", c_designs)

        def c_vector_and_generate():
            vf = self.send_json("POST", "/vector/from-spec", {"spec": {"category": "jackets", "garment_type": "cropped jacket"}})
            assert "vector_doc" in vf and vf["illustrations"]["front"].startswith("<svg")
            vr = self.send_json("POST", "/vector/render", {"vector_doc": vf["vector_doc"]})
            assert "svg" in vr and "front" in vr["illustrations"]

            gen = self.send_json("POST", "/generate", {"prompt": "structured wool blazer with peak lapels and oxblood silk lining", "count": 2, "save": False})
            assert len(gen["concepts"]) == 2
            assert gen["image_service"]["available"] is False
            c0 = gen["concepts"][0]
            assert 4 <= len(c0["colorways"]) <= 6 and 3 <= len(c0["fabric_suggestions"]) <= 5
            assert "<svg" in c0["outfit_svg"]
            st, _, _ = self._request("POST", self.api + "/generate", {"prompt": "", "garment_type": ""})
            assert st == 400

            cw = self.send_json("POST", "/colorways", {"base_colors": ["#8c1d2f", "#c9b48f", "#3b2f2a"], "count": 4, "harmony": "triadic"})
            assert len(cw["colorways"]) == 4
            return "vector + generator + colorways OK"

        self.check("vector_and_generator_and_colorways", c_vector_and_generate)

        def c_fabrics():
            fl = self.get_json("/fabrics")
            assert fl["total"] == 19 and "disclaimer" in fl
            one = self.get_json("/fabrics/cotton-gabardine")
            assert one["supplier_verified"] is False and one["swatch_svg"].startswith("<svg")
            rec = self.send_json("POST", "/fabrics/recommend", {"garment_type": "silk slip dress", "category": "dresses", "silhouette": "fluid"})
            assert len(rec["recommendations"]) == 5
            comp = self.send_json("POST", "/fabrics/compatibility", {"fabric_id": "cotton-gabardine", "garment_type": "trench coat", "category": "outerwear"})
            assert comp["verdict"] in ("excellent", "good", "use-with-care", "poor")
            st, _, _ = self._request("GET", self.api + "/fabrics/unknown")
            assert st == 404
            return "fabrics library/recommend/compatibility OK"

        self.check("fabrics_library_recommend_compatibility", c_fabrics)

        def c_patterns():
            blocks = self.get_json("/patterns/blocks")
            assert len(blocks["blocks"]) == 6 and len(blocks["measurement_fields"]) == 18
            pat = self.send_json("POST", "/patterns/generate", {"block": "dress_bodice_skirt", "ease_profile": "relaxed", "sleeve_length_factor": 0.7})
            assert pat["pieces"] and pat["sheet_width_cm"] >= 150 and pat["svg"].startswith("<svg")
            hdrs, pdf = self.expect_status("POST", self.api + "/patterns/export", 200, body={"pattern": pat, "format": "pdf"})
            assert pdf.startswith(b"%PDF-1.4") and b"%%EOF" in pdf[-32:]
            assert "application/pdf" in hdrs.get("Content-Type", hdrs.get("content-type", ""))
            hdrs2, svg = self.expect_status("POST", self.api + "/patterns/export", 200, body={"pattern": pat, "format": "svg"})
            assert b"<svg" in svg and "image/svg+xml" in hdrs2.get("Content-Type", hdrs2.get("content-type", ""))
            return f"{len(pat['pieces'])} pieces; pattern PDF {len(pdf)} bytes OK"

        self.check("patterns_generate_and_pdf_svg_export", c_patterns)

        asset_holder = {}

        def post_raw_multipart(filename, content, ctype):
            boundary = "----FFSmokeBoundary" + uuid.uuid4().hex
            body = (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n".encode()
                + content + f"\r\n--{boundary}--\r\n".encode()
            )
            return self._request("POST", self.api + "/assets/upload", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})

        def c_assets_clean():
            a = json.loads(self.multipart_post("/assets/upload", "file", "smoke.png", PNG_1PX, "image/png")[1].decode("utf-8"))
            aid = a["id"]
            asset_holder["aid"] = aid
            asset_holder["filename"] = a["filename"]
            assert a["url"] == f"api/assets/{aid}/file"
            hdrs, content = self.expect_status("GET", f"{self.base}/{a['url']}", 200)
            assert content == PNG_1PX and hdrs.get("X-Content-Type-Options", hdrs.get("x-content-type-options")) == "nosniff"

            st, _, resp = post_raw_multipart("bad.svg", b"<svg><script>alert(1)</script></svg>", "image/svg+xml")
            assert st == 400 and b"SVG uploads disabled for security" in resp
            st2, _, _ = post_raw_multipart("fake.png", b"<svg/>", "image/png")
            assert st2 == 400

            ar = self.send_json("POST", "/assets/analyze-reference", {"asset_id": aid, "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"]})
            assert ar["palette"] and ar["fabric_pairings"] and "harmony_note" in ar
            return aid

        self.check("asset_upload_magic_bytes_headers_analysis", c_assets_clean)
        aid = asset_holder.get("aid")

        def c_moodboards():
            items = [{"kind": "swatch", "x": 20, "y": 20, "w": 90, "h": 90, "color": "#8c1d2f"}]
            if aid:
                items.append({"kind": "image", "x": 130, "y": 20, "w": 200, "h": 200, "src": f"api/assets/{aid}/file"})
            b = self.send_json("POST", "/moodboards", {"name": f"Smoke Board {tag}", "palette": ["#8c1d2f", "#c9b48f", "#3b2f2a"], "items": items})
            bid = b["id"]
            self.cleanup.append(("DELETE", f"/moodboards/{bid}"))
            up = self.send_json("PUT", f"/moodboards/{bid}", {"theme": "Smoke Theme", "items": items})
            assert up["theme"] == "Smoke Theme" and up["item_count"] == len(items)

            for bad_src in ("blob:http://x/1", "https://external.example/x.png", "javascript:alert(1)"):
                st, _, _ = self._request("POST", self.api + "/moodboards", {
                    "name": "Bad", "items": [{"kind": "image", "x": 0, "y": 0, "w": 100, "h": 100, "src": bad_src}],
                })
                assert st == 400, f"src {bad_src} should be 400, got {st}"

            auto = self.send_json("POST", "/moodboards/auto-compose", {"moodboard_name": f"Smoke Auto {tag}", "aesthetic": "Luxury", "save": True, "reference_asset_ids": [aid] if aid else []})
            aid_board = auto["id"]
            self.cleanup.append(("DELETE", f"/moodboards/{aid_board}"))
            assert isinstance(aid_board, int) and auto["styling_notes"] and auto["item_count"] >= 12

            unsaved = self.send_json("POST", "/moodboards/auto-compose", {"moodboard_name": "Unsaved", "save": False})
            assert unsaved["id"] is None

            hdrs, pdf = self.expect_status("GET", self.api + f"/export/moodboards/{aid_board}/moodboard.pdf", 200)
            assert pdf.startswith(b"%PDF-1.4") and b"%%EOF" in pdf[-32:]
            return f"boards CRUD + security + auto-compose + PDF ({len(pdf)} B) OK"

        self.check("moodboards_security_auto_compose_pdf", c_moodboards)

        def c_styling():
            o = self.send_json("POST", "/styling/outfits", {"aesthetic": "Streetwear", "occasion": "weekend", "count": 3, "base_palette": ["#2d3a2e", "#1f2328", "#b8a17e"]})
            assert len(o["outfits"]) == 3 and "<svg" in o["outfits"][0]["outfit_svg"]
            cr = self.send_json("POST", "/styling/croquis", {"pose": "contrapposto", "top_color": "#8c1d2f"})
            assert "<svg" in cr["svg"] and cr["pose"] == "contrapposto"
            return "styling outfits + croquis OK"

        self.check("styling_outfits_and_croquis", c_styling)

        def c_techpack_and_exports():
            did = did_holder.get("did")
            if did is None:
                designs = self.get_json("/designs")
                if not designs:
                    raise AssertionError("no designs available for techpack smoke")
                did = designs[0]["id"]
            tp = self.get_json(f"/designs/{did}/techpack")
            assert tp["design_id"] == did and all(v is None for k, v in tp["costing"].items() if k.endswith("_per_unit"))
            assert all(b["supplier_verified"] is False for b in tp["materials_bom"])

            tp_up = self.send_json("PUT", f"/designs/{did}/techpack", {"costing": {"fabric_cost_per_unit": 12.75}, "version": "0.2-smoke"})
            assert tp_up["costing"]["fabric_cost_per_unit"] == 12.75
            tp_reg = self.send_json("POST", f"/designs/{did}/techpack/regenerate", {"preserve_notes": True})
            assert tp_reg["costing"]["fabric_cost_per_unit"] == 12.75

            for name in ("brief.pdf", "techpack.pdf", "spec.json", "spec.md", "bom.csv", "measurements.csv", "pattern.svg", "techpack.zip"):
                hdrs, content = self.expect_status("GET", self.api + f"/export/designs/{did}/{name}", 200)
                cd = hdrs.get("Content-Disposition", hdrs.get("content-disposition", ""))
                assert "attachment" in cd, f"{name} missing attachment header"
                if name.endswith(".pdf"):
                    assert content.startswith(b"%PDF-1.4") and b"%%EOF" in content[-32:]
                if name == "techpack.zip":
                    with zipfile.ZipFile(io.BytesIO(content)) as zf:
                        required = {"README.txt", "design-brief.pdf", "techpack.pdf", "spec.json", "spec.md", "bom.csv", "measurements.csv", "pattern.svg", "front.svg", "back.svg", "side.svg"}
                        assert required <= set(zf.namelist()), "ZIP missing required members"

            if cid:
                for suffix in ("summary.pdf", "summary.md"):
                    hdrs, content = self.expect_status("GET", self.api + f"/export/collections/{cid}/{suffix}", 200)
                    if suffix.endswith(".pdf"):
                        assert content.startswith(b"%PDF-1.4")
                    else:
                        assert len(content) > 50
            return "tech pack costing null/preserve + all exports OK"

        self.check("techpack_costing_and_all_exports", c_techpack_and_exports)

        def c_assistant():
            did = did_holder.get("did")
            r = self.send_json("POST", "/assistant/chat", {"message": "Where can I export the tech pack PDF and what fabric do you recommend?", "design_id": did, "session_id": "smoke-session"})
            assert r["reply"] and len(r["suggestions"]) >= 3 and r["used_llm"] is False
            r2 = self.send_json("POST", "/assistant/chat", {"message": "Generate a photorealistic runway photo", "design_id": did, "session_id": "smoke-session"})
            assert "image-generation service is configured" in r2["reply"]
            h = self.get_json("/assistant/history?session_id=smoke-session")
            assert len(h["messages"]) >= 4
            cl = self.send_json("DELETE", "/assistant/history?session_id=smoke-session", None)
            assert cl == {"cleared": "smoke-session"}
            return r["engine"]

        self.check("assistant_chat_honesty_and_history", c_assistant)

        # Cleanup created resources (best-effort, reported separately)
        cleanup_errors = []
        for method, path in reversed(self.cleanup):
            st, _, body = self._request(method, self.api + path)
            if st not in (200, 404):
                cleanup_errors.append(f"{method} {path} -> {st}")
        if asset_holder.get("aid"):
            st_a, _, _ = self._request("DELETE", self.api + f"/assets/{asset_holder['aid']}")
            if st_a not in (200, 404):
                cleanup_errors.append(f"DELETE /assets/{asset_holder['aid']} -> {st_a}")
        if cleanup_errors:
            self.checks.append({"name": "cleanup_created_records", "ok": False, "error": "; ".join(cleanup_errors)})
        else:
            self.checks.append({"name": "cleanup_created_records", "ok": True, "detail": f"{len(self.cleanup)} records cleaned"})

        ok = all(c["ok"] for c in self.checks)
        return {"ok": ok, "checks": self.checks}


def main() -> None:
    parser = argparse.ArgumentParser(description="FashionForge AI live HTTP smoke journey")
    parser.add_argument("--base-url", default="http://127.0.0.1:8781", help="Server base URL (default http://127.0.0.1:8781)")
    parser.add_argument("--prefix", default="", help="Optional mount prefix such as /forge (default '')")
    args = parser.parse_args()
    runner = SmokeRunner(args.base_url, args.prefix)
    summary = runner.run()
    print(json.dumps(summary, indent=2))
    sys.exit(0 if summary["ok"] else 1)


if __name__ == "__main__":
    main()
