"""SQLite: только обезличенные документы, анализы и чаты; TTL.

Сюда передаётся уже обезличенный текст. Таблицу соответствий этот модуль не
принимает и не хранит. Просроченные документы удаляются при каждом обращении. Срок хранения — выбранный
владельцем (1, 7 или 30 дней), без выбора — DOC_TTL_HOURS.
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
RETENTION_DAYS = (1, 7, 30)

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
CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner_id);
CREATE TABLE IF NOT EXISTS chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS embeddings (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    clause_id TEXT NOT NULL,
    model TEXT NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (document_id, clause_id, model)
);
CREATE TABLE IF NOT EXISTS user_settings (
    owner_id TEXT PRIMARY KEY,
    retention_days INTEGER NOT NULL
);
-- Только случайный ID: чтобы загрузка, шедшая во время удаления аккаунта, ничего не сохранила.
CREATE TABLE IF NOT EXISTS deleted_owners (
    owner_id TEXT PRIMARY KEY
);
"""


class OwnerDeletedError(RuntimeError):
    """Аккаунт удалён: для него ничего не сохраняется."""


@dataclass(frozen=True)
class Document:
    id: str
    name: str
    created_at: datetime
    expires_at: datetime
    redacted_text: str
    clauses: list[Clause]
    analysis: Analysis


def default_ttl_hours() -> float:
    return float(os.environ.get("DOC_TTL_HOURS") or DEFAULT_TTL_HOURS)


def _retention(connection: sqlite3.Connection, owner_id: str) -> int | None:
    row = connection.execute(
        "SELECT retention_days FROM user_settings WHERE owner_id = ?", (owner_id,)
    ).fetchone()
    return row["retention_days"] if row else None


def _ttl(connection: sqlite3.Connection, owner_id: str) -> timedelta:
    days = _retention(connection, owner_id)
    return timedelta(days=days) if days else timedelta(hours=default_ttl_hours())


def _require_owner(connection: sqlite3.Connection, owner_id: str) -> None:
    """Вызывается после записи в той же транзакции: исключение её откатывает."""
    if connection.execute("SELECT 1 FROM deleted_owners WHERE owner_id = ?", (owner_id,)).fetchone():
        raise OwnerDeletedError


def db_path() -> Path:
    return Path(os.environ.get("DB_PATH") or DEFAULT_DB_PATH)


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = db_path()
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
    return connection.execute(
        "DELETE FROM documents WHERE created_at <= ? - COALESCE("
        " (SELECT retention_days * 86400 FROM user_settings s WHERE s.owner_id = documents.owner_id), ?)",
        (time.time(), default_ttl_hours() * 3600),
    ).rowcount


def _document(row: sqlite3.Row, ttl: timedelta) -> Document:
    created = datetime.fromtimestamp(row["created_at"], timezone.utc)
    return Document(
        id=row["id"],
        name=row["name"],
        created_at=created,
        expires_at=created + ttl,
        redacted_text=row["redacted_text"],
        clauses=[Clause(**clause) for clause in json.loads(row["clauses"])],
        analysis=Analysis.model_validate_json(row["analysis"]),
    )


def save_document(
    owner_id: str, name: str, redacted_text: str, clauses: list[Clause], analysis: Analysis
) -> Document:
    row = {
        "id": uuid.uuid4().hex,
        "owner_id": owner_id,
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
        _require_owner(connection, owner_id)
        ttl = _ttl(connection, owner_id)
    return _document(row, ttl)


def get_document(document_id: str, owner_id: str) -> Document | None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM documents WHERE id = ? AND owner_id = ?", (document_id, owner_id)
        ).fetchone()
        ttl = _ttl(connection, owner_id)
    return _document(row, ttl) if row else None


def list_documents(owner_id: str) -> list[Document]:
    """Новые первыми."""
    with _connect() as connection:
        rows = connection.execute(
            "SELECT * FROM documents WHERE owner_id = ? ORDER BY created_at DESC, rowid DESC",
            (owner_id,),
        ).fetchall()
        ttl = _ttl(connection, owner_id)
    return [_document(row, ttl) for row in rows]


def delete_document(document_id: str, owner_id: str) -> bool:
    """Удаляет документ вместе с чатом; False, если у владельца такого нет."""
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM documents WHERE id = ? AND owner_id = ?", (document_id, owner_id)
        )
    return cursor.rowcount > 0


def get_retention(owner_id: str) -> int | None:
    """Выбранный срок в днях; None — действует DOC_TTL_HOURS."""
    with _connect() as connection:
        return _retention(connection, owner_id)


def set_retention(owner_id: str, days: int) -> None:
    """Действует и на загруженные документы: вышедшие за новый срок удаляются сразу."""
    if days not in RETENTION_DAYS:
        raise ValueError("недопустимый срок хранения")
    with _connect() as connection:
        connection.execute("INSERT OR REPLACE INTO user_settings VALUES (?, ?)", (owner_id, days))
        _require_owner(connection, owner_id)
        _delete_expired(connection)


def delete_owner(owner_id: str) -> None:
    """Все документы владельца (с чатами и индексами) и его настройки."""
    with _connect() as connection:
        connection.execute("INSERT OR IGNORE INTO deleted_owners VALUES (?)", (owner_id,))
        connection.execute("DELETE FROM documents WHERE owner_id = ?", (owner_id,))
        connection.execute("DELETE FROM user_settings WHERE owner_id = ?", (owner_id,))


def save_embeddings(document_id: str, model: str, vectors: dict[str, bytes]) -> None:
    """sqlite3.IntegrityError, если документ уже удалён."""
    with _connect() as connection:
        connection.executemany(
            "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?, ?)",
            [(document_id, clause_id, model, vector) for clause_id, vector in vectors.items()],
        )


def load_embeddings(document_id: str, model: str) -> dict[str, bytes]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT clause_id, vector FROM embeddings WHERE document_id = ? AND model = ?",
            (document_id, model),
        ).fetchall()
    return {row["clause_id"]: row["vector"] for row in rows}


def add_messages(document_id: str, messages: list[tuple[str, dict]]) -> None:
    """Пары (роль, содержимое) — только обезличенные. IntegrityError, если документа нет."""
    now = time.time()
    with _connect() as connection:
        connection.executemany(
            "INSERT INTO chats (document_id, created_at, role, content) VALUES (?, ?, ?, ?)",
            [
                (document_id, now, role, json.dumps(content, ensure_ascii=False))
                for role, content in messages
            ],
        )


def get_chat(document_id: str) -> list[tuple[str, dict]]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT role, content FROM chats WHERE document_id = ? ORDER BY id", (document_id,)
        ).fetchall()
    return [(row["role"], json.loads(row["content"])) for row in rows]


def purge_expired() -> None:
    with _connect():
        pass  # очистка выполняется при открытии соединения
