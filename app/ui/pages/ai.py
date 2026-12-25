"""AI workspace: chat, summaries, translation, extraction and comparison."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from app.core.language_manager import tr
from app.services.export_service import export_rows, export_text
from app.utils.workers import Job
from app.ui.components.widgets import (Card, FileList, JobPanel, button, confirm, label, row, scrollable, warn)
from app.ui.pages.tools import ToolPanel

PDFS = (".pdf",)


def status_text(ctx):
    offline = ctx.ai_offline()
    if offline is None:
        return tr("No AI provider is set up. Search, extractive summaries, pattern extraction and comparison still work offline.")
    if offline:
        return tr("Local AI: document content stays on this computer.")
    return tr("Online AI: document content is sent to an external service.")


def consent(ctx, parent):
    """Ask once per session before any content leaves the computer."""
    if ctx.ai_offline() is False and ctx.settings.get("confirm_cloud_upload") and not ctx.state.get("consent"):
        if not confirm(parent, tr("This sends document text to an external AI service. Continue?")):
            return False
        ctx.state["consent"] = True
    return True


class Tab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        body = QWidget()
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(0, 16, 0, 0)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(body))

    def cfg(self):
        return self.ctx.ai_config()


class ChatTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.chat_id = ctx.state.get("chat_id")
        self.last = ""
        left = QVBoxLayout()
        left.addWidget(label(tr("Documents"), "h3"))
        self.files = FileList(PDFS, height=90)
        left.addWidget(self.files)
        left.addWidget(label(tr("Conversations"), "h3"))
        self.chats = QListWidget()
        self.chats.itemClicked.connect(lambda i: self.load(i.data(Qt.UserRole)))
        left.addWidget(self.chats, 1)
        left.addLayout(row(button(tr("New chat"), "plus", slot=self.new), button("", "trash-2", slot=self.delete, tip=tr("Delete")), None))
        side = QWidget()
        side.setLayout(left)
        side.setFixedWidth(320)

        right = QVBoxLayout()
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        right.addWidget(self.view, 1)
        self.cites = QListWidget()
        self.cites.setMaximumHeight(100)
        self.cites.setToolTip(tr("Double-click a citation to open the page"))
        self.cites.itemDoubleClicked.connect(self.open_citation)
        self.cites.hide()
        right.addWidget(self.cites)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText(tr("Ask a question about your documents"))
        self.input.setMaximumHeight(72)
        right.addWidget(self.input)
        right.addLayout(row(button(tr("Ask"), "send", primary=True, slot=self.ask),
                            button(tr("Copy answer"), "copy", slot=lambda: QGuiApplication.clipboard().setText(self.last)),
                            button(tr("Export"), "download", slot=self.export), None))
        self.panel = JobPanel(ctx, show_text=False)
        right.addWidget(self.panel)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 16, 0, 0)
        lay.addWidget(side)
        lay.addLayout(right, 1)
        self.refresh()
        if self.chat_id:
            self.load(self.chat_id)

    def refresh(self):
        self.chats.clear()
        for c in self.ctx.chats.chats():
            item = QListWidgetItem(c["title"])
            item.setData(Qt.UserRole, c["id"])
            self.chats.addItem(item)

    def messages(self):
        if self.chat_id and self.ctx.settings.get("keep_chats"):
            return self.ctx.chats.messages(self.chat_id)
        return self.ctx.state.setdefault("messages", [])

    def new(self):
        self.chat_id = self.ctx.state["chat_id"] = None
        self.ctx.state["messages"] = []
        self.files.list.clear()
        self.show_messages()

    def delete(self):
        item = self.chats.currentItem()
        if item and confirm(self, tr("Delete this conversation?")):
            self.ctx.chats.delete(item.data(Qt.UserRole))
            self.new()
            self.refresh()

    def load(self, chat_id):
        import json
        found = [c for c in self.ctx.chats.chats() if c["id"] == chat_id]
        if not found:
            return
        self.chat_id = self.ctx.state["chat_id"] = chat_id
        self.files.list.clear()
        self.files.add(json.loads(found[0]["files"]))
        self.show_messages()

    def show_messages(self):
        import html
        parts = []
        self.cites.clear()
        msgs = self.messages()
        for m in msgs:
            who = tr("You") if m["role"] == "user" else tr("Assistant")
            parts.append(f"<p dir='auto'><b>{who}</b><br>{html.escape(m['content']).replace(chr(10), '<br>')}</p>")
        self.view.setHtml("".join(parts) or f"<p>{html.escape(status_text(self.ctx))}</p>")
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())
        if msgs and msgs[-1]["role"] == "assistant":
            self.last = msgs[-1]["content"]
            for c in msgs[-1]["citations"]:
                item = QListWidgetItem(f"[{c['n']}] {c['doc']} - {tr('page')} {c['page']}")
                item.setData(Qt.UserRole, c)
                item.setToolTip(c["snippet"])
                self.cites.addItem(item)
        self.cites.setVisible(self.cites.count() > 0)

    def add_message(self, role, content, citations=()):
        if self.chat_id and self.ctx.settings.get("keep_chats"):
            self.ctx.chats.add(self.chat_id, role, content, citations)
        else:
            self.messages().append({"role": role, "content": content, "citations": list(citations)})

    def ask(self):
        question, files = self.input.toPlainText().strip(), self.files.files()
        if not files or not question:
            warn(self, "Add a document and type a question")
            return
        if self.panel.busy() or not consent(self.ctx, self):
            return
        if not self.chat_id and self.ctx.settings.get("keep_chats"):
            self.chat_id = self.ctx.state["chat_id"] = self.ctx.chats.create(question, files)
            self.refresh()
        history = [{"role": m["role"], "content": m["content"]} for m in self.messages()]
        self.add_message("user", question)
        self.input.clear()
        self.show_messages()
        job = Job("app.ai.chat_service:chat_job", dict(cfg=self.ctx.ai_config(), files=files,
                                                        question=question, history=history))
        self.panel.start(job, "Chat with PDF", files, self.answered)

    def answered(self, result, notes, text):
        self.add_message("assistant", result["answer"], result["citations"])
        self.show_messages()

    def open_citation(self, item):
        c = item.data(Qt.UserRole)
        for f in self.files.files():
            if Path(f).name == c["doc"]:
                self.window().open_in_editor(f, c["page"] - 1)
                return

    def export(self):
        msgs = self.messages()
        if msgs:
            out = export_text("\n\n".join(f"{m['role']}: {m['content']}\n" + "".join(
                f"  [{c['n']}] {c['doc']} p.{c['page']}\n" for c in m["citations"]) for m in msgs),
                self.ctx.settings.output_dir(), "conversation", "docx")
            self.ctx.jobs.notify(f"{tr('Saved')}: {out}")


class SummaryTab(Tab):
    def __init__(self, ctx):
        super().__init__(ctx)
        card = Card(tr("Summarization"))
        self.files = card.add(FileList(PDFS))
        self.style = QComboBox()
        for key, text in (("full", "Full document summary"), ("chapters", "Chapter summaries"), ("points", "Key points"),
                          ("executive", "Executive summary"), ("actions", "Action items"), ("findings", "Important findings")):
            self.style.addItem(tr(text), key)
        self.lang = QComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("العربية", "ar")
        self.lang.setCurrentIndex(self.lang.findData(ctx.settings.get("language")))
        card.add(row(self.style, self.lang, None))
        card.add(row(button(tr("Summarize"), "sparkles", primary=True, slot=self.run),
                     button(tr("Export"), "download", slot=self.export), None))
        self.panel = card.add(JobPanel(ctx))
        self.box.addWidget(card)
        self.box.addStretch(1)

    def run(self):
        files = self.files.files()
        if not files:
            return warn(self, "Add at least one file")
        if not self.panel.busy() and consent(self.ctx, self):
            self.panel.start(Job("app.ai.summarizer:summarize_job", dict(
                cfg=self.cfg(), files=files, style=self.style.currentData(), language=self.lang.currentData())),
                "Summarization", files)

    def export(self):
        if self.panel.text.toPlainText():
            out = export_text(self.panel.text.toPlainText(), self.ctx.settings.output_dir(), "summary", "docx")
            self.ctx.jobs.notify(f"{tr('Saved')}: {out}")


class TranslateTab(Tab):
    def __init__(self, ctx):
        super().__init__(ctx)
        card = Card(tr("Translation"))
        self.target = QComboBox()
        self.target.addItem(tr("Arabic to English"), "en")
        self.target.addItem(tr("English to Arabic"), "ar")
        self.fmt = QComboBox()
        self.fmt.addItem(tr("PDF (keeps page layout approximately)"), "pdf")
        self.fmt.addItem(tr("Word document"), "docx")
        card.add(row(self.target, self.fmt, None))
        card.add(label(tr("Text to translate (ignored when a document is added)"), "muted"))
        self.text = card.add(QPlainTextEdit(ctx.state.get("selection", "")))
        self.text.setMaximumHeight(120)
        self.files = card.add(FileList(PDFS, multi=False, height=70))
        card.add(row(button(tr("Translate"), "languages", primary=True, slot=self.run), None))
        self.panel = card.add(JobPanel(ctx))
        self.box.addWidget(card)
        self.box.addStretch(1)

    def run(self):
        files = self.files.files()
        if not files and not self.text.toPlainText().strip():
            return warn(self, "Enter text to translate or choose a document")
        if not self.panel.busy() and consent(self.ctx, self):
            self.panel.start(Job("app.ai.translator:translate_job", dict(
                cfg=self.cfg(), text=self.text.toPlainText(), source=files[0] if files else "",
                target=self.target.currentData(), outdir=self.ctx.settings.output_dir(),
                fmt=self.fmt.currentData())), "Translation", files)


class ExtractTab(Tab):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows = []
        card = Card(tr("Data Extraction"))
        self.files = card.add(FileList(PDFS))
        self.use_ai = card.add(QCheckBox(tr("Also find names and entities with AI")))
        self.use_ai.setEnabled(ctx.ai_offline() is not None)
        card.add(row(button(tr("Extract"), "scan-search", primary=True, slot=self.run),
                     button(tr("Export to Excel"), "file-spreadsheet", slot=lambda: self.export("xlsx")),
                     button(tr("Export to CSV"), "download", slot=lambda: self.export("csv")), None))
        self.panel = card.add(JobPanel(ctx))
        self.table = card.add(QTableWidget(0, 4))
        self.table.setHorizontalHeaderLabels([tr("Type"), tr("Value"), tr("Page"), tr("Document")])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(1, 360)
        self.table.setMinimumHeight(280)
        self.box.addWidget(card)

    def run(self):
        files = self.files.files()
        if not files:
            return warn(self, "Add at least one file")
        ai = self.use_ai.isChecked()
        if not self.panel.busy() and (not ai or consent(self.ctx, self)):
            self.panel.start(Job("app.ai.extractor:extract_job", dict(cfg=self.cfg(), files=files, use_ai=ai)),
                             "Data Extraction", files, self.fill)

    def fill(self, rows, notes, text):
        self.rows = rows
        self.table.setRowCount(min(len(rows), 2000))
        for i, r in enumerate(rows[:2000]):
            for j, v in enumerate(r):
                self.table.setItem(i, j, QTableWidgetItem(tr(v) if j == 0 else str(v)))

    def export(self, fmt):
        if self.rows:
            out = export_rows(self.rows, ["Type", "Value", "Page", "Document"],
                              self.ctx.settings.output_dir(), "extracted", fmt)
            self.ctx.jobs.notify(f"{tr('Saved')}: {out}")
            self.panel.status.setText(f"{tr('Saved')}: {out}")


class AIPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 20, 32, 20)
        box.addWidget(label(status_text(ctx), "muted", wrap=True))
        self.tabs = QTabWidget()
        self.chat = ChatTab(ctx)
        self.tabs.addTab(self.chat, tr("Chat with PDF"))
        self.tabs.addTab(SummaryTab(ctx), tr("Summarization"))
        self.tabs.addTab(TranslateTab(ctx), tr("Translation"))
        self.tabs.addTab(ExtractTab(ctx), tr("Data Extraction"))
        self.tabs.addTab(ToolPanel(ctx, "compare"), tr("Compare Documents"))
        box.addWidget(self.tabs, 1)
