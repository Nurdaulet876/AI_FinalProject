import csv
import json
import re

import pytest

from app.llm import FakeLLM
from eval import metrics, run_eval


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    for name in ("DOC_TTL_HOURS", "RAG_TOP_K", "RAG_MIN_SCORE"):
        monkeypatch.delenv(name, raising=False)


def test_pii_recall_and_precision():
    text = "Арендатор: Ковалева Марина Игоревна, email m@example.com, ключ XK-12."
    gold = [
        {"type": "name", "value": "Ковалева Марина Игоревна"},
        {"type": "email", "value": "m@example.com"},
        {"type": "id_doc", "value": "XK-12"},
    ]

    result = metrics.score_pii(text, gold)

    assert result["counts"]["name"] == {"found": 1, "total": 1, "correct": 1, "predicted": 1}
    assert result["counts"]["id_doc"]["found"] == 0
    assert [kind for kind, _ in result["missed"]] == ["id_doc"]


@pytest.mark.parametrize(
    "text",
    ["до 10 марта 2026 года", "10.03.2026", "March 10, 2026", "10th March 2026", "2026-03-10"],
)
def test_dates_are_read_in_any_form(text):
    assert metrics.dates_in(text) == {"2026-03-10"}


def test_field_scores():
    gold = {
        "amounts": [{"value": 250000, "clause_id": "3.1"}],
        "deadlines": [{"value": "2 дня", "clause_id": "4.1"}, {"value": "2026-05-20", "clause_id": "2.1"}],
        "parties": [{"name": "ТОО «Пульс Фит»", "clause_id": "1.1"}],
    }
    predicted = {
        "amounts": [{"value": "250 000"}],
        "deadlines": [{"value": "2 дня", "clause_id": "п. 4.1"}],
        "parties": [{"name": 'ТОО "Пульс Фит"'}],
    }

    counts = metrics.score_fields(gold, predicted)["counts"]

    assert counts == {"amounts": (1, 1), "dates": (1, 2), "parties": (1, 1)}


def test_each_gold_risk_is_matched_once():
    gold = [{"category": "penalty", "severity": "high", "clause_id": "3.5"}]
    predicted = [
        {"category": "penalty", "severity": "med", "clause_id": "п. 3.5"},
        {"category": "penalty", "severity": "high", "clause_id": "3.5"},
    ]

    result = metrics.score_risks(gold, predicted)

    assert (result["matched"], result["predicted"], result["severity_ok"]) == (1, 2, 0)


def test_baseline_answer_is_parsed_leniently():
    parsed = metrics.parse_baseline('Вот разбор:\n```json\n{"risks": [{"category": "penalty"}, 5]}\n```')

    assert parsed["risks"] == [{"category": "penalty"}] and parsed["amounts"] == []
    assert metrics.parse_baseline("не знаю") is None


class JudgingLLM(FakeLLM):
    """FakeLLM, который ещё и ставит оценки."""

    def generate_json(self, *, system, prompt, schema, validate=None):
        if "score" not in schema.get("properties", {}):
            return super().generate_json(system=system, prompt=prompt, schema=schema, validate=validate)
        self.calls.append({"system": system, "prompt": prompt})
        return json.dumps({"score": 2, "reason": "ок"})


def read_csv(path):
    return list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))


def test_run_on_two_documents(tmp_path):
    llm = JudgingLLM()

    report = run_eval.evaluate(llm, limit=2, results=tmp_path, judge=True)

    assert report["meta"]["documents"] == 2
    for extension in ("md", "json"):
        named = (tmp_path / f"fake.{extension}").read_bytes()
        assert named == (tmp_path / f"latest-fake.{extension}").read_bytes()
    assert json.loads((tmp_path / "latest-fake.json").read_text(encoding="utf-8")) == report
    assert len(report["worst"]) <= 10
    keys = {row["key"] for row in report["metrics"]}
    assert {"fields", "risk_precision", "risk_recall", "grounding", "chat_clause", "refusal"} <= keys

    # Ни одно персональное значение, которое умеет находить redact, не ушло в модель.
    sent = json.dumps(llm.calls, ensure_ascii=False)
    gold = run_eval.load_gold(2)
    values = [i["value"] for g in gold for i in g["pii"] if i["type"] in {"iin", "phone", "email", "iban"}]
    assert [value for value in values if value in sent] == []


