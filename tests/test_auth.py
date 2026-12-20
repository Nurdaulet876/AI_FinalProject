import json
import logging
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api, auth

DATA = Path(__file__).parents[1] / "data"
GOLD = sorted((DATA / "gold").glob("*.json"))
CONTRACT = "1.1 Арендатор: Ковалева Марина Игоревна. Пеня 1% в день."
PASSWORD = "correct-horse-battery"
EMAIL_A, EMAIL_B = "anna@example.com", "boris@example.com"


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET", "test-secret-" + "x" * 32)
    monkeypatch.delenv("DOC_TTL_HOURS", raising=False)
    return tmp_path / "test.db"


@pytest.fixture
def client():
    """Запуск приложения и клиент без входа."""
    with TestClient(api.app) as client:
        yield client


def register(client, email=EMAIL_A, password=PASSWORD, **extra):
    return client.post("/auth/register", json={"email": email, "password": password, **extra})


def login(client, email=EMAIL_A, password=PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def signed_in(email):
    """Отдельный клиент со своей cookie; приложение уже запущено фикстурой client."""
    user = TestClient(api.app)
    assert register(user, email).status_code == 201
    assert login(user, email).status_code == 204
    return user


def upload(client, content=CONTRACT.encode(), name="dogovor.txt"):
    return client.post("/documents", files={"file": (name, content)}, data={"consent": "true"})


def test_register_stores_only_a_password_hash(client, environment):
    response = register(client, is_superuser=True)

    assert response.status_code == 201
    assert response.json()["email"] == EMAIL_A
    assert response.json()["is_superuser"] is False
    assert "password" not in response.text
    connection = sqlite3.connect(environment)
    (hashed,) = connection.execute("SELECT hashed_password FROM user").fetchone()
    connection.close()
    assert hashed.startswith("$argon2")
    assert PASSWORD.encode() not in environment.read_bytes()


def test_same_email_cannot_register_twice(client):
    register(client)

    response = register(client, EMAIL_A.upper())

    assert response.status_code == 400
    assert response.json()["detail"] == "REGISTER_USER_ALREADY_EXISTS"


@pytest.mark.parametrize("password", ["short", EMAIL_A], ids=["short", "same-as-email"])
def test_weak_password_is_rejected(client, password):
    response = register(client, password=password)

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "REGISTER_INVALID_PASSWORD"


def test_login_sets_an_http_only_cookie(client):
    register(client)

    response = login(client)

    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("sd_session=")
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/users/me").json()["email"] == EMAIL_A
    assert client.get("/documents").status_code == 200


@pytest.mark.parametrize(
    "email, password", [(EMAIL_A, "wrong-password"), (EMAIL_B, PASSWORD)], ids=["password", "email"]
)
def test_wrong_credentials_are_rejected(client, email, password):
    register(client)

    response = login(client, email, password)

    assert response.status_code == 400
    assert response.json()["detail"] == "LOGIN_BAD_CREDENTIALS"
    assert "set-cookie" not in response.headers
    assert client.get("/documents").status_code == 401


def test_logout_ends_the_session(client):
    user = signed_in(EMAIL_A)

    assert user.post("/auth/logout").status_code == 204
    assert user.get("/documents").status_code == 401


def test_forged_cookie_is_rejected(client):
    client.cookies.set("sd_session", "not-a-token")

    assert client.get("/documents").status_code == 401


@pytest.mark.parametrize(
    "method, path, kwargs",
    [
        ("get", "/users/me", {}),
        ("get", "/documents", {}),
        ("post", "/documents", {"files": {"file": ("a.txt", b"text")}, "data": {"consent": "true"}}),
        ("get", "/documents/{id}", {}),
        ("delete", "/documents/{id}", {}),
        ("get", "/documents/{id}/chat", {}),
        ("post", "/documents/{id}/chat", {"json": {"question": "Пеня?"}}),
    ],
)
def test_requires_login(client, method, path, kwargs):
    document_id = upload(signed_in(EMAIL_A)).json()["id"]

    response = client.request(method, path.format(id=document_id), **kwargs)

    assert response.status_code == 401


def test_user_cannot_reach_another_users_document(client):
    anna, boris = signed_in(EMAIL_A), signed_in(EMAIL_B)
    document_id = upload(boris).json()["id"]
    path = f"/documents/{document_id}"

    assert anna.get("/documents").json() == []
    assert anna.get(path).status_code == 404
    assert anna.get(f"{path}/chat").status_code == 404
    assert anna.post(f"{path}/chat", json={"question": "Какая пеня?"}).status_code == 404
    assert anna.delete(path).status_code == 404

    assert boris.get(path).status_code == 200
    assert boris.get(f"{path}/chat").json() == []
    assert [d["id"] for d in boris.get("/documents").json()] == [document_id]
    assert boris.post(f"{path}/chat", json={"question": "Какая пеня в день?"}).status_code == 200
    assert boris.delete(path).status_code == 204


@pytest.mark.parametrize("gold_path", GOLD[:3], ids=lambda path: path.stem)
def test_mapping_is_not_stored_for_signed_in_users(client, environment, gold_path):
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    content = (DATA / "docs" / gold["file"]).read_bytes()

    response = upload(signed_in(EMAIL_A), content, gold["file"])

    assert response.status_code == 201
    stored = environment.read_bytes()
    for value in [*response.json()["mapping"].values(), *(item["value"] for item in gold["pii"])]:
        assert value.encode() not in stored


def test_email_and_password_are_not_logged(client, caplog, capfd):
    caplog.set_level(logging.DEBUG)

    user = signed_in(EMAIL_A)
    upload(user)
    login(client, EMAIL_A, "wrong-password")

    output = caplog.text + "".join(capfd.readouterr())
    for secret in ("anna@", PASSWORD, "wrong-password", "Ковалева"):
        assert secret not in output


def test_empty_secret_is_replaced_by_a_temporary_one(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "")

    secret = auth.session_secret()

    assert len(secret) >= 32
    assert auth.session_secret() == secret
