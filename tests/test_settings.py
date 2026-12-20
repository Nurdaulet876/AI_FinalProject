import logging
import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import api, storage

PASSWORD = "correct-horse-battery"
EMAIL_A, EMAIL_B = "anna.unique@example.com", "boris.unique@example.com"


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("AUTH_SECRET", "test-secret-" + "x" * 32)
    monkeypatch.delenv("DOC_TTL_HOURS", raising=False)
    return tmp_path / "test.db"


@pytest.fixture
def client():
    with TestClient(api.app) as client:
        yield client


def signed_in(email):
    user = TestClient(api.app)
    credentials = {"email": email, "password": PASSWORD}
    assert user.post("/auth/register", json=credentials).status_code == 201
    assert user.post("/auth/login", data={"username": email, "password": PASSWORD}).status_code == 204
    return user


def upload(user, marker):
    text = f"1.1 Пеня 1% в день, {marker}."
    response = user.post("/documents", files={"file": ("a.txt", text.encode())}, data={"consent": "true"})
    assert response.status_code == 201
    return response.json()["id"]


def delete_account(user, password=PASSWORD):
    return user.request("DELETE", "/account", json={"password": password})


def later(monkeypatch, **age):
    # Только часы storage: общий time.time подменять нельзя, клиент выбросил бы cookie.
    now = storage.time.time() + timedelta(**age).total_seconds()
    monkeypatch.setattr(storage, "time", SimpleNamespace(time=lambda: now))


def rows(path, table):
    connection = sqlite3.connect(path)
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        connection.close()


def lifetime(user):
    (document,) = user.get("/documents").json()
    return datetime.fromisoformat(document["expires_at"]) - datetime.fromisoformat(document["created_at"])


def test_default_retention_is_one_day(client):
    user = signed_in(EMAIL_A)
    upload(user, "МАРКЕР")

    assert user.get("/settings").json() == {"retention_days": None, "default_hours": 24}
    assert lifetime(user) == timedelta(days=1)


@pytest.mark.parametrize("days", [1, 7, 30])
def test_ttl_follows_the_users_setting(client, environment, monkeypatch, days):
    chosen, default = signed_in(EMAIL_A), signed_in(EMAIL_B)
    assert chosen.patch("/settings", json={"retention_days": days}).json()["retention_days"] == days
    upload(chosen, "ПЕРВЫЙ")
    upload(default, "ВТОРОЙ")
    assert lifetime(chosen) == timedelta(days=days)

    later(monkeypatch, days=days, hours=-1)
    assert len(chosen.get("/documents").json()) == 1
    assert len(default.get("/documents").json()) == (1 if days == 1 else 0)

    later(monkeypatch, hours=2)
    assert chosen.get("/documents").json() == []
    assert rows(environment, "documents") == 0


def test_shorter_retention_deletes_old_documents_at_once(client, environment, monkeypatch):
    user = signed_in(EMAIL_A)
    user.patch("/settings", json={"retention_days": 7})
    upload(user, "СТАРЫЙ-ДОКУМЕНТ")
    later(monkeypatch, days=3)

    user.patch("/settings", json={"retention_days": 1})

    assert rows(environment, "documents") == 0
    assert "СТАРЫЙ-ДОКУМЕНТ".encode() not in environment.read_bytes()


@pytest.mark.parametrize("days", [0, 2, 365, None, "7 days"])
def test_other_retention_values_are_rejected(client, days):
    assert signed_in(EMAIL_A).patch("/settings", json={"retention_days": days}).status_code == 422


@pytest.mark.parametrize("method, path", [("get", "/settings"), ("patch", "/settings"), ("get", "/export"), ("delete", "/account")])
def test_requires_login(client, method, path):
    body = {"json": {"retention_days": 7, "password": PASSWORD}} if method != "get" else {}

    assert client.request(method, path, **body).status_code == 401


def test_export_has_only_own_data(client):
    anna, boris = signed_in(EMAIL_A), signed_in(EMAIL_B)
    document_id = upload(anna, "МАРКЕР-АННЫ")
    upload(boris, "МАРКЕР-БОРИСА")
    anna.post(f"/documents/{document_id}/chat", json={"question": "Какая пеня в день?"})

    response = anna.get("/export")

    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["email"] == EMAIL_A
    (document,) = body["documents"]
    assert document["id"] == document_id
    assert [message["role"] for message in document["chat"]] == ["user", "bot"]
    assert "МАРКЕР-АННЫ" in response.text and "МАРКЕР-БОРИСА" not in response.text
    assert "argon2" not in response.text and "password" not in response.text


def test_wrong_password_deletes_nothing(client, environment):
    user = signed_in(EMAIL_A)
    upload(user, "МАРКЕР")

    assert delete_account(user, "wrong-password").status_code == 400
    assert user.get("/users/me").status_code == 200
    assert rows(environment, "documents") == 1


def test_deleted_account_leaves_no_data(client, environment, caplog, capfd):
    anna, boris = signed_in(EMAIL_A), signed_in(EMAIL_B)
    anna.patch("/settings", json={"retention_days": 30})
    document_id = upload(anna, "МАРКЕР-АННЫ")
    anna.post(f"/documents/{document_id}/chat", json={"question": "Какая пеня в день?"})
    upload(boris, "МАРКЕР-БОРИСА")
    cookie = anna.cookies["sd_session"]
    assert rows(environment, "embeddings") > 0
    caplog.set_level(logging.DEBUG)

    response = delete_account(anna)

    assert response.status_code == 204
    assert 'sd_session=""' in response.headers["set-cookie"]
    stored = environment.read_bytes()
    assert EMAIL_A.encode() not in stored and "МАРКЕР-АННЫ".encode() not in stored
    assert rows(environment, "user") == rows(environment, "documents") == 1
    assert rows(environment, "chats") == rows(environment, "user_settings") == 0
    assert len(boris.get("/documents").json()) == 1

    anna.cookies.set("sd_session", cookie)
    assert anna.get("/documents").status_code == 401
    login = {"username": EMAIL_A, "password": PASSWORD}
    assert client.post("/auth/login", data=login).status_code == 400
    assert "anna.unique" not in caplog.text + "".join(capfd.readouterr())


def test_nothing_is_saved_for_a_deleted_owner(environment):
    storage.delete_owner("gone")

    with pytest.raises(storage.OwnerDeletedError):
        storage.save_document("gone", "d.txt", "ПОЗДНИЙ-ДОКУМЕНТ", [], _empty_analysis())
    with pytest.raises(storage.OwnerDeletedError):
        storage.set_retention("gone", 7)
    assert rows(environment, "documents") == rows(environment, "user_settings") == 0


def _empty_analysis():
    return storage.Analysis(parties=[], amounts=[], deadlines=[], obligations=[], risks=[], conflicts=[])
