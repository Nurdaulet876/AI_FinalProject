import json
import re
from pathlib import Path

import pytest

from app.analyze import AnalysisError, analyze_file, analyze_text, build_prompt, main
from app.extract import extract_text
from app.llm import FakeLLM
from app.redact import redact
from app.segment import segment

DATA = Path(__file__).parents[1] / "data"
GOLD = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "gold").glob("*.json"))]


@pytest.fixture(autouse=True)
def fake_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")


def assert_no_personal_data(sent, gold):
    squashed = " ".join(sent.split())
    digits = re.sub(r"[ \u00a0()-]", "", sent)
    for item in gold["pii"]:
        assert item["value"] not in squashed, (gold["file"], item["type"])
        if item["type"] in {"iin", "bin", "phone", "iban", "id_doc"}:
            assert re.sub(r"[ ()-]", "", item["value"]) not in digits, (gold["file"], item["type"])


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["file"])
def test_llm_receives_only_redacted_text(gold):
    llm = FakeLLM()

    result = analyze_file(DATA / "docs" / gold["file"], llm)

    assert len(llm.calls) == 1
    assert_no_personal_data(json.dumps(llm.calls[0]["system"], ensure_ascii=False), gold)
    assert_no_personal_data(llm.calls[0]["prompt"], gold)
    redacted = redact(extract_text(DATA / "docs" / gold["file"])).text
    assert llm.calls[0]["prompt"] == build_prompt(segment(redacted))
    assert result.mapping and result.redacted_text == redacted


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["file"])
def test_every_element_is_grounded(gold):
    analysis = analyze_file(DATA / "docs" / gold["file"], FakeLLM()).analysis

    assert analysis.items()
    assert all(item.clause_id and item.quote for item in analysis.items())
    assert analysis.grounded_ratio == 1


def test_mapping_is_not_in_repr():
    result = analyze_text("1.1 Почта: test.user@example.com.", FakeLLM())

    assert "test.user@example.com" not in repr(result)


@pytest.mark.parametrize("response", ["не JSON", '{"parties": [{"name": "SECRET"}]}'])
def test_invalid_answer_gives_error_without_its_text(response):
    with pytest.raises(AnalysisError) as caught:
        analyze_text("1.1 Текст.", FakeLLM(response=response))

    assert "SECRET" not in str(caught.value)
    assert caught.value.__suppress_context__


def test_empty_document_is_not_sent():
    llm = FakeLLM()

    with pytest.raises(AnalysisError):
        analyze_text("  \n ", llm)

    assert llm.calls == []


def test_cli_prints_analysis_without_personal_data(capsys):
    gold = next(g for g in GOLD if g["file"] == "rent_01.txt")

    assert main([str(DATA / "docs" / gold["file"])]) == 0

    output = capsys.readouterr().out
    assert json.loads(output)["risks"]
    assert "mapping" not in output
    assert_no_personal_data(output, gold)


@pytest.mark.parametrize("name", ["a.rtf", "missing.txt"])
def test_cli_reports_unreadable_file(name, tmp_path, capsys):
    assert main([str(tmp_path / name)]) == 2
    assert capsys.readouterr().err


def test_one_clause_can_carry_several_risk_categories():
    quote = "Исполнитель вправе отказаться в любой момент, сохранив аванс."
    risk = {
        "clause_id": "1.1",
        "quote": quote,
        "categories": ["unequal_termination", "non_refundable", "non_refundable"],
        "severity": "high",
        "explanation": "x",
    }
    empty = {key: [] for key in ("parties", "amounts", "deadlines", "obligations", "conflicts")}
    llm = FakeLLM(response=json.dumps({**empty, "risks": [risk]}, ensure_ascii=False))

    analysis = analyze_text(f"1.1 {quote}", llm).analysis

    (found,) = analysis.risks
    assert found.categories == ["unequal_termination", "non_refundable"] and found.verified
    # Пункт считается в оценке один раз, сколько бы категорий у него ни было.
    assert analysis.risk_score == 18
