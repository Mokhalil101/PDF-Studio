from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from app.core.language_manager import tr, tr_error
from app.utils.file_utils import open_path
from app.ui.components.widgets import button, confirm, label, row, warn


class HistoryPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 24, 32, 24)
        box.addLayout(row(button(tr("Open Output Folder"), "folder-open", slot=self.open),
                          button(tr("Refresh"), "refresh-cw", slot=self.refresh), None,
                          button(tr("Clear history"), "trash-2", slot=self.clear)))
        self.empty = label(tr("No operations yet"), "muted")
        box.addWidget(self.empty)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([tr(x) for x in (
            "Operation", "Source file", "Output file", "Date", "Status", "Duration (s)", "Error")])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((170, 200, 200, 150, 90, 100)):
            self.table.setColumnWidth(i, w)
        self.table.cellDoubleClicked.connect(lambda *_: self.open())
        box.addWidget(self.table, 1)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        rows = self.ctx.history.recent(500)
        self.empty.setVisible(not rows)
        self.table.setRowCount(len(rows))
        names = lambda s: ", ".join(Path(p).name for p in s.split("\n") if p)
        for i, h in enumerate(rows):
            values = [tr(h["operation"]), names(h["source"]), names(h["output"]), h["created"], tr(h["status"]),
                      f"{h['duration']:.2f}", tr_error(h["error"] or "")]
            for j, v in enumerate(values):
                item = QTableWidgetItem(v)
                item.setToolTip(h["output"] if j == 2 else v)
                if j == 0:
                    item.setData(Qt.UserRole, h["output"].split("\n")[0])
                self.table.setItem(i, j, item)

    def open(self):
        r = self.table.currentRow()
        path = self.table.item(r, 0).data(Qt.UserRole) if r >= 0 else ""
        if path and Path(path).parent.is_dir():
            open_path(str(Path(path).parent))
        else:
            warn(self, "Select an operation that produced an output")

    def clear(self):
        if confirm(self, tr("Clear all history entries? Files are not deleted.")):
            self.ctx.history.clear()
            self.refresh()
