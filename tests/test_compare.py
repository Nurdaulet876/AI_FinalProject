import json
import logging
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api
from app.compare import compare_risks, compare_texts, diff, match_clauses
from app.extract import extract_text
from app.llm import FakeLLM
from app.redact import redact_pair
from app.schemas import Risk
from app.segment import Clause, segment
from eval import run_compare

DATA = Path(__file__).parents[1] / "data" / "compare"
GOLD = run_compare.load_gold()

OLD = """1.1 Арендатор: Ковалева Марина Игоревна, тел. +7 700 000 11 01.
2.1 Арендная плата составляет 200 000 тенге в месяц.
2.2 За просрочку Арендатор уплачивает пеню 0,1% в день.
2.3 Арендатор вправе держать домашних животных.
"""
NEW = """1.1 Арендатор: Ковалева Марина Игоревна, тел. +7 700 000 11 01.
2.1 Арендная плата составляет 230 000 тенге в месяц.
2.2 За обработку платежа взимается сервисная комиссия 3%.
2.3 За просрочку Арендатор уплачивает пеню 0,1% в день.
"""


def statuses(old, new):
    return [
        (p.status, p.old and p.old.clause_id, p.new and p.new.clause_id)
        for p in match_clauses(segment(old), segment(new))
    ]


def test_renumbered_clause_is_not_a_change():
    assert statuses(OLD, NEW) == [
        ("unchanged", "1.1", "1.1"),
        ("changed", "2.1", "2.1"),
        ("added", None, "2.2"),
        ("unchanged", "2.2", "2.3"),
        ("removed", "2.3", None),
    ]


def test_rewritten_clause_keeps_its_number():
    old = "2.2 Работы сдаются Заказчику не позднее 30 июня."
    new = "2.2 Работы выполняются в разумный срок."

    assert statuses(old, new) == [("changed", "2.2", "2.2")]


def test_diff_keeps_labels_whole():
    segments = diff("Платит [ФИО_1] 200 тенге.", "Платит [ФИО_2] 200 тенге.")

    assert [(s.kind, s.text) for s in segments if s.kind != "same"] == [
        ("removed", "[ФИО_1]"),
        ("added", "[ФИО_2]"),
    ]
    assert "".join(s.text for s in segments if s.kind != "added") == "Платит [ФИО_1] 200 тенге."
    assert "".join(s.text for s in segments if s.kind != "removed") == "Платит [ФИО_2] 200 тенге."


def test_same_person_gets_one_label_in_both_versions():
    old, new, mapping = redact_pair(
        "Арендатор: Ковалева Марина Игоревна.",
        "Арендодатель: Серикбаев Даурен Маратович. Арендатор: Ковалева Марина Игоревна.",
    )

    label = next(k for k, v in mapping.items() if v.startswith("Ковалева"))
    assert label in old and label in new
    assert len(mapping) == 2
    assert "Ковалева" not in old + new


def test_model_receives_only_redacted_text():
    llm = FakeLLM()

    compare_texts(OLD, NEW, llm)

    assert len(llm.calls) == 3  # два анализа и одно объяснение
    sent = json.dumps(llm.calls, ensure_ascii=False)
    assert "Ковалева" not in sent and "700 000 11 01" not in sent


def test_changes_have_clause_ids_quotes_and_risks():
    comparison, mapping = compare_texts(OLD, NEW, FakeLLM())

    assert [(c.kind, c.old_clause_id, c.new_clause_id) for c in comparison.changes] == [
        ("changed", "2.1", "2.1"),
        ("added", None, "2.2"),
        ("removed", "2.3", None),
    ]
    assert all(c.verified for c in comparison.changes)
    assert comparison.changes[1].new_quote and not comparison.changes[1].old_quote
    assert [(r.kind, r.new_clause_id) for r in comparison.risk_changes] == [("appeared", "2.2")]
    assert comparison.new_score - comparison.old_score == 7
    assert comparison.unchanged == 2
    assert "Ковалева Марина Игоревна" in mapping.values()


def test_identical_versions_need_no_explanation():
    llm = FakeLLM()

    comparison, _ = compare_texts(OLD, OLD, llm)

    assert comparison.changes == [] and comparison.risk_changes == []
    assert comparison.old_score == comparison.new_score
    assert len(llm.calls) == 2


