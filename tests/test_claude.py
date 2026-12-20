"""ClaudeLLM на подставном клиенте: без сети и без настоящего ключа."""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.llm import (
    CachedLLM,
    ClaudeLLM,
    FakeLLM,
    GeminiLLM,
    LLMError,
    LLMRateLimitError,
    LLMUnavailableError,
    QuotaExhaustedError,
    get_llm,
)
from app.schemas import Extraction, llm_json_schema

REQUEST = {"system": "s", "prompt": "<<1.1>> Пеня 1% в день.", "schema": llm_json_schema()}
HTTP_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def message(text="{}", stop_reason="end_turn"):
    blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


def api_error(status, kind="x_error", headers=None, text="SECRET", code=None):
    body = {"type": "error", "error": {"type": kind, "message": text}}
    if code:
        body["error"]["details"] = {"error_code": code}
    response = httpx2.Response(status, request=HTTP_REQUEST, headers=headers or {}, json=body)
    cls = {429: anthropic.RateLimitError, 529: anthropic.OverloadedError}.get(status)
    cls = cls or (anthropic.InternalServerError if status >= 500 else anthropic.BadRequestError)
    return cls(text, response=response, body=body)


class StubClient:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def claude(*outcomes, **options):
    pauses = []
    client = StubClient(*outcomes)
    return ClaudeLLM(client=client, sleep=pauses.append, **options), client, pauses


@pytest.fixture(autouse=True)
def no_model_override(monkeypatch):
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_EMBED_MODEL", raising=False)


def test_structured_output_request():
    llm, client, _ = claude(message('{"a": 1}'))

    assert llm.generate_json(**REQUEST) == '{"a": 1}'  # блок thinking пропущен
    (request,) = client.requests
    assert request["model"] == "claude-haiku-5-5"
    assert request["system"] == "s"
    assert request["messages"] == [{"role": "user", "content": REQUEST["prompt"]}]
    assert "temperature" not in request and "effort" not in request["output_config"]
    schema = request["output_config"]["format"]["schema"]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert schema["additionalProperties"] is False
    risk = schema["properties"]["risks"]["items"]["properties"]
    assert "minLength" not in risk["quote"]
    # Исходная схема не меняется: от неё зависит ключ кэша.
    assert REQUEST["schema"] == llm_json_schema()


def test_validation_still_applies_the_full_schema():
    llm, _, _ = claude(message('{"parties": []}'))

    with pytest.raises(ValueError):
        llm.generate_json(**REQUEST, validate=Extraction.model_validate_json)


def test_free_text_request_and_model_from_env(monkeypatch):
    monkeypatch.setenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    llm, client, _ = claude(message("ответ"))

    assert llm.generate_text(system="s", prompt="p") == "ответ"
    assert client.requests[0]["model"] == "claude-sonnet-5-5"
    assert "output_config" not in client.requests[0]


@pytest.mark.parametrize("outcome", [message("{", "max_tokens"), message("", "refusal"), message("")])
def test_incomplete_answers_are_errors(outcome):
    llm, _, _ = claude(outcome)

    with pytest.raises(LLMError):
        llm.generate_json(**REQUEST)


@pytest.mark.parametrize(
    "status, expected",
    [(529, LLMUnavailableError), (503, LLMUnavailableError), (429, LLMRateLimitError)],
)
def test_chat_makes_two_attempts_with_a_short_pause(status, expected, caplog):
    errors = [api_error(status, headers={"retry-after": "60"}) for _ in range(3)]
    llm, client, pauses = claude(*errors, attempts=2, max_pause=3.0)

    with pytest.raises(expected) as caught:
        llm.generate_json(**REQUEST)

    assert len(client.requests) == 2 and pauses == [3.0]
    assert str(status) in str(caught.value) and str(status) not in caught.value.public
    assert "SECRET" not in str(caught.value) + caught.value.public
    assert caught.value.__suppress_context__
    assert f"attempt=2/2 code={status}" in caplog.text


def test_temporary_error_then_answer():
    llm, _, pauses = claude(api_error(529, "overloaded_error"), message())

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [2.0]


@pytest.mark.parametrize(
    "error, expected",
    [
        (api_error(400), LLMError),
        (api_error(429, code="enforced_spend_limit_reached"), QuotaExhaustedError),
        (anthropic.APITimeoutError(request=HTTP_REQUEST), LLMUnavailableError),
    ],
)
def test_errors_that_are_not_retried(error, expected):
    llm, client, pauses = claude(error, message())

    with pytest.raises(expected):
        llm.generate_json(**REQUEST)

    assert len(client.requests) == 1 and pauses == []


def test_connection_error_is_retried():
    llm, _, pauses = claude(anthropic.APIConnectionError(request=HTTP_REQUEST), message())

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [2.0]


def test_log_hides_a_message_that_repeats_the_request(caplog):
    prompt = "<<1.1>> Арендатор платит пеню 1% в день."
    llm, _, _ = claude(api_error(400, text=f"Invalid input: {prompt}"))

    with pytest.raises(LLMError):
        llm.generate_text(system="s", prompt=prompt)

    assert "пеню" not in caplog.text and "[скрыто" in caplog.text


def test_embeddings_go_to_gemini():
    embedder = FakeLLM()
    llm = ClaudeLLM(client=StubClient(), embedder=embedder)

    assert llm.embed(["а"], "query") == embedder.embed(["а"], "query")
    assert (llm.embed_name, llm.embed_model) == ("gemini", "gemini-embedding-2")


def test_cache_key_includes_provider_and_model(tmp_path):
    answers = []
    for name, model in (("claude", "m1"), ("claude", "m2"), ("gemini", "m1")):
        inner = FakeLLM()
        inner.name, inner.model = name, model
        answers.append(CachedLLM(inner, tmp_path).generate_text(system="s", prompt="p"))
        assert len(inner.calls) == 1

    assert len(list(tmp_path.iterdir())) == 3


def test_cached_embeddings_are_shared_with_gemini(tmp_path):
    first, second = FakeLLM(), ClaudeLLM(client=StubClient(), embedder=FakeLLM(error=LLMError("x")))
    first.name, first.embed_model = "gemini", second.embed_model

    vectors = CachedLLM(first, tmp_path).embed(["а"], "query")

    assert CachedLLM(second, tmp_path).embed(["а"], "query") == vectors


def test_provider_selection(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY") as caught:
        get_llm()
    assert "ANTHROPIC" not in caught.value.public

    created = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: created.append(options))

    assert isinstance(get_llm(), CachedLLM)
    assert isinstance(get_llm(cache=False), ClaudeLLM)  # ключ Gemini для генерации не нужен
    chat = get_llm(cache=False, interactive=True)
    assert created[0] == {"api_key": "test-key", "max_retries": 0, "timeout": 120.0}
    assert created[-1]["timeout"] == 30.0
    assert (chat._attempts, chat._max_pause, chat._effort) == (2, 3.0, "low")


def test_gemini_chat_limits(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    created = {}
    monkeypatch.setattr("google.genai.Client", lambda **options: created.update(options))

    llm = get_llm(cache=False, interactive=True)

    assert isinstance(llm, GeminiLLM) and (llm._attempts, llm._max_pause) == (2, 3.0)
    assert created["http_options"].timeout == 30_000
