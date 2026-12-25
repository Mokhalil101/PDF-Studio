"""Application shell. Pages are rebuilt on a language switch; jobs and documents survive."""
import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from app.core import language_manager, theme_manager
from app.core.language_manager import tr
from app.engines.registry import OPS
from app.utils.file_utils import open_path
from app.ui.components.widgets import confirm, file_filter
from app.ui.pages.ai import AIPage
from app.ui.pages.automation import AutomationPage
from app.ui.pages.editor import EditorPage
from app.ui.pages.history import HistoryPage
from app.ui.pages.home import HomePage
from app.ui.pages.library import LibraryPage
from app.ui.pages.settings import SettingsPage
from app.ui.pages.tools import ToolPanel, ToolsPage
from app.ui.sidebar import PAGES, Sidebar
from app.ui.topbar import TopBar


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.current = "home"
        self.setWindowTitle("PDF Studio")
        self.setMinimumSize(1100, 700)
        self.resize(1360, 860)
        self.apply_preferences()
        for i, (key, _, _) in enumerate(PAGES[:9]):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda k=key: self.show_page(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: self.topbar.search.setFocus())
        QShortcut(QKeySequence.Open, self, activated=self.open_dialog)
        QApplication.styleHints().colorSchemeChanged.connect(lambda _: self.apply_theme())
        if ctx.settings.get("check_updates") and ctx.settings.get("update_url"):
            QTimer.singleShot(1500, self.check_updates)

    def apply_theme(self):
        theme_manager.apply(QApplication.instance(), self.ctx.settings.get("theme"), self.ctx.settings.get("language"))
        self.update()

    def apply_preferences(self):
        lang = self.ctx.settings.get("language")
        language_manager.set_language(lang)
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
        self.apply_theme()
        self.build()

    def build(self):
        ctx = self.ctx
        root = QWidget()
        root.setObjectName("page")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.sidebar = Sidebar(ctx.settings.get("sidebar_collapsed"),
                               lambda v: ctx.settings.set("sidebar_collapsed", v))
        self.sidebar.navigate.connect(self.show_page)
        outer.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setSpacing(0)
        self.topbar = TopBar(ctx, self)
        right.addWidget(self.topbar)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)
        self.pages = {}
        self.setCentralWidget(root)
        self.show_page(self.current)

    def create_page(self, key):
        ctx = self.ctx
        if key == "home":
            return HomePage(ctx, self)
        if key == "tools":
            return ToolsPage(ctx, ["organize", "optimize", "edit"],
                             "Editing tools add content on top of pages. They do not rewrite existing text.")
        if key == "converter":
            return ToolsPage(ctx, ["convert"], "Converted layouts can differ from the original, especially for scans and complex designs.")
        if key == "protect":
            return ToolsPage(ctx, ["protect"], "A visual signature is a picture. A digital signature is cryptographic. "
                             "PDF Studio verifies digital signatures but does not provide a legally compliant signing workflow.")
        if key == "ocr":
            panel = ToolPanel(ctx, "ocr")
            return panel
        if key == "editor":
            return EditorPage(ctx)
        if key == "ai":
            return AIPage(ctx)
        if key == "library":
            return LibraryPage(ctx)
        if key == "automation":
            return AutomationPage(ctx)
        if key == "history":
            return HistoryPage(ctx)
        return SettingsPage(ctx, self)

    def show_page(self, key):
        if key not in self.pages:
            self.pages[key] = self.create_page(key)
            self.stack.addWidget(self.pages[key])
        self.current = key
        self.stack.setCurrentWidget(self.pages[key])
        self.sidebar.select(key)
        self.topbar.title.setText(tr(next(t for k, t, _ in PAGES if k == key)))
        return self.pages[key]

    def open_tool(self, op_id):
        group = OPS[op_id].group
        if op_id == "ocr":
            return self.show_page("ocr")
        if op_id == "compare":
            page = self.show_page("ai")
            page.tabs.setCurrentIndex(4)
            return page
        key = {"convert": "converter", "protect": "protect"}.get(group, "tools")
        return self.show_page(key).open_tool(op_id)

    def open_in_editor(self, path, page=0):
        editor = self.show_page("editor")
        editor.open(path)
        if page:
            QTimer.singleShot(80, lambda: editor.go(page))

    def open_document(self, path):
        if path.lower().endswith(".pdf"):
            self.open_in_editor(path)
        else:
            open_path(path)

    def open_dialog(self):
        path = QFileDialog.getOpenFileName(self, tr("Open a PDF"), "", file_filter((".pdf",)))[0]
        if path:
            try:
                self.ctx.library.add(path, index=False)
            except Exception:
                pass
            self.open_in_editor(path)

    def toggle_theme(self):
        dark = theme_manager.colors["bg"] == theme_manager.DARK["bg"]
        self.ctx.settings.set("theme", "light" if dark else "dark")
        self.apply_theme()
        self.pages.pop("settings", None)

    def toggle_language(self):
        self.ctx.settings.set("language", "en" if self.ctx.settings.get("language") == "ar" else "ar")
        QTimer.singleShot(0, self.apply_preferences)

    def check_updates(self):
        from app.utils.workers import Job
        url = self.ctx.settings.get("update_url")

        def event(kind, *data):
            if kind == "done" and data[2]:
                self.ctx.jobs.notify(f"{tr('A newer version is available')}: {data[2]}")
        self.ctx.jobs.track(Job("app.services.export_service:update_job", {"url": url}), "Update check", [], event)

    def closeEvent(self, event):
        if self.ctx.jobs.active and not confirm(self, tr("Operations are still running. Cancel them and quit?")):
            return event.ignore()
        session = self.ctx.state.get("session")
        if session and session.dirty and not confirm(self, tr("Discard unsaved changes?")):
            return event.ignore()
        self.ctx.jobs.cancel_all()
        event.accept()
