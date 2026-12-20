"""Единственное место вызова LLM: GeminiLLM, ClaudeLLM, FakeLLM, ретраи, кэш.

Сюда приходит только обезличенный текст. В лог пишутся только неудачные попытки:
код, сообщение сервера и пауза, без запроса и ответа. Сообщения исключений не содержат
ни запроса, ни ответа, ни ключа. Ключи читаются только из GEMINI_API_KEY и ANTHROPIC_API_KEY.
"""

import hashlib
import json
import logging
import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger("smartdocument.llm")

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
# Thinking у Claude тоже расходует max_tokens, поэтому запас большой.
CLAUDE_MAX_TOKENS = 16_000
DEFAULT_CACHE_DIR = ".cache/llm"
DEFAULT_EMBED_MODEL = "gemini-embedding-2"

# У gemini-embedding-2 нет task_type: задача задаётся префиксом в самом тексте.
_EMBED_PREFIXES = {
    "document": "title: none | text: ",
    "query": "task: question answering | query: ",
}
# gemini-embedding-001, наоборот, принимает тип задачи отдельным параметром.
_EMBED_TASK_TYPES = {"document": "RETRIEVAL_DOCUMENT", "query": "RETRIEVAL_QUERY"}
# Сколько текстов уходит в одном запросе (лимит в документации не указан).
_EMBED_BATCH = 100

_RETRY_CODES = {429, 500, 503, 504}
_UNAVAILABLE_CODES = {500, 503, 504, 529}
_MAX_ATTEMPTS = 5
_MIN_PAUSE = 1.0
_MAX_PAUSE = 60.0
# HttpOptions.timeout в google-genai задаётся в миллисекундах: это 2 минуты, а не 120 000 с.
GEMINI_TIMEOUT_MS = 120_000
CLAUDE_TIMEOUT_S = 120.0
# Чат: человек ждёт ответ, поэтому две короткие попытки, а дальше кнопка «Повторить».
CHAT_ATTEMPTS = 2
CHAT_MAX_PAUSE = 3.0
CHAT_TIMEOUT_S = 30.0

# Разметка пунктов в запросе. Не «[id]»: с квадратной скобки начинаются метки [ФИО_1].
CLAUSE_MARK = "<<{clause_id}>>"


class LLMError(RuntimeError):
    """Модель не дала ответа.

    `str()` — технические подробности для лога и консоли, `public` — текст для пользователя.
    """

    public = "Не удалось получить ответ сервиса ИИ. Повторите попытку."


class LLMUnavailableError(LLMError):
    """Сервис перегружен или не отвечает."""

    public = "Сервис ИИ сейчас перегружен. Подождите немного и повторите."


class LLMRateLimitError(LLMError):
    public = "Слишком много запросов к сервису ИИ. Подождите минуту и повторите."


class QuotaExhaustedError(LLMRateLimitError):
    """Дневная квота или лимит расходов кончились: повторять сейчас бессмысленно."""

    public = "Лимит запросов к сервису ИИ исчерпан. Попробуйте позже."


def _error_class(code: int) -> type[LLMError]:
    if code == 429:
        return LLMRateLimitError
    return LLMUnavailableError if code in _UNAVAILABLE_CODES else LLMError


