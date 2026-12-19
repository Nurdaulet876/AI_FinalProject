import json
import re
from pathlib import Path

import pytest

from app.extract import extract_text
from app.redact import redact
from app.segment import segment

DATA = Path(__file__).parents[1] / "data"
GOLD = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "gold").glob("*.json"))]
LABELS = {
    "name": "ФИО",
    "iin": "ИИН",
    "bin": "БИН",
    "phone": "ТЕЛЕФОН",
    "email": "EMAIL",
    "iban": "IBAN",
    "address": "АДРЕС",
    "id_doc": "ДОКУМЕНТ",
}


def squash(text):
    return " ".join(text.split())


def document(gold):
    return extract_text(DATA / "docs" / gold["file"])


def kind(label):
    return re.fullmatch(r"\[(\w+)_\d+\]", label)[1]


def unmask(result):
    text = result.text
    for label, value in result.mapping.items():
        text = text.replace(label, value)
    return text


# ───────────── Набор data/gold ─────────────


@pytest.mark.parametrize("pii_type", LABELS)
def test_recall_on_gold(pii_type):
    """Значение исчезло из текста, а в таблице лежит целиком, а не куском."""
    total, missed = 0, []
    for gold in GOLD:
        result = redact(document(gold))
        text = squash(result.text)
        values = {v for label, v in result.mapping.items() if kind(label) == LABELS[pii_type]}
        for item in gold["pii"]:
            if item["type"] != pii_type:
                continue
            total += 1
            # Краткая форма имени сходится с полной, поэтому в таблице её может не быть.
            whole = item["value"] in values or (pii_type == "name" and "." in item["value"])
            if item["value"] in text or not whole:
                missed.append((gold["file"], item["value"]))

    assert total > 0
    assert missed == []


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["file"])
def test_only_personal_data_is_redacted(gold):
    result = redact(document(gold))

    assert set(result.mapping.values()) <= {item["value"] for item in gold["pii"]}


@pytest.mark.parametrize("gold", GOLD, ids=lambda gold: gold["file"])
def test_clauses_survive_redaction(gold):
    text = document(gold)

    assert [c.clause_id for c in segment(redact(text).text)] == [c.clause_id for c in segment(text)]


# ───────────── Номера ─────────────


def test_iin_with_wrong_checksum_is_not_iin():
    assert redact("Код 800314305120").mapping == {}


def test_mistyped_iin_after_the_word_is_still_hidden():
    result = redact("ИИН 800314305120")

    assert result.text == "ИИН [НОМЕР_1]"


def test_valid_iin_and_bin_are_distinguished():
    iin, bin_ = (next(i["value"] for g in GOLD for i in g["pii"] if i["type"] == t) for t in ("iin", "bin"))

    assert redact(f"{iin} и {bin_}").text == "[ИИН_1] и [БИН_1]"


@pytest.mark.parametrize(
    "phone",
    ["+7 701 000 00 01", "87010000001", "8 (701) 000-00-01", "+7(701)0000001", "+7-701-000-00-01", "+7 495 000-00-01"],
)
def test_phone_formats(phone):
    assert redact(f"Звонить {phone}, днём.").text == "Звонить [ТЕЛЕФОН_1], днём."


def test_same_phone_in_different_formats_has_one_label():
    assert redact("+7 701 000 00 01 или 87010000001").text == "[ТЕЛЕФОН_1] или [ТЕЛЕФОН_1]"


def test_landline_after_word():
    assert redact("тел. (727) 000-00-01").text == "тел. [ТЕЛЕФОН_1]"


def test_iban_with_spaces():
    iban = next(i["value"] for g in GOLD for i in g["pii"] if i["type"] == "iban")
    spaced = " ".join(iban[i : i + 4] for i in range(0, 20, 4))

    assert redact(f"Счёт {spaced} в банке").text == "Счёт [IBAN_1] в банке"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("паспорт серии 4500 № 123456 выдан", "паспорт серии [ДОКУМЕНТ_1] выдан"),
        ("Паспорт гражданина РФ серия 45 00 номер 123456", "Паспорт гражданина РФ серия [ДОКУМЕНТ_1]"),
        ("passport No. N7654321 issued", "passport No. [ДОКУМЕНТ_1] issued"),
        ("удостоверение личности: 012345678", "удостоверение личности: [ДОКУМЕНТ_1]"),
    ],
)
def test_id_documents(text, expected):
    assert redact(text).text == expected


