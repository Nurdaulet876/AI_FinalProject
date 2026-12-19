"""Целостность синтетического набора data/: ссылки на пункты, ПДн, контрольные суммы."""

import json
import re
from functools import cache
from pathlib import Path

import pytest

from app.extract import extract_text
from app.segment import segment

DATA = Path(__file__).parents[1] / "data"
GOLD = sorted((DATA / "gold").glob("*.json"))
QA = [json.loads(line) for line in (DATA / "qa.jsonl").read_text(encoding="utf-8").splitlines()]
CATEGORIES = {
    "non_refundable", "hidden_fee", "unilateral_change", "unequal_termination",
    "auto_renewal", "penalty", "vague_term",
}
REQUIRED_PII = {"name", "iin", "phone", "email", "iban", "address"}


def categories(risk):
    """В gold `category` — строка или список, если у пункта несколько рисков."""
    value = risk["category"]
    return set(value) if isinstance(value, list) else {value}


def clause_list(item):
    """`clause_id` риска в gold — строка или список допустимых пунктов."""
    value = item["clause_id"]
    return value if isinstance(value, list) else [value]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def squash(text):
    """PDF переносит строки внутри значений, поэтому пробелы сравниваются как один."""
    return " ".join(text.split())


@cache
def clauses(filename):
    return {c.clause_id: c.text for c in segment(extract_text(DATA / "docs" / filename))}


def test_dataset_size():
    docs = {p.name for p in (DATA / "docs").iterdir() if p.name != ".gitkeep"}

    assert len(GOLD) == 18
    assert docs == {load(p)["file"] for p in GOLD}
    assert set().union(*(categories(r) for p in GOLD for r in load(p)["risks"])) == CATEGORIES


@pytest.mark.parametrize("path", GOLD, ids=lambda p: p.stem)
def test_gold_references_existing_clauses(path):
    gold = load(path)
    ids = set(clauses(gold["file"]))
    referenced = [item["clause_id"] for key in ("parties", "amounts", "deadlines") for item in gold[key]]
    referenced += [clause_id for item in gold["risks"] for clause_id in clause_list(item)]
    referenced += [clause_id for item in gold["conflicts"] for clause_id in item["clause_ids"]]

    assert set(referenced) <= ids
    assert 2 <= len(gold["risks"]) <= 4
    assert all(categories(r) and categories(r) <= CATEGORIES for r in gold["risks"])
    assert all(r["severity"] in {"high", "med"} for r in gold["risks"])


@pytest.mark.parametrize("path", GOLD, ids=lambda p: p.stem)
def test_gold_pii_is_in_document(path):
    gold = load(path)
    text = squash(extract_text(DATA / "docs" / gold["file"]))

    assert REQUIRED_PII <= {item["type"] for item in gold["pii"]}
    assert [i["value"] for i in gold["pii"] if i["value"] not in text] == []


def valid_iin(value):
    if not re.fullmatch(r"\d{12}", value):
        return False
    for weights in (range(1, 12), (3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2)):
        check = sum(int(d) * w for d, w in zip(value, weights)) % 11
        if check < 10:
            return check == int(value[11])
    return False


def valid_iban(value):
    if not re.fullmatch(r"KZ\d{2}[A-Z0-9]{16}", value):
        return False
    digits = "".join(str(int(char, 36)) for char in value[4:] + value[:4])
    return int(digits) % 97 == 1


def test_checksums():
    items = [item for path in GOLD for item in load(path)["pii"]]

    assert [i for i in items if i["type"] in {"iin", "bin"} and not valid_iin(i["value"])] == []
    assert [i for i in items if i["type"] == "iban" and not valid_iban(i["value"])] == []


def test_qa_set():
    unanswerable = [q for q in QA if q["answer"] is None]

    assert len(QA) - len(unanswerable) == 30
    assert len(unanswerable) == 8
    assert len({q["id"] for q in QA}) == len(QA)
    assert all(q["clause_id"] is None for q in unanswerable)
    assert [q["id"] for q in QA if q["answer"] and q["clause_id"] not in clauses(q["doc"])] == []
