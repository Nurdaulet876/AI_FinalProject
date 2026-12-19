import pytest

from app.segment import Clause, segment


def ids(text):
    return [clause.clause_id for clause in segment(text)]


def test_three_levels_with_and_without_trailing_dot():
    text = "4. Оплата\n4.2 Аренда вносится ежемесячно.\n4.2.1. Депозит не возвращается."

    assert segment(text) == [
        Clause("4", "Оплата"),
        Clause("4.2", "Аренда вносится ежемесячно."),
        Clause("4.2.1", "Депозит не возвращается."),
    ]


def test_unnumbered_lines_join_current_clause():
    text = "1.1 Арендодатель передаёт\nквартиру.\n\nСостояние хорошее.\n1.2 Срок — год."

    assert segment(text)[0] == Clause(
        "1.1", "Арендодатель передаёт\nквартиру.\nСостояние хорошее."
    )


@pytest.mark.parametrize(
    "line",
    [
        "01.02.2026 подписан акт",
        "15.12.2026 подписан акт",
        "15.12.26 г. подписан акт",
        "1.5 млн тенге",
        "10.000 тенге",
        "2.5 % от суммы",
        "12 месяцев с даты подписания",
        "1.5 million tenge",
    ],
)
def test_dates_and_amounts_are_not_clauses(line):
    assert ids(f"3.1 Условие действует\n{line}") == ["3.1"]


@pytest.mark.parametrize("line", ["1.1 Квартира", "1.1 Годовая плата", "1.1 Рублёвый счёт"])
def test_words_starting_like_units_are_clauses(line):
    assert ids(line) == ["1.1"]


@pytest.mark.parametrize("reference", ["в соответствии с п.", "согласно пункту", "under Clause"])
def test_wrapped_reference_is_not_a_clause(reference):
    assert ids(f"5.3 Штраф {reference}\n4.2 настоящего Договора") == ["5.3"]


def test_preamble_is_kept_as_paragraphs():
    text = "ДОГОВОР АРЕНДЫ\n\nАрендодатель и Арендатор\nзаключили договор.\n\n1. Предмет"

    assert segment(text) == [
        Clause("p1", "ДОГОВОР АРЕНДЫ"),
        Clause("p2", "Арендодатель и Арендатор\nзаключили договор."),
        Clause("1", "Предмет"),
    ]


def test_repeated_number_gets_unique_id():
    text = "1. Предмет\n1.1 Квартира\nПриложение\n1. Опись\n1.1 Стол"

    assert ids(text) == ["1", "1.1", "1#2", "1.1#2"]


def test_fallback_by_blank_lines():
    assert segment("Первый абзац.\nПродолжение.\n\n\nВторой абзац.") == [
        Clause("p1", "Первый абзац.\nПродолжение."),
        Clause("p2", "Второй абзац."),
    ]


def test_fallback_without_blank_lines():
    assert segment("Длинный абзац\nс переносом.\nВторой абзац.") == [
        Clause("p1", "Длинный абзац\nс переносом."),
        Clause("p2", "Второй абзац."),
    ]


@pytest.mark.parametrize("text", ["", " \n\n "])
def test_empty_text(text):
    assert segment(text) == []
