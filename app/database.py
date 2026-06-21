from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from .models import Analytics, DocumentInfo


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = Lock()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    title TEXT NOT NULL,
                    checksum TEXT NOT NULL UNIQUE,
                    chunk_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS queries (
                    id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    grounded INTEGER NOT NULL,
                    grounding_score REAL NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    embedding_tokens INTEGER NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    cache_hit INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id TEXT NOT NULL,
                    rating TEXT NOT NULL CHECK(rating IN ('helpful', 'unhelpful')),
                    comment TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(query_id) REFERENCES queries(id)
                );
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    index_version INTEGER NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS system_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                INSERT OR IGNORE INTO system_state(key, value) VALUES ('index_version', '1');
                """
            )

    def save_document(self, document: DocumentInfo, checksum: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO documents
                (id, filename, title, checksum, chunk_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    document.id,
                    document.filename,
                    document.title,
                    checksum,
                    document.chunk_count,
                    document.created_at.isoformat(),
                ),
            )
            current = int(
                connection.execute(
                    "SELECT value FROM system_state WHERE key='index_version'"
                ).fetchone()[0]
            )
            connection.execute(
                "UPDATE system_state SET value=? WHERE key='index_version'", (str(current + 1),)
            )
            connection.execute("DELETE FROM response_cache")

    def list_documents(self) -> list[DocumentInfo]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [
            DocumentInfo(
                id=row["id"],
                filename=row["filename"],
                title=row["title"],
                chunk_count=row["chunk_count"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def index_version(self) -> int:
        with self._connect() as connection:
            return int(
                connection.execute(
                    "SELECT value FROM system_state WHERE key='index_version'"
                ).fetchone()[0]
            )

    def cache_get(self, cache_key: str) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            row = connection.execute(
                """SELECT payload_json FROM response_cache
                WHERE cache_key=? AND index_version=? AND expires_at>?""",
                (cache_key, self.index_version(), now),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def cache_set(self, cache_key: str, payload: dict[str, Any], expires_at: datetime) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO response_cache
                (cache_key, payload_json, index_version, expires_at) VALUES (?, ?, ?, ?)""",
                (cache_key, json.dumps(payload), self.index_version(), expires_at.isoformat()),
            )

    def record_query(self, record: dict[str, Any]) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO queries
                (id, question, answer, citations_json, grounded, grounding_score, latency_ms,
                 input_tokens, output_tokens, embedding_tokens, estimated_cost_usd, cache_hit,
                 model, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["id"],
                    record["question"],
                    record["answer"],
                    json.dumps(record["citations"]),
                    int(record["grounded"]),
                    record["grounding_score"],
                    record["latency_ms"],
                    record["input_tokens"],
                    record["output_tokens"],
                    record["embedding_tokens"],
                    record["estimated_cost_usd"],
                    int(record["cache_hit"]),
                    record["model"],
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def save_feedback(self, query_id: str, rating: str, comment: str) -> bool:
        with self._lock, self._connect() as connection:
            exists = connection.execute("SELECT 1 FROM queries WHERE id=?", (query_id,)).fetchone()
            if not exists:
                return False
            connection.execute(
                "INSERT INTO feedback(query_id, rating, comment, created_at) VALUES (?, ?, ?, ?)",
                (query_id, rating, comment, datetime.now(timezone.utc).isoformat()),
            )
            return True

    def analytics(self) -> Analytics:
        with self._connect() as connection:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            query_row = connection.execute(
                """SELECT COUNT(*) count, COALESCE(AVG(latency_ms), 0) latency,
                COALESCE(AVG(cache_hit), 0) cache_rate,
                COALESCE(AVG(grounding_score), 0) grounding,
                COALESCE(SUM(estimated_cost_usd), 0) cost FROM queries"""
            ).fetchone()
            feedback_row = connection.execute(
                "SELECT COUNT(*) count, COALESCE(AVG(rating='helpful'), 0) helpful FROM feedback"
            ).fetchone()
        return Analytics(
            document_count=documents,
            query_count=query_row["count"],
            average_latency_ms=round(query_row["latency"]),
            cache_hit_rate=round(query_row["cache_rate"], 3),
            average_grounding_score=round(query_row["grounding"], 3),
            helpful_rate=round(feedback_row["helpful"], 3) if feedback_row["count"] else None,
            total_estimated_cost_usd=round(query_row["cost"], 6),
        )

