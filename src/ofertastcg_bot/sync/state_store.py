"""Local SQLite store for tracking active bot listings and OAuth tokens."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional


class StateStore:
    """Persists active external IDs per source and OAuth tokens across bot runs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS active_offers (
                    source_key TEXT NOT NULL,
                    store_name TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (source_key, store_name, external_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kv_store (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def get_active_ids(self, source_key: str) -> dict[str, set[str]]:
        """Return active external_ids grouped by store_name for a source_key."""
        grouped: dict[str, set[str]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT store_name, external_id FROM active_offers WHERE source_key = ?",
                (source_key,),
            ).fetchall()
        for row in rows:
            grouped.setdefault(row["store_name"], set()).add(row["external_id"])
        return grouped

    def replace_active_ids(self, source_key: str, active_pairs: list[tuple[str, str]]) -> None:
        """Replace tracked active `(store_name, external_id)` pairs for a source."""
        with self._connect() as conn:
            conn.execute("DELETE FROM active_offers WHERE source_key = ?", (source_key,))
            conn.executemany(
                "INSERT INTO active_offers (source_key, store_name, external_id) VALUES (?, ?, ?)",
                [(source_key, store_name, ext_id) for store_name, ext_id in active_pairs],
            )

    def clear_source(self, source_key: str) -> None:
        """Delete all tracked active IDs for a source_key."""
        with self._connect() as conn:
            conn.execute("DELETE FROM active_offers WHERE source_key = ?", (source_key,))

    def get_kv(self, key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM kv_store WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def set_kv(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO kv_store (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, value),
            )