def test_my_score_overrides_the_judge(tmp_path):
    run_eval.evaluate(JudgingLLM(), limit=2, results=tmp_path, judge=True)
    path = tmp_path / "judge_review-fake.csv"
    lines = read_csv(path)
    chosen = [line for line in lines if line["review"] == "проверить"]
    assert len(chosen) == 10
    target = next(line for line in chosen if line["judge_score"] == "2")
    text = path.read_text(encoding="utf-8-sig")
    # my_score — пустая колонка сразу после judge_score.
    text = re.sub(
        rf"^({target['id']};{target['system']};проверить;2;)(;)",
        r"\g<1>0\2",
        text,
        flags=re.M,
    )
    path.write_text(text, encoding="utf-8-sig", newline="")

    report = run_eval.evaluate(JudgingLLM(), limit=2, results=tmp_path, judge=True)

    assert report["judge"] == {"file": path.name, "checked": 1, "agreed": 0, "agreement": 0.0}
    kept = [line for line in read_csv(path) if line["my_score"]]
    assert [(line["id"], line["system"], line["my_score"]) for line in kept] == [(target["id"], target["system"], "0")]


class NamedLLM(JudgingLLM):
    name = "gemini"
    model = "models/light 1"


@pytest.mark.parametrize("limit, name, latest", [(1, "models-light-1-limit", "latest-limit")])
def test_report_is_named_after_the_model(tmp_path, limit, name, latest):
    run_eval.evaluate(NamedLLM(), limit=limit, results=tmp_path, judge=False)

    assert (tmp_path / f"{name}.json").read_bytes() == (tmp_path / f"{latest}.json").read_bytes()
    assert not (tmp_path / "latest.json").exists()


def test_full_run_is_copied_to_latest(tmp_path):
    run_eval.evaluate(NamedLLM(), results=tmp_path, judge=False)

    assert (tmp_path / "models-light-1.md").read_bytes() == (tmp_path / "latest.md").read_bytes()


def test_table_has_every_metric_of_the_plan(tmp_path):
    report = run_eval.evaluate(FakeLLM(), limit=2, results=tmp_path)

    rows = {row["key"]: row for row in report["metrics"]}
    expected = {"fields", "risk_precision", "risk_recall", "grounding", "chat_score", "chat_clause", "refusal"}
    expected |= {f"pii_{m}_{kind}" for m in ("recall", "precision") for kind in ["all", *report["pii"]]}
    assert expected <= set(rows)
    table = (tmp_path / "latest-fake.md").read_text(encoding="utf-8")
    assert all(f"| {rows[key]['label']} |" in table for key in expected)


@pytest.mark.parametrize(
    "gold_value, predicted, matched",
    [
        ("non_refundable", {"categories": ["unequal_termination", "non_refundable"]}, 1),
        (["vague_term", "penalty"], {"category": "penalty"}, 1),
        ("penalty", {"categories": ["vague_term"]}, 0),
        ("penalty", {"categories": None}, 0),
    ],
    ids=["model-list", "gold-list", "no-common", "junk"],
)
def test_risk_matches_by_clause_and_any_category(gold_value, predicted, matched):
    gold = [{"category": gold_value, "severity": "high", "clause_id": "5.1"}]

    result = metrics.score_risks(gold, [{**predicted, "clause_id": "5.1", "severity": "high"}])

    assert result["matched"] == matched


@pytest.mark.parametrize(
    "found, matched, predicted",
    [
        (["5.1"], 1, 1),
        (["5.2"], 1, 1),
        (["5.1", "5.2"], 1, 1),
        (["5.2", "5.2"], 1, 2),
        (["5.3"], 0, 1),
    ],
    ids=["first", "second", "both-sides", "duplicate-is-false", "other-clause"],
)
def test_paired_risk_accepts_any_listed_clause(found, matched, predicted):
    gold = [{"category": "unequal_termination", "severity": "high", "clause_id": ["5.1", "5.2"]}]
    items = [{"categories": ["unequal_termination"], "severity": "high", "clause_id": c} for c in found]

    result = metrics.score_risks(gold, items)

    assert (result["matched"], result["predicted"], result["total"]) == (matched, predicted, 1)
