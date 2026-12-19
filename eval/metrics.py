"""Чистые функции метрик (PLAN.md, раздел 4). Без сети и LLM."""

import json
import re

from app.grounding import normalize
from app.redact import find_spans

# Метки redact → типы ПДн в data/gold. «НОМЕР» — всё, что не прошло проверку формата.
LABEL_TYPES = {
    "ФИО": "name",
    "ИИН": "iin",
    "БИН": "bin",
    "ТЕЛЕФОН": "phone",
    "EMAIL": "email",
    "IBAN": "iban",
    "АДРЕС": "address",
    "ДОКУМЕНТ": "id_doc",
    "НОМЕР": "other",
}

_MONTHS = {
    name: number
    for names in (
        "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
        "january february march april may june july august september october november december",
    )
    for number, name in enumerate(names.split(), start=1)
}
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUMERIC = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
_DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-zа-я]+),?\s+(\d{4})")
_MONTH_DAY = re.compile(r"\b([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})")


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


# ───────────── Обезличивание ─────────────


def _occurrences(text: str, value: str) -> list[tuple[int, int]]:
    pattern = r"\s+".join(map(re.escape, value.split()))
    return [match.span() for match in re.finditer(pattern, text)]


def _covered(text: str, start: int, end: int, spans) -> bool:
    """Каждый видимый символ значения попал в какую-нибудь метку."""
    return all(
        text[i].isspace() or any(span.start <= i < span.stop for span in spans)
        for i in range(start, end)
    )


def score_pii(text: str, gold: list[dict]) -> dict:
    """recall — по вхождениям значений из gold, precision — по найденным фрагментам."""
    spans = find_spans(text)
    places = {(item["type"], span) for item in gold for span in _occurrences(text, item["value"])}
    name_stems = {
        word[: max(4, len(word) - 3)]
        for item in gold
        if item["type"] == "name"
        for word in normalize(item["value"]).split()
        if len(word) >= 4
    }
    counts: dict[str, dict[str, int]] = {}
    missed: list[tuple[str, int]] = []

    def bucket(kind):
        return counts.setdefault(kind, {"found": 0, "total": 0, "correct": 0, "predicted": 0})

    for kind, (start, end) in sorted(places, key=lambda place: place[1]):
        bucket(kind)["total"] += 1
        if _covered(text, start, end, spans):
            bucket(kind)["found"] += 1
        else:
            missed.append((kind, start))
    false = []
    for span in spans:
        kind = LABEL_TYPES[span.label]
        bucket(kind)["predicted"] += 1
        overlaps = any(span.start < end and span.stop > start for _, (start, end) in places)
        # Инициалы и падежи: «Ковалевой М. И.» нет в gold дословно, но это то же лицо.
        fragment = normalize(text[span.start : span.stop])
        if overlaps or (kind == "name" and any(stem in fragment for stem in name_stems)):
            bucket(kind)["correct"] += 1
        else:
            false.append((kind, span.start))
    return {"counts": counts, "missed": missed, "false": false}


def merge_counts(parts: list[dict]) -> dict[str, dict]:
    total: dict[str, dict[str, int]] = {}
    for part in parts:
        for kind, counts in part.items():
            target = total.setdefault(kind, dict.fromkeys(counts, 0))
            for key, value in counts.items():
                target[key] += value
    return {
        kind: {
            **c,
            "recall": ratio(c["found"], c["total"]),
            "precision": ratio(c["correct"], c["predicted"]),
        }
        for kind, c in sorted(total.items())
    }


# ───────────── Поля, риски, противоречия ─────────────


def clause_key(value) -> str:
    """«п. 4.2.», «<<4.2>>» и «4.2» — один пункт."""
    return re.sub(r"^(?:п\.|пункт|clause|section)\s*", "", str(value or "").strip("<> ."), flags=re.I)


def dates_in(text: str) -> set[str]:
    text = normalize(text)
    found = set(_ISO.findall(text))
    found |= {f"{y}-{int(m):02d}-{int(d):02d}" for d, m, y in _NUMERIC.findall(text)}
    for day, month, year in _DAY_MONTH.findall(text):
        if month in _MONTHS:
            found.add(f"{year}-{_MONTHS[month]:02d}-{int(day):02d}")
    for month, day, year in _MONTH_DAY.findall(text):
        if month in _MONTHS:
            found.add(f"{year}-{_MONTHS[month]:02d}-{int(day):02d}")
    return found


