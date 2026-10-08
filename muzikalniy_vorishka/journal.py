"""Persistent download journal used for retries and resumable batches."""

from __future__ import annotations

import sqlite3
import csv
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class JournalEntry:
    source: str
    item_key: str
    label: str
    target: str
    status: str
    attempts: int
    error: str | None


class DownloadJournal:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._database() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS downloads (
                    source TEXT NOT NULL,
                    item_key TEXT NOT NULL,
                    label TEXT NOT NULL,
                    target TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (source, item_key)
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @contextmanager
    def _database(self):
        db = self._connect()
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def begin(self, source: str, item_key: str, label: str, target: Path) -> bool:
        """Start an item and return False when it was already completed."""
        with self._database() as db:
            row = db.execute(
                "SELECT status FROM downloads WHERE source = ? AND item_key = ?",
                (source, item_key),
            ).fetchone()
            if row and row[0] == "completed":
                try:
                    if target.is_file() and target.stat().st_size > 0:
                        return False
                except OSError:
                    pass
            db.execute(
                """
                INSERT INTO downloads
                    (source, item_key, label, target, status, attempts, error, updated_at)
                VALUES (?, ?, ?, ?, 'running', 1, NULL, ?)
                ON CONFLICT(source, item_key) DO UPDATE SET
                    label=excluded.label, target=excluded.target, status='running',
                    attempts=downloads.attempts + 1, error=NULL,
                    updated_at=excluded.updated_at
                """,
                (source, item_key, label, str(target), _now()),
            )
        return True

    def finish(
        self,
        source: str,
        item_key: str,
        *,
        success: bool,
        error: str | None = None,
    ) -> None:
        with self._database() as db:
            db.execute(
                """
                UPDATE downloads
                SET status = ?, error = ?, updated_at = ?
                WHERE source = ? AND item_key = ?
                """,
                (
                    "completed" if success else "failed",
                    error[:1000] if error else None,
                    _now(),
                    source,
                    item_key,
                ),
            )

    def list_entries(self, limit: int = 100) -> list[JournalEntry]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT source, item_key, label, target, status, attempts, error
                FROM downloads ORDER BY updated_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [JournalEntry(*row) for row in rows]

    def export_csv(self, destination: Path, limit: int = 10000) -> Path:
        """Export a bounded diagnostic/report view without exposing tokens."""
        entries = self.list_entries(limit)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                ["source", "item_key", "label", "target", "status", "attempts", "error"]
            )
            writer.writerows(
                [
                    [
                        entry.source,
                        entry.item_key,
                        entry.label,
                        entry.target,
                        entry.status,
                        entry.attempts,
                        entry.error or "",
                    ]
                    for entry in entries
                ]
            )
        return destination

    def failed_entries(self, limit: int = 1000) -> list[JournalEntry]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT source, item_key, label, target, status, attempts, error
                FROM downloads WHERE status = 'failed'
                ORDER BY updated_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [JournalEntry(*row) for row in rows]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
