from types import SimpleNamespace

import pytest
from google.genai import errors

from app.llm import CachedLLM, FakeLLM, GeminiLLM, LLMError, QuotaExhaustedError, get_llm
from app.schemas import Extraction, llm_json_schema

REQUEST = {"system": "s", "prompt": "<<1.1>> Пеня 1% в день.", "schema": llm_json_schema()}


class StubClient:
    """Вместо genai.Client: отдаёт по очереди ответы или бросает ошибки."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.models = self

    def generate_content(self, **request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


def api_error(code, **details):
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": {"code": code, "status": "X", "message": "SECRET", **details}})


def gemini(*outcomes):
    pauses = []
    client = StubClient(*outcomes)
    return GeminiLLM(model="m", client=client, sleep=pauses.append), client, pauses


@pytest.mark.parametrize("value", [None, "", "fake"])
def test_fake_is_the_default(monkeypatch, value):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    if value is not None:
        monkeypatch.setenv("LLM_PROVIDER", value)

    assert isinstance(get_llm(), FakeLLM)


def test_unknown_provider_and_missing_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(LLMError):
        get_llm()

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        get_llm()


def test_fake_returns_valid_extraction():
    result = Extraction.model_validate_json(FakeLLM().generate_json(**REQUEST))

    assert [(risk.categories, risk.clause_id) for risk in result.risks] == [(["penalty"], "1.1")]


def test_gemini_asks_for_structured_output():
    llm, client, _ = gemini("{}")

    assert llm.generate_json(**REQUEST) == "{}"
    request = client.requests[0]
    assert request["model"] == "m"
    assert request["contents"] == REQUEST["prompt"]
    assert request["config"].response_mime_type == "application/json"
    assert request["config"].response_json_schema == REQUEST["schema"]
    assert request["config"].system_instruction == "s"


def test_rate_limit_is_retried_with_server_delay():
    delay = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"}
    llm, client, pauses = gemini(api_error(429, details=[delay]), api_error(503), "{}")

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [37.0, 4.0]
    assert len(client.requests) == 3


@pytest.mark.parametrize("code", [429, 500, 503, 504])
def test_temporary_errors_are_retried(code):
    llm, client, pauses = gemini(api_error(code), "{}")

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [2.0] and len(client.requests) == 2


def test_client_timeout_is_two_minutes_in_milliseconds(monkeypatch):
    created = {}
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("google.genai.Client", lambda **options: created.update(options))

    GeminiLLM()

    assert created["http_options"].timeout == 2 * 60 * 1000


def test_retries_end_with_an_error_without_server_text():
    llm, client, pauses = gemini(*[api_error(429)] * 5)

    with pytest.raises(LLMError, match="429") as caught:
        llm.generate_json(**REQUEST)

    assert pauses == [2.0, 4.0, 8.0, 16.0]
    assert "SECRET" not in str(caught.value)
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("outcome", [api_error(400), ConnectionError("SECRET"), ""])
def test_other_failures_are_not_retried(outcome):
    llm, client, pauses = gemini(outcome)

    with pytest.raises(LLMError) as caught:
        llm.generate_json(**REQUEST)

    assert pauses == [] and len(client.requests) == 1
    assert "SECRET" not in str(caught.value)


def test_cache_answers_repeated_requests(tmp_path):
    inner = FakeLLM()
    llm = CachedLLM(inner, tmp_path)

    first = llm.generate_json(**REQUEST)

    assert llm.generate_json(**REQUEST) == first
    assert len(inner.calls) == 1
    llm.generate_json(**{**REQUEST, "prompt": "<<1.1>> Другой пункт."})
    assert len(inner.calls) == 2
    assert len(list(tmp_path.iterdir())) == 2


def test_cache_directory_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_CACHE_DIR", str(tmp_path / "c"))

    CachedLLM(FakeLLM()).generate_json(**REQUEST)

    assert len(list((tmp_path / "c").iterdir())) == 1


def test_invalid_answer_is_not_cached(tmp_path):
    llm = CachedLLM(FakeLLM(response="{"), tmp_path)

    with pytest.raises(ValueError):
        llm.generate_json(**REQUEST, validate=Extraction.model_validate_json)

    assert list(tmp_path.glob("*")) == []


def test_broken_cache_entry_is_replaced(tmp_path):
    llm = CachedLLM(FakeLLM(), tmp_path)
    good = llm.generate_json(**REQUEST)
    next(tmp_path.iterdir()).write_text("{", encoding="utf-8")

    assert llm.generate_json(**REQUEST, validate=Extraction.model_validate_json) == good


class EmbedStub:
    def __init__(self, drop=0):
        self.requests = []
        self.models = self
        self.drop = drop

    def embed_content(self, *, model, contents, config=None):
        self.requests.append((model, contents))
        self.config = config
        items = [SimpleNamespace(values=[1.0, 0.0]) for _ in contents]
        return SimpleNamespace(embeddings=items[self.drop :])


def test_gemini_embeds_each_text_separately_with_task_prefix(monkeypatch):
    monkeypatch.delenv("GEMINI_EMBED_MODEL", raising=False)
    client = EmbedStub()

    vectors = GeminiLLM(client=client).embed(["а"] * 101, "document")

    assert len(vectors) == 101
    assert [len(contents) for _, contents in client.requests] == [100, 1]
    model, contents = client.requests[0]
    assert model == "gemini-embedding-2"
    assert contents[0].parts[0].text == "title: none | text: а"


def test_gemini_rejects_missing_embeddings():
    with pytest.raises(LLMError):
        GeminiLLM(client=EmbedStub(drop=1)).embed(["а", "б"], "query")


@pytest.mark.parametrize("task, task_type", [("document", "RETRIEVAL_DOCUMENT"), ("query", "RETRIEVAL_QUERY")])
def test_first_embedding_model_gets_task_type_instead_of_prefix(monkeypatch, task, task_type):
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    client = EmbedStub()

    GeminiLLM(client=client).embed(["а"], task)

    assert client.config.task_type == task_type
    assert client.requests[0][1][0].parts[0].text == "а"


def test_cache_key_includes_the_model(tmp_path):
    first, second = FakeLLM(), FakeLLM()
    second.model, second.embed_model = "other", "other-embed"

    for inner in (first, second):
        llm = CachedLLM(inner, tmp_path)
        llm.generate_json(**REQUEST)
        llm.generate_text(system="s", prompt="p")
        llm.embed(["a"], "query")

    assert len(first.calls) == len(second.calls) == 3
    assert len(list(tmp_path.iterdir())) == 6


@pytest.mark.parametrize(
    "extra",
    [
        {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]},
        {"message": "Quota exceeded: requests per day"},
    ],
    ids=["quota-id", "message"],
)
def test_daily_quota_is_not_retried(extra):
    llm, client, pauses = gemini(api_error(429, **extra), "{}")

    with pytest.raises(QuotaExhaustedError, match="Дневная квота"):
        llm.generate_json(**REQUEST)

    assert pauses == [] and len(client.requests) == 1


def test_minute_quota_is_retried_and_pause_is_capped():
    details = [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProject"}]}, {"retryDelay": "900s"}]
    llm, client, pauses = gemini(api_error(429, details=details), "{}")

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [60.0]


def test_every_failed_attempt_is_logged(caplog):
    llm, _, _ = gemini(*[api_error(503, message="model is overloaded")] * 5)

    with pytest.raises(LLMError):
        llm.generate_json(**REQUEST)

    lines = [r.getMessage() for r in caplog.records if r.name == "smartdocument.llm"]
    assert len(lines) == 5
    assert "attempt=1/5 code=503" in lines[0] and "pause=2s message=model is overloaded" in lines[0]
    assert "attempt=5/5" in lines[4] and "pause=0s" in lines[4]


def test_log_hides_a_message_that_repeats_the_request(caplog):
    prompt = "<<1.1>> Арендатор платит пеню 1% в день."
    llm, _, _ = gemini(api_error(400, message=f"Invalid input: {prompt}"))

    with pytest.raises(LLMError):
        llm.generate_json(**{**REQUEST, "prompt": prompt})

    assert "пеню" not in caplog.text and "[скрыто" in caplog.text


@pytest.mark.parametrize("delay", ["0s", "0.3s"])
def test_pause_is_at_least_a_second(delay):
    llm, _, pauses = gemini(api_error(429, details=[{"retryDelay": delay}]), "{}")

    assert llm.generate_json(**REQUEST) == "{}"
    assert pauses == [1.0]
