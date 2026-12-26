"""Kleiner persistenter JSON-Cache auf SQLite-Basis.

Speichert Antworten der Live-Quellen mit TTL; abgelaufene Einträge bleiben als
„letzter bekannter Stand" erhalten und werden nur bei Ausfall der Quelle
ausgeliefert (dann als status="stale" markiert).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_VALUE_BYTES = 2 * 1024 * 1024  # 2 MB pro Eintrag reichen dicke


@dataclass
class CacheEntry:
    value: Any
    fetched_at: float
    ttl: int

    @property
    def fresh(self) -> bool:
        return (time.time() - self.fetched_at) < self.ttl


class CacheStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False, timeout=15)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                fetched_at REAL NOT NULL,
                ttl INTEGER NOT NULL
            )
            """
        )
        self._conn.commit()

    def read(self, key: str) -> CacheEntry | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value, fetched_at, ttl FROM cache WHERE key = ?", (key,)
            ).fetchone()
        if not row:
            return None
        try:
            value = json.loads(row[0])
        except (ValueError, TypeError):
            return None
        return CacheEntry(value=value, fetched_at=float(row[1]), ttl=int(row[2]))

    def write(self, key: str, value: Any, ttl: int) -> None:
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_VALUE_BYTES:
            # Zu groß für den Cache – nicht schreiben, Aufrufer bekommt die Daten trotzdem.
            return
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO cache (key, value, fetched_at, ttl) VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    fetched_at = excluded.fetched_at,
                    ttl = excluded.ttl
                """,
                (key, encoded, now, int(ttl)),
            )
            self._conn.commit()

    def stats(self) -> dict:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*), MIN(fetched_at), MAX(fetched_at) FROM cache").fetchone()
            try:
                size = self.path.stat().st_size
            except OSError:
                size = 0
        return {"entries": int(row[0] or 0), "oldest": row[1], "newest": row[2], "size_bytes": size}

    def close(self) -> None:
        with self._lock:
            self._conn.close()
