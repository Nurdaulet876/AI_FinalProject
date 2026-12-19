"""Разбиение текста договора на пункты с устойчивыми ID.

ID пункта — его номер («4.2»). Повтор номера, например в приложении, получает
суффикс: «4.2#2». Текст без номера (преамбула или весь документ, если нумерации
нет) делится на абзацы с ID p1, p2…
"""

import re
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Clause:
    clause_id: str
    text: str


# «1.», «4.2», «4.2.1.». Одиночному числу точка обязательна, иначе «12 месяцев»
# стало бы пунктом. Компоненты без ведущего нуля: это отсекает «01.02.2026» и «10.000».
_NUMBER = re.compile(
    r"^\s*(?P<id>[1-9]\d{0,2}(?:(?:\.[1-9]\d{0,2})+(?=\.?\s)|(?=\.\s)))\.?\s+(?P<text>\S.*)$"
)

# После номера стоит единица измерения: это сумма, процент или дата, а не пункт.
# Только целые слова и с учётом регистра: «кв. м» — единица, «Квартира» и «Год» — нет.
_UNIT = re.compile(
    r"(?:(?:млн|млрд|тыс|тысяч[аи]?|тенге|тг|руб|рубл(?:ь|я|ей)|доллар(?:а|ов)?|евро"
    r"|кв|км|кг|м|м2|м²|г|год|года|million|billion|thousand|percent|KZT|USD|EUR|RUB)\b"
    r"|[%₸₽$€])"
)

# Строка обрывается на ссылке «в соответствии с п.», и номер на следующей строке — её часть.
_OPEN_REFERENCE = re.compile(
    r"(?:\bп\.|\bпп\.|\bст\.|\bпункт\w*|\bподпункт\w*|\bстать\w+|\bраздел\w*"
    r"|\bclauses?|\bsections?|\barticles?|\bparagraphs?)\s*$",
    re.IGNORECASE,
)

_SENTENCE_END = (".", "!", "?", ":", ";")


def segment(text: str) -> list[Clause]:
    """Делит текст на пункты; порядок пунктов совпадает с порядком в документе."""
    preamble: list[str] = []
    numbered: list[tuple[str, list[str]]] = []
    previous = ""

    for line in text.splitlines():
        match = _match_number(line, previous)
        if match:
            numbered.append((match["id"], [match["text"].strip()]))
        elif numbered:
            if line.strip():
                numbered[-1][1].append(line.strip())
        else:
            preamble.append(line)
        if line.strip():
            previous = line

    clauses = [
        Clause(f"p{index}", paragraph)
        for index, paragraph in enumerate(_paragraphs(preamble), start=1)
    ]
    seen: Counter[str] = Counter()
    for number, lines in numbered:
        seen[number] += 1
        clause_id = number if seen[number] == 1 else f"{number}#{seen[number]}"
        clauses.append(Clause(clause_id, "\n".join(lines)))
    return clauses


def _match_number(line: str, previous: str) -> re.Match[str] | None:
    match = _NUMBER.match(line)
    if not match or _UNIT.match(match["text"]) or _OPEN_REFERENCE.search(previous):
        return None
    return match


def _paragraphs(lines: list[str]) -> list[str]:
    """Абзацы по пустым строкам; если их нет (типично для PDF) — по концам предложений."""
    stripped = [line.strip() for line in lines]
    while stripped and not stripped[0]:
        stripped.pop(0)
    while stripped and not stripped[-1]:
        stripped.pop()
    has_blank_lines = "" in stripped

    paragraphs: list[list[str]] = [[]]
    for line in stripped:
        if line:
            paragraphs[-1].append(line)
        if not line or (not has_blank_lines and line.endswith(_SENTENCE_END)):
            paragraphs.append([])
    return ["\n".join(paragraph) for paragraph in paragraphs if paragraph]
