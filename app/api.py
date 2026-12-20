"""FastAPI-приложение.

Логи содержат только ID документа, размер, время и тип ошибки. Таблица
соответствий отдаётся один раз в ответе на загрузку и никуда не записывается.
Запуск: uvicorn app.api:app --reload
"""

import logging
import os
import re
import sqlite3
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app import auth, rag, storage
from app.compare import compare_texts
from app.analyze import AnalysisError, analyze_text
from app.extract import ExtractionError, extract_text
from app.llm import LLMError, LLMRateLimitError, LLMUnavailableError, get_llm
from app.schemas import Analysis, Citation, Comparison

# Уже заданные переменные окружения важнее значений из .env.
load_dotenv(encoding="utf-8-sig")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_QUESTION_CHARS = 1000
SUPPORTED_SUFFIXES = (".pdf", ".docx", ".txt")
EVAL_REPORT = Path(__file__).parents[1] / "eval" / "results" / "latest.json"

logger = logging.getLogger("smartdocument")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
# Предупреждения pdfminer могут цитировать содержимое файла.
logging.getLogger("pdfminer").setLevel(logging.ERROR)


DocType = Literal["rent", "service", "invoice", "other"]
# Порядок важен: «счёт за услуги» — это счёт, а не договор услуг.
_DOC_TYPES: tuple[tuple[DocType, re.Pattern[str]], ...] = (
    ("invoice", re.compile(r"\b(сч[её]т|invoice)\b", re.IGNORECASE)),
    ("rent", re.compile(r"\b(аренд|найм|lease\b|rental\b)", re.IGNORECASE)),
    ("service", re.compile(r"\b(услуг|подряд|разработк|выполнени\w* работ|service|subscription)", re.IGNORECASE)),
)


class ClauseOut(BaseModel):
    clause_id: str
    text: str


class DocumentSummary(BaseModel):
    id: str
    name: str
    created_at: datetime
    expires_at: datetime
    risk_score: int
    risk_count: int
    doc_type: DocType


class DocumentDetail(DocumentSummary):
    clauses: list[ClauseOut]
    analysis: Analysis


class UploadResponse(DocumentDetail):
    mapping: dict[str, str]


class CompareResponse(Comparison):
    mapping: dict[str, str]


class Settings(BaseModel):
    """retention_days = None: пользователь не выбирал, действует default_hours."""

    retention_days: Literal[1, 7, 30] | None
    default_hours: float


class SettingsUpdate(BaseModel):
    retention_days: Literal[1, 7, 30]


class ChatRequest(BaseModel):
    question: str


class ChatMessage(BaseModel):
    role: Literal["user", "bot"]
    text: str
    found: bool = True
    citations: list[Citation] = []


class ChatResponse(BaseModel):
    question: str
    reply: ChatMessage
    mapping: dict[str, str]


class ExportedDocument(BaseModel):
    id: str
    name: str
    created_at: datetime
    expires_at: datetime
    clauses: list[ClauseOut]
    analysis: Analysis
    chat: list[ChatMessage]


class Export(BaseModel):
    """Всё, что сервер хранит о пользователе, кроме хэша пароля и векторов поиска."""

    email: str
    exported_at: datetime
    retention_days: int | None
    documents: list[ExportedDocument]


class EvalMeta(BaseModel):
    model: str
    documents: int
    questions: int
    date: datetime


class EvalCell(BaseModel):
    value: float | None
    num: float
    den: float


class EvalMetric(BaseModel):
    key: str
    label: str
    baseline: EvalCell
    pipeline: EvalCell


class EvalJudge(BaseModel):
    checked: int
    agreed: int


class EvalReport(BaseModel):
    """Только сводные цифры: примеры ошибок с цитатами из отчёта наружу не отдаются."""

    meta: EvalMeta
    metrics: list[EvalMetric]
    judge: EvalJudge


def _doc_type(text: str) -> DocType:
    """Тип по заголовку (первые строки). Только для списка, на анализ не влияет."""
    title = " ".join([line for line in text.splitlines() if line.strip()][:3])
    return next((kind for kind, pattern in _DOC_TYPES if pattern.search(title)), "other")


def _summary(document: storage.Document) -> dict:
    return {
        "id": document.id,
        "name": document.name,
        "created_at": document.created_at,
        "expires_at": document.expires_at,
        "risk_score": document.analysis.risk_score,
        "risk_count": len(document.analysis.risks),
        "doc_type": _doc_type(document.redacted_text),
    }


