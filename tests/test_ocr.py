import shutil
import unicodedata

import cv2
import numpy as np
import pymupdf
import pytest

from app.engines.image_engine.enhance import enhance

pytestmark = pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract not installed")


def scan(tmp_path, text, rtl=False, angle=0, turn=0):
    """Render text to a picture-only PDF, optionally skewed or rotated."""
    from app.engines.pdf_engine.common import draw_text
    d = pymupdf.open()
    p = d.new_page()
    for i in range(12):
        draw_text(p, (60, 60 + i * 50, 540, 110 + i * 50), text, 22)
    pix = p.get_pixmap(dpi=200)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n).copy()
    if angle:
        m = cv2.getRotationMatrix2D((pix.width / 2, pix.height / 2), angle, 1)
        img = cv2.warpAffine(img, m, (pix.width, pix.height), borderValue=(255, 255, 255))
    if turn:
        img = np.ascontiguousarray(np.rot90(img, turn))
    png = tmp_path / "scan.png"
    cv2.imwrite(str(png), img)
    out = pymupdf.open()
    page = out.new_page(width=img.shape[1] * .36, height=img.shape[0] * .36)
    page.insert_image(page.rect, filename=str(png))
    path = tmp_path / "scan.pdf"
    out.save(path)
    return str(path), str(png)


def test_english_searchable_pdf(run, tmp_path):
    src, _ = scan(tmp_path, "The quick brown fox jumps over the lazy dog")
    out = run("ocr", src, language="eng")[0]
    with pymupdf.open(out) as d:
        assert d[0].search_for("quick brown")
    assert "confidence" in run.ctx.notes[0].lower()


def test_arabic_text(run, tmp_path):
    src, _ = scan(tmp_path, "مرحبا بكم في التقرير السنوي للشركة")
    out = run("ocr", src, language="ara", output="txt")[0]
    assert "التقرير" in unicodedata.normalize("NFKC", open(out, encoding="utf-8-sig").read())


def test_rotated_page_and_image_input(run, tmp_path):
    src, png = scan(tmp_path, "The quick brown fox jumps over the lazy dog", turn=1)
    text = open(run("ocr", src, language="eng", output="txt")[0], encoding="utf-8-sig").read()
    assert "quick brown" in text
    assert run("ocr", png, language="eng", output="docx")[0].endswith(".docx")


def test_deskew(tmp_path):
    _, png = scan(tmp_path, "The quick brown fox jumps over the lazy dog", angle=4)
    _, applied = enhance(cv2.imread(png))
    assert applied == pytest.approx(-4, abs=0.5)
