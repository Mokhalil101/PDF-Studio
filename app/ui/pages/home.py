"""Dashboard built from real application data."""
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGridLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from app.core import theme_manager
from app.core.language_manager import tr
from app.engines.registry import OPS
from app.utils.file_utils import find_tool, human_size, open_path
from app.ui.components.widgets import Card, button, label, row, scrollable
from app.ui.pages.tools import tool_card


class ActivityChart(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        self.setMinimumHeight(130)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = max((n for _, n in self.data), default=0) or 1
        w = self.width() / len(self.data)
        for i, (day, n) in enumerate(self.data):
            h = (self.height() - 40) * n / top
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme_manager.colors["primary" if n else "border"]))
            p.drawRoundedRect(int(i * w + w * .25), int(self.height() - 20 - max(h, 3)), int(w * .5), int(max(h, 3)), 3, 3)
            p.setPen(QColor(theme_manager.colors["text2"]))
            p.drawText(int(i * w), self.height() - 16, int(w), 16, Qt.AlignCenter, day[5:])
            if n:
                p.drawText(int(i * w), int(self.height() - 38 - h), int(w), 16, Qt.AlignCenter, str(n))


class HomePage(QWidget):
    def __init__(self, ctx, window):
        super().__init__()
        self.ctx, self.main = ctx, window
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.body = None
        self.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def recent_list(self, rows, empty):
        if not rows:
            return label(tr(empty), "muted", wrap=True)
        w = QListWidget()
        w.setMinimumHeight(190)
        for text, path in rows:
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            w.addItem(item)
        w.itemDoubleClicked.connect(lambda i: self.open(i.data(Qt.UserRole)))
        return w

    def open(self, path):
        if path and os.path.isfile(path):
            if path.lower().endswith(".pdf"):
                self.main.open_in_editor(path)
            else:
                open_path(path)

    def refresh(self):
        if self.body:
            self.body.hide()
            self.lay.removeWidget(self.body)
            self.body.deleteLater()
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(32, 32, 32, 32)
        box.setSpacing(16)
        box.addWidget(label(tr("Welcome to PDF Studio"), "h1"))
        box.addWidget(label(tr("Every Document. Perfectly Managed."), "muted"))
        box.addWidget(label(tr("Quick Access"), "h2"))
        quick = [tool_card(OPS[i], self.main.open_tool, True) for i in ("merge", "split", "compress", "ocr", "pdf_docx")]
        box.addLayout(row(*quick, spacing=16))
        favorites = [OPS[i] for i in self.ctx.settings.get("favorites") if i in OPS]
        box.addWidget(label(tr("Favorite Tools"), "h2"))
        if favorites:
            grid = QGridLayout()
            for i, op in enumerate(favorites):
                grid.addWidget(tool_card(op, self.main.open_tool, True), i // 5, i % 5)
            for c in range(5):
                grid.setColumnStretch(c, 1)
            box.addLayout(grid)
        else:
            box.addWidget(label(tr("Press the star on any tool to pin it here"), "muted"))

        history = self.ctx.history.recent(8)
        docs = self.ctx.library.list(recent=True, limit=8)
        a, b = Card(tr("Recent Documents")), Card(tr("Recent Operations"))
        a.add(self.recent_list([(d["name"], d["path"]) for d in docs], "No documents yet. Open one or add it to the library"))
        b.add(self.recent_list([(f"{tr(h['operation'])} - {tr(h['status'])} - {h['created'][5:16]}",
                                 h["output"].split("\n")[0]) for h in history], "No operations yet"))
        box.addLayout(row(a, b, spacing=16))

        c, d = Card(tr("Processing Activity")), Card(tr("Storage and status"))
        c.add(ActivityChart(self.ctx.history.activity()))
        free = shutil.disk_usage(self.ctx.settings.output_dir()).free
        offline = self.ctx.ai_offline()
        lines = [(tr("Output folder"), self.ctx.settings.output_dir()), (tr("Free disk space"), human_size(free)),
                 (tr("Library documents"), str(len(self.ctx.library.list(limit=100000)))),
                 ("Tesseract OCR", tr("Found") if find_tool("tesseract", self.ctx.settings.get("tesseract_path")) else tr("Not found")),
                 ("LibreOffice", tr("Found") if find_tool("soffice", self.ctx.settings.get("libreoffice_path")) else tr("Not found")),
                 ("AI", tr("Off") if offline is None else tr("Local") if offline else tr("Online"))]
        for k, v in lines:
            d.add(row(label(k, "muted"), None, label(v)))
        lower = row(c, d, spacing=16)
        lower.setStretch(0, 1)
        lower.setStretch(1, 1)
        box.addLayout(lower)
        box.addStretch(1)
        self.body = scrollable(body)
        self.lay.addWidget(self.body)
