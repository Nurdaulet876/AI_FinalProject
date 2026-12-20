import sqlite3

import pytest

from app import storage
from app.schemas import Analysis
from app.segment import Clause

EMPTY = Analysis(
    parties=[], amounts=[], deadlines=[], obligations=[], risks=[], conflicts=[]
)


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.delenv("DOC_TTL_HOURS", raising=False)
    return path


def save(text="Пункт про МАРКЕР-УДАЛЕНИЯ."):
    return storage.save_document("local", "Документ.txt", text, [Clause("1.1", text)], EMPTY)


def add_chat(database, document_id):
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO chats (document_id, created_at, role, content) VALUES (?, 0, 'user', 'q')",
            (document_id,),
        )
    connection.close()


def count(database, table):
    connection = sqlite3.connect(database)
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        connection.close()


def test_saved_document_is_read_back():
    saved = save()

    assert storage.get_document(saved.id, "local") == saved
    assert storage.list_documents("local") == [saved]
    assert saved.expires_at - saved.created_at == storage.timedelta(hours=24)


def test_newest_first():
    first, second = save("Первый."), save("Второй.")

    assert [d.id for d in storage.list_documents("local")] == [second.id, first.id]


def test_delete_removes_document_chat_and_bytes(database):
    saved = save()
    add_chat(database, saved.id)

    assert storage.delete_document(saved.id, "local") is True
    assert storage.delete_document(saved.id, "local") is False
    assert storage.get_document(saved.id, "local") is None
    assert count(database, "chats") == 0
    assert "МАРКЕР-УДАЛЕНИЯ".encode() not in database.read_bytes()


def test_another_owner_cannot_see_or_delete(database):
    saved = save()

    assert storage.get_document(saved.id, "other") is None
    assert storage.list_documents("other") == []
    assert storage.delete_document(saved.id, "other") is False
    assert storage.get_document(saved.id, "local") == saved


@pytest.mark.parametrize("hours, age, alive", [(None, 23, True), (None, 25, False), ("1", 2, False)])
def test_expired_documents_are_deleted(database, monkeypatch, hours, age, alive):
    now = storage.time.time()
    monkeypatch.setattr(storage.time, "time", lambda: now - age * 3600)
    saved = save()
    add_chat(database, saved.id)
    monkeypatch.setattr(storage.time, "time", lambda: now)
    if hours:
        monkeypatch.setenv("DOC_TTL_HOURS", hours)

    storage.purge_expired()

    assert count(database, "documents") == count(database, "chats") == int(alive)
    assert (storage.get_document(saved.id, "local") is not None) is alive
