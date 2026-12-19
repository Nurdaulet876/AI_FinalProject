"""Единственное место вызова LLM: GeminiLLM, FakeLLM, ретраи, кэш.

Сюда приходит только обезличенный текст. Модуль ничего не логирует, а сообщения
об ошибках не содержат ни запроса, ни ответа, ни ключа. Ключ читается только из
GEMINI_API_KEY.
"""

import hashlib
import json
import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_CACHE_DIR = ".cache/llm"

_RETRY_CODES = {429, 500, 503, 504}
_MAX_ATTEMPTS = 5
_MAX_PAUSE = 60.0
# HttpOptions.timeout в google-genai задаётся в миллисекундах: это 2 минуты, а не 120 000 с.
GEMINI_TIMEOUT_MS = 120_000

# Разметка пунктов в запросе. Не «[id]»: с квадратной скобки начинаются метки [ФИО_1].
CLAUSE_MARK = "<<{clause_id}>>"


class LLMError(RuntimeError):
    """Модель не дала ответа."""


class LLM(ABC):
    name = "llm"
    model = ""

    @abstractmethod
    def generate_json(
        self,
        *,
        system: str,
        prompt: str,
        schema: dict,
        validate: Callable[[str], object] | None = None,
    ) -> str:
        """Возвращает JSON-текст по схеме.

        `validate` бросает исключение на непригодном ответе; такой ответ не кэшируется.
        """


# ───────────── Gemini ─────────────


class GeminiLLM(LLM):
    name = "gemini"

    def __init__(
        self,
        model: str | None = None,
        client=None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        self._sleep = sleep
        self._client = client or _make_client()

    def generate_json(self, *, system, prompt, schema, validate=None):
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema,
        )
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model, contents=prompt, config=config
                )
                break
            except errors.APIError as error:
                if error.code not in _RETRY_CODES or attempt == _MAX_ATTEMPTS:
                    # from None: исходное исключение несёт тело ответа сервера.
                    raise LLMError(f"Gemini API: ошибка {error.code} {error.status}") from None
                self._sleep(_pause(error.details, attempt))
            except Exception as error:
                raise LLMError(f"Gemini API недоступен: {type(error).__name__}") from None

        text = response.text
        if not text:
            raise LLMError("Gemini вернул пустой ответ")
        if validate:
            validate(text)
        return text


def _make_client():
    from google import genai
    from google.genai import types

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("Не задан GEMINI_API_KEY")
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS))


def _pause(details: object, attempt: int) -> float:
    """Пауза из `retryDelay` («37s»), если сервер её прислал, иначе 2, 4, 8, 16 секунд."""
    delay = re.search(r"""['"]retryDelay['"]:\s*['"](\d+(?:\.\d+)?)s['"]""", str(details))
    return min(float(delay[1]) if delay else 2.0**attempt, _MAX_PAUSE)


# ───────────── Кэш ─────────────


class CachedLLM(LLM):
    """Ответы на диске по хэшу запроса. Сам запрос не сохраняется."""

    def __init__(self, inner: LLM, cache_dir: str | Path | None = None):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.cache_dir = Path(cache_dir or os.environ.get("LLM_CACHE_DIR") or DEFAULT_CACHE_DIR)

    def generate_json(self, *, system, prompt, schema, validate=None):
        request = json.dumps(
            [self.name, self.model, system, prompt, schema], ensure_ascii=False, sort_keys=True
        )
        path = self.cache_dir / f"{hashlib.sha256(request.encode()).hexdigest()}.json"
        if path.exists():
            text = path.read_text(encoding="utf-8")
            try:
                if validate:
                    validate(text)
                return text
            except Exception:
                path.unlink()  # повреждённая или устаревшая запись
        text = self.inner.generate_json(
            system=system, prompt=prompt, schema=schema, validate=validate
        )
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)
        return text


# ───────────── FakeLLM ─────────────