# ───────────── Имена: примеры не из data/gold ─────────────


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Арендатор Тестов Иван Петрович согласен.", "Арендатор [ФИО_1] согласен."),
        ("Договор подписал Иван Петрович Тестов.", "Договор подписал [ФИО_1]."),
        ("Заказчик: ТЕСТОВ ИВАН ПЕТРОВИЧ", "Заказчик: [ФИО_1]"),
        ("Арендатор: Сапар Данияр Маратұлы.", "Арендатор: [ФИО_1]."),
        ("Подпись: И. П. Тестов", "Подпись: [ФИО_1]"),
        ("Borrower: Alice Stone. Lender: Northern Trade LLP.", "Borrower: [ФИО_1]. Lender: Northern Trade LLP."),
        ("Payment is made by Mr. Stone in cash.", "Payment is made by Mr. [ФИО_1] in cash."),
        ("Alice Stone (IIN is attached) agrees.", "[ФИО_1] (IIN is attached) agrees."),
        ("Can Alice Stone terminate the contract?", "Can [ФИО_1] terminate the contract?"),
        ("Can Daniyar Testov leave early?", "Can [ФИО_1] leave early?"),
        ("The tenant, Quentin Stone, lives here.", "The tenant, [ФИО_1], lives here."),
        ("Signed: Q. Stone", "Signed: [ФИО_1]"),
        (
            "This Lease is made between Quentin Stone and Zelda Green.",
            "This Lease is made between [ФИО_1] and [ФИО_2].",
        ),
    ],
)
def test_names(text, expected):
    assert redact(text).text == expected


def test_forms_of_one_person_share_a_label():
    text = (
        "Арендатор: Тестов Иван Петрович. Квартира передана Тестову Ивану Петровичу. "
        "Подпись: Тестов И. П. Телефон Тестова указан ниже."
    )
    result = redact(text)

    assert result.text.count("[ФИО_1]") == 4
    assert result.mapping == {"[ФИО_1]": "Тестов Иван Петрович"}


def test_english_name_is_hidden_everywhere():
    result = redact("Tenant: Alice Stone. Alice Stone pays rent. Stone may leave.")

    assert result.text == "Tenant: [ФИО_1]. [ФИО_1] pays rent. [ФИО_1] may leave."


def test_different_people_have_different_labels():
    result = redact("Тестов Иван Петрович и Тестов Олег Петрович.")

    assert result.text == "[ФИО_1] и [ФИО_2]."


# ───────────── Адреса: примеры не из data/gold ─────────────


@pytest.mark.parametrize(
    "address",
    [
        "г. Алматы, ул. Толе би, д. 5А, кв. 10",
        "г. Алматы, улица Сатпаева, 90/2, офис 14",
        "050000, Республика Казахстан, г. Алматы, пр. Достык, 132, кв. 7",
        "г. Алматы, мкр. Аксай-4, дом 17, квартира 33",
        "Алматинская область, г. Талгар, ул. Рыскулова, д. 1",
        "г. Астана, пр. Кабанбай батыра,\nд. 11, кв. 2",
        "Apartment 3, 77 Furmanov Street, Almaty",
        "18 Baitursynov Street, Apt 4, Almaty",
        "г. Алматы, ул. Жандосова 58 кв 12",
        "Office 5, 10 Abay\nAvenue, Astana",
    ],
)
def test_addresses(address):
    result = redact(f"1.1 Адрес: {address}.\n1.2 Далее")

    assert result.text == "1.1 Адрес: [АДРЕС_1].\n1.2 Далее"
    assert result.mapping == {"[АДРЕС_1]": squash(address)}


def test_address_does_not_swallow_next_clause_number():
    assert redact("1.1 Дом на ул. Абая\n5. Оплата").text == "1.1 Дом на [АДРЕС_1]\n5. Оплата"


# ───────────── Что остаётся и что возвращается ─────────────


@pytest.mark.parametrize(
    "text",
    [
        "г. Алматы, 12 января 2026 года",
        "Договор № 123456789 от 01.02.2026",
        "Арендодатель передаёт, а Арендатор принимает квартиру площадью 45 кв. м.",
        "Плата составляет 8 700 000 тенге, депозит — 250 000 тенге.",
        "Срок 12 месяцев, пеня 0,5% в день согласно п. 4.2 Договора.",
        "ТОО «Сарыарка Проперти» и Northfield Equipment LLP",
        "The Tenant may terminate this Agreement on 30 days notice.",
        "",
    ],
)
def test_ordinary_text_is_unchanged(text):
    assert redact(text).text == text


def test_labels_restore_the_text():
    text = "Арендатор: Тестов Иван Петрович, тел. +7 701 000 00 01, test@example.com."

    assert unmask(redact(text)) == text


def test_label_already_present_in_text_is_not_reused():
    result = redact("Шаблон [EMAIL_1], почта test@example.com")

    assert result.mapping == {"[EMAIL_2]": "test@example.com"}


def test_mapping_does_not_leak_through_repr_logs_or_stdout(caplog, capfd):
    caplog.set_level(0)
    result = redact("Почта secret@example.com, Тестов Иван Петрович")

    output = repr(result) + caplog.text + "".join(capfd.readouterr())
    assert "secret@example.com" not in output
    assert "Тестов" not in output
