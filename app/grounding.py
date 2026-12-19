"""Проверка, что цитата есть в указанном пункте."""

import re
import unicodedata

from app.schemas import Analysis, Conflict, Extraction
from app.segment import Clause

_QUOTES = str.maketrans({char: '"' for char in "«»“”„‟‘’‚‛'`"})


def normalize(value: str) -> str:
    """Убирает различия, не меняющие смысл: пробелы, регистр, ё/е, вид кавычек."""
    value = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
    return " ".join(value.translate(_QUOTES).split())


def quote_in_clause(quote: str, clause_text: str) -> bool:
    """Цитата встречается в тексте пункта целыми словами."""
    needle = normalize(quote)
    if not needle:
        return False
    # Границы слов: цитата «50 000» не должна подтверждаться суммой «250 000».
    start = r"(?<!\w)" if re.match(r"\w", needle) else ""
    end = r"(?!\w)" if re.match(r"\w", needle[-1]) else ""
    return re.search(start + re.escape(needle) + end, normalize(clause_text)) is not None


def ground(extraction: Extraction, clauses: list[Clause]) -> Analysis:
    """Расставляет `verified`. Неподтверждённые элементы остаются, чтобы их было видно."""
    texts = {clause.clause_id: clause.text for clause in clauses}

    def check(clause_id: str, quote: str) -> bool:
        return clause_id in texts and quote_in_clause(quote, texts[clause_id])

    analysis = Analysis.model_validate(extraction.model_dump())
    for item in analysis.items():
        item.verified = check(item.clause_id, item.quote)
        if isinstance(item, Conflict):
            item.other_verified = check(item.other_clause_id, item.other_quote)
    return analysis
