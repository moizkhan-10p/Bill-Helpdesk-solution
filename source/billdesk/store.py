"""Cases in SQLite, with each bill image in a local folder."""

import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .models import Reading

INTERRUPTED = "The app closed while this bill was being read. Select Read again."
_TABLE = """CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY, filename TEXT NOT NULL, state TEXT NOT NULL,
    error TEXT, reading TEXT, added REAL NOT NULL)"""


class CaseStore:
    def __init__(self, data_dir: Path):
        self.images = Path(data_dir) / "cases"
        self.images.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(Path(data_dir) / "cases.db", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._run("PRAGMA secure_delete = ON")
        self._run(_TABLE)
        self._run("UPDATE cases SET state = 'failed', error = ? WHERE state = 'reading'", INTERRUPTED)

    def _run(self, sql: str, *values) -> list[sqlite3.Row]:
        with self._lock, self._db:
            return self._db.execute(sql, values).fetchall()

    def add(self, filename: str, data: bytes) -> str:
        case_id = uuid.uuid4().hex
        self.image_path(case_id).write_bytes(data)
        self._run("INSERT INTO cases (id, filename, state, added) VALUES (?, ?, 'reading', ?)",
                  case_id, filename, time.time())
        return case_id

    def image_path(self, case_id: str) -> Path:
        return self.images / f"{case_id}.img"

    def get(self, case_id: str) -> dict | None:
        rows = self._run("SELECT * FROM cases WHERE id = ?", case_id)
        return dict(rows[0]) if rows else None

    def all(self) -> list[dict]:
        return [dict(row) for row in self._run("SELECT * FROM cases ORDER BY added, rowid")]

    def reading(self, case_id: str):
        self._run("UPDATE cases SET state = 'reading', error = NULL WHERE id = ?", case_id)

    def done(self, case_id: str, reading: Reading):
        self._run("UPDATE cases SET state = 'done', error = NULL, reading = ? WHERE id = ?",
                  reading.model_dump_json(), case_id)

    def failed(self, case_id: str, message: str):
        self._run("UPDATE cases SET state = 'failed', error = ? WHERE id = ?", message, case_id)

    def delete(self, case_id: str):
        self._run("DELETE FROM cases WHERE id = ?", case_id)
        self.image_path(case_id).unlink(missing_ok=True)

    def close(self):
        self._db.close()
