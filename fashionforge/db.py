"""Persistence layer for FashionForge AI (SQLite locally, PostgreSQL/Supabase when configured).

- Default: a dedicated local SQLite file (never Sentinel's sentinel.db) with WAL mode.
- When FASHIONFORGE_DATABASE_URL (or DATABASE_URL) is set to a PostgreSQL connection
  string, all queries run against PostgreSQL via psycopg 3 (e.g. Supabase Postgres).
- JSON structures are stored as JSON text so behaviour is identical across engines.
All timestamps are UTC ISO-8601 strings.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT '',
    brand_line TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT '',
    theme TEXT NOT NULL DEFAULT '',
    aesthetic TEXT NOT NULL DEFAULT '',
    palette_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS designs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER,
    collection_id INTEGER,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'dresses',
    garment_type TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Concept',
    description TEXT NOT NULL DEFAULT '',
    inspiration TEXT NOT NULL DEFAULT '',
    fabric_id TEXT,
    fabric_name TEXT NOT NULL DEFAULT '',
    color_palette_json TEXT NOT NULL DEFAULT '[]',
    pattern_direction TEXT NOT NULL DEFAULT 'solid',
    sleeve_design TEXT NOT NULL DEFAULT '',
    neckline TEXT NOT NULL DEFAULT '',
    silhouette TEXT NOT NULL DEFAULT '',
    length TEXT NOT NULL DEFAULT '',
    decorative_details_json TEXT NOT NULL DEFAULT '[]',
    occasion TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT 'SS27',
    style_tags_json TEXT NOT NULL DEFAULT '[]',
    measurements_json TEXT NOT NULL DEFAULT '{}',
    seam_allowance_mm REAL NOT NULL DEFAULT 10.0,
    vector_doc_json TEXT,
    illustrations_json TEXT NOT NULL DEFAULT '{}',
    materials_json TEXT NOT NULL DEFAULT '[]',
    tech_notes TEXT NOT NULL DEFAULT '',
    production_notes TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    estimated_cost REAL,
    currency TEXT NOT NULL DEFAULT 'USD',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_designs_collection ON designs(collection_id);
CREATE INDEX IF NOT EXISTS idx_designs_project ON designs(project_id);
CREATE INDEX IF NOT EXISTS idx_designs_category ON designs(category);

CREATE TABLE IF NOT EXISTS techpacks (
    design_id INTEGER PRIMARY KEY,
    data_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marketplace_listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    design_id INTEGER NOT NULL,
    channel TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    status TEXT NOT NULL DEFAULT 'draft',
    listing_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(design_id, channel)
);

CREATE TABLE IF NOT EXISTS moodboards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    theme TEXT NOT NULL DEFAULT '',
    aesthetic TEXT NOT NULL DEFAULT '',
    occasion TEXT NOT NULL DEFAULT '',
    palette_json TEXT NOT NULL DEFAULT '[]',
    items_json TEXT NOT NULL DEFAULT '[]',
    styling_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    original_name TEXT NOT NULL DEFAULT '',
    content_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    palette_json TEXT NOT NULL DEFAULT '[]',
    file_data BLOB,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assistant_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    engine TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_session ON assistant_messages(session_id, id);
"""

DESIGN_COLUMNS = [
    "project_id", "collection_id", "name", "category", "garment_type", "status",
    "description", "inspiration", "fabric_id", "fabric_name", "color_palette_json",
    "pattern_direction", "sleeve_design", "neckline", "silhouette", "length",
    "decorative_details_json", "occasion", "season", "style_tags_json",
    "measurements_json", "seam_allowance_mm", "vector_doc_json", "illustrations_json",
    "materials_json", "tech_notes", "production_notes", "source", "estimated_cost",
    "currency",
]

DESIGN_JSON_MAP = {
    "color_palette_json": "color_palette",
    "decorative_details_json": "decorative_details",
    "style_tags_json": "style_tags",
    "measurements_json": "measurements",
    "vector_doc_json": "vector_doc",
    "illustrations_json": "illustrations",
    "materials_json": "materials",
}


def postgres_schema_sql() -> str:
    """Translate the canonical SQLite DDL into PostgreSQL DDL (single source of truth)."""
    ddl = SCHEMA
    ddl = ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
    ddl = ddl.replace(" BLOB", " BYTEA")
    ddl = ddl.replace(" REAL", " DOUBLE PRECISION")
    return ddl


