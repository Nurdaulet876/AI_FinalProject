import docx
import pytest
from fpdf import FPDF

from app.extract import ExtractionError, extract_text


def make_pdf(path, pages):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for lines in pages:
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def test_pdf_pages_in_order(tmp_path):
    path = tmp_path / "contract.pdf"
    make_pdf(path, [["1. Subject", "1.1 The Landlord leases a flat."], ["2. Payment"]])

    assert extract_text(path).splitlines() == [
        "1. Subject",
        "1.1 The Landlord leases a flat.",
        "2. Payment",
    ]


def test_pdf_without_text_layer(tmp_path):
    path = tmp_path / "scan.pdf"
    make_pdf(path, [[]])

    with pytest.raises(ExtractionError, match="текстового слоя"):
        extract_text(path)


def test_docx_keeps_tables_in_document_order(tmp_path):
    path = tmp_path / "contract.docx"
    document = docx.Document()
    document.add_paragraph("1. Предмет договора")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, ["Услуга", "Цена", "Уборка", "50 000 тенге"]):
        cell.text = text
    document.add_paragraph("2. Сроки")
    document.save(str(path))

    assert extract_text(path) == (
        "1. Предмет договора\n\nУслуга | Цена\nУборка | 50 000 тенге\n\n2. Сроки"
    )


def test_docx_merged_cell_is_not_repeated(tmp_path):
    path = tmp_path / "merged.docx"
    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Итого"
    table.cell(0, 2).text = "100"
    document.save(str(path))

    assert extract_text(path) == "Итого | 100"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1251"])
def test_txt_encodings(tmp_path, encoding):
    path = tmp_path / "contract.TXT"
    path.write_bytes("1. Предмет\r\n2. Оплата".encode(encoding))

    assert extract_text(path) == "1. Предмет\n2. Оплата"


def test_unsupported_format(tmp_path):
    with pytest.raises(ExtractionError, match="не поддерживается"):
        extract_text(tmp_path / "contract.rtf")