class LLM(ABC):
    name = "llm"
    model = ""
    embed_model = ""

    @property
    def embed_name(self) -> str:
        """Провайдер эмбеддингов: у Claude их нет, поэтому он может отличаться от `name`."""
        return self.name

    @abstractmethod
    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        """Вектор на каждый текст; `task` — «document» (пункт) или «query» (вопрос)."""

    @abstractmethod
    def generate_text(self, *, system: str, prompt: str) -> str:
        """Свободный ответ без JSON-схемы (baseline в eval)."""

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
        attempts: int = _MAX_ATTEMPTS,
        max_pause: float = _MAX_PAUSE,
        timeout_ms: int = GEMINI_TIMEOUT_MS,
    ):
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        self.embed_model = _gemini_embed_model()
        self._sleep = sleep
        self._attempts = attempts
        self._max_pause = max_pause
        self._client = client or _make_client(timeout_ms)

    def _call(self, request: Callable[[], object], sent: str):
        """Не больше self._attempts попыток при временных ошибках; `sent` не должен попасть в лог."""
        from google.genai import errors

        for attempt in range(1, self._attempts + 1):
            try:
                return request()
            except errors.APIError as error:
                daily = error.code == 429 and _is_daily_quota(error)
                retry = error.code in _RETRY_CODES and not daily and attempt < self._attempts
                pause = min(_pause(error.details, attempt), self._max_pause) if retry else 0.0
                logger.warning(
                    "llm attempt=%d/%d code=%s status=%s pause=%.0fs message=%s",
                    attempt,
                    self._attempts,
                    error.code,
                    error.status,
                    pause,
                    _safe_message(error.message, sent),
                )
                # from None: исходное исключение несёт тело ответа сервера.
                if daily:
                    raise QuotaExhaustedError(
                        f"Дневная квота Gemini для модели {self.model} исчерпана (429). "
                        "Повторите после сброса квоты или выберите другую модель в GEMINI_MODEL."
                    ) from None
                if not retry:
                    raise _error_class(error.code)(
                        f"Gemini API: ошибка {error.code} {error.status}"
                    ) from None
                self._sleep(pause)
            except Exception as error:
                logger.warning(
                    "llm attempt=%d/%d error=%s pause=0s", attempt, self._attempts, type(error).__name__
                )
                raise LLMUnavailableError(f"Gemini API недоступен: {type(error).__name__}") from None

    def embed(self, texts, task):
        from google.genai import types

        if "gemini-embedding-001" in self.embed_model:
            prefix = ""
            config = types.EmbedContentConfig(task_type=_EMBED_TASK_TYPES[task])
        else:
            prefix, config = _EMBED_PREFIXES[task], None
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _EMBED_BATCH):
            # Каждый текст — отдельный Content: список строк модель склеила бы в один вектор.
            contents = [
                types.Content(parts=[types.Part.from_text(text=prefix + text)])
                for text in texts[start : start + _EMBED_BATCH]
            ]
            response = self._call(
                lambda: self._client.models.embed_content(
                    model=self.embed_model, contents=contents, config=config
                ),
                "\n".join(texts[start : start + _EMBED_BATCH]),
            )
            embeddings = response.embeddings or []
            if len(embeddings) != len(contents) or not all(item.values for item in embeddings):
                raise LLMError("Gemini вернул не все эмбеддинги")
            vectors += [list(item.values) for item in embeddings]
        return vectors

    def _generate(self, prompt: str, config) -> str:
        response = self._call(
            lambda: self._client.models.generate_content(
                model=self.model, contents=prompt, config=config
            ),
            prompt,
        )
        if not response.text:
            raise LLMError("Gemini вернул пустой ответ")
        return response.text

    def generate_text(self, *, system, prompt):
        from google.genai import types

        config = types.GenerateContentConfig(system_instruction=system, temperature=0)
        return self._generate(prompt, config)

    def generate_json(self, *, system, prompt, schema, validate=None):
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema,
        )
        text = self._generate(prompt, config)
        if validate:
            validate(text)
        return text


def _gemini_embed_model() -> str:
    return os.environ.get("GEMINI_EMBED_MODEL") or DEFAULT_EMBED_MODEL


def _make_client(timeout_ms: int):
    from google import genai
    from google.genai import types

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("Не задан GEMINI_API_KEY")
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))


def _is_daily_quota(error) -> bool:
    """Дневная квота названа в quotaId («…PerDayPerProject…») или в тексте («per day»)."""
    return bool(re.search(r"per[ _-]?day", f"{error.details} {error.message}", re.IGNORECASE))


