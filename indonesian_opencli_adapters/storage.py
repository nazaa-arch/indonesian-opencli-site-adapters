"""Zero-dependency persistent rate limiter (SQLite) and hash-chained JSONL audit logger."""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from .models import AuditEntry


class PersistentRateLimiter:
    """SQLite-backed sliding-window per-adapter rate limiter surviving across CLI runs."""

    def __init__(self, db_path: str | Path, window_seconds: float = 60.0) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._window_seconds = window_seconds
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path), timeout=10.0)

    def _init_db(self) -> None:
        with contextlib.closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rate_limit_hits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    adapter_id TEXT NOT NULL,
                    ts REAL NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rl_adapter_ts ON rate_limit_hits(adapter_id, ts)"
            )
            conn.commit()

    def check_and_record(
        self, adapter_id: str, limit_rpm: int, now: float | None = None
    ) -> tuple[bool, int]:
        """Record an attempt atomically and return (allowed, remaining_quota)."""
        current = time.time() if now is None else now
        cutoff = current - self._window_seconds
        with contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM rate_limit_hits WHERE adapter_id = ? AND ts <= ?",
                (adapter_id, cutoff),
            )
            row = conn.execute(
                "SELECT COUNT(*) FROM rate_limit_hits WHERE adapter_id = ?",
                (adapter_id,),
            ).fetchone()
            count = int(row[0]) if row else 0
            if count >= limit_rpm:
                conn.rollback()
                return False, 0
            conn.execute(
                "INSERT INTO rate_limit_hits (adapter_id, ts) VALUES (?, ?)",
                (adapter_id, current),
            )
            conn.commit()
            return True, max(0, limit_rpm - (count + 1))

    def reset(self, adapter_id: str | None = None) -> None:
        """Clear recorded timestamps for one or all adapters."""
        with contextlib.closing(self._connect()) as conn:
            if adapter_id is None:
                conn.execute("DELETE FROM rate_limit_hits")
            else:
                conn.execute(
                    "DELETE FROM rate_limit_hits WHERE adapter_id = ?", (adapter_id,)
                )
            conn.commit()


def _compute_record_hash(record_body: dict[str, Any], prev_hash: str) -> str:
    canonical = json.dumps(
        {"prev_hash": prev_hash, "record": record_body},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditLogger:
    """Append-only JSONL audit logger with SHA-256 hash chaining (UU PDP accountability)."""

    def __init__(self, log_path: str | Path | None = None) -> None:
        self.log_path = Path(log_path) if log_path is not None else None
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str:
        if self.log_path is None or not self.log_path.exists():
            return "GENESIS"
        last_line = ""
        with self.log_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    last_line = line.strip()
        if not last_line:
            return "GENESIS"
        try:
            data = json.loads(last_line)
            return str(data.get("entry_hash", "GENESIS"))
        except json.JSONDecodeError:
            return "CORRUPTED"

    def append(self, entry: AuditEntry) -> dict[str, Any]:
        """Serialize and append a redacted AuditEntry with hash chaining."""
        prev_hash = self._last_hash()
        body = entry.to_dict()
        entry_hash = _compute_record_hash(body, prev_hash)
        chained = {
            **body,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
        }
        if self.log_path is not None:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(chained, ensure_ascii=False) + "\n")
        return chained

    def verify_chain(self) -> tuple[bool, str]:
        """Verify integrity of every record in the JSONL audit log."""
        if self.log_path is None or not self.log_path.exists():
            return True, "No audit log file present."
        expected_prev = "GENESIS"
        count = 0
        with self.log_path.open("r", encoding="utf-8") as fh:
            for line_no, raw in enumerate(fh, start=1):
                line = raw.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    return False, f"Line {line_no}: invalid JSON ({exc})."
                prev_hash = item.get("prev_hash")
                entry_hash = item.get("entry_hash")
                if prev_hash != expected_prev:
                    return False, f"Line {line_no}: broken prev_hash link."
                body = {k: v for k, v in item.items() if k not in ("prev_hash", "entry_hash")}
                recomputed = _compute_record_hash(body, expected_prev)
                if entry_hash != recomputed:
                    return False, f"Line {line_no}: entry_hash mismatch (tampering detected)."
                expected_prev = str(entry_hash)
                count += 1
        return True, f"Verified {count} chained audit entry/entries."
