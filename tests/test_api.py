import json
import logging
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api, storage
from app.llm import CachedLLM, FakeLLM, GeminiLLM, LLMError, LLMRateLimitError, LLMUnavailableError, get_llm

DATA = Path(__file__).parents[1] / "data"
GOLD = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "gold").glob("*.json"))]
CONTRACT = "1.1 Арендатор: Ковалева Марина Игоревна. Пеня 1% в день, СЕКРЕТНЫЙ-ПУНКТ."


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("DOC_TTL_HOURS", raising=False)
    monkeypatch.setenv("AUTH_SECRET", "test-secret-" + "x" * 32)
    temporary = tmp_path / "uploads"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    return tmp_path


@pytest.fixture
def client():
    """Клиент с выполненным входом; изоляция и отказ без входа — в test_auth.py."""
    with TestClient(api.app) as client:
        credentials = {"email": "user@example.com", "password": "correct-horse-battery"}
        assert client.post("/auth/register", json=credentials).status_code == 201
        login = {"username": credentials["email"], "password": credentials["password"]}
        assert client.post("/auth/login", data=login).status_code == 204
        yield client


def upload(client, content=CONTRACT, name="dogovor.txt", consent="true"):
    if isinstance(content, str):
        content = content.encode()
    data = {} if consent is None else {"consent": consent}
    return client.post("/documents", files={"file": (name, content)}, data=data)


def database(path):
    return (path / "test.db").read_bytes()


@pytest.mark.parametrize("consent", [None, "", "false", "1"])
def test_upload_without_consent_is_rejected(client, consent):
    response = upload(client, consent=consent)

    assert response.status_code == 400
    assert client.get("/documents").json() == []


def test_upload_returns_analysis_and_mapping_once(client):
    response = upload(client)

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["mapping"] == {"[ФИО_1]": "Ковалева Марина Игоревна"}
    assert body["risk_score"] == body["analysis"]["risk_score"] == 18
    assert "Ковалева" not in json.dumps(body["clauses"], ensure_ascii=False)

    detail = client.get(f"/documents/{body['id']}").json()
    assert detail == {key: value for key, value in body.items() if key != "mapping"}
    (summary,) = client.get("/documents").json()
    assert summary["id"] == body["id"] and "analysis" not in summary


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["file"])
def test_mapping_and_personal_data_are_not_stored(client, environment, gold):
    content = (DATA / "docs" / gold["file"]).read_bytes()

    response = upload(client, content, gold["file"])

    assert response.status_code == 201
    stored = database(environment)
    for value in [*response.json()["mapping"].values(), *(item["value"] for item in gold["pii"])]:
        assert value.encode() not in stored


@pytest.mark.parametrize("path", sorted((DATA / "docs").glob("*_*")), ids=lambda path: path.name)
def test_list_shows_type_and_number_of_risks(client, path):
    body = upload(client, path.read_bytes(), path.name).json()

    (summary,) = client.get("/documents").json()

    assert summary["doc_type"] == path.name.split("_")[0]
    assert summary["risk_count"] == len(body["analysis"]["risks"])


@pytest.mark.parametrize("text", ["1. Расчёт производится ежемесячно.", "Просто письмо"])
def test_unknown_document_type_is_other(client, text):
    assert upload(client, text).json()["doc_type"] == "other"


def test_file_name_is_not_stored(client, environment):
    body = upload(client, name="Договор Ковалевой.txt").json()

    assert body["name"] == "Документ.txt"
    assert "Ковалевой".encode() not in database(environment)


def test_deleted_document_is_gone(client, environment):
    document_id = upload(client).json()["id"]

    assert client.delete(f"/documents/{document_id}").status_code == 204
    assert client.get(f"/documents/{document_id}").status_code == 404
    assert client.delete(f"/documents/{document_id}").status_code == 404
    assert client.get("/documents").json() == []
    assert "СЕКРЕТНЫЙ-ПУНКТ".encode() not in database(environment)


@pytest.mark.parametrize(
    "content, name, status",
    [
        (b"text", "a.rtf", 400),
        (b"   \n", "a.txt", 400),
        (b"not a pdf", "a.pdf", 400),
        (b"not a docx", "a.docx", 400),
        (b"x" * (api.MAX_UPLOAD_BYTES + 1), "a.txt", 413),
    ],
    ids=["format", "empty", "broken-pdf", "broken-docx", "too-big"],
)
def test_bad_files_are_rejected(client, environment, content, name, status):
    assert upload(client, content, name).status_code == status
    assert client.get("/documents").json() == []
    assert list((environment / "uploads").iterdir()) == []


def test_missing_file_is_rejected(client):
    assert client.post("/documents", data={"consent": "true"}).status_code == 400


def test_temporary_file_is_removed(client, environment):
    assert upload(client).status_code == 201

    assert list((environment / "uploads").iterdir()) == []


def test_model_failure_saves_nothing(client, monkeypatch):
    monkeypatch.setattr(api, "get_llm", lambda **options: FakeLLM(response="{"))

    assert upload(client).status_code == 502
    assert client.get("/documents").json() == []


def test_logs_have_only_id_size_and_time(client, caplog, capfd):
    caplog.set_level(logging.DEBUG)

    document_id = upload(client, name="Ковалева.txt").json()["id"]
    client.delete(f"/documents/{document_id}")

    ours = [r.getMessage() for r in caplog.records if r.name == "smartdocument"]
    assert ours[0].startswith(f"uploaded id={document_id} size={len(CONTRACT.encode())} time=")
    assert ours[1] == f"deleted id={document_id}"
    output = caplog.text + "".join(capfd.readouterr())
    assert "Ковалева" not in output and "СЕКРЕТНЫЙ" not in output