def _safe_message(message: str | None, sent: str) -> str:
    """Сообщение сервера одной строкой; скрывается, если повторяет кусок запроса."""
    text = " ".join((message or "").split())[:500]
    request = " ".join(sent.split())
    window = 16
    echoed = (request and request in text) or any(
        text[i : i + window] in request for i in range(len(text) - window + 1)
    )
    return "[скрыто: повторяет запрос]" if echoed else text


def _pause(details: object, attempt: int) -> float:
    """Пауза из `retryDelay` («37s»), если сервер её прислал, иначе 2, 4, 8, 16 секунд."""
    delay = re.search(r"""['"]retryDelay['"]:\s*['"](\d+(?:\.\d+)?)s['"]""", str(details))
    return max(_MIN_PAUSE, min(float(delay[1]) if delay else 2.0**attempt, _MAX_PAUSE))


# ───────────── Claude ─────────────


class ClaudeLLM(LLM):
    """Генерация — Claude, эмбеддинги — Gemini (своих у Claude нет).

    Встроенные повторы SDK выключены: они ждут по retry-after сколько угодно.
    temperature не задаётся: claude-haiku-5-5 отвечает на него 400.
    """

    name = "claude"
    embed_name = "gemini"

    def __init__(
        self,
        model: str | None = None,
        client=None,
        embedder: LLM | None = None,
        sleep: Callable[[float], None] = time.sleep,
        attempts: int = _MAX_ATTEMPTS,
        max_pause: float = _MAX_PAUSE,
        timeout: float = CLAUDE_TIMEOUT_S,
        effort: str | None = None,
    ):
        self.model = model or os.environ.get("CLAUDE_MODEL") or DEFAULT_CLAUDE_MODEL
        self.embed_model = _gemini_embed_model()
        self._sleep = sleep
        self._attempts = attempts
        self._max_pause = max_pause
        self._timeout = timeout
        self._effort = effort
        self._embedder = embedder
        self._client = client or _make_claude_client(timeout)

    def embed(self, texts, task):
        # Создаётся при первом обращении: анализу при загрузке ключ Gemini не нужен.
        if self._embedder is None:
            self._embedder = GeminiLLM(
                sleep=self._sleep,
                attempts=self._attempts,
                max_pause=self._max_pause,
                timeout_ms=int(self._timeout * 1000),
            )
        return self._embedder.embed(texts, task)

    def generate_text(self, *, system, prompt):
        return self._generate(system, prompt, {})

    def generate_json(self, *, system, prompt, schema, validate=None):
        import anthropic

        # Claude не принимает часть ограничений JSON Schema (minLength и т. п.): они уходят
        # в описания полей, а проверяет ответ по-прежнему `validate` по полной схеме.
        output = {"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}}
        text = self._generate(system, prompt, output)
        if validate:
            validate(text)
        return text

    def _generate(self, system: str, prompt: str, output: dict) -> str:
        if self._effort:
            output = {**output, "effort": self._effort}
        request = {
            "model": self.model,
            "max_tokens": CLAUDE_MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        if output:
            request["output_config"] = output
        response = self._call(lambda: self._client.messages.create(**request), prompt)
        # Обрезанный ответ и отказ модели не соответствуют схеме.
        if response.stop_reason in ("refusal", "max_tokens"):
            logger.warning("llm stop_reason=%s", response.stop_reason)
            raise LLMError(f"Claude не дал полного ответа: {response.stop_reason}")
        # Перед текстом могут идти блоки thinking.
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise LLMError("Claude вернул пустой ответ")
        return text

    def _call(self, request: Callable[[], object], sent: str):
        import anthropic

        for attempt in range(1, self._attempts + 1):
            try:
                return request()
            except anthropic.APIStatusError as error:
                code = 529 if error.type == "overloaded_error" else error.status_code
                # Лимит расходов тоже приходит как 429, но сам не пройдёт.
                spent = "spend_limit" in (error.error_code or "")
                temporary = code == 429 or code in _UNAVAILABLE_CODES
                retry = temporary and not spent and attempt < self._attempts
                pause = self._retry_pause(error.response, attempt) if retry else 0.0
                logger.warning(
                    "llm attempt=%d/%d code=%s type=%s request_id=%s pause=%.0fs message=%s",
                    attempt,
                    self._attempts,
                    error.status_code,
                    error.type,
                    error.request_id,
                    pause,
                    _safe_message(str(error.api_message or ""), sent),
                )
                if retry:
                    self._sleep(pause)
                    continue
                kind = QuotaExhaustedError if spent else _error_class(code)
                raise kind(f"Claude API: ошибка {error.status_code} {error.type}") from None
            except anthropic.APIConnectionError as error:
                # Таймаут не повторяется: вторая попытка удвоила бы ожидание.
                retry = not isinstance(error, anthropic.APITimeoutError) and attempt < self._attempts
                pause = min(2.0**attempt, self._max_pause) if retry else 0.0
                logger.warning(
                    "llm attempt=%d/%d error=%s pause=%.0fs",
                    attempt,
                    self._attempts,
                    type(error).__name__,
                    pause,
                )
                if retry:
                    self._sleep(pause)
                    continue
                raise LLMUnavailableError(f"Claude API недоступен: {type(error).__name__}") from None
            except Exception as error:
                logger.warning(
                    "llm attempt=%d/%d error=%s pause=0s", attempt, self._attempts, type(error).__name__
                )
                raise LLMError(f"Claude API: {type(error).__name__}") from None

    def _retry_pause(self, response, attempt: int) -> float:
        """retry-after в секундах, иначе 2, 4, 8, 16; не больше max_pause."""
        try:
            delay = float(response.headers["retry-after"])
        except (KeyError, ValueError):
            delay = 2.0**attempt
        return max(_MIN_PAUSE, min(delay, self._max_pause))


def _make_claude_client(timeout: float):
    import anthropic

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise LLMError("Не задан ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=key, max_retries=0, timeout=timeout)


# ───────────── Кэш ─────────────


class CachedLLM(LLM):
    """Ответы на диске по хэшу запроса. Сам запрос не сохраняется."""

    embed_name = ""

    def __init__(self, inner: LLM, cache_dir: str | Path | None = None):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.embed_model = inner.embed_model
        self.embed_name = inner.embed_name
        self.cache_dir = Path(cache_dir or os.environ.get("LLM_CACHE_DIR") or DEFAULT_CACHE_DIR)

    def embed(self, texts, task):
        request = json.dumps([self.embed_name, self.embed_model, task, texts], ensure_ascii=False)
        path = self.cache_dir / f"{hashlib.sha256(request.encode()).hexdigest()}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                path.unlink()
        vectors = self.inner.embed(texts, task)
        self._write(path, json.dumps(vectors))
        return vectors

    def generate_text(self, *, system, prompt):
        request = json.dumps([self.name, self.model, "text", system, prompt], ensure_ascii=False)
        path = self.cache_dir / f"{hashlib.sha256(request.encode()).hexdigest()}.txt"
        if path.exists():
            return path.read_text(encoding="utf-8")
        text = self.inner.generate_text(system=system, prompt=prompt)
        self._write(path, text)
        return text

    def _write(self, path: Path, text: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)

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
        self._write(path, text)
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
    `response` подменяет ответ готовой строкой, `error` бросается вместо любого ответа
    (имитация перегрузки и лимитов).
    """

    name = "fake"
    model = "fake"
    embed_model = "fake-hash"

    def __init__(self, response: str | None = None, error: LLMError | None = None):
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def generate_text(self, *, system, prompt):
        self.calls.append({"system": system, "prompt": prompt})
        self._fail()
        return self.response if self.response is not None else "NOT_FOUND"

    def embed(self, texts, task):
        self.calls.append({"task": task, "texts": list(texts)})
        self._fail()
        return [_hash_vector(text) for text in texts]

    def generate_json(self, *, system, prompt, schema, validate=None):
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        self._fail()
        properties = schema.get("properties", {})
        if "found" in properties:
            fake = _fake_chat
        elif "changes" in properties:
            fake = _fake_compare
        else:
            fake = _fake_extraction
        text = self.response if self.response is not None else fake(prompt)
        if validate:
            validate(text)
        return text

    def _fail(self):
        if self.error:
            raise self.error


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
                        {**source, "categories": [category], "severity": severity, "explanation": line}
                    )
    return json.dumps(result, ensure_ascii=False)


_FAKE_DIMENSIONS = 512
_FAKE_STOP = frozenset(
    "что как это для при или если можно будет могут меня мой моя его они она сколько когда "
    "какая какие какой ли the and for what when how can".split()
)


def _hash_vector(text: str) -> list[float]:
    """Мешок слов: каждое слово (первые 5 букв) по хэшу попадает в свою координату."""
    vector = [0.0] * _FAKE_DIMENSIONS
    for word in re.findall(r"\w+", text.lower().replace("ё", "е")):
        if len(word) < 3 or word in _FAKE_STOP:
            continue
        digest = hashlib.sha256(word[:5].encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % _FAKE_DIMENSIONS] += 1.0
    length = sum(value * value for value in vector) ** 0.5
    return [value / length for value in vector] if length else vector


_FAKE_CHANGE = re.compile(r"^<<(c\d+)>>.*$", re.MULTILINE)


def _fake_compare(prompt: str) -> str:
    """Цитирует каждую сторону изменения целиком."""
    parts = _FAKE_CHANGE.split(prompt)[1:]
    changes = []
    for change_id, body in zip(parts[::2], parts[1::2]):
        sides = dict(re.findall(r"^(БЫЛО|СТАЛО) \(п\. [^)]*\): (.*)$", body, re.MULTILINE))
        changes.append(
            {
                "change_id": change_id,
                "summary": "Пункт изменён.",
                "why_it_matters": "Проверьте новую редакцию.",
                "old_quote": sides.get("БЫЛО", ""),
                "new_quote": sides.get("СТАЛО", ""),
            }
        )
    return json.dumps({"changes": changes}, ensure_ascii=False)


def _fake_chat(prompt: str) -> str:
    """Отвечает первым найденным пунктом и цитирует его первую строку."""
    parts = _FAKE_CLAUSE.split(prompt)[1:]
    if not parts:
        return json.dumps({"found": False, "answer": "", "citations": []})
    clause_id, line = parts[0], parts[1].strip().split("\n")[0]
    answer = f"Согласно п. {clause_id}: {line}"
    citations = [{"clause_id": clause_id, "quote": line}]
    return json.dumps({"found": True, "answer": answer, "citations": citations}, ensure_ascii=False)


# ───────────── Выбор провайдера ─────────────


def get_llm(cache: bool = True, interactive: bool = False) -> LLM:
    """Провайдер из LLM_PROVIDER; по умолчанию `fake`.

    `cache=False` — для API: ответы с цитатами не должны переживать удаление документа.
    `interactive=True` — для чата: не больше двух коротких попыток.
    """
    provider = (os.environ.get("LLM_PROVIDER") or "fake").strip().lower()
    if provider == "fake":
        return FakeLLM()
    chat = {"attempts": CHAT_ATTEMPTS, "max_pause": CHAT_MAX_PAUSE} if interactive else {}
    if provider == "gemini":
        if interactive:
            chat["timeout_ms"] = int(CHAT_TIMEOUT_S * 1000)
        llm = GeminiLLM(**chat)
    elif provider == "claude":
        if interactive:
            chat |= {"timeout": CHAT_TIMEOUT_S, "effort": "low"}
        llm = ClaudeLLM(**chat)
    else:
        raise LLMError("LLM_PROVIDER должен быть «gemini», «claude» или «fake»")
    return CachedLLM(llm) if cache else llm
