from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu

from app.core.language_manager import tr
from app.engines.registry import OPS
from app.ui.components.icons import icon
from app.ui.components.widgets import button, label


class TopBar(QFrame):
    def __init__(self, ctx, window):
        super().__init__()
        self.ctx, self.main = ctx, window
        self.setObjectName("topbar")
        self.setFixedHeight(64)
        box = QHBoxLayout(self)
        box.setContentsMargins(24, 0, 20, 0)
        box.setSpacing(8)
        self.title = label("", "pageTitle")
        box.addWidget(self.title)
        box.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search tools and documents (Ctrl+K)"))
        self.search.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search.setFixedWidth(330)
        self.search.returnPressed.connect(self.run_search)
        box.addWidget(self.search)
        offline = ctx.ai_offline()
        self.status = label(tr("AI off") if offline is None else tr("Local AI") if offline else tr("Online AI"), "muted")
        box.addWidget(self.status)
        box.addWidget(button(tr("Quick action"), "plus", primary=True, slot=self.quick))
        box.addWidget(button("", "sun-moon", slot=window.toggle_theme, tip=tr("Switch theme")))
        lang = button("", "languages", slot=window.toggle_language, tip=tr("Switch language"))
        box.addWidget(lang)
        self.bell = button("", "bell", slot=self.show_notifications, tip=tr("Notifications"))
        box.addWidget(self.bell)

    def menu_at(self, widget, menu):
        menu.exec(widget.mapToGlobal(QPoint(0, widget.height() + 4)))

    def quick(self):
        m = QMenu(self)
        m.addAction(tr("Open a PDF"), self.main.open_dialog)
        for op in ("merge", "compress", "ocr", "images_pdf"):
            m.addAction(tr(OPS[op].label), lambda op=op: self.main.open_tool(op))
        self.menu_at(self.sender() or self.search, m)

    def run_search(self):
        term = self.search.text().strip()
        if not term:
            return
        low = term.casefold()
        m = QMenu(self)
        for op in OPS.values():
            if low in op.label.casefold() or low in tr(op.label).casefold():
                m.addAction(icon(op.icon), tr(op.label), lambda i=op.id: self.main.open_tool(i))
        for d in self.ctx.library.list(term, limit=10):
            m.addAction(icon("file-text"), d["name"], lambda p=d["path"]: self.main.open_document(p))
        if m.isEmpty():
            m.addAction(tr("No matches")).setEnabled(False)
        self.menu_at(self.search, m)

    def show_notifications(self):
        m = QMenu(self)
        for job in self.ctx.jobs.active:
            m.addAction(icon("loader"), f"{tr('Working')}: {tr(job[1])}")
        for n in self.ctx.jobs.notifications:
            m.addAction(n[:110])
        if m.isEmpty():
            m.addAction(tr("No notifications")).setEnabled(False)
        self.menu_at(self.bell, m)