_FAKE_RISKS = (
    ("non_refundable", "high", r"не возвраща|невозвратн|non-?refundable|not (?:be )?refund"),
    ("penalty", "high", r"\bпен[яию]\b|неустойк|штраф|penalty|late fee"),
    ("auto_renewal", "med", r"продл[её]н|продлевает|renews? automatically|automatically renew"),
    ("hidden_fee", "med", r"комисси|surcharge|service fee|processing fee"),
    ("unilateral_change", "high", r"в одностороннем порядке|unilaterally|may change"),
    ("unequal_termination", "high", r"в любое время без|at any time without"),
    ("vague_term", "med", r"разумн\w+ срок|по усмотрению|ориентировочно|reasonable time|discretion"),
)
_FAKE_PARTY = re.compile(
    r"\b(Арендодатель|Арендатор|Наймодатель|Наниматель|Исполнитель|Заказчик|Продавец|Покупатель"
    r"|Landlord|Tenant|Contractor|Client|Seller|Buyer|Provider|Customer)\s*:\s*"
    r"(\[ФИО_\d+\]|[^,;\n]+)"
)
_FAKE_AMOUNT = re.compile(r"(\d[\d \u00a0]*)\s*(тенге|KZT)")
_FAKE_DEADLINE = re.compile(r"\b\d+\s+(?:(?:календарн|рабоч|банковск)\w+\s+)?(?:дн\w+|days?)\b")
_FAKE_OBLIGATION = re.compile(r"\b(Арендодатель|Арендатор|Исполнитель|Заказчик)\s+обязан")
_FAKE_CLAUSE = re.compile(r"^<<([^>\n]+)>> ", re.MULTILINE)


class FakeLLM(LLM):
    """Детерминированная замена модели без сети: ищет ключевые слова в пунктах.

    `calls` хранит всё, что «ушло в модель», — тесты проверяют, что там нет ПДн.
    `response` подменяет ответ готовой строкой.
    """

    name = "fake"
    model = "fake"

    def __init__(self, response: str | None = None):
        self.response = response
        self.calls: list[dict] = []

    def generate_json(self, *, system, prompt, schema, validate=None):
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        text = self.response if self.response is not None else _fake_extraction(prompt)
        if validate:
            validate(text)
        return text


def _fake_extraction(prompt: str) -> str:
    result = {
        key: []
        for key in ("parties", "amounts", "deadlines", "obligations", "risks", "conflicts")
    }
    parts = _FAKE_CLAUSE.split(prompt)[1:]
    for clause_id, body in zip(parts[::2], parts[1::2]):
        for line in filter(None, map(str.strip, body.split("\n"))):
            source = {"clause_id": clause_id, "quote": line}
            for match in _FAKE_PARTY.finditer(line):
                result["parties"].append({**source, "role": match[1], "name": match[2].strip(" .")})
            for match in _FAKE_AMOUNT.finditer(line):
                value = float(re.sub(r"\D", "", match[1]))
                result["amounts"].append(
                    {**source, "label": "Сумма", "value": value, "currency": "KZT"}
                )
            for match in _FAKE_DEADLINE.finditer(line):
                result["deadlines"].append({**source, "label": "Срок", "value": match[0]})
            for match in _FAKE_OBLIGATION.finditer(line):
                result["obligations"].append({**source, "party": match[1], "description": line})
            for category, severity, pattern in _FAKE_RISKS:
                if re.search(pattern, line, re.IGNORECASE):
                    result["risks"].append(
                        {**source, "category": category, "severity": severity, "explanation": line}
                    )
    return json.dumps(result, ensure_ascii=False)


# ───────────── Выбор провайдера ─────────────


def get_llm(cache: bool = True) -> LLM:
    """Провайдер из LLM_PROVIDER; по умолчанию `fake`.

    `cache=False` — для API: ответы с цитатами не должны переживать удаление документа.
    """
    provider = (os.environ.get("LLM_PROVIDER") or "fake").strip().lower()
    if provider == "fake":
        return FakeLLM()
    if provider == "gemini":
        return CachedLLM(GeminiLLM()) if cache else GeminiLLM()
    raise LLMError("LLM_PROVIDER должен быть «gemini» или «fake»")
