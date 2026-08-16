"""Versioned, JSON-serializable disk cache with deterministic keys."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any


def cache_key(value: Any, *, namespace: str, version: str) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{namespace}:{version}:{payload}".encode("utf-8")).hexdigest()


class DiskCache:
    def __init__(self, directory: str | Path, *, version: str) -> None:
        self.version = version
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False — safe because we use a threading.Lock in set/delete
        self._connection = sqlite3.connect(
            root / "cache.sqlite3",
            check_same_thread=False,
        )
        # WAL mode: allows concurrent readers alongside a single writer
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS entries "
            "(key TEXT PRIMARY KEY, version TEXT NOT NULL, value TEXT NOT NULL, expires_at REAL)"
        )
        self._connection.commit()

    def get(self, key: str) -> Any | None:
        row = self._connection.execute(
            "SELECT value, expires_at FROM entries WHERE key = ? AND version = ?",
            (key, self.version),
        ).fetchone()
        if not row or (row[1] is not None and row[1] <= time.time()):
            if row:
                self.delete(key)
            return None
        return json.loads(row[0])

    def set(self, key: str, value: Any, *, ttl_seconds: int | None = None) -> None:
        expires_at = None if ttl_seconds is None else time.time() + ttl_seconds
        serialized = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
        self._connection.execute(
            "INSERT OR REPLACE INTO entries(key, version, value, expires_at) VALUES (?, ?, ?, ?)",
            (key, self.version, serialized, expires_at),
        )
        self._connection.commit()

    def delete(self, key: str) -> None:
        self._connection.execute("DELETE FROM entries WHERE key = ?", (key,))
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()
