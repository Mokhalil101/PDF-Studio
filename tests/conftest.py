import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
import pytest

from app.engines import registry
from app.engines.pdf_engine.common import draw_text


def make_pdf(path, pages=3, text="Page {n} alpha bravo"):
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), text.format(n=i + 1))
    doc.save(path)
    doc.close()
    return str(path)


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("PDFSTUDIO_DATA", str(tmp_path / "appdata"))


@pytest.fixture
def pdf(tmp_path):
    return make_pdf(tmp_path / "sample.pdf")


@pytest.fixture
def run(tmp_path):
    def _run(op, files, **params):
        ctx = registry.Context()
        out = registry.run(op, [str(f) for f in ([files] if isinstance(files, (str, Path)) else files)],
                           params, str(tmp_path / "out"), ctx)
        _run.ctx = ctx
        return out
    return _run


@pytest.fixture
def arabic_pdf(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    draw_text(page, (60, 60, 540, 120), "مرحبا بكم في التقرير السنوي للشركة", 24)
    path = tmp_path / "arabic.pdf"
    doc.save(path)
    return str(path)
