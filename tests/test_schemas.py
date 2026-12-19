import json

import pytest
from pydantic import ValidationError

from app.schemas import Analysis, Party, Risk, llm_json_schema

SOURCE = {"clause_id": "1.1", "quote": "цитата"}


def risk(severity="high", category="penalty", **extra):
    fields = {**SOURCE, "category": category, "severity": severity, "explanation": "", **extra}
    return Risk(**fields)


def analysis(risks):
    empty = dict.fromkeys(("parties", "amounts", "deadlines", "obligations", "conflicts"), [])
    return Analysis(**empty, risks=risks)


@pytest.mark.parametrize("missing", ["clause_id", "quote"])
def test_every_element_needs_clause_and_quote(missing):
    for value in (None, ""):
        with pytest.raises(ValidationError):
            Party(**{**SOURCE, missing: value}, role="r", name="n")
    with pytest.raises(ValidationError):
        Party(**{k: v for k, v in SOURCE.items() if k != missing}, role="r", name="n")


@pytest.mark.parametrize("fields", [{"category": "other"}, {"severity": "low"}])
def test_risk_outside_taxonomy_is_rejected(fields):
    with pytest.raises(ValidationError):
        risk(**fields)


@pytest.mark.parametrize("high, med, score", [(0, 0, 0), (1, 2, 32), (6, 0, 100)])
def test_risk_score(high, med, score):
    assert analysis([risk("high")] * high + [risk("med")] * med).risk_score == score


def test_llm_schema_is_flat_and_has_no_service_fields():
    schema = llm_json_schema()
    dumped = json.dumps(schema)

    assert "$ref" not in dumped and "$defs" not in dumped
    assert "verified" not in dumped
    conflict = schema["properties"]["conflicts"]["items"]
    assert {"clause_id", "quote", "other_clause_id", "other_quote"} <= set(conflict["required"])
    assert set(schema["required"]) == set(schema["properties"])


def test_stored_single_category_is_read_as_a_list():
    assert Risk.model_validate(risk(category="penalty")).categories == ["penalty"]
