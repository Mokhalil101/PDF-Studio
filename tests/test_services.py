import json
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymupdf
import pytest

from app.ai import chat_service, extractor, summarizer, translator
from app.ai.cloud_provider import CloudProvider
from app.ai.local_provider import LocalProvider
from app.ai.rag_pipeline import extract_chunks
from app.core.settings_manager import SettingsManager
from app.database.database import Database
from app.services.document_service import DocumentSession
from app.services.export_service import export_rows
from app.services.history_service import HistoryService
from app.services.library_service import LibraryService
from app.utils.validators import UserError
from conftest import make_pdf


class Fake(BaseHTTPRequestHandler):
    """Speaks the Ollama and OpenAI wire formats so providers are tested without a model."""
    reply = "Revenue was 500 [1] [9]"
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send({"models": [{"name": "llama3.1:latest"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen.append((self.path, body, self.headers.get("Authorization")))
        message = {"content": Fake.reply}
        if self.path.startswith("/api/"):
            self.send({"message": message})
        else:
            self.send({"choices": [{"message": message}]})

    def send(self, data):
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture
def server():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.fixture
def report(tmp_path):
    return make_pdf(tmp_path / "report.pdf", 3,
                    "Page {n}: total revenue was 500 USD on 2025-03-0{n}, contact a@b.com, growth 12%")


def test_settings_and_theme_persist(tmp_path):
    s = SettingsManager()
    s.set("theme", "dark")
    s.set("language", "ar")
    again = SettingsManager()
    assert again.get("theme") == "dark" and again.get("language") == "ar"
    (again.path).write_text("{broken")
    assert SettingsManager().get("theme") == "system"


def test_history_persists():
    settings = SettingsManager()
    HistoryService(Database(), settings).record("Merge PDF", ["a"], ["b"], "success", 1.5)
    row = HistoryService(Database(), settings).recent()[0]
    assert row["operation"] == "Merge PDF" and row["duration"] == 1.5
    assert sum(n for _, n in HistoryService(Database(), settings).activity()) == 1


def test_library_search_duplicates_missing(tmp_path, arabic_pdf):
    lib = LibraryService(Database())
    a = make_pdf(tmp_path / "invoice.pdf", 1, "unique zebra content")
    shutil.copy(a, tmp_path / "copy.pdf")
    ids = [lib.add(a, folder="Finance"), lib.add(tmp_path / "copy.pdf"), lib.add(arabic_pdf)]
    assert lib.add(a) == ids[0]
    assert len(lib.list("zebra")) == 2
    assert [d["name"] for d in lib.list("التقرير")] == ["arabic.pdf"]
    assert len(lib.duplicates()) == 1 and lib.list(folder="Finance")
    lib.update(ids[0], favorite=1, category="x")
    assert lib.list(favorites=True)[0]["category"] == "x"
    lib.remove(ids[0])
    assert (tmp_path / "invoice.pdf").exists()      # removing never deletes the file
    (tmp_path / "copy.pdf").unlink()
    assert any(d["missing"] for d in lib.list())


def test_editor_session_undo_redo(tmp_path, pdf):
    s = DocumentSession(pdf)
    s.mark(0, (60, 60, 300, 80))
    assert list(s.doc[0].annots())
    s.undo()
    assert not list(s.doc[0].annots())
    s.redo()
    assert list(s.doc[0].annots())
    s.replace_text(0, (70, 60, 300, 80), "REPLACED")
    assert "REPLACED" in s.doc[0].get_text() and "alpha" not in s.doc[0].get_text()
    out = s.save_copy(str(tmp_path / "out"))
    assert out != pdf and "alpha" in pymupdf.open(pdf)[0].get_text()
    with pytest.raises(UserError):
        s.save_as(pdf)


def test_chat_without_provider_is_labelled_search(report):
    chunks = extract_chunks([report])
    r = chat_service.answer("What was the revenue?", chunks, None)
    assert r["mode"] == "search" and "not an answer" in r["answer"] and r["citations"][0]["page"] in (1, 2, 3)
    assert chat_service.answer("zeppelin warranty", chunks, None)["answer"] == chat_service.NOT_FOUND["en"]


def test_grounded_answer_and_citations(server, report):
    chunks = extract_chunks([report])
    local = LocalProvider(server, "llama3.1")
    assert local.offline and local.status() == "Ready"
    Fake.reply = "Revenue was 500 [1] [9]"
    r = chat_service.answer("What was the revenue?", chunks, local)
    assert r["answer"] == "Revenue was 500 [1]" and [c["n"] for c in r["citations"]] == [1]
    assert "Sources:" in Fake.seen[-1][1]["messages"][-1]["content"]
    Fake.reply = "NOT_FOUND"
    assert chat_service.answer("What was the revenue?", chunks, local)["citations"] == []
    Fake.reply = "It was big."
    assert "did not link" in chat_service.answer("revenue?", chunks, local)["answer"]


def test_cloud_provider(server, report):
    cloud = CloudProvider("openai", server, "m", "key-1")
    assert not cloud.offline
    Fake.reply = "Summary text"
    assert summarizer.summarize(extract_chunks([report]), "actions", cloud) == "Summary text"
    assert Fake.seen[-1][2] == "Bearer key-1"
    with pytest.raises(UserError):
        CloudProvider("openai", "http://example.com/v1", "m", "k").chat("s", [])


def test_unavailable_provider_is_graceful():
    with pytest.raises(UserError):
        LocalProvider("http://127.0.0.1:1", "x").chat("s", [])
    assert not LocalProvider("http://10.0.0.5:11434", "x").offline


def test_offline_summary_and_extraction(tmp_path, report):
    chunks = extract_chunks([report])
    assert "not an AI summary" in summarizer.summarize(chunks, "points", None)
    with pytest.raises(UserError):
        summarizer.summarize(chunks, "actions", None)
    rows = extractor.extract_patterns(chunks)
    kinds = {r[0] for r in rows}
    assert {"Date", "Money", "Email", "Percentage"} <= kinds
    for fmt in ("csv", "xlsx"):
        assert export_rows(rows, ["Type", "Value", "Page", "Document"], tmp_path, "x", fmt)


def test_translation_keeps_layout(server, tmp_path, report):
    Fake.reply = '["مرحبا بالعالم"]'
    local = LocalProvider(server, "llama3.1")
    out = translator.translate_document(local, report, "ar", str(tmp_path))
    with pymupdf.open(out) as d:
        assert d.page_count == 3 and "revenue" not in d[0].get_text()
    assert translator.translate_document(local, report, "ar", str(tmp_path), "docx").endswith(".docx")
