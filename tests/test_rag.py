import json

import numpy as np
import pytest

from app import config, rag, storage
from app.analyze import analyze_text
from app.llm import CachedLLM, FakeLLM

CONTRACT = """1. Оплата
1.1 Арендная плата составляет 250 000 тенге в месяц.
1.2 Депозит не возвращается при досрочном расторжении.
2. Расторжение
2.1 Арендатор: Ковалева Марина Игоревна, телефон +7 701 123 45 67.
2.2 Арендодатель вправе расторгнуть договор в любое время без объяснения причин."""


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    for name in ("DOC_TTL_HOURS", "RAG_TOP_K", "RAG_MIN_SCORE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def document():
    result = analyze_text(CONTRACT, FakeLLM())
    return storage.save_document("local", "d.txt", result.redacted_text, result.clauses, result.analysis)


def generations(llm):
    return [call for call in llm.calls if "prompt" in call]


def reply(*citations, found=True):
    items = [{"clause_id": c, "quote": q} for c, q in citations]
    return json.dumps({"found": found, "answer": "Ответ", "citations": items})


def test_fake_vectors_are_deterministic():
    assert FakeLLM().embed(["депозит"], "query") == FakeLLM().embed(["депозит"], "document")


def test_search_orders_by_cosine():
    matrix = np.array([[0, 1], [10, 0], [1, 1], [0, 0]], dtype=np.float32)

    hits = rag.search(np.array([1, 0], dtype=np.float32), matrix, 3)

    assert [i for i, _ in hits] == [1, 2, 0]
    assert hits[0][1] == pytest.approx(1.0)


def test_answer_cites_a_retrieved_clause(document):
    result = rag.answer(document, "Какая арендная плата в месяц?", FakeLLM())

    assert result.found
    assert [(c.clause_id, c.verified) for c in result.citations] == [("1.1", True)]


def test_headings_are_not_indexed(document):
    clauses, _ = rag.ensure_index(document, FakeLLM())

    assert [c.clause_id for c in clauses] == ["1.1", "1.2", "2.1", "2.2"]


def test_index_is_built_once(document):
    rag.answer(document, "Депозит?", FakeLLM())
    llm = FakeLLM()

    rag.answer(document, "Депозит?", llm)

    assert [call["task"] for call in llm.calls if "task" in call] == ["query"]


def test_off_topic_question_is_refused_without_generation(document):
    llm = FakeLLM()

    result = rag.answer(document, "Можно ли держать кошку?", llm)

    assert (result.found, result.text, result.citations) == (False, rag.NOT_FOUND, [])
    assert generations(llm) == []


def test_threshold_comes_from_config(document, monkeypatch):
    monkeypatch.setenv("RAG_MIN_SCORE", "1.01")

    assert not rag.answer(document, "Депозит не возвращается?", FakeLLM()).found


def test_top_k_limits_what_the_model_sees(document, monkeypatch):
    monkeypatch.setenv("RAG_TOP_K", "1")
    llm = FakeLLM()

    rag.answer(document, "Депозит не возвращается при расторжении?", llm)

    assert generations(llm)[0]["prompt"].count("<<") == 1


def test_personal_data_of_the_question_never_reaches_the_model(document):
    llm = FakeLLM()

    result = rag.answer(document, "Вернут депозит на почту petr@example.com и +7 777 000 11 22?", llm)

    sent = json.dumps(llm.calls, ensure_ascii=False)
    assert "petr@example.com" not in sent and "777 000" not in sent
    assert "petr@example.com" in result.mapping.values()
    assert "petr@example.com" not in result.question


def test_question_labels_do_not_collide(document):
    first = rag.answer(document, "Депозит: звонить +7 777 000 11 22?", FakeLLM())
    # Метка [ТЕЛЕФОН_1] занята документом.
    assert list(first.mapping) == ["[ТЕЛЕФОН_2]"]
    assert "[ТЕЛЕФОН_2]" in first.question

    storage.add_messages(document.id, [("user", {"text": first.question})])
    second = rag.answer(document, "Депозит: звонить +7 777 000 33 44?", FakeLLM())

    assert list(second.mapping) == ["[ТЕЛЕФОН_3]"]


@pytest.mark.parametrize(
    "response",
    [reply(("9.9", "Депозит")), reply(), reply(("1.2", "Депозит"), found=False)],
    ids=["foreign-clause", "no-citations", "model-says-no"],
)
def test_answer_without_a_source_is_refused(document, response):
    result = rag.answer(document, "Депозит не возвращается?", FakeLLM(response=response))

    assert (result.found, result.text, result.citations) == (False, rag.NOT_FOUND, [])


def test_invented_quote_is_marked(document):
    llm = FakeLLM(response=reply(("1.2", "Депозит возвращается всегда")))

    (citation,) = rag.answer(document, "Депозит не возвращается?", llm).citations

    assert not citation.verified


def test_broken_model_answer_has_no_text_in_error(document):
    with pytest.raises(rag.RagError) as caught:
        rag.answer(document, "Депозит не возвращается?", FakeLLM(response="{"))

    assert caught.value.__suppress_context__


def test_delete_removes_vectors_and_chat(document):
    rag.answer(document, "Депозит?", FakeLLM())
    storage.add_messages(document.id, [("user", {"text": "q"})])

    storage.delete_document(document.id, "local")

    assert storage.load_embeddings(document.id, "fake-hash") == {}
    assert storage.get_chat(document.id) == []


def test_embeddings_are_cached_on_disk(tmp_path):
    inner = FakeLLM()
    llm = CachedLLM(inner, tmp_path / "cache")

    assert llm.embed(["a1b2"], "query") == llm.embed(["a1b2"], "query")
    assert len(inner.calls) == 1


def test_threshold_checks_the_best_clause_and_model_gets_top_k(document, monkeypatch, caplog):
    monkeypatch.setenv("RAG_MIN_SCORE", "0.3")
    caplog.set_level("INFO", logger="smartdocument")
    llm = FakeLLM()

    rag.answer(document, "Депозит не возвращается при расторжении?", llm)

    assert generations(llm)[0]["prompt"].count("<<") == 4
    assert "provider=fake" in caplog.text and "hits=1.2:" in caplog.text and "sent=4" in caplog.text
    assert "Депозит" not in caplog.text


def test_default_threshold_per_provider():
    assert config.rag_min_score("gemini") == 0.65
    assert config.rag_min_score("fake") == 0.15