def _number(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    digits = re.sub(r"[^\d.]", "", str(value or "").replace(",", "."))
    try:
        return float(digits)
    except ValueError:
        return None


def _deadline_text(item: dict) -> str:
    return " ".join(str(item.get(key) or "") for key in ("label", "value", "quote"))


def _has_deadline(gold: dict, predicted: list[dict]) -> bool:
    value = gold["value"]
    if _ISO.fullmatch(value):
        return any(value in dates_in(_deadline_text(item)) for item in predicted)
    # Срок словами: тот же пункт и те же числа.
    numbers = set(re.findall(r"\d+", value))
    return any(
        clause_key(item.get("clause_id")) == gold["clause_id"]
        and numbers <= set(re.findall(r"\d+", _deadline_text(item)))
        for item in predicted
    )


def score_fields(gold: dict, predicted: dict) -> dict:
    """Какие суммы, даты и стороны из gold найдены. `predicted` — уже с настоящими именами."""
    amounts = [_number(item.get("value")) for item in predicted["amounts"]]
    names = [normalize(str(item.get("name") or "")) for item in predicted["parties"]]
    checks = {
        "amounts": [(g, float(g["value"]) in amounts) for g in gold["amounts"]],
        "dates": [(g, _has_deadline(g, predicted["deadlines"])) for g in gold["deadlines"]],
        "parties": [
            (g, any(n and (normalize(g["name"]) in n or n in normalize(g["name"])) for n in names))
            for g in gold["parties"]
        ],
    }
    return {
        "counts": {k: (sum(ok for _, ok in v), len(v)) for k, v in checks.items()},
        "missed": [(kind, item) for kind, values in checks.items() for item, ok in values if not ok],
    }


def categories(risk: dict) -> set[str]:
    """`categories` или прежнее `category`; в gold и у baseline это строка или список."""
    value = risk.get("categories", risk.get("category"))
    values = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return {item for item in values if isinstance(item, str)}


def clause_ids(risk: dict) -> list[str]:
    """Допустимые пункты эталонного риска: строка или список (у парных рисков)."""
    value = risk["clause_id"]
    return value if isinstance(value, list) else [value]


def score_risks(gold: list[dict], predicted: list[dict]) -> dict:
    """Совпадение по любому из пунктов эталона и хотя бы одной общей категории.

    Эталонный риск засчитывается один раз. Если тот же парный риск отмечен ещё и на другом
    допустимом пункте, эта запись не считается ни найденным, ни лишним.
    """
    remaining = list(predicted)
    matched, missed = [], []
    def fits(risk, item, allowed):
        return clause_key(item.get("clause_id")) in allowed and categories(risk) & categories(item)

    for risk in gold:
        for item in remaining:
            if fits(risk, item, clause_ids(risk)):
                matched.append((risk, item))
                remaining.remove(item)
                break
        else:
            missed.append(risk)
    paired = 0
    for risk, found in matched:
        others = set(clause_ids(risk)) - {clause_key(found.get("clause_id"))}
        for item in list(remaining):
            if fits(risk, item, others):
                others.discard(clause_key(item.get("clause_id")))
                remaining.remove(item)
                paired += 1
    return {
        "matched": len(matched),
        "predicted": len(predicted) - paired,
        "total": len(gold),
        "severity_ok": sum(risk["severity"] == item.get("severity") for risk, item in matched),
        "missed": missed,
        "false": remaining,
    }


def score_conflicts(gold: list[dict], predicted: list[dict]) -> tuple[int, int, int]:
    """(найдено, предсказано, всего в gold) по паре пунктов."""
    expected = {frozenset(item["clause_ids"]) for item in gold}
    got = {
        frozenset((clause_key(i.get("clause_id")), clause_key(i.get("other_clause_id"))))
        for i in predicted
    }
    return len(expected & got), len(predicted), len(expected)


# ───────────── Разбор ответа baseline ─────────────


def parse_baseline(response: str) -> dict | None:
    """JSON из свободного ответа; None, если разобрать нельзя."""
    start, end = response.find("{"), response.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        data = json.loads(response[start : end + 1])
    except ValueError:
        return None
    result = {}
    for key in ("parties", "amounts", "deadlines", "obligations", "risks", "conflicts"):
        items = data.get(key)
        result[key] = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    return result
