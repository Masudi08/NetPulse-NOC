"""Stores serialized ProbeMetricSample JSON payloads in SQLite WAL mode"""

import sqlite3
from pathlib import Path

from netpulse_collector.core.models import ProbeMetricSample


class SQLiteRingBuffer:
    """Disk-backed FIFO ring-buffer for surviving upstream ingestion outages."""

    def __init__(self, db_path: Path, max_records: int = 10_000) -> None:
        if max_records <= 0:
            raise ValueError("max_records must be positive")
        self.db_path = db_path
        self.max_records = max_records
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._configure_db()

    def _configure_db(self) -> None:
        with self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_buffer(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )

    def count(self) -> int:
        cursor = self._conn.execute("SELECT COUNT(*) FROM telemetry_buffer;")
        row = cursor.fetchone()
        return int(row[0]) if row is not None else 0

    def enqueue(self, samples: list[ProbeMetricSample]) -> int:
        """Persist a batch of samples and evict oldest rows if capacity is exceeded."""
        if not samples:
            return 0

        rows = [(s.timestamp_utc.isoformat(), s.model_dump_json()) for s in samples]
        with self._conn:
            self._conn.executemany(
                "INSERT INTO telemetry_buffer (created_at,payload_json) VALUES(?,?);",
                rows,
            )
            current_count = self.count()
            overflow = current_count - self.max_records
            if overflow > 0:
                self._conn.execute(
                    """
                    DELETE FROM telemetry_buffer
                    WHERE id IN (
                        SELECT id FROM telemetry_buffer ORDER BY id ASC LIMIT ?
                    );
                    """,
                    (overflow,),
                )
        return len(rows)

    def peek_batch(self, limit: int = 100) -> list[tuple[int, ProbeMetricSample]]:
        """Read up to `limit` oldest buffered samples without deleting them yet."""
        cursor = self._conn.execute(
            "SELECT id,payload_json FROM telemetry_buffer ORDER BY id ASC LIMIT ?;",
            (limit,),
        )
        batch: list[tuple[int, ProbeMetricSample]] = []
        for row_id, payload_json in cursor.fetchall():
            sample = ProbeMetricSample.model_validate_json(payload_json)
            batch.append((int(row_id), sample))
        return batch

    def ack_batch(self, row_ids: list[int]) -> int:
        """Delete successfully transmitted records by row ID"""
        if not row_ids:
            return 0
        placeholders = ",".join("?" for _ in row_ids)
        with self._conn:
            cursor = self._conn.execute(
                f"DELETE FROM telemetry_buffer WHERE id IN ({placeholders});",
                row_ids,
            )
        return int(cursor.rowcount)

    def close(self) -> None:
        self._conn.close()