def _detail(document: storage.Document) -> dict:
    return {
        **_summary(document),
        "clauses": [{"clause_id": c.clause_id, "text": c.text} for c in document.clauses],
        "analysis": document.analysis,
    }


@asynccontextmanager
async def _lifespan(app: FastAPI):
    storage.purge_expired()
    # Предупреждение о временном секрете должно быть видно при запуске.
    auth.session_secret()
    # Переменная окружения сильнее .env: по этой строке видно, какой провайдер работает.
    logger.info("llm provider=%s", (os.environ.get("LLM_PROVIDER") or "fake").strip().lower())
    async with auth.database(app):
        yield


app = FastAPI(title="SmartDocument AI", lifespan=_lifespan)
app.include_router(auth.router)


@app.middleware("http")
async def _hide_unexpected_errors(request: Request, call_next):
    # Без этого сервер напечатал бы traceback, а в тексте исключения может быть договор.
    try:
        return await call_next(request)
    except Exception as error:
        logger.error("unexpected error type=%s", type(error).__name__)
        return JSONResponse({"detail": "Внутренняя ошибка сервера"}, status_code=500)


def _model_error(error: Exception) -> HTTPException:
    """Пользователю — понятный текст; код и статус провайдера остаются в логе."""
    if not isinstance(error, LLMError):
        return HTTPException(502, str(error))
    logger.warning("llm failed: %s", error)
    if isinstance(error, LLMRateLimitError):
        return HTTPException(429, error.public)
    return HTTPException(503 if isinstance(error, LLMUnavailableError) else 502, error.public)


def _require_consent(consent: str) -> None:
    if consent != "true":
        raise HTTPException(400, "Нужно согласие на анализ обезличенного текста (consent=true)")


def _require_suffix(file: UploadFile | None) -> str:
    if file is None:
        raise HTTPException(400, "Не приложен файл")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise HTTPException(400, "Формат не поддерживается. Доступны: PDF, DOCX, TXT")
    return suffix


def _read_text(upload: UploadFile, suffix: str) -> tuple[str, int]:
    data = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Файл больше 10 МБ")
    # Файл с персональными данными лежит на диске только пока извлекается текст.
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / f"upload{suffix}"
        path.write_bytes(data)
        try:
            text = extract_text(path)
        except ExtractionError as error:
            raise HTTPException(400, str(error)) from None
        except Exception as error:
            logger.warning("extraction failed type=%s size=%d", type(error).__name__, len(data))
            raise HTTPException(400, "Не удалось прочитать файл") from None
    if not text.strip():
        raise HTTPException(400, "В документе нет текста")
    return text, len(data)


@app.get("/eval/latest", response_model=EvalReport)
def latest_eval():
    try:
        return EvalReport.model_validate_json(EVAL_REPORT.read_bytes())
    except FileNotFoundError:
        raise HTTPException(404, "Отчёта об оценке ещё нет: запустите python eval/run_eval.py") from None
    except (OSError, ValidationError):
        raise HTTPException(404, "Отчёт об оценке не читается: запустите python eval/run_eval.py") from None


@app.post("/documents", status_code=201, response_model=UploadResponse)
def upload_document(
    response: Response,
    file: UploadFile | None = File(None),
    consent: str = Form(""),
    owner: str = Depends(auth.current_owner),
):
    _require_consent(consent)
    suffix = _require_suffix(file)

    started = time.monotonic()
    text, size = _read_text(file, suffix)
    try:
        # Без кэша: ответ с цитатами не должен пережить удаление документа.
        result = analyze_text(text, get_llm(cache=False))
    except (AnalysisError, LLMError) as error:
        logger.warning("analysis failed type=%s size=%d", type(error).__name__, size)
        raise _model_error(error) from None

    # Имя файла не сохраняется: в нём бывают ФИО. Настоящее имя остаётся у браузера.
    try:
        document = storage.save_document(
            owner, f"Документ{suffix}", result.redacted_text, result.clauses, result.analysis
        )
    except storage.OwnerDeletedError:
        # Аккаунт удалили, пока шёл анализ.
        raise HTTPException(401, "Нужно войти") from None
    logger.info(
        "uploaded id=%s size=%d time=%.2fs", document.id, size, time.monotonic() - started
    )
    response.headers["Cache-Control"] = "no-store"
    return {**_detail(document), "mapping": result.mapping}


def _settings(owner: str) -> dict:
    return {
        "retention_days": storage.get_retention(owner),
        "default_hours": storage.default_ttl_hours(),
    }