def test_unexpected_error_is_logged_without_its_text(client, monkeypatch, caplog, capfd):
    def fail(*args):
        raise RuntimeError("СЕКРЕТНЫЙ-ПУНКТ")

    monkeypatch.setattr(storage, "save_document", fail)

    response = upload(client)

    assert response.status_code == 500
    output = response.text + caplog.text + "".join(capfd.readouterr())
    assert "RuntimeError" in output and "СЕКРЕТНЫЙ" not in output


def test_api_does_not_use_the_disk_cache(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    assert isinstance(get_llm(cache=False), GeminiLLM)
    assert isinstance(get_llm(), CachedLLM)


def ask(client, document_id, question):
    return client.post(f"/documents/{document_id}/chat", json={"question": question})


def test_chat_answers_with_a_clause_and_keeps_history(client, environment, caplog):
    caplog.set_level(logging.DEBUG)
    document_id = upload(client).json()["id"]

    response = ask(client, document_id, "Какая пеня в день? Мой email petr@example.com")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["reply"]["found"]
    assert body["reply"]["citations"][0]["clause_id"] == "1.1"
    assert list(body["mapping"].values()) == ["petr@example.com"]
    history = client.get(f"/documents/{document_id}/chat").json()
    assert [message["role"] for message in history] == ["user", "bot"]
    assert history[0]["text"] == body["question"]
    assert b"petr@example.com" not in database(environment)
    assert "petr@" not in caplog.text and "пеня" not in caplog.text


@pytest.mark.parametrize("question", ["  ", "а" * 1001], ids=["empty", "too-long"])
def test_bad_question_is_rejected(client, question):
    document_id = upload(client).json()["id"]

    assert ask(client, document_id, question).status_code == 400


def test_chat_of_missing_document(client):
    assert ask(client, "нет", "Пеня?").status_code == 404
    assert client.get("/documents/нет/chat").status_code == 404


def test_chat_model_failure_saves_nothing(client, monkeypatch):
    document_id = upload(client).json()["id"]
    monkeypatch.setattr(api, "get_llm", lambda **options: FakeLLM(response="{"))

    assert ask(client, document_id, "Какая пеня в день?").status_code == 502
    assert client.get(f"/documents/{document_id}/chat").json() == []


def test_eval_report_is_served_without_examples(client, tmp_path, monkeypatch):
    cell = {"value": 0.5, "num": 1, "den": 2}
    report = {
        "meta": {"model": "m", "documents": 18, "questions": 38, "date": "2026-12-19T21:17:15+00:00"},
        "metrics": [{"key": "fields", "label": "Поля", "baseline": cell, "pipeline": cell}],
        "judge": {"checked": 22, "agreed": 20},
        "worst": [{"got": "цитата из договора"}],
    }
    path = tmp_path / "latest.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(api, "EVAL_REPORT", path)

    response = client.get("/eval/latest")

    assert response.status_code == 200
    assert response.json()["metrics"][0]["pipeline"] == cell
    assert "worst" not in response.json()


@pytest.mark.parametrize("content", [None, "{не json", "{}"], ids=["missing", "broken", "empty"])
def test_missing_or_broken_eval_report_is_404(client, tmp_path, monkeypatch, content):
    path = tmp_path / "latest.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(api, "EVAL_REPORT", path)

    response = client.get("/eval/latest")

    assert response.status_code == 404
    assert "run_eval" in response.json()["detail"]


@pytest.mark.parametrize(
    "error, status",
    [
        (LLMUnavailableError("Claude API: ошибка 529 overloaded_error"), 503),
        (LLMRateLimitError("Gemini API: ошибка 429 RESOURCE_EXHAUSTED"), 429),
        (LLMError("Не задан ANTHROPIC_API_KEY"), 502),
    ],
    ids=["overloaded", "rate-limit", "other"],
)
def test_chat_model_failure_is_friendly_and_can_be_retried(client, monkeypatch, caplog, error, status):
    document = upload(client).json()["id"]
    requested = []

    def failing(**options):
        requested.append(options)
        return FakeLLM(error=error)

    monkeypatch.setattr(api, "get_llm", failing)
    question = {"question": "Какая пеня?"}
    response = client.post(f"/documents/{document}/chat", json=question)

    assert response.status_code == status
    assert response.json() == {"detail": error.public}
    assert str(error) in caplog.text and "Какая пеня" not in caplog.text
    assert requested == [{"cache": False, "interactive": True}]
    assert client.get(f"/documents/{document}/chat").json() == []

    # Повтор того же вопроса после сбоя: в истории одна пара сообщений.
    monkeypatch.setattr(api, "get_llm", lambda **options: FakeLLM())
    assert client.post(f"/documents/{document}/chat", json=question).status_code == 200
    assert len(client.get(f"/documents/{document}/chat").json()) == 2


def test_upload_during_overload_is_friendly(client, monkeypatch):
    error = LLMUnavailableError("Claude API: ошибка 529 overloaded_error")
    monkeypatch.setattr(api, "get_llm", lambda **options: FakeLLM(error=error))

    response = upload(client)

    assert response.status_code == 503
    assert response.json() == {"detail": error.public}
    assert client.get("/documents").json() == []
