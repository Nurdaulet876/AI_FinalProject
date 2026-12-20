"""Настройки с обоснованием значений. Каждую можно переопределить переменной окружения."""

import os

# Сколько пунктов получает модель в чате (RAG_TOP_K).
RAG_TOP_K = 4

# Порог отказа (RAG_MIN_SCORE): если лучшая близость ниже, «в документе нет» без вызова LLM.
# gemini-embedding-2, eval на 38 вопросах: с ответом 0.710–0.905, без ответа 0.633–0.719.
# Диапазоны перекрываются, поэтому порог взят с запасом 0.06 ниже минимума вопросов с ответом:
# лучше лишний раз спросить модель (она сама отвечает found=false), чем отказать по ошибке.
# Ключ — провайдер эмбеддингов (с LLM_PROVIDER=claude это тоже gemini).
# Значение для fake относится к его хэш-векторам и с gemini не сравнимо.
RAG_MIN_SCORE = {"fake": 0.15, "gemini": 0.65}


# Сколько часов действует вход. Совпадает с DOC_TTL_HOURS по умолчанию: вход не переживает
# документы, а отозвать выданный JWT до истечения срока нельзя.
SESSION_HOURS = 24


def _flag(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("1", "true", "yes")


def cookie_secure() -> bool:
    """COOKIE_SECURE: cookie только по HTTPS. Локально сервер работает по http."""
    return _flag("COOKIE_SECURE")


# Сравнение версий: с какого сходства слов два разных пункта считаются одним изменённым.
# Тот же номер пункта даёт надбавку. Оставшиеся пункты с одинаковым номером считаются
# переписанными, если у них есть хоть немного общих слов (второй порог): так «не позднее
# 30 июня» → «в разумный срок» остаётся изменением. Ниже — «удалён» и «добавлен».
# Пороги подобраны на data/compare.
COMPARE_MIN_SIMILARITY = 0.5
COMPARE_SAME_NUMBER_BONUS = 0.15
COMPARE_REWRITTEN_MIN_SIMILARITY = 0.15


def rag_top_k() -> int:
    return int(os.environ.get("RAG_TOP_K") or RAG_TOP_K)


def rag_min_score(provider: str) -> float:
    default = RAG_MIN_SCORE.get(provider, RAG_MIN_SCORE["gemini"])
    return float(os.environ.get("RAG_MIN_SCORE") or default)