@app.get("/settings", response_model=Settings)
def get_settings(owner: str = Depends(auth.current_owner)):
    return _settings(owner)


@app.patch("/settings", response_model=Settings)
def update_settings(update: SettingsUpdate, owner: str = Depends(auth.current_owner)):
    try:
        storage.set_retention(owner, update.retention_days)
    except storage.OwnerDeletedError:
        raise HTTPException(401, "Нужно войти") from None
    return _settings(owner)


@app.get("/export", response_model=Export)
def export_data(response: Response, user: auth.User = Depends(auth.current_user)):
    owner = str(user.id)
    documents = [
        {
            **_detail(document),
            "chat": [{"role": role, **content} for role, content in storage.get_chat(document.id)],
        }
        for document in storage.list_documents(owner)
    ]
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Disposition"] = 'attachment; filename="smartdocument-export.json"'
    return {
        "email": user.email,
        "exported_at": datetime.now(timezone.utc),
        "retention_days": storage.get_retention(owner),
        "documents": documents,
    }


@app.post("/compare", response_model=CompareResponse)
def compare_documents(
    response: Response,
    old_file: UploadFile | None = File(None),
    new_file: UploadFile | None = File(None),
    consent: str = Form(""),
    owner: str = Depends(auth.current_owner),  # нужен только вход: ничего не сохраняется
):
    _require_consent(consent)
    suffixes = [_require_suffix(old_file), _require_suffix(new_file)]

    started = time.monotonic()
    old_text, old_size = _read_text(old_file, suffixes[0])
    new_text, new_size = _read_text(new_file, suffixes[1])
    try:
        comparison, mapping = compare_texts(old_text, new_text, get_llm(cache=False))
    except (AnalysisError, LLMError) as error:
        logger.warning("compare failed type=%s size=%d", type(error).__name__, old_size + new_size)
        raise _model_error(error) from None
    logger.info("compared size=%d time=%.2fs", old_size + new_size, time.monotonic() - started)
    response.headers["Cache-Control"] = "no-store"
    return {**comparison.model_dump(), "mapping": mapping}


@app.get("/documents", response_model=list[DocumentSummary])
def list_documents(owner: str = Depends(auth.current_owner)):
    return [_summary(document) for document in storage.list_documents(owner)]


@app.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, owner: str = Depends(auth.current_owner)):
    return _detail(_require_document(document_id, owner))


@app.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str, owner: str = Depends(auth.current_owner)):
    if not storage.delete_document(document_id, owner):
        raise HTTPException(404, "Документ не найден")
    logger.info("deleted id=%s", document_id)


def _require_document(document_id: str, owner: str) -> storage.Document:
    """Чужой документ неотличим от несуществующего: 404."""
    document = storage.get_document(document_id, owner)
    if document is None:
        raise HTTPException(404, "Документ не найден")
    return document


@app.get("/documents/{document_id}/chat", response_model=list[ChatMessage])
def get_chat(document_id: str, owner: str = Depends(auth.current_owner)):
    _require_document(document_id, owner)
    return [{"role": role, **content} for role, content in storage.get_chat(document_id)]


@app.post("/documents/{document_id}/chat", response_model=ChatResponse)
def ask(
    document_id: str,
    request: ChatRequest,
    response: Response,
    owner: str = Depends(auth.current_owner),
):
    question = request.question.strip()
    if not question:
        raise HTTPException(400, "Пустой вопрос")
    if len(question) > MAX_QUESTION_CHARS:
        raise HTTPException(400, f"Вопрос длиннее {MAX_QUESTION_CHARS} символов")
    document = _require_document(document_id, owner)

    started = time.monotonic()
    try:
        result = rag.answer(document, question, get_llm(cache=False, interactive=True))
        reply = {
            "text": result.text,
            "found": result.found,
            "citations": [citation.model_dump() for citation in result.citations],
        }
        storage.add_messages(document_id, [("user", {"text": result.question}), ("bot", reply)])
    except (rag.RagError, LLMError) as error:
        logger.warning("chat failed id=%s type=%s", document_id, type(error).__name__)
        raise _model_error(error) from None
    except sqlite3.IntegrityError:
        # Документ удалили, пока готовился ответ.
        raise HTTPException(404, "Документ не найден") from None
    logger.info(
        "chat id=%s size=%d time=%.2fs",
        document_id,
        len(question.encode()),
        time.monotonic() - started,
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "question": result.question,
        "reply": {"role": "bot", **reply},
        "mapping": result.mapping,
    }