class InventingLLM(FakeLLM):
    """Выдумывает цитату в объяснении."""

    def generate_json(self, *, system, prompt, schema, validate=None):
        text = super().generate_json(system=system, prompt=prompt, schema=schema, validate=validate)
        if "changes" in schema["properties"]:
            data = json.loads(text)
            data["changes"][0]["new_quote"] = "такого в договоре нет"
            del data["changes"][1]
            return json.dumps(data, ensure_ascii=False)
        return text


def test_invented_or_missing_explanation_is_not_verified():
    comparison, _ = compare_texts(OLD, NEW, InventingLLM())

    assert [c.verified for c in comparison.changes] == [False, False, True]
    assert comparison.changes[1].summary == ""


def risk(clause_id, severity="med", category="penalty"):
    return Risk(clause_id=clause_id, quote="q", categories=[category], severity=severity, explanation="")


def test_risk_changes():
    pairs = match_clauses(
        [Clause("1", "пеня один процент"), Clause("2", "штраф сто тенге"), Clause("3", "без изменений")],
        [Clause("1", "пеня два процента"), Clause("3", "без изменений"), Clause("4", "совсем новое")],
    )

    changes, old_score, new_score = compare_risks(
        pairs,
        [risk("1"), risk("2", "high")],
        [risk("1", "high"), risk("3"), risk("4")],
    )

    assert sorted((c.kind, c.old_clause_id, c.new_clause_id) for c in changes) == [
        ("appeared", None, "4"),
        ("changed", "1", "1"),
        ("disappeared", "2", None),
    ]
    # Риск неизменённого пункта 3 учтён в обеих оценках, хотя в старом анализе его нет.
    assert (old_score, new_score) == (7 + 18 + 7, 18 + 7 + 7)


# ───────────── API ─────────────


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("AUTH_SECRET", "test-secret-" + "x" * 32)
    return tmp_path / "test.db"


def post(client, consent="true", old=OLD, new=NEW):
    files = {"old_file": ("old.txt", old.encode()), "new_file": ("Ковалева.txt", new.encode())}
    return client.post("/compare", files=files, data={"consent": consent})


@pytest.fixture
def client():
    with TestClient(api.app) as client:
        yield client


def sign_in(client):
    credentials = {"email": "user@example.com", "password": "correct-horse-battery"}
    client.post("/auth/register", json=credentials)
    login = {"username": credentials["email"], "password": credentials["password"]}
    assert client.post("/auth/login", data=login).status_code == 204


def test_compare_requires_login_and_consent(client):
    assert post(client).status_code == 401
    sign_in(client)
    assert post(client, consent="false").status_code == 400
    assert client.post("/compare", data={"consent": "true"}).status_code == 400


def test_comparison_is_returned_and_not_stored(client, environment, caplog, capfd):
    sign_in(client)
    caplog.set_level(logging.DEBUG)

    response = post(client)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "Ковалева Марина Игоревна" in response.json()["mapping"].values()
    assert client.get("/documents").json() == []
    connection = sqlite3.connect(environment)
    assert connection.execute("SELECT COUNT(*) FROM documents").fetchone() == (0,)
    connection.close()
    assert "домашних".encode() not in environment.read_bytes()
    output = caplog.text + "".join(capfd.readouterr())
    assert "Ковалева" not in output and "домашних" not in output


def test_model_failure_is_502(client, monkeypatch):
    sign_in(client)
    monkeypatch.setattr(api, "get_llm", lambda **options: FakeLLM(response="{"))

    assert post(client).status_code == 502


# ───────────── Данные и метрики ─────────────


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["name"])
def test_gold_references_existing_clauses(gold):
    old, new = (
        {c.clause_id for c in segment(extract_text(DATA / f"{gold['name']}_{v}.txt"))} for v in ("v1", "v2")
    )

    for item in [*gold["changes"], *gold["risk_changes"]]:
        assert item["old_clause_id"] is None or item["old_clause_id"] in old
        assert item["new_clause_id"] is None or item["new_clause_id"] in new


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["name"])
def test_all_known_changes_are_found(gold):
    old, new = (extract_text(DATA / f"{gold['name']}_{v}.txt") for v in ("v1", "v2"))

    comparison, _ = compare_texts(old, new, FakeLLM())

    result = run_compare.score(gold, comparison)
    for key in ("change_precision", "change_recall"):
        assert result[key][0] == result[key][1] == len(gold["changes"])


def test_compare_eval_writes_a_separate_report(tmp_path):
    report = run_compare.evaluate(FakeLLM(), tmp_path)

    assert report["metrics"]["change_recall"]["value"] == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["compare-fake.json", "compare-fake.md"]
