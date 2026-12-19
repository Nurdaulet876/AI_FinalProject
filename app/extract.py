"""Извлечение текста из PDF, DOCX и TXT.

Сообщения об ошибках не содержат текста документа: они могут попасть в логи.
"""

from pathlib import Path

import docx
import pdfplumber
from docx.table import Table


class ExtractionError(ValueError):
    """Из файла нельзя получить текст."""


def extract_text(path: str | Path) -> str:
    """Возвращает текст документа; формат определяется по расширению."""
    path = Path(path)
    extractor = _EXTRACTORS.get(path.suffix.lower())
    if extractor is None:
        supported = ", ".join(sorted(_EXTRACTORS))
        raise ExtractionError(f"Формат не поддерживается. Доступны: {supported}")
    return extractor(path)


def _extract_pdf(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    # Один перенос, а не пустая строка: пункт может продолжаться на новой странице.
    text = "\n".join(page for page in pages if page.strip())
    if not text:
        raise ExtractionError("В PDF нет текстового слоя (вероятно, это скан)")
    return text


def _extract_docx(path: Path) -> str:
    document = docx.Document(str(path))
    return "\n\n".join(_docx_blocks(document))


def _docx_blocks(container) -> list[str]:
    """Абзацы и таблицы документа или ячейки в исходном порядке."""
    blocks = []
    for item in container.iter_inner_content():
        if isinstance(item, Table):
            rows = [_docx_row(row) for row in item.rows]
            text = "\n".join(row for row in rows if row)
        else:
            text = item.text.strip()
        if text:
            blocks.append(text)
    return blocks


def _docx_row(row) -> str:
    cells = []
    previous = None
    for cell in row.cells:
        # Объединённая ячейка повторяется в row.cells несколько раз.
        if cell._tc is previous:
            continue
        previous = cell._tc
        cells.append(" ".join(_docx_blocks(cell)))
    return " | ".join(cell for cell in cells if cell)


def _extract_txt(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding).replace("\r\n", "\n")
        except UnicodeDecodeError:
            continue
    raise ExtractionError("Не удалось определить кодировку TXT (нужна UTF-8 или Windows-1251)")


_EXTRACTORS = {
    ".pdf": _extract_pdf,
    ".docx": _extract_docx,
    ".txt": _extract_txt,
}
