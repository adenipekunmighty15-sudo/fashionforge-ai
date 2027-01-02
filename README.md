# FashionForge AI

[![Live App on Vercel](https://img.shields.io/badge/Live%20App-fashionforge--ai.vercel.app-000000?logo=vercel)](https://fashionforge-ai.vercel.app)

- **🌐 Live App:** https://fashionforge-ai.vercel.app
- **📚 API Docs (Swagger):** https://fashionforge-ai.vercel.app/api/docs
- **💚 Live Health (Supabase Postgres):** https://fashionforge-ai.vercel.app/api/health

FashionForge AI is a fashion design and atelier studio built with **FastAPI + vanilla JS/SVG/3D**. It runs **locally on SQLite** out of the box (offline-first) and can run in the cloud on **Vercel** backed by **Supabase PostgreSQL**.

## Features

- **Design Studio & 2D/3D Preview** — parametric garment specs, vector tech-flats, palette control, and interactive 3D garment preview.
- **Pattern & Vector Studio** — seam allowances, pattern pieces, custom SVG vector documents rendered to illustrations.
- **Collections & Moodboards** — seasonal capsules, moodboards, palette extraction, and curated 19-fabric library.
- **Tech Packs** — structured bill of materials, measurements, construction notes, and cost estimates, auto-generated or edited.
- **Sell & Launch** — channel-specific listing drafts tied to saved designs, retail prices, accurate product descriptions, JSON export, and a real published URL field. Publishing directly to Etsy, Shopify, or Instagram is not simulated; use the seller account and record the resulting URL.
- **Image Reference Analysis & Uploads** — PNG/JPEG/WebP magic-byte validation (SVG uploads disabled for XSS safety); asset bytes stored in the database so they persist on serverless infrastructure.
- **Studio Assistant** — built-in deterministic design assistant, with optional LLM callback integration.

## Run locally (SQLite, no cloud needed)

```bash
pip install -r requirements.txt
python run.py --port 8781
# Open http://127.0.0.1:8781
```

Run the test suite:

```bash
python -m pytest -q
```

## Database backends

`fashionforge.db.Store` supports two backends through the exact same API:

| Mode | Configuration | Storage |
|---|---|---|
| Local SQLite (default) | None (or `FASHIONFORGE_DB=/path/to.db`) | Local file `data/fashionforge.db`, WAL mode |
| Supabase Postgres over HTTPS | `FASHIONFORGE_SUPABASE_URL`, `FASHIONFORGE_SUPABASE_ANON_KEY`, `FASHIONFORGE_DB_TOKEN` | PostgreSQL 17 on Supabase via token-gated `public.fashionforge_sql` RPC |
| Direct PostgreSQL URL (optional) | `FASHIONFORGE_DATABASE_URL` or `DATABASE_URL` (`postgresql://...`, requires `pip install "psycopg[binary]>=3.1"`) | Any direct Postgres connection (TCP 5432, non-pooled) |

### Why token-gated HTTPS RPC?

Supabase's IPv4 transaction pooler (`aws-*.pooler.supabase.com:6543`) only authenticates its built-in `postgres` superuser role — custom least-privilege roles get `ENOTFOUND tenant/user`. Direct `db.<ref>.supabase.co:5432` resolves to IPv6 only, which Vercel serverless functions cannot reach reliably.

To keep production credentials strictly **least-privilege** and reachable from Vercel over IPv4 HTTPS (443):

1. All application tables (`projects`, `collections`, `designs`, `techpacks`, `moodboards`, `assets`, `assistant_messages`) have **Row-Level Security enabled** and **all privileges revoked from `anon` and `authenticated`**. Calling Supabase's normal REST table endpoints with the public anon key returns **HTTP 401**.
2. A single `SECURITY DEFINER` function `public.fashionforge_sql(q text, secret text)` executes SQL only when `secret` matches a value stored in **Supabase Vault** (`vault.decrypted_secrets`, never exposed via SQL/API).
3. The function rejects multi-statement queries and dangerous DDL/admin operations, and only `anon` receives `EXECUTE` (revoked from `PUBLIC` and `authenticated`).
4. Uploaded image bytes are persisted in the `assets.file_data` `BYTEA` column, so serverless instances do not lose uploads on ephemeral filesystem resets.
5. When deploying a Supabase-backed version that predates the marketplace workspace, apply `migrations/0002_marketplace_listings.sql` in the Supabase SQL editor before opening Sell & Launch. It creates only the listing-draft table and keeps direct browser access revoked.

## Cloud environment variables (set in Vercel, never commit `.env`)

```
FASHIONFORGE_SUPABASE_URL=https://<project-ref>.supabase.co
FASHIONFORGE_SUPABASE_ANON_KEY=<anon-or-publishable-key>
FASHIONFORGE_DB_TOKEN=<secret-stored-in-supabase-vault>
```

## Verify against live Supabase

With a local gitignored `.env` containing the three variables above:

```bash
python scripts/supabase_smoke.py
```

This exercises real HTTP endpoints (projects, collections, designs, techpacks, moodboards, image upload/download from Postgres `BYTEA`), asserts direct anon table access is blocked, and cleans up every temporary record.

## Deploy on Vercel

The repository is Vercel-native FastAPI:

- `main.py` exports `app = create_app()`
- `pyproject.toml` sets `[tool.vercel] entrypoint = "main:app"`
- `framework` preset: `fastapi`
- `requirements.txt` lists `fastapi`, `uvicorn`, `python-multipart`, `httpx`
