import pytest

from app.grounding import ground, quote_in_clause
from app.schemas import Extraction
from app.segment import Clause

CLAUSE = "Арендатор вносит депозит\nв размере 250 000 тенге. Объект «Счётчик» передаётся по акту."


@pytest.mark.parametrize(
    "quote",
    [
        "депозит в размере",
        "ДЕПОЗИТ   В РАЗМЕРЕ",
        "250\u00a0000 тенге",
        "Объект \"Счетчик\" передается",
        "объект “счётчик”",
    ],
)
def test_formatting_differences_are_ignored(quote):
    assert quote_in_clause(quote, CLAUSE)


@pytest.mark.parametrize(
    "quote",
    ["депозит не возвращается", "50 000 тенге", "депозит в разме", "   ", ""],
)
def test_wrong_quote_is_not_verified(quote):
    assert not quote_in_clause(quote, CLAUSE)


def extraction(**lists):
    empty = dict.fromkeys(Extraction.model_fields, [])
    return Extraction.model_validate({**empty, **lists})


def test_quote_must_be_in_the_cited_clause():
    clauses = [Clause("1.1", "Оплата ежемесячно."), Clause("1.2", "Пеня 1% в день.")]
    deadlines = [
        {"clause_id": clause_id, "quote": "Пеня 1% в день", "label": "l", "value": "v"}
        for clause_id in ("1.2", "1.1", "9.9")
    ]

    result = ground(extraction(deadlines=deadlines), clauses)

    assert [item.verified for item in result.deadlines] == [True, False, False]
    assert result.grounded_ratio == pytest.approx(1 / 3)


def test_model_cannot_verify_itself():
    party = {"clause_id": "1", "quote": "выдумка", "verified": True, "role": "r", "name": "n"}

    result = ground(extraction(parties=[party]), [Clause("1", "Текст.")])

    assert result.parties[0].verified is False


def test_conflict_needs_both_quotes():
    clauses = [Clause("3.3", "Срок 14 дней."), Clause("3.4", "Срок 30 дней.")]
    conflict = {
        "clause_id": "3.3",
        "quote": "14 дней",
        "other_clause_id": "3.4",
        "other_quote": "60 дней",
        "description": "d",
    }

    result = ground(extraction(conflicts=[conflict]), clauses)

    assert result.conflicts[0].verified is True
    assert result.conflicts[0].other_verified is False
    assert result.grounded_ratio == 0


def test_empty_analysis_has_no_ratio():
    assert ground(extraction(), []).grounded_ratio is None
