import shutil

import docx
import openpyxl
import pptx
import pymupdf
import pytest
from PIL import Image
from app.utils.file_utils import find_tool

needs_office = pytest.mark.skipif(not find_tool("soffice"), reason="LibreOffice not installed")


@pytest.fixture
def table_pdf(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 60), "Quarterly figures")
    for r, row in enumerate([("Item", "Qty", "Code"), ("Pen", "12", "007"), ("Book", "1,500", "=1+1")]):
        for c, value in enumerate(row):
            rect = pymupdf.Rect(72 + c * 100, 100 + r * 24, 172 + c * 100, 124 + r * 24)
            p.draw_rect(rect)
            p.insert_text((rect.x0 + 4, rect.y0 + 16), value)
    p.insert_image(pymupdf.Rect(72, 300, 172, 360), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 50, 30), False))
    path = tmp_path / "table.pdf"
    d.save(path)
    return str(path)


def test_pdf_to_office(run, table_pdf):
    d = docx.Document(run("pdf_docx", table_pdf)[0])
    assert "Quarterly figures" in [p.text for p in d.paragraphs]
    assert d.tables[0].cell(1, 0).text == "Pen" and d.inline_shapes
    ws = openpyxl.load_workbook(run("pdf_xlsx", table_pdf)[0]).worksheets[0]
    assert ws["B2"].value == 12 and ws["B3"].value == 1500 and ws["C2"].value == "007"
    assert ws["C3"].data_type == "s"          # PDF text never becomes a formula
    assert len(pptx.Presentation(run("pdf_pptx", table_pdf)[0]).slides) == 1
    text = pptx.Presentation(run("pdf_pptx", table_pdf, mode="text")[0])
    assert any(s.has_text_frame and "Quarterly" in s.text_frame.text for s in text.slides[0].shapes)


def test_images_round_trip(run, tmp_path, pdf):
    for op in ("pdf_png", "pdf_jpg"):
        outs = run(op, pdf, dpi=72)
        assert len(outs) == 3 and Image.open(outs[0]).size == (595, 842)
    with pymupdf.open(run("images_pdf", run("pdf_png", pdf))[0]) as d:
        assert d.page_count == 3


def test_html(run, tmp_path):
    page = tmp_path / "p.html"
    page.write_text("<h1>Title</h1><p>Body مرحبا</p>", encoding="utf-8")
    with pymupdf.open(run("html_pdf", page)[0]) as d:
        assert "Title" in d[0].get_text()


@needs_office
@pytest.mark.parametrize("op,ext", [("docx_pdf", "docx"), ("xlsx_pdf", "xlsx"), ("pptx_pdf", "pptx")])
def test_office_to_pdf(run, tmp_path, op, ext):
    src = tmp_path / f"مستند file.{ext}"
    if ext == "docx":
        d = docx.Document()
        d.add_paragraph("OfficeText مرحبا")
        d.save(src)
    elif ext == "xlsx":
        wb = openpyxl.Workbook()
        wb.active["A1"] = "OfficeText"
        wb.save(src)
    else:
        deck = pptx.Presentation()
        deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = "OfficeText"
        deck.save(src)
    with pymupdf.open(run(op, src)[0]) as out:
        assert "OfficeText" in out[0].get_text()