def resolve_database_url(database_url: str | None = None) -> str | None:
    """Resolve a PostgreSQL URL from explicit arg or environment (never logged)."""
    raw = database_url or os.environ.get("FASHIONFORGE_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    raw = raw.strip()
    if raw.startswith("postgres://") or raw.startswith("postgresql://") or raw.startswith("postgres+psycopg://"):
        return raw
    return None


def _sql_literal(value: Any) -> str:
    """Render a Python value as a safe SQL literal (used only for the gated HTTPS RPC)."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "decode('" + bytes(value).hex() + "', 'hex')"
    text = str(value).replace("'", "''")
    return f"'{text}'"


def _render_sql(sql: str, params: tuple = ()) -> str:
    """Replace ? placeholders outside string literals with safely escaped literals."""
    if not params:
        return sql
    out: list[str] = []
    p_idx = 0
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                out.append(sql[i])
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        out.append("'")
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                out.append(sql[i])
                if sql[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if ch == "?":
            if p_idx >= len(params):
                raise ValueError("Not enough parameters for SQL statement")
            out.append(_sql_literal(params[p_idx]))
            p_idx += 1
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


class _RpcCursor:
    """Cursor facade executing SQL via the token-gated Supabase RPC function over HTTPS."""

    def __init__(self, conn: "_SupabaseRpcConnection") -> None:
        self._conn = conn
        self._rows: list[dict[str, Any]] = []
        self.lastrowid: int | None = None

    def execute(self, sql: str, params: tuple = ()) -> "_RpcCursor":
        s = sql.strip()
        if s.upper().startswith("PRAGMA"):
            self._rows = []
            self.lastrowid = None
            return self
        rendered = _render_sql(sql, params).replace("COLLATE NOCASE", "")
        rows, last_id = self._conn.query(rendered)
        self._rows = rows
        self.lastrowid = last_id
        return self

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows.pop(0) if self._rows else None

    def fetchall(self) -> list[dict[str, Any]]:
        rows, self._rows = self._rows, []
        return rows

    def close(self) -> None:
        self._rows = []


class _SupabaseRpcConnection:
    """Executes SQL against Supabase Postgres via the token-gated RPC function (HTTPS 443)."""

    def __init__(self, url: str, anon_key: str, secret: str) -> None:
        import httpx
        self._endpoint = url.rstrip("/") + "/rest/v1/rpc/fashionforge_sql"
        self._secret = secret
        self._client = httpx.Client(
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {anon_key}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    def query(self, sql: str) -> tuple[list[dict[str, Any]], int | None]:
        resp = self._client.post(self._endpoint, json={"q": sql, "secret": self._secret})
        if resp.status_code != 200:
            raise RuntimeError(f"Supabase DB RPC error (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        return list(data.get("rows") or []), data.get("lastrowid")

    def execute(self, sql: str, params: tuple = ()) -> _RpcCursor:
        cur = _RpcCursor(self)
        cur.execute(sql, params)
        return cur

    def executescript(self, script: str) -> None:
        for stmt in script.split(";"):
            if stmt.strip():
                self.query(stmt.strip())

    def commit(self) -> None:
        return None

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass


def resolve_supabase_rpc() -> tuple[str, str, str] | None:
    url = (os.environ.get("FASHIONFORGE_SUPABASE_URL") or os.environ.get("SUPABASE_URL") or "").strip()
    key = (os.environ.get("FASHIONFORGE_SUPABASE_ANON_KEY") or os.environ.get("SUPABASE_ANON_KEY")
           or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    secret = (os.environ.get("FASHIONFORGE_DB_TOKEN") or "").strip()
    if url.startswith("https://") and key and secret:
        return url, key, secret
    return None


class _PgCursor:
    """Small DB-API cursor facade around psycopg returning dict rows."""

    def __init__(self, cur: Any) -> None:
        self._cur = cur
        self._rows: list[dict[str, Any]] = []
        self.lastrowid: int | None = None

    def _translate(self, sql: str) -> str:
        return sql.replace("?", "%s").replace("COLLATE NOCASE", "")

    def execute(self, sql: str, params: tuple = ()) -> "_PgCursor":
        s = sql.strip()
        if s.upper().startswith("PRAGMA") or s.upper().startswith("VACUUM"):
            self._rows = []
            self.lastrowid = None
            return self
        translated = self._translate(sql)
        is_insert = translated.upper().startswith("INSERT INTO")
        self._cur.execute(translated, params)
        desc = self._cur.description
        if desc is not None:
            names = [col.name for col in desc]
            self._rows = [dict(zip(names, row)) for row in self._cur.fetchall()]
        else:
            self._rows = []
        if is_insert and "ON CONFLICT" not in translated.upper() and "RETURNING" not in translated.upper():
            self._cur.execute("SELECT LASTVAL() AS lastval")
            row = self._cur.fetchone()
            self.lastrowid = int(row[0]) if row and row[0] is not None else None
        return self

    def executescript(self, script: str) -> None:
        self._cur.execute(script)
        self._rows = []

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows.pop(0) if self._rows else None

    def fetchall(self) -> list[dict[str, Any]]:
        rows, self._rows = self._rows, []
        return rows

    def close(self) -> None:
        try:
            self._cur.close()
        except Exception:
            pass


class _PgConnection:
    """Single-connection PostgreSQL wrapper with autocommit and sqlite-like surface."""

    def __init__(self, url: str) -> None:
        import psycopg
        self._conn = psycopg.connect(url, autocommit=True)

    def execute(self, sql: str, params: tuple = ()) -> _PgCursor:
        cur = _PgCursor(self._conn.cursor())
        cur.execute(sql, params)
        return cur

    def executescript(self, script: str) -> None:
        cur = self._conn.cursor()
        try:
            for stmt in script.split(";"):
                if stmt.strip():
                    cur.execute(stmt)
        finally:
            cur.close()

    def commit(self) -> None:
        return None

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _loads(value: Any, default: Any) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Store:
    """Thread-safe store safe for FastAPI threadpool + async handlers (SQLite or Postgres)."""

    def __init__(self, db_path: str | Path | None = None, *, database_url: str | None = None, force_sqlite: bool = False) -> None:
        rpc_cfg = None if force_sqlite else resolve_supabase_rpc()
        url = None if force_sqlite else (
            resolve_database_url(database_url)
            or (resolve_database_url(str(db_path)) if db_path is not None else None)
            or resolve_database_url(os.environ.get("FASHIONFORGE_DATABASE_URL") or os.environ.get("DATABASE_URL"))
        )
        self.is_postgres = bool(rpc_cfg or url)
        self.backend = ("postgresql (supabase rpc)" if rpc_cfg else "postgresql") if self.is_postgres else "sqlite"
        self._lock = threading.RLock()

        tmp_root = Path(os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp")
        default_data_dir = Path(__file__).resolve().parent.parent / "data"

        if rpc_cfg:
            self.db_path = None
            self.conn = _SupabaseRpcConnection(*rpc_cfg)
            self.uploads_dir = (tmp_root / "fashionforge_uploads").resolve()
            # Schema is provisioned by versioned SQL migrations; avoid DDL per cold start.
        elif url:
            self.db_path = None
            self.conn = _PgConnection(url)
            self.uploads_dir = (tmp_root / "fashionforge_uploads").resolve()
            with self._lock:
                self.conn.executescript(postgres_schema_sql())
                self._ensure_asset_bytes_column()
        else:
            self.db_path = (Path(db_path).expanduser().resolve() if db_path is not None else default_data_dir / "fashionforge.db").resolve()
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.uploads_dir = self.db_path.parent / "uploads"
            self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30.0)
            self.conn.row_factory = sqlite3.Row
            with self._lock:
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
                self.conn.executescript(SCHEMA)
                self._ensure_asset_bytes_column()

        try:
            self.uploads_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.uploads_dir = tmp_root / "fashionforge_uploads"
            self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _ensure_asset_bytes_column(self) -> None:
        if self.is_postgres:
            self.conn.execute("ALTER TABLE assets ADD COLUMN IF NOT EXISTS file_data BYTEA")
        else:
            cols = {r["name"] for r in self._fetchall("PRAGMA table_info(assets)")}
            if "file_data" not in cols:
                self.conn.execute("ALTER TABLE assets ADD COLUMN file_data BLOB")

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            cur = self.conn.execute(sql, params)
            row = cur.fetchone()
            cur.close()
            return row

    def _fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self.conn.execute(sql, params)
            rows = cur.fetchall()
            cur.close()
            return rows

    def _execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            last_id = cur.lastrowid
            cur.close()
            return int(last_id or 0)

    # ------------------------------------------------------------------
    # Row converters
    # ------------------------------------------------------------------
    @staticmethod
    def design_from_row(row: sqlite3.Row | None, omit_vector: bool = False) -> dict[str, Any] | None:
        if row is None:
            return None
        d: dict[str, Any] = {}
        for k in row.keys():
            if k in DESIGN_JSON_MAP:
                default: Any = {} if k in ("measurements_json", "illustrations_json") else (
                    None if k == "vector_doc_json" else []
                )
                d[DESIGN_JSON_MAP[k]] = _loads(row[k], default)
            else:
                d[k] = row[k]
        d["seam_allowance_mm"] = float(d.get("seam_allowance_mm") or 0.0)
        if d.get("illustrations") is None:
            d["illustrations"] = {}
        if omit_vector:
            d.pop("vector_doc", None)
        return d

    @staticmethod
    def board_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        items = _loads(row["items_json"], [])
        palette = _loads(row["palette_json"], [])
        preview = [
            it for it in items
            if isinstance(it, dict) and it.get("kind") not in ("note",)
        ][:3]
        return {
            "id": row["id"],
            "name": row["name"],
            "theme": row["theme"],
            "aesthetic": row["aesthetic"],
            "occasion": row["occasion"],
            "palette": palette,
            "items": items,
            "item_count": len(items),
            "preview": preview,
            "styling_notes": row["styling_notes"] if "styling_notes" in row.keys() else "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def asset_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "id": row["id"],
            "filename": row["filename"],
            "original_name": row["original_name"],
            "content_type": row["content_type"],
            "size_bytes": row["size_bytes"],
            "palette": _loads(row["palette_json"], []),
            "url": f"api/assets/{row['id']}/file",
            "created_at": row["created_at"],
        }

    # ------------------------------------------------------------------
    # Counts
    # ------------------------------------------------------------------
    def counts(self, fabrics_count: int = 0) -> dict[str, int]:
        out = {}
        for t in ("designs", "collections", "projects", "moodboards", "assets"):
            r = self._fetchone(f"SELECT COUNT(*) AS n FROM {t}")
            out[t] = int(r["n"] if r else 0)
        out["fabrics"] = fabrics_count
        return out

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def list_projects(self) -> list[dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM projects ORDER BY updated_at DESC, id DESC")
        out = []
        for r in rows:
            cnt = self._fetchone("SELECT COUNT(*) AS n FROM designs WHERE project_id = ?", (r["id"],))
            out.append({
                "id": r["id"], "name": r["name"], "description": r["description"],
                "season": r["season"], "brand_line": r["brand_line"],
                "design_count": int(cnt["n"] if cnt else 0),
                "created_at": r["created_at"], "updated_at": r["updated_at"],
            })
        return out

    def create_project(self, data: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        pid = self._execute(
            "INSERT INTO projects (name, description, season, brand_line, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (data["name"], data.get("description", ""), data.get("season", ""), data.get("brand_line", ""), ts, ts),
        )
        return self.get_project_summary(pid)

    def get_project_summary(self, pid: int) -> dict[str, Any]:
        r = self._fetchone("SELECT * FROM projects WHERE id = ?", (pid,))
        if not r:
            raise KeyError(f"Project {pid} not found")
        cnt = self._fetchone("SELECT COUNT(*) AS n FROM designs WHERE project_id = ?", (pid,))
        return {
            "id": r["id"], "name": r["name"], "description": r["description"],
            "season": r["season"], "brand_line": r["brand_line"],
            "design_count": int(cnt["n"] if cnt else 0),
            "created_at": r["created_at"], "updated_at": r["updated_at"],
        }

    def get_project(self, pid: int) -> dict[str, Any]:
        p = self.get_project_summary(pid)
        designs = self.list_designs({"project_id": pid})
        p["designs"] = designs
        return p

    def update_project(self, pid: int, data: dict[str, Any]) -> dict[str, Any]:
        cur = self.get_project_summary(pid)
        merged = {k: data.get(k, cur[k]) for k in ("name", "description", "season", "brand_line")}
        with self._lock:
            self.conn.execute(
                "UPDATE projects SET name=?, description=?, season=?, brand_line=?, updated_at=? WHERE id=?",
                (merged["name"], merged["description"], merged["season"], merged["brand_line"], now_iso(), pid),
            )
            self.conn.commit()
        return self.get_project_summary(pid)

    def delete_project(self, pid: int) -> bool:
        self.get_project_summary(pid)
        with self._lock:
            self.conn.execute("UPDATE designs SET project_id = NULL, updated_at=? WHERE project_id=?", (now_iso(), pid))
            self.conn.execute("DELETE FROM projects WHERE id=?", (pid,))
            self.conn.commit()
        return True

    # ------------------------------------------------------------------
    # Collections
    # ------------------------------------------------------------------
    def _collection_summary(self, row: sqlite3.Row) -> dict[str, Any]:
        drows = self._fetchall(
            "SELECT id, illustrations_json, color_palette_json FROM designs WHERE collection_id = ? ORDER BY updated_at DESC, id DESC",
            (row["id"],),
        )
        previews = []
        agg_palette: list[str] = []
        for d in drows:
            ill = _loads(d["illustrations_json"], {})
            if isinstance(ill, dict) and ill.get("front") and len(previews) < 4:
                previews.append(ill["front"])
            for c in _loads(d["color_palette_json"], []):
                if isinstance(c, str) and c not in agg_palette:
                    agg_palette.append(c)
        pal = _loads(row["palette_json"], []) or agg_palette[:6]
        return {
            "id": row["id"], "name": row["name"], "description": row["description"],
            "season": row["season"], "theme": row["theme"], "aesthetic": row["aesthetic"],
            "design_count": len(drows), "created_at": row["created_at"], "updated_at": row["updated_at"],
            "preview_svgs": previews, "palette": pal,
        }

    def list_collections(self) -> list[dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM collections ORDER BY id ASC")
        return [self._collection_summary(r) for r in rows]

    def get_collection_summary(self, cid: int) -> dict[str, Any]:
        r = self._fetchone("SELECT * FROM collections WHERE id = ?", (cid,))
        if not r:
            raise KeyError(f"Collection {cid} not found")
        return self._collection_summary(r)

    def create_collection(self, data: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        with self._lock:
            cur = self.conn.execute(
                "INSERT INTO collections (name, description, season, theme, aesthetic, palette_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    data["name"], data.get("description", ""), data.get("season", ""),
                    data.get("theme", ""), data.get("aesthetic", ""),
                    _dumps(data.get("palette") or []), ts, ts,
                ),
            )
            cid = int(cur.lastrowid)
            cur.close()
            for did in data.get("design_ids") or []:
                self.conn.execute("UPDATE designs SET collection_id=?, updated_at=? WHERE id=?", (cid, ts, int(did)))
            self.conn.commit()
        return self.get_collection(cid)

    def get_collection(self, cid: int) -> dict[str, Any]:
        summary = self.get_collection_summary(cid)
        summary["designs"] = self.list_designs({"collection_id": cid, "sort": "name"})
        summary["palette_summary"] = summary.get("palette") or []
        return summary

    def update_collection(self, cid: int, data: dict[str, Any]) -> dict[str, Any]:
        cur = self.get_collection_summary(cid)
        fields = {k: data.get(k, cur[k]) for k in ("name", "description", "season", "theme", "aesthetic")}
        ts = now_iso()
        with self._lock:
            self.conn.execute(
                "UPDATE collections SET name=?, description=?, season=?, theme=?, aesthetic=?, updated_at=? WHERE id=?",
                (fields["name"], fields["description"], fields["season"], fields["theme"], fields["aesthetic"], ts, cid),
            )
            for did in data.get("assign_design_ids") or []:
                self.conn.execute("UPDATE designs SET collection_id=?, updated_at=? WHERE id=?", (cid, ts, int(did)))
            for did in data.get("remove_design_ids") or []:
                self.conn.execute("UPDATE designs SET collection_id=NULL, updated_at=? WHERE id=? AND collection_id=?", (ts, int(did), cid))
            self.conn.commit()
        return self.get_collection(cid)

    def delete_collection(self, cid: int) -> bool:
        self.get_collection_summary(cid)
        with self._lock:
            self.conn.execute("UPDATE designs SET collection_id=NULL, updated_at=? WHERE collection_id=?", (now_iso(), cid))
            self.conn.execute("DELETE FROM collections WHERE id=?", (cid,))
            self.conn.commit()
        return True

    # ------------------------------------------------------------------
    # Designs
    # ------------------------------------------------------------------
    def list_designs(self, filters: dict[str, Any] | None = None, omit_vector: bool = False) -> list[dict[str, Any]]:
        f = filters or {}
        clauses, params = [], []
        if f.get("q"):
            q = f"%{str(f['q']).strip()}%"
            clauses.append("(name LIKE ? OR garment_type LIKE ? OR fabric_name LIKE ? OR description LIKE ? OR category LIKE ?)")
            params.extend([q, q, q, q, q])
        if f.get("category"):
            clauses.append("category = ?")
            params.append(str(f["category"]).lower())
        if f.get("collection_id") not in (None, ""):
            clauses.append("collection_id = ?")
            params.append(int(f["collection_id"]))
        if f.get("project_id") not in (None, ""):
            clauses.append("project_id = ?")
            params.append(int(f["project_id"]))
        if f.get("status"):
            clauses.append("status = ?")
            params.append(str(f["status"]))
        if f.get("season"):
            clauses.append("season = ?")
            params.append(str(f["season"]))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        sort = str(f.get("sort") or "newest")
        order = {
            "newest": "id DESC",
            "oldest": "id ASC",
            "name": "name COLLATE NOCASE ASC",
            "updated": "updated_at DESC, id DESC",
        }.get(sort, "id DESC")
        rows = self._fetchall(f"SELECT * FROM designs{where} ORDER BY {order}", tuple(params))
        return [self.design_from_row(r, omit_vector=omit_vector) for r in rows]

    def get_design(self, did: int) -> dict[str, Any]:
        r = self._fetchone("SELECT * FROM designs WHERE id = ?", (did,))
        if not r:
            raise KeyError(f"Design {did} not found")
        return self.design_from_row(r)

    def create_design(self, fields: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        rec = dict(fields)
        rec["created_at"] = ts
        rec["updated_at"] = ts
        cols, vals = [], []
        for col in DESIGN_COLUMNS:
            key = DESIGN_JSON_MAP.get(col, col)
            val = rec.get(key)
            if col in DESIGN_JSON_MAP:
                val = _dumps(val)
            cols.append(col)
            vals.append(val)
        sql = f"INSERT INTO designs ({', '.join(cols)}, created_at, updated_at) VALUES ({', '.join(['?'] * len(cols))}, ?, ?)"
        did = self._execute(sql, tuple(vals) + (ts, ts))
        return self.get_design(did)

    def update_design_raw(self, did: int, fields: dict[str, Any]) -> dict[str, Any]:
        self.get_design(did)
        sets, vals = [], []
        for key, val in fields.items():
            col = key if key in DESIGN_COLUMNS else None
            for jcol, jkey in DESIGN_JSON_MAP.items():
                if key == jkey:
                    col = jcol
                    val = _dumps(val)
                    break
            if col:
                sets.append(f"{col} = ?")
                vals.append(val)
        sets.append("updated_at = ?")
        vals.append(now_iso())
        vals.append(did)
        with self._lock:
            self.conn.execute(f"UPDATE designs SET {', '.join(sets)} WHERE id = ?", tuple(vals))
            self.conn.commit()
        return self.get_design(did)

    def delete_design(self, did: int) -> bool:
        self.get_design(did)
        with self._lock:
            self.conn.execute("DELETE FROM techpacks WHERE design_id=?", (did,))
            self.conn.execute("DELETE FROM designs WHERE id=?", (did,))
            self.conn.commit()
        return True

    def unlink_collection_designs(self, cid: int) -> None:
        with self._lock:
            self.conn.execute("UPDATE designs SET collection_id=NULL WHERE collection_id=?", (cid,))
            self.conn.commit()

    # ------------------------------------------------------------------
    # Tech packs
    # ------------------------------------------------------------------
    def get_techpack_row(self, design_id: int) -> dict[str, Any] | None:
        r = self._fetchone("SELECT data_json, updated_at FROM techpacks WHERE design_id=?", (design_id,))
        if not r:
            return None
        data = _loads(r["data_json"], {})
        if isinstance(data, dict):
            data["updated_at"] = r["updated_at"]
        return data

    def save_techpack(self, design_id: int, data: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        data = dict(data)
        data["updated_at"] = ts
        if "generated_at" not in data:
            data["generated_at"] = ts
        payload = _dumps(data)
        with self._lock:
            self.conn.execute(
                "INSERT INTO techpacks (design_id, data_json, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(design_id) DO UPDATE SET data_json=excluded.data_json, updated_at=excluded.updated_at",
                (design_id, payload, ts),
            )
            self.conn.commit()
        out = dict(data)
        return out

    # ------------------------------------------------------------------
    # Moodboards
    # ------------------------------------------------------------------
    def list_moodboards(self) -> list[dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM moodboards ORDER BY updated_at DESC, id DESC")
        return [self.board_from_row(r) for r in rows]

    def get_moodboard(self, bid: int) -> dict[str, Any]:
        r = self._fetchone("SELECT * FROM moodboards WHERE id=?", (bid,))
        if not r:
            raise KeyError(f"Moodboard {bid} not found")
        return self.board_from_row(r)

    def create_moodboard(self, data: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        bid = self._execute(
            "INSERT INTO moodboards (name, theme, aesthetic, occasion, palette_json, items_json, styling_notes, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                data["name"], data.get("theme", ""), data.get("aesthetic", ""), data.get("occasion", ""),
                _dumps(data.get("palette") or []), _dumps(data.get("items") or []),
                data.get("styling_notes", ""), ts, ts,
            ),
        )
        return self.get_moodboard(bid)

    def update_moodboard(self, bid: int, data: dict[str, Any]) -> dict[str, Any]:
        cur = self.get_moodboard(bid)
        merged = {
            k: data.get(k, cur[k]) for k in ("name", "theme", "aesthetic", "occasion", "palette", "items")
        }
        styling_notes = data.get("styling_notes", cur.get("styling_notes", ""))
        with self._lock:
            self.conn.execute(
                "UPDATE moodboards SET name=?, theme=?, aesthetic=?, occasion=?, palette_json=?, items_json=?, styling_notes=?, updated_at=? WHERE id=?",
                (
                    merged["name"], merged["theme"], merged["aesthetic"], merged["occasion"],
                    _dumps(merged["palette"] or []), _dumps(merged["items"] or []),
                    styling_notes, now_iso(), bid,
                ),
            )
            self.conn.commit()
        return self.get_moodboard(bid)

    def delete_moodboard(self, bid: int) -> bool:
        self.get_moodboard(bid)
        self._execute("DELETE FROM moodboards WHERE id=?", (bid,))
        return True

    # ------------------------------------------------------------------
    # Assets
    # ------------------------------------------------------------------
    def create_asset(self, data: dict[str, Any]) -> dict[str, Any]:
        ts = now_iso()
        aid = self._execute(
            "INSERT INTO assets (filename, original_name, content_type, size_bytes, palette_json, file_data, created_at) VALUES (?,?,?,?,?,?,?)",
            (data["filename"], data.get("original_name", ""), data["content_type"], int(data["size_bytes"]),
             _dumps(data.get("palette") or []), data.get("file_bytes"), ts),
        )
        return self.get_asset(aid)

    def get_asset(self, aid: int) -> dict[str, Any]:
        r = self._fetchone("SELECT * FROM assets WHERE id=?", (aid,))
        if not r:
            raise KeyError(f"Asset {aid} not found")
        return self.asset_from_row(r)

    def list_assets(self) -> list[dict[str, Any]]:
        rows = self._fetchall("SELECT * FROM assets ORDER BY id DESC")
        return [self.asset_from_row(r) for r in rows]

    def update_asset_palette(self, aid: int, palette: list[str]) -> None:
        with self._lock:
            self.conn.execute("UPDATE assets SET palette_json=? WHERE id=?", (_dumps(palette), aid))
            self.conn.commit()

    def delete_asset(self, aid: int) -> str:
        a = self.get_asset(aid)
        self._execute("DELETE FROM assets WHERE id=?", (aid,))
        fname = a["filename"]
        if Path(fname).name == fname:
            fpath = self.uploads_dir / fname
            try:
                if fpath.exists():
                    fpath.unlink()
            except OSError:
                pass
        return aid

    def asset_bytes(self, aid: int) -> tuple[bytes, dict[str, Any]]:
        """Return (image_bytes, metadata) from DB blob first, then local upload cache."""
        a = self.get_asset(aid)
        r = self._fetchone("SELECT file_data FROM assets WHERE id = ?", (aid,))
        raw = r["file_data"] if r else None
        if raw is not None:
            if isinstance(raw, (bytes, memoryview, bytearray)):
                data = bytes(raw)
            elif isinstance(raw, str) and raw.startswith("\\x"):
                try:
                    data = bytes.fromhex(raw[2:])
                except ValueError:
                    data = b""
            else:
                data = b""
            if data:
                return data, a

        fpath, meta = self.asset_file_path(aid)
        return fpath.read_bytes(), meta

    def asset_file_path(self, aid: int) -> tuple[Path, dict[str, Any]]:
        a = self.get_asset(aid)
        fpath = (self.uploads_dir / Path(a["filename"]).name).resolve()
        if self.uploads_dir.resolve() not in fpath.parents or not fpath.exists():
            raise FileNotFoundError(f"Stored asset file for {aid} is missing")
        return fpath, a

    # ------------------------------------------------------------------
    # Marketplace listings
    # ------------------------------------------------------------------
    def list_marketplace_listings(self) -> list[dict[str, Any]]:
        rows = self._fetchall(
            """SELECT l.*, d.name AS design_name, d.category, d.garment_type,
                      d.fabric_name, d.season, d.illustrations_json, d.color_palette_json
               FROM marketplace_listings l
               JOIN designs d ON d.id=l.design_id
               ORDER BY l.updated_at DESC, l.id DESC"""
        )
        return [{
            "id": row["id"],
            "design_id": row["design_id"],
            "design_name": row["design_name"],
            "category": row["category"],
            "garment_type": row["garment_type"],
            "fabric_name": row["fabric_name"],
            "season": row["season"],
            "illustrations": _loads(row["illustrations_json"], {}),
            "color_palette": _loads(row["color_palette_json"], []),
            "channel": row["channel"],
            "title": row["title"],
            "description": row["description"],
            "price": row["price"],
            "currency": row["currency"],
            "status": row["status"],
            "listing_url": row["listing_url"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        } for row in rows]

    def save_marketplace_listing(self, data: dict[str, Any]) -> dict[str, Any]:
        now = now_iso()
        self.get_design(data["design_id"])
        with self._lock:
            self.conn.execute(
                """INSERT INTO marketplace_listings
                   (design_id,channel,title,description,price,currency,status,listing_url,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(design_id,channel) DO UPDATE SET
                     title=excluded.title,description=excluded.description,price=excluded.price,
                     currency=excluded.currency,status=excluded.status,listing_url=excluded.listing_url,
                     updated_at=excluded.updated_at""",
                (data["design_id"], data["channel"], data["title"], data["description"],
                 data["price"], data["currency"], data["status"], data["listing_url"], now, now),
            )
            self.conn.commit()
        for listing in self.list_marketplace_listings():
            if listing["design_id"] == data["design_id"] and listing["channel"] == data["channel"]:
                return listing
        raise RuntimeError("Saved marketplace listing could not be reloaded")

    def delete_marketplace_listing(self, listing_id: int) -> bool:
        with self._lock:
            cursor = self.conn.execute("DELETE FROM marketplace_listings WHERE id=?", (listing_id,))
            self.conn.commit()
            return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # Assistant messages
    # ------------------------------------------------------------------
    def add_message(self, session_id: str, role: str, content: str, engine: str = "", model: str = "") -> None:
        self._execute(
            "INSERT INTO assistant_messages (session_id, role, content, engine, model, created_at) VALUES (?,?,?,?,?,?)",
            (session_id, role, content, engine, model, now_iso()),
        )

    def history(self, session_id: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._fetchall(
            "SELECT id, session_id, role, content, engine, model, created_at FROM assistant_messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, max(1, min(200, int(limit)))),
        )
        rows = list(reversed(rows))
        return [dict(r) for r in rows]

    def clear_history(self, session_id: str) -> None:
        with self._lock:
            self.conn.execute("DELETE FROM assistant_messages WHERE session_id=?", (session_id,))
            self.conn.commit()
