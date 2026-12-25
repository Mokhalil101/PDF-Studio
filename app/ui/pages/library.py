"""Local document library (Model/View)."""
import json
import os
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QInputDialog, QLineEdit, QMenu, QTableView, QVBoxLayout, QWidget)

from app.core.language_manager import tr
from app.services.library_service import SUPPORTED, metadata, save_metadata
from app.utils.file_utils import human_size, open_path
from app.utils.validators import UserError
from app.utils.workers import Job
from app.ui.components.icons import icon
from app.ui.components.widgets import Card, JobPanel, button, confirm, file_filter, label, row, warn

COLUMNS = ["Name", "Folder", "Category", "Size", "Pages", "Added", "Status"]


class DocumentModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return tr(COLUMNS[section])

    def data(self, index, role=Qt.DisplayRole):
        d, c = self.rows[index.row()], index.column()
        if role == Qt.DecorationRole and c == 0:
            return icon("star" if d["favorite"] else "file-text", "warning" if d["favorite"] else "text2")
        if role == Qt.ToolTipRole:
            return d["path"]
        if role == Qt.DisplayRole:
            return [d["name"], d["folder"], d["category"], human_size(d["size"]), d["pages"] or "",
                    d["added"][:10], tr("Missing") if d["missing"] else tr("Available")][c]


class LibraryPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setAcceptDrops(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 24, 32, 24)
        box.addLayout(row(button(tr("Add files"), "file-plus", primary=True, slot=self.add_files),
                          button(tr("Add folder"), "folder-plus", slot=self.add_folder),
                          button(tr("Import copy"), "copy", slot=self.import_copy),
                          button(tr("Find duplicates"), "copy-check", slot=self.duplicates), None))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search names and contents"))
        self.folder, self.category = QComboBox(), QComboBox()
        self.fav, self.recent = QCheckBox(tr("Favorites")), QCheckBox(tr("Recent first"))
        box.addLayout(row(self.search, self.folder, self.category, self.fav, self.recent))
        self.model = DocumentModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 260)
        self.table.doubleClicked.connect(lambda _: self.open())
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.menu)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self.preview())
        side = Card(tr("Preview"), 14)
        side.setFixedWidth(270)
        self.thumb = side.add(label(""))
        self.thumb.setAlignment(Qt.AlignCenter)
        self.details = side.add(label(tr("Select a document"), "muted", wrap=True))
        for text, ic, fn in (("Open", "book-open", self.open), ("Open file location", "folder-open", self.location),
                             ("Favorite", "star", self.favorite), ("Set folder", "folder", lambda: self.set_field("folder")),
                             ("Set category", "tag", lambda: self.set_field("category")),
                             ("Metadata", "info", self.edit_metadata), ("Remove from library", "trash-2", self.remove)):
            side.add(button(tr(text), ic, slot=fn))
        side.box.addStretch(1)
        box.addLayout(row(self.table, side, spacing=16), 1)
        self.panel = JobPanel(ctx)
        box.addWidget(self.panel)
        self.reload_filters()
        self.search.textChanged.connect(lambda *_: self.refresh())
        for w in (self.folder, self.category):
            w.currentIndexChanged.connect(lambda *_: self.refresh())
        for w in (self.fav, self.recent):
            w.toggled.connect(lambda *_: self.refresh())
        self.refresh()

    def reload_filters(self):
        for combo, column, all_text in ((self.folder, "folder", "All folders"), (self.category, "category", "All categories")):
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(tr(all_text), "")
            for v in self.ctx.library.values(column):
                combo.addItem(v, v)
            combo.setCurrentIndex(max(0, combo.findData(current)))
            combo.blockSignals(False)

    def refresh(self):
        self.model.set_rows(self.ctx.library.list(self.search.text(), self.folder.currentData(),
                                                  self.category.currentData(), self.fav.isChecked(),
                                                  self.recent.isChecked()))

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def index_files(self, paths, folder=""):
        if paths and not self.panel.busy():
            job = Job("app.services.library_service:index_job",
                      dict(db_path=self.ctx.db.path, paths=paths, folder=folder))
            self.panel.start(job, "Library indexing", paths, lambda *_: (self.reload_filters(), self.refresh()))

    def add_files(self):
        self.index_files(QFileDialog.getOpenFileNames(self, tr("Add files"), "", file_filter(SUPPORTED))[0])

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Add folder"))
        if folder:
            paths = [str(p) for p in Path(folder).rglob("*") if p.suffix.lower() in SUPPORTED and p.is_file()]
            self.index_files(paths[:5000], Path(folder).name)

    def import_copy(self):
        for p in QFileDialog.getOpenFileNames(self, tr("Import copy"), "", file_filter(SUPPORTED))[0]:
            try:
                self.ctx.library.import_copy(p)
            except (UserError, OSError) as exc:
                warn(self, str(exc))
        self.refresh()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.index_files([u.toLocalFile() for u in e.mimeData().urls() if os.path.isfile(u.toLocalFile())])

    def selected(self):
        idx = self.table.selectionModel().selectedRows()
        return self.model.rows[idx[0].row()] if idx else None

    def preview(self):
        d = self.selected()
        self.thumb.clear()
        if not d:
            self.details.setText(tr("Select a document"))
            return
        self.details.setText(f"{d['name']}\n{human_size(d['size'])}\n{d['path']}")
        if not d["missing"] and d["name"].lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
            import pymupdf
            from app.ui.pages.editor import pixmap
            try:
                with pymupdf.open(d["path"]) as doc:
                    if not doc.needs_pass:
                        page = doc[0]
                        self.thumb.setPixmap(pixmap(page, 200 / max(page.rect.width, page.rect.height)))
            except Exception:
                self.thumb.setText(tr("No preview"))

    def require(self):
        d = self.selected()
        if d and d["missing"]:
            if confirm(self, tr("The file was moved or deleted. Locate it?")):
                path = QFileDialog.getOpenFileName(self, tr("Choose file"), "", file_filter(SUPPORTED))[0]
                if path:
                    self.ctx.library.relocate(d["id"], path)
                    self.refresh()
            return None
        return d

    def open(self):
        d = self.require()
        if d:
            self.ctx.library.touch(d["path"])
            if d["path"].lower().endswith(".pdf"):
                self.window().open_in_editor(d["path"])
            else:
                open_path(d["path"])

    def location(self):
        d = self.require()
        if d:
            open_path(str(Path(d["path"]).parent))

    def favorite(self):
        d = self.selected()
        if d:
            self.ctx.library.update(d["id"], favorite=0 if d["favorite"] else 1)
            self.refresh()

    def set_field(self, field):
        d = self.selected()
        if d:
            value, ok = QInputDialog.getText(self, "PDF Studio", tr(field.capitalize()), text=d[field])
            if ok:
                self.ctx.library.update(d["id"], **{field: value.strip()})
                self.reload_filters()
                self.refresh()

    def edit_metadata(self):
        d = self.require()
        if not d or not d["path"].lower().endswith(".pdf"):
            return
        try:
            values = metadata(d["path"])
        except UserError as exc:
            return warn(self, str(exc))
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Metadata"))
        form = QFormLayout(dlg)
        edits = {k: QLineEdit(v) for k, v in values.items()}
        for k, w in edits.items():
            w.setMinimumWidth(360)
            form.addRow(tr(k.capitalize()), w)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(tr("Save a copy"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() == QDialog.Accepted:
            out = save_metadata(d["path"], {k: w.text() for k, w in edits.items()}, self.ctx.settings.output_dir())
            self.ctx.library.add(out)
            self.ctx.history.record("Edit metadata", [d["path"]], [out], "success", 0)
            self.refresh()

    def remove(self):
        d = self.selected()
        if d and confirm(self, tr("Remove from library? The file itself is not deleted.")):
            self.ctx.library.remove(d["id"])
            self.refresh()

    def duplicates(self):
        groups = self.ctx.library.duplicates()
        if not groups:
            self.panel.status.setText(tr("No duplicates found"))
        else:
            self.model.set_rows([d for g in groups for d in g])
            self.panel.status.setText(f"{tr('Duplicate groups')}: {len(groups)}")

    def menu(self, pos):
        m = QMenu(self)
        for text, fn in (("Open", self.open), ("Open file location", self.location), ("Remove from library", self.remove)):
            m.addAction(tr(text), fn)
        m.exec(self.table.viewport().mapToGlobal(pos))
