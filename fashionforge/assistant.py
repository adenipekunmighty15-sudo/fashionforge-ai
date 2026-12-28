"""FashionForge Studio Assistant.

Routing order (never fabricates LLM availability):
1. Optional `llm_callback` bridge supplied by host (Sentinel `service.ai_chat`).
2. Optional local llama.cpp HTTP server on `127.0.0.1:9931` (0.5s probe, cached 15s,
   disabled entirely when env FASHIONFORGE_USE_LOCAL_LLAMA == "0").
3. Deterministic `local-fashion-rules-v1` domain rules engine (always offline).

User and assistant messages are persisted per session in SQLite.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any, Callable

from .color_utils import generate_harmonies, palette_contrast_note, palette_lightness_note, color_temperature_note
from .config import APP_NAME, APP_VERSION, DEFAULT_PALETTE
from .fabric_library import all_fabrics, get_fabric, recommend_fabrics
from .generator import image_service_status
from .styling_engine import outfits as build_outfits

ENGINE_NAME = "local-fashion-rules-v1"
ENGINE_MODEL = "deterministic-fashion-rules (local, offline)"

# Cached probe for local llama.cpp server: {ts: float, ok: bool, model: str|None}
_LLAMA_CACHE: dict[str, Any] = {"ts": 0.0, "ok": False, "model": None}


def probe_local_llama(force: bool = False) -> dict[str, Any]:
    """Probe 127.0.0.1:9931 /v1/models with a 0.5s timeout, cached for 15 seconds."""
    now = time.time()
    if not force and (now - float(_LLAMA_CACHE.get("ts", 0.0))) < 15.0:
        return {"available": bool(_LLAMA_CACHE.get("ok")), "model": _LLAMA_CACHE.get("model")}
    ok, model_id = False, None
    try:
        req = urllib.request.Request("http://127.0.0.1:9931/v1/models", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=0.5) as resp:
            raw = resp.read(256 * 1024)
            data = json.loads(raw.decode("utf-8", errors="replace"))
            models = data.get("data") if isinstance(data, dict) else None
            if isinstance(models, list) and models:
                ok = True
                m0 = models[0]
                model_id = str(m0.get("id") or m0.get("model") or "local-gguf") if isinstance(m0, dict) else "local-gguf"
    except Exception:
        ok, model_id = False, None
    _LLAMA_CACHE.update({"ts": now, "ok": ok, "model": model_id})
    return {"available": ok, "model": model_id}


def any_llm_available(llm_callback: Callable | None = None) -> tuple[bool, str]:
    if llm_callback is not None:
        return True, "Sentinel AI bridge (hybrid router via llm_callback)"
    if os.environ.get("FASHIONFORGE_USE_LOCAL_LLAMA", "1") != "0":
        p = probe_local_llama()
        if p["available"]:
            return True, f"Local llama.cpp at 127.0.0.1:9931 ({p.get('model') or 'GGUF model'})"
    return False, "Deterministic local fashion rules (no LLM server connected)"


def _compact_design(d: dict[str, Any] | None) -> dict[str, Any] | None:
    if not d:
        return None
    return {
        "id": d.get("id"), "name": d.get("name"), "category": d.get("category"),
        "garment_type": d.get("garment_type"), "status": d.get("status"),
        "silhouette": d.get("silhouette"), "neckline": d.get("neckline"),
        "sleeve_design": d.get("sleeve_design"), "length": d.get("length"),
        "fabric_name": d.get("fabric_name"), "color_palette": d.get("color_palette"),
        "pattern_direction": d.get("pattern_direction"),
        "decorative_details": (d.get("decorative_details") or [])[:8],
        "occasion": d.get("occasion"), "season": d.get("season"),
        "measurements": d.get("measurements") or {},
    }


class Assistant:
    def __init__(self, store: Any, llm_callback: Callable | None = None) -> None:
        self.store = store
        self.llm_callback = llm_callback

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def chat(self, body: dict[str, Any]) -> dict[str, Any]:
        msg = str((body or {}).get("message") or "").strip()
        if not (1 <= len(msg) <= 6000):
            raise ValueError("message is required and must be 1..6000 characters")
        session_id = str(body.get("session_id") or "studio-main").strip()[:80] or "studio-main"
        session_id = re.sub(r"[^A-Za-z0-9_.\-]", "_", session_id) or "studio-main"

        design_id = body.get("design_id")
        collection_id = body.get("collection_id")
        design = None
        if design_id not in (None, ""):
            try:
                design = self.store.get_design(int(design_id))
            except Exception:
                raise KeyError(f"Design {design_id} not found")

        coll_designs: list[dict[str, Any]] = []
        coll_name = ""
        if collection_id not in (None, ""):
            try:
                c = self.store.get_collection(int(collection_id))
                coll_designs = c.get("designs") or []
                coll_name = c.get("name") or ""
            except Exception:
                raise KeyError(f"Collection {collection_id} not found")
        elif design and design.get("collection_id"):
            try:
                c = self.store.get_collection(int(design["collection_id"]))
                coll_designs = c.get("designs") or []
                coll_name = c.get("name") or ""
            except Exception:
                pass

        history = self.store.history(session_id, limit=50)
        self.store.add_message(session_id, "user", msg, engine="user", model="")

        system_prompt = self._system_prompt(design, coll_designs, coll_name, body)
        llm_messages = [
            {"role": h["role"], "content": h["content"]}
            for h in history[-6:]
            if h.get("role") in ("user", "assistant") and h.get("content")
        ]
        llm_messages.append({"role": "user", "content": msg})

        reply = ""
        engine = ENGINE_NAME
        model = ENGINE_MODEL
        used_llm = False
        fallback_reason: str | None = None

        # 1) Host llm_callback bridge
        if self.llm_callback is not None:
            try:
                cb_result = self.llm_callback(llm_messages, system=system_prompt)
                content = ""
                model_name = ""
                if isinstance(cb_result, str):
                    content = cb_result.strip()
                elif isinstance(cb_result, dict):
                    content = str(cb_result.get("content") or cb_result.get("reply") or "").strip()
                    model_name = str(cb_result.get("model") or cb_result.get("provider") or "bridge-llm")
                else:
                    content = str(cb_result or "").strip()
                if content:
                    reply = content
                    engine = "llm-bridge"
                    model = model_name or "host-llm-router"
                    used_llm = True
                else:
                    fallback_reason = "Host llm_callback returned an empty response."
            except Exception as exc:
                fallback_reason = f"Host llm_callback failed ({type(exc).__name__}); used local fallback."

        # 2) Local llama.cpp server on 127.0.0.1:9931 (CPU-friendly, strictly localhost)
        if not reply and os.environ.get("FASHIONFORGE_USE_LOCAL_LLAMA", "1") != "0":
            p = probe_local_llama()
            if p["available"]:
                try:
                    payload = json.dumps({
                        "model": p.get("model") or "local-gguf",
                        "messages": [{"role": "system", "content": system_prompt}] + llm_messages,
                        "temperature": 0.55,
                        "max_tokens": 650,
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        "http://127.0.0.1:9931/v1/chat/completions",
                        data=payload,
                        headers={"Content-Type": "application/json", "Accept": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=30.0) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    choices = data.get("choices") or []
                    content = str(((choices[0] or {}).get("message") or {}).get("content") or "").strip() if choices else ""
                    if content:
                        reply = content
                        engine = "llama.cpp"
                        model = str(data.get("model") or p.get("model") or "local-gguf")
                        used_llm = True
                    else:
                        fallback_reason = fallback_reason or "Local llama.cpp returned an empty completion."
                except Exception as exc:
                    fallback_reason = f"Local llama.cpp call failed ({type(exc).__name__}); used deterministic fallback."
            elif fallback_reason is None:
                fallback_reason = "No host LLM bridge is connected and no local llama.cpp server with a loaded GGUF model is reachable at 127.0.0.1:9931."

        related_fabrics = self._related_fabrics(msg, design)

        if not reply:
            reply = self._rules_reply(msg, design, coll_designs, coll_name, body)

        suggestions = self._suggestions(msg, design)
        referenced_design = {"id": design["id"], "name": design["name"]} if design else None

        self.store.add_message(session_id, "assistant", reply, engine=engine, model=model)

        return {
            "reply": reply,
            "engine": engine,
            "model": model,
            "used_llm": used_llm,
            "fallback_reason": fallback_reason if not used_llm else None,
            "suggestions": suggestions[:5],
            "related_fabrics": related_fabrics[:4],
            "referenced_design": referenced_design,
            "session_id": session_id,
        }

    def history(self, session_id: str = "studio-main") -> dict[str, Any]:
        sid = str(session_id or "studio-main")[:80] or "studio-main"
        return {"messages": self.store.history(sid, limit=50)}

    def clear_history(self, session_id: str = "studio-main") -> dict[str, Any]:
        sid = str(session_id or "studio-main")[:80] or "studio-main"
        self.store.clear_history(sid)
        return {"cleared": sid}

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _system_prompt(self, design: dict | None, coll_designs: list, coll_name: str, body: dict) -> str:
        ctx: dict[str, Any] = {
            "app": APP_NAME,
            "active_design": _compact_design(design),
            "collection": {
                "name": coll_name or None,
                "design_count": len(coll_designs),
                "designs": [
                    {"id": d.get("id"), "name": d.get("name"), "category": d.get("category"), "color_palette": d.get("color_palette")}
                    for d in coll_designs[:12]
                ],
            } if coll_designs else None,
            "image_generation_service": image_service_status(),
        }
        return (
            f"You are the {APP_NAME} atelier assistant, an expert fashion designer, textile advisor and technical designer. "
            "Give concise, concrete, professional fashion guidance (silhouette, textile behavior, seams, construction, color harmony, capsule planning). "
            "Never invent supplier quotes, prices, fabric certifications or market statistics — costing fields must come only from real user quotes. "
            "Never claim to generate photorealistic images: image-generation services are NOT configured, and all flats are parametric editable vector illustrations. "
            "Label patterns, measurements and patterns specs as unverified planning templates that need a toile and professional pattern maker. "
            "Context JSON: " + json.dumps(ctx, ensure_ascii=False)
        )

    def _related_fabrics(self, msg: str, design: dict | None) -> list[dict[str, Any]]:
        low = msg.lower()
        # Prefer exact fabric mentions
        chosen: list[dict[str, Any]] = []
        for f in all_fabrics():
            name_words = [w.lower() for w in f["name"].split() if len(w) >= 4]
            if any(w in low for w in name_words):
                chosen.append(f)
        if len(chosen) >= 3:
            return chosen[:4]
        q = {
            "garment_type": design.get("garment_type") if design else msg[:120],
            "category": design.get("category") if design else None,
            "silhouette": design.get("silhouette") if design else None,
            "occasion": design.get("occasion") if design else None,
            "prompt": msg,
        }
        rec = recommend_fabrics(q, limit=5).get("recommendations", [])
        out = list(chosen)
        seen_ids = {f["id"] for f in out}
        for r in rec:
            f = r.get("fabric") or {}
            if f and f.get("id") not in seen_ids:
                seen_ids.add(f["id"])
                out.append(f)
            if len(out) >= 4:
                break
        return out

    def _suggestions(self, msg: str, design: dict | None) -> list[str]:
        low = msg.lower()
        pool = [
            "Recommend a fabric for this silhouette",
            "Build a colorway harmony from the current palette",
            "How do I adjust fit and waist ease on a toile?",
            "Show tech pack export links",
            "Write an editorial description for this design",
            "Create a capsule lineup for this collection",
        ]
        if "fabric" not in low:
            pool.insert(0, "What fabric weight and drape suit this design?")
        if design:
            return pool[:5]
        return [
            "Explain how FashionForge creates vector technical flats",
            "Show me a colorway palette idea in oxblood and camel",
            "How do I draft a tech pack and export BOM CSV?",
            "What fabrics work for a structured trench coat?",
            "Plan a 12-look SS27 capsule collection",
        ]

    def _rules_reply(self, msg: str, d: dict[str, Any] | None, coll_designs: list[dict[str, Any]], coll_name: str, body: dict[str, Any]) -> str:
        low = msg.lower()

        # 1) Image generation request -> honest answer
        if any(k in low for k in ("render photo", "photorealistic", "photoreal", "generate image", "create image", "runway photo", "realistic photo", "generate a photo", "ai image", "make an image", "generate picture", "photo render")):
            flats = ""
            if d:
                flats = f" Your active design **{d['name']}** already has editable front/back/side vector flats — open **2D Vector Studio** to tweak seams, proportions and colors, or download `api/export/designs/{d['id']}/brief.pdf`."
            return (
                "I cannot generate photorealistic runway photographs here: **no authorized image-generation service is configured** "
                f"in this local FashionForge workspace (`image_service.available: false`).{flats}\n\n"
                "What I *can* produce locally with full honesty:\n"
                "- **Parametric 2D vector technical flats** (front/back/side, layered and editable in Vector Studio).\n"
                "- **Full outfit croquis illustrations** on 9-head stylized figures (Moodboard Studio → Styling).\n"
                "- **Art-directed moodboards** combining fabric swatches, palette strips, croquis and sketches (Moodboard Studio → Auto-Compose).\n"
                "- **Parametric 3D garment previews** (Studio 3D — geometric/mannequin preview, explicitly not physics cloth simulation).\n\n"
                "If you want photoreal imagery later, connect an authorized image model/API outside this MVP; nothing is simulated or passed off as a photo here."
            )

        # 2) Tech pack / docs / measurement / costing
        if any(k in low for k in ("tech pack", "techpack", "tech-pack", "tech pack", "bom", "bill of materials", "costing", "cost", "price", "measurement spec", "grading", "graded", "export", "pdf", "documentation", "download spec")):
            if d:
                base = f"api/export/designs/{d['id']}/"
                return (
                    f"Here is the technical documentation for **{d['name']}** (also available in the **Tech Docs** tab after selecting this design):\n\n"
                    f"- Design brief PDF (vector flats + specs): `{base}brief.pdf`\n"
                    f"- Full tech pack PDF (BOM, XS–XXL graded spec, seams, QC): `{base}techpack.pdf`\n"
                    f"- Structured JSON: `{base}spec.json` · Markdown: `{base}spec.md`\n"
                    f"- BOM CSV: `{base}bom.csv` · Graded measurements CSV: `{base}measurements.csv`\n"
                    f"- Pattern template SVG: `{base}pattern.svg` · Complete bundle: `{base}techpack.zip`\n\n"
                    "**Key fields in the Tech Docs editor:**\n"
                    "1. *Design Brief* — narrative, target audience, garment description, technical & production notes.\n"
                    "2. *Bill of Materials* — component, material, specification, placement, estimated qty, unit. Every row has `supplier_verified: false` until you confirm mill certificates.\n"
                    "3. *Measurement Spec (XS–XXL)* — Points of Measure (POM) in cm with base size M, tolerances and planning grade steps.\n"
                    "4. *Construction & Seams* — numbered sequence plus stitch type (e.g. 301 lockstitch), seam class and SPI.\n"
                    "5. *Care, Labels & QC* — unverified care guidance (validate with lab tests), label/packaging list and QC checkpoints.\n"
                    "6. *Costing* — fabric, trim and labor cost per unit are **null (empty)** by design. FashionForge never invents prices: enter only actual supplier/workshop quotes.\n\n"
                    f"{d.get('name')} already has a tech pack you can open and edit in **Tech Docs → Measurement Spec / Bill of Materials**."
                )
            return (
                "Tech packs live per design in the **Tech Docs** tab. Select a design (or save one from AI Generator / Collections) to generate its draft tech pack.\n\n"
                "Each tech pack includes:\n"
                "- **Design Brief**: story, silhouette, audience and styling context.\n"
                "- **Bill of Materials**: component, material, spec, placement, estimated quantity/unit — marked `supplier_verified: false`.\n"
                "- **Measurement Spec (XS–XXL)**: POM rows in cm, base size M, tolerances, graded columns and a Regrade helper.\n"
                "- **Construction & Seams**: step sequence and stitch/SPI schedule.\n"
                "- **Costing**: fabric, trim and labor cost fields left **null** until you type real supplier quotes (never pre-filled with invented numbers).\n"
                "- **Exports**: `brief.pdf`, `techpack.pdf`, `spec.json`, `spec.md`, `bom.csv`, `measurements.csv`, `pattern.svg` and `techpack.zip` (available at `api/export/designs/{id}/...`).\n\n"
                "Tell me which saved design (name or ID) you are working on and I can give exact export URLs."
            )

        # 3) Collection / capsule / season planning (uses REAL DB designs)
        if any(k in low for k in ("collection", "capsule", "season", "lineup", "line plan", "assortment", "range plan")):
            source_list = coll_designs if coll_designs else self.store.list_designs({"sort": "name"})
            scope_label = f"collection **{coll_name}**" if coll_designs and coll_name else ("the studio" if source_list else "your current (empty) studio database")
            by_cat: dict[str, int] = {}
            for x in source_list:
                c = x.get("category") or "uncategorized"
                by_cat[c] = by_cat.get(c, 0) + 1
            lines = [
                f"**Capsule & Collection Planning — {scope_label}**",
                "",
                f"Right now there are **{len(source_list)} saved design(s)** in {scope_label}" + (f": {', '.join(f'{k} ({v})' for k, v in sorted(by_cat.items()))}." if by_cat else "."),
            ]
            if source_list:
                sample_names = [x.get("name", "") for x in source_list[:8]]
                lines.append(f"Existing pieces you can build around: {', '.join(sample_names)}.")
            lines += [
                "",
                "**Recommended 12-look capsule architecture (studio planning heuristic, not market demand research):**",
                "- **4 core tailored anchors** (~33%): jacket/blazer or structured coat, 2 trouser silhouettes, 1 skirt — in neutral grounds (camel, charcoal, espresso).",
                "- **4 fluid bridge pieces** (~33%): blouses, slip or wrap dresses, soft knit tops — sharing 2 core colors and 1 accent.",
                "- **2 statement / cultural heritage pieces** (~17%): embroidery, woven jacquard or dramatic silhouette in your hero hue (e.g. oxblood #8c1d2f).",
                "- **2 outerwear / layering toppers** (~17%): trench or overshirt that pulls every look together.",
                "",
                "**Palette architecture:** 60% base neutral / 30% secondary tone / 10% accent; run **Collections → Generate Moodboard** to art-direct the capsule board with fabric swatches and croquis.",
            ]
            return "\n".join(lines)

        # 4) Color / palette
        if any(k in low for k in ("color", "colour", "palette", "combination", "match", "harmony", "swatch", "hue", "tonal")):
            base = (d.get("color_palette") if d else None) or DEFAULT_PALETTE
            # Detect if user named hex codes in message
            hexes = re.findall(r"#[0-9a-fA-F]{6}\b", msg)
            if hexes:
                base = hexes[:5]
            harmony = "auto"
            for h in ("analogous", "complementary", "triadic", "monochrome", "split_complementary"):
                if h.replace("_", " ") in low or h in low:
                    harmony = h
                    break
            h = generate_harmonies(base, count=4, harmony=harmony)
            lines = ["**Colorway Directions from Your Palette**", ""]
            for cw in (h.get("colorways") or [])[:4]:
                lines.append(f"- **{cw['name']}**: `{'`, `'.join(cw['palette'])}`")
            lines += [
                "",
                f"**Palette science:** {color_temperature_note(base)} {palette_lightness_note(base)}",
                f"{palette_contrast_note(base)}",
                "",
                "Tip: in an outfit, place the highest-contrast pairing at the face (neckline/scarf) or focal seam line; keep large body panels in mid-contrast tones so proportions read long and clean.",
            ]
            return "\n".join(lines)

        # 5) Silhouette / fit / alterations (check before generic fabric so "waist too tight" hits fit)
        if any(k in low for k in ("fit", "tight", "loose", "oversized", "silhouette", "dart", "princess seam", "easing", "waist", "alter", "too big", "too small", "muslin", "toile", "ease", "adjust")):
            fab_hint = f" (fabric: {d['fabric_name']})" if d and d.get("fabric_name") else ""
            m = (d.get("measurements") if d else None) or {}
            bust = m.get("bust", 92)
            waist = m.get("waist", 74)
            return (
                f"**Silhouette, Fit & Alteration Guidance**{fab_hint}\n\n"
                f"1. **Start with a toile/muslin in cheap plain-woven cotton** at your base measurements (current draft bust {bust} cm, waist {waist} cm — unverified template values). Mark center front, bust apex, waistline and hip level with tape.\n"
                "2. **Diagnose drag lines, not just tightness:**\n"
                "   - *Horizontal drag lines across the waist/back* → not enough circumference ease; add 1–2 cm per side seam rather than cutting darts out.\n"
                "   - *Diagonal drag lines from neck/shoulder to bust apex* → bust dart intake or shoulder slope too small; lower apex 1–1.5 cm or rotate dart volume into princess seams.\n"
                "   - *Horizontal hem lifting in front* → back length or shoulder balance too short; slash-and-spread horizontally between shoulder and bust.\n"
                "3. **Adjusting darts & princess seams:** move dart legs symmetrically around the apex, add intake 2:1 at waist darts for fitted silhouettes, and always **true** side seams and waistlines after redrawing so adjoining lengths match exactly.\n"
                "4. **Oversized vs. tailored ease:** for relaxed/oversized looks add volume through a drop-shoulder line or a box pleat on the back yoke rather than simply scaling all body points up (which distorts armhole depth and neckline width).\n"
                "5. **Ease & Pattern Studio:** open **Pattern & 3D → Pattern Studio**, set `ease_profile` to `fitted | standard | relaxed | oversized` and use size presets XS–XXL — then cut a toile and verify with a professional pattern maker before production fabric.\n\n"
                "Honest caveat: parametric patterns here are drafting starting points, never a substitute for physical fitting on a body or dress form."
            )

        # 6) Neckline / sleeve / collar / lapel / trims / pockets / construction details
        if any(k in low for k in ("neckline", "sleeve", "collar", "lapel", "trim", "pocket", "cuff", "button", "zip", "placket", "belt", "hood", "stitch", "hem", "pleat", "seam", "sewing", "how to construct", "how do i sew")):
            target = "neckline"
            for t in ("neckline", "collar", "lapel", "sleeve", "pocket", "cuff", "zip", "placket", "button", "belt", "hood", "pleat", "hem"):
                if t in low:
                    target = t
                    break
            guides = {
                "neckline": (
                    "1. Stay-stitch the neckline within 1.5 mm of the seam allowance before handling to prevent stretching.\n"
                    "2. Interface facings with lightweight fusible woven interfacing (test on a scrap for bubbling/shine).\n"
                    "3. Stitch facing to shell, clip curves every 1–1.5 cm (notch convex curves, V-clip concave curves), grade seam allowances and understitch facing to seam allowance.\n"
                    "4. For cowl or V-necklines: stabilize V points with hand basting, miter cleanly at the V point, and check neckline width against bra-strap position on a fitting toile."
                ),
                "collar": (
                    "1. Interface the under-collar (use hair canvas for tailored wool collars, fusible woven for casual).\n"
                    "2. Pad-stitch or hand-roll the lapel roll line between gorge seam and button break so the collar hugs the neck instead of standing away.\n"
                    "3. Trim collar seam allowances in half at the outer edge, notch the neckline seam, and understitch under-collar.\n"
                    "4. Bag out collar points, baste along roll line and stitch-in-ditch or hand-fell upper collar neckline by hand with silk thread."
                ),
                "lapel": (
                    "1. Mark gorge seam, break point and roll line with chalk; baste canvas interlining along roll line with diagonal pad stitches.\n"
                    "2. Match lapel notches carefully — a 3–4 mm gap between collar and lapel at notch looks intentional; pinched notches look puckered.\n"
                    "3. Topstitch or pick-stitch lapels (3 mm edge for crisp tailored blazers, 8–10 mm for relaxed coats) and press over a tailor's ham on a low-moisture steam setting."
                ),
                "sleeve": (
                    "1. Run two rows of basting stitches 2–6 mm from the raw edge around the sleeve cap between notches.\n"
                    "2. Set in by matching shoulder point notch, underarm seam and front/back balance notches; ease fullness gently with a needle tip rather than pleats (unless design calls for gathered sleeve).\n"
                    "3. Sew armhole seam over your hand (pressing sleeve over a sleeve board after), then add a second overlocked edge or armhole stay tape to stabilize.\n"
                    "4. Check sleeve pitch on a live wearer: arms hanging naturally should show minimal diagonal creasing under the bicep."
                ),
                "pocket": (
                    "1. Reinforce pocket opening placement with fusible interfacing on the reverse side.\n"
                    "2. For patch pockets: mitre corners at 45°, turn and press using a template card, edgestitch 1.5–2 mm and topstitch again at 6–8 mm for utility styles; reinforce opening corners with bar tacks.\n"
                    "3. For welt/flap pockets: mark exact placement, interface opening area, stitch pocket bag cleanly and check flap width symmetry left-to-right before felling inner bag by hand."
                ),
            }
            detail = guides.get(target, guides.get("neckline") if target in ("cuff", "placket") else guides["pocket"] if target == "button" else (
                "1. Follow notch marks precisely and baste closures before permanent stitching so zip teeth or belt tabs align across left/right fronts.\n"
                "2. Use 301 lockstitch (10–12 SPI) for construction seams and 4-thread overlock (504) or French seams for clean interior finishes suited to your fabric.\n"
                "3. Press every seam as you sew (press, don't rub) over a tailor's ham or sleeve roll so 3D curves set cleanly.\n"
                "4. Verify finished measurements against your tech pack POM table after pressing — heat and handling can shift bias edges by 5–10 mm."
            ))
            return (
                f"**Construction Guide: {target.title()}** — specific steps and seam/stitch choices (draft guidance, test on your exact fabric first):\n\n"
                + detail +
                "\n\n**General atelier checkpoints:** seam allowance " + str((d or {}).get("seam_allowance_mm", 10)) + " mm on pattern drafts; match thread weight to fabric (tex 30–40 core-spun polyester is a versatile starting point); never stretch rib knit bindings — let the binding feed slightly tauter than the neckline edge."
            )

        # 7) Fabric advice
        if any(k in low for k in ("fabric", "material", "cotton", "silk", "wool", "linen", "stretch", "drape", "textile", "gabardine", "twill", "satin", "denim", "knit", "jersey", "gsm", "cloth")):
            rec = recommend_fabrics({
                "garment_type": d.get("garment_type") if d else msg,
                "category": d.get("category") if d else None,
                "silhouette": d.get("silhouette") if d else None,
                "season": d.get("season") if d else None,
                "occasion": d.get("occasion") if d else None,
                "prompt": msg,
            }, limit=3)
            lines = [
                "**Textile Pairing Recommendations** (from the 19-fabric educational reference library — general textile knowledge, not verified mill specs):",
                "",
            ]
            for r in rec.get("recommendations", []):
                f = r.get("fabric") or {}
                reasons = "; ".join(r.get("reasons") or [])[:180]
                cautions = "; ".join(r.get("cautions") or [])[:140]
                lines.append(f"- **{f.get('name')}** — {r.get('score', 0)}/100 match. {f.get('weight_gsm_range', '')}, drape: {f.get('drape', '')}, sheen: {f.get('sheen', '')}. {reasons}.")
                if cautions:
                    lines.append(f"  - *Cautions:* {cautions}.")
                care = f.get("care") or []
                if care:
                    first_care = care[0] if isinstance(care, list) else str(care)
                    lines.append(f"  - *Care reference:* {first_care}")
            if len(lines) == 2:
                for f in all_fabrics()[:3]:
                    lines.append(f"- **{f['name']}** — {f.get('weight_gsm_range', '')}, drape {f.get('drape', '')}: good all-round studio reference.")
            lines += [
                "",
                "**How to choose confidently:** order physical swatches and test (a) crush recovery in your fist, (b) drape over your forearm at 45°, (c) seam puckering on a test strip with your intended stitch density, and (d) light transmission. For the full compatibility checker, open the **Fabric Library** tab.",
            ]
            return "\n".join(lines)

        # 8) Outfit / styling
        if any(k in low for k in ("style", "wear with", "shoe", "accessorize", "accessorise", "look", "outfit", "pair", "styling", "layer")):
            aesthetic = "Luxury"
            if d:
                tags = " ".join(d.get("style_tags") or []).lower() + " " + (d.get("category") or "")
                for cand in ("Streetwear", "Sportswear", "Traditional Fusion", "Bohemian", "Minimalist", "Vintage", "Workwear"):
                    if cand.lower().split()[0] in tags:
                        aesthetic = cand
                        break
            pal = (d.get("color_palette") if d else None) or DEFAULT_PALETTE
            o = build_outfits({
                "aesthetic": aesthetic, "base_palette": pal,
                "occasion": (d.get("occasion") if d else "day to evening"),
                "season": (d.get("season") if d else "SS27"), "count": 2,
            })["outfits"]
            lines = [f"**Styled Outfit Formulas** (built around {('**' + d['name'] + '**') if d else 'an atelier capsule palette'} in a **{aesthetic}** direction):", ""]
            for i, item in enumerate(o):
                it = item["items"]
                lines += [
                    f"**Look {i + 1}: {item['name']}**",
                    f"- Top: {it.get('top')}",
                    f"- Bottom: {it.get('bottom')}",
                    f"- Outerwear: {it.get('outerwear')}",
                    f"- Footwear: {it.get('footwear')}",
                    f"- Accessories: {', '.join(it.get('accessories') or [])}",
                    f"- Color note: {item.get('color_harmony_note', '')[:180]}",
                    "",
                ]
            lines.append("Tip: open **Moodboard Studio → Styling Studio** to render these formulas directly as vector croquis illustrations on your board.")
            return "\n".join(lines)

        # 9) Product description / naming / copy
        if any(k in low for k in ("description", "name", "copy", "caption", "tagline", "story", "marketing", "title", "write a blurb", "product blurb")):
            if d:
                pal = d.get("color_palette") or []
                pal_phrase = "earth and ink tones" if len(pal) < 2 else f"tones anchored by {pal[0].upper()}"
                details = ", ".join(d.get("decorative_details") or []) or "clean, deliberate seaming"
                fabric = d.get("fabric_name") or "fine fabric"
                gt = d.get("garment_type") or d.get("category", "garment")
                name = d.get("name")
                return (
                    f"**Editorial Copy Options for {name}**\n\n"
                    f"**Tagline:** *Sculpted in {d.get('silhouette') or 'clean'} proportion, finished with quiet intention.*\n\n"
                    f"**Long product description (original):**\n"
                    f"{name} reimagines the {gt} as a study in {d.get('silhouette') or 'tailored'} balance and unforced ease. Cut in {fabric}, "
                    f"it is defined by {d.get('neckline') or 'a refined neckline'} and {d.get('sleeve_design') or 'considered sleeves'}, "
                    f"with {details} lending structure without excess. Presented in {pal_phrase}, it moves effortlessly from "
                    f"{d.get('occasion') or 'day to evening'} — a piece designed to be lived in, layered, and kept.\n\n"
                    "**Social caption:**\n"
                    f"{name.split(' ')[0]} — where architecture meets drape. {gt.title()} in {fabric.lower()}. #{d.get('season', 'SS27').replace(' ', '')} #FashionForgeAtelier\n\n"
                    "**Alternative name directions:**\n"
                    "- Keep *" + name + "* for archival continuity, or add a colorway suffix (e.g. *" + name + " — Oxblood*).\n"
                    f"- Lineage naming: *Atelier No. {(d.get('id') or 1):02d} — {str(gt).title()[:32]}*."
                )
            return (
                "To write tailored product copy I use the actual design fields (garment type, fabric, silhouette, neckline, details, palette) — select a design or give me those details.\n\n"
                "Formula I use for honest, non-hyped fashion copy:\n"
                "1. **Lead with silhouette + material** ('A fluid bias-cut dress in lustrous silk charmeuse…') rather than generic superlatives.\n"
                "2. **Name one craft detail** that creates real value (understitched collar, French-seamed interior, hand-felled hem).\n"
                "3. **Give one styling context** (day-to-evening, travel capsule) without inventing sustainability certifications, origin claims or customer numbers.\n\n"
                "Describe your garment in one sentence and I will draft 3 naming directions, a tagline, a 60-word product story and a social caption."
            )

        # 10) Default -> contextual summary
        if d:
            return (
                f"You're working on **{d['name']}** (Design #{d['id']}, status: {d.get('status')}).\n\n"
                f"- **Category / type:** {d.get('category')} — {d.get('garment_type')}\n"
                f"- **Silhouette & lines:** {d.get('silhouette')} · {d.get('neckline')} · {d.get('sleeve_design')} · {d.get('length')}\n"
                f"- **Fabric & palette:** {d.get('fabric_name') or 'unspecified'} · `{'` `'.join(d.get('color_palette') or [])}`\n"
                f"- **Details:** {', '.join(d.get('decorative_details') or []) or 'none listed yet'}\n\n"
                "What would you like to develop next? I can recommend fabrics, suggest colorway harmonies, walk through fit adjustments and sewing construction, write product copy, or give tech pack export links. "
                "You can also say things like *'recommend a lining fabric'*, *'give me 4 analogous colorways'*, or *'export tech pack links'*."
            )
        return (
            "Welcome to the **FashionForge Studio Assistant**.\n\n"
            "I run locally and honestly: when a local LLM (Sentinel bridge or `127.0.0.1:9931` llama.cpp) is connected I use it; right now I am answering with my deterministic fashion knowledge base (`local-fashion-rules-v1`).\n\n"
            "Select a design (click a card in **Collections** or generate one in **AI Generator**) to unlock design-specific advice, or ask me directly about:\n"
            "- **Fabrics:** *'What fabric works for a structured trench coat?'*\n"
            "- **Fit & patterns:** *'How do I adjust a tight waist on a muslin toile?'*\n"
            "- **Color:** *'Give me colorway harmonies for oxblood and camel'*\n"
            "- **Construction:** *'How should I sew and interface a notched lapel?'*\n"
            "- **Tech packs & exports:** *'Show tech pack and CSV export links'*\n"
            "- **Collections & styling:** *'Plan a 12-piece capsule'*, *'Style this look with shoes and accessories'*\n"
            "- **Copy:** *'Write an editorial description for my wrap skirt'*"
        )
