"""SQLite access for people, face embeddings, facts and summaries.

Shared by the vision thread and the main loop, so every call takes a lock.
"""

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

import numpy as np

from canuseeme_core.config import MemoryConfig
from canuseeme_core.memory.models import Fact, Person, Summary


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    def __init__(self, config: MemoryConfig):
        if config.db_path != ":memory:":
            Path(config.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(config.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._ensure_schema(config.schema_path)

    def close(self) -> None:
        self._conn.close()

    def _ensure_schema(self, schema_path: str) -> None:
        exists = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'people'"
        ).fetchone()
        if not exists:
            self._conn.executescript(Path(schema_path).read_text(encoding="utf-8"))

    # --- people -----------------------------------------------------------

    def create_person(self, name: str) -> int:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "INSERT INTO people (name, created_at, last_seen_at) VALUES (?, ?, ?)",
                (name, _now(), _now()),
            )
            return cursor.lastrowid

    def find_person_by_name(self, name: str) -> Person | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM people WHERE lower(name) = lower(?) ORDER BY id LIMIT 1", (name,)
            ).fetchone()
        return Person(**row) if row else None

    def list_people(self) -> list[Person]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM people ORDER BY id").fetchall()
        return [Person(**row) for row in rows]

    def touch_last_seen(self, person_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE people SET last_seen_at = ? WHERE id = ?", (_now(), person_id)
            )

    # --- face embeddings --------------------------------------------------

    def add_face_embedding(self, person_id: int, embedding: np.ndarray) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO face_embeddings (person_id, embedding) VALUES (?, ?)",
                (person_id, embedding.astype(np.float32).tobytes()),
            )

    def load_face_embeddings(self) -> tuple[list[int], np.ndarray]:
        """Returns (person_ids, matrix) where row i belongs to person_ids[i]."""
        with self._lock:
            rows = self._conn.execute("SELECT person_id, embedding FROM face_embeddings").fetchall()
        if not rows:
            return [], np.zeros((0, 128), dtype=np.float32)
        person_ids = [row["person_id"] for row in rows]
        matrix = np.stack([np.frombuffer(row["embedding"], dtype=np.float32) for row in rows])
        return person_ids, matrix

    # --- facts ------------------------------------------------------------

    def add_fact(self, person_id: int, text: str) -> None:
        with self._lock, self._conn:
            duplicate = self._conn.execute(
                "SELECT 1 FROM facts WHERE person_id = ? AND lower(text) = lower(?)",
                (person_id, text),
            ).fetchone()
            if not duplicate:
                self._conn.execute(
                    "INSERT INTO facts (person_id, text, created_at) VALUES (?, ?, ?)",
                    (person_id, text, _now()),
                )

    def get_facts(self, person_id: int, limit: int) -> list[Fact]:
        """Most recent facts first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT person_id, text, created_at FROM facts WHERE person_id = ? "
                "ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (person_id, limit),
            ).fetchall()
        return [Fact(**row) for row in rows]

    def search_facts(self, person_id: int, query: str, limit: int) -> list[Fact]:
        """Full-text search (FTS5) of a person's facts by the words in `query`."""
        words = [w for w in re.findall(r"\w+", query) if len(w) > 2]
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        with self._lock:
            rows = self._conn.execute(
                "SELECT person_id, text, created_at FROM facts "
                "WHERE facts MATCH ? AND person_id = ? ORDER BY rank LIMIT ?",
                (match, person_id, limit),
            ).fetchall()
        return [Fact(**row) for row in rows]

    # --- summaries --------------------------------------------------------

    def add_summary(self, person_id: int, text: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO summaries (person_id, text, created_at) VALUES (?, ?, ?)",
                (person_id, text, _now()),
            )

    def get_last_summary(self, person_id: int) -> Summary | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT person_id, text, created_at FROM summaries WHERE person_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (person_id,),
            ).fetchone()
        return Summary(**row) if row else None
