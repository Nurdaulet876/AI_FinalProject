"""SQLite: только обезличенные документы, анализы и чаты; TTL.

Сюда передаётся уже обезличенный текст. Таблицу соответствий этот модуль не
принимает и не хранит. Просроченные документы удаляются при каждом обращении.
"""

import json
import os
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.schemas import Analysis
from app.segment import Clause

DEFAULT_DB_PATH = Path(__file__).parents[1] / "data" / "app.db"
DEFAULT_TTL_HOURS = 24.0
OWNER_ID = "local"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at REAL NOT NULL,
    redacted_text TEXT NOT NULL,
    clauses TEXT NOT NULL,
    analysis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Document:
    id: str
    name: str
    created_at: datetime
    expires_at: datetime
    redacted_text: str
    clauses: list[Clause]
    analysis: Analysis


def _ttl() -> timedelta:
    return timedelta(hours=float(os.environ.get("DOC_TTL_HOURS") or DEFAULT_TTL_HOURS))


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = Path(os.environ.get("DB_PATH") or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        # Удалённые строки затираются нулями, а не остаются в файле базы.
        connection.execute("PRAGMA secure_delete = ON")
        connection.executescript(_SCHEMA)
        with connection:
            _delete_expired(connection)
        with connection:
            yield connection
    finally:
        connection.close()


def _delete_expired(connection: sqlite3.Connection) -> int:
    border = time.time() - _ttl().total_seconds()
    return connection.execute("DELETE FROM documents WHERE created_at <= ?", (border,)).rowcount


def _document(row: sqlite3.Row) -> Document:
    created = datetime.fromtimestamp(row["created_at"], timezone.utc)
    return Document(
        id=row["id"],
        name=row["name"],
        created_at=created,
        expires_at=created + _ttl(),
        redacted_text=row["redacted_text"],
        clauses=[Clause(**clause) for clause in json.loads(row["clauses"])],
        analysis=Analysis.model_validate_json(row["analysis"]),
    )


def save_document(
    name: str, redacted_text: str, clauses: list[Clause], analysis: Analysis
) -> Document:
    row = {
        "id": uuid.uuid4().hex,
        "owner_id": OWNER_ID,
        "name": name,
        "created_at": time.time(),
        "redacted_text": redacted_text,
        "clauses": json.dumps([asdict(clause) for clause in clauses], ensure_ascii=False),
        "analysis": analysis.model_dump_json(),
    }
    with _connect() as connection:
        connection.execute(
            "INSERT INTO documents VALUES"
            " (:id, :owner_id, :name, :created_at, :redacted_text, :clauses, :analysis)",
            row,
        )
    return _document(row)


def get_document(document_id: str) -> Document | None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM documents WHERE id = ? AND owner_id = ?", (document_id, OWNER_ID)
        ).fetchone()
    return _document(row) if row else None


def list_documents() -> list[Document]:
    """Новые первыми."""
    with _connect() as connection:
        rows = connection.execute(
            "SELECT * FROM documents WHERE owner_id = ? ORDER BY created_at DESC, rowid DESC",
            (OWNER_ID,),
        ).fetchall()
    return [_document(row) for row in rows]


def delete_document(document_id: str) -> bool:
    """Удаляет документ вместе с чатом; False, если его нет."""
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM documents WHERE id = ? AND owner_id = ?", (document_id, OWNER_ID)
        )
    return cursor.rowcount > 0


def purge_expired() -> None:
    with _connect():
        pass  # очистка выполняется при открытии соединения
