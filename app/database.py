import json
import sqlite3
from pathlib import Path

DB_PATH = Path("/app/data/brief.db")


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cache_store (
                key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def set_cache(key: str, payload: object, updated_at: str) -> None:
    raw = json.dumps(payload, ensure_ascii=False)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO cache_store (key, payload, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                payload = excluded.payload,
                updated_at = excluded.updated_at
            """,
            (key, raw, updated_at),
        )
        conn.commit()


def get_cache(key: str) -> tuple[object, str | None]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT payload, updated_at FROM cache_store WHERE key = ?",
            (key,),
        ).fetchone()
    if not row:
        return None, None
    return json.loads(row["payload"]), row["updated_at"]
