"""Reusable building blocks."""
import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from app.core.language_manager import tr, tr_error
from app.utils.file_utils import human_size, open_path
from app.utils.validators import IMAGES
from .icons import icon


def label(text, name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, icon_name=None, primary=False, slot=None, tip=""):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif not text:
        b.setObjectName("icon")
    if icon_name:
        b.setIcon(icon(icon_name, "on_primary" if primary else "text"))
        b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if slot:
        b.clicked.connect(lambda _=False: slot())
    return b


def row(*items, spacing=8):
    box = QHBoxLayout()
    box.setSpacing(spacing)
    for item in items:
        if item is None:
            box.addStretch(1)
        elif isinstance(item, QWidget):
            box.addWidget(item)
        else:
            box.addLayout(item)
    return box


class Card(QFrame):
    def __init__(self, title="", margin=20):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(margin, margin, margin, margin)
        self.box.setSpacing(10)
        if title:
            self.box.addWidget(label(title, "h3"))

    def add(self, item):
        if isinstance(item, QWidget):
            self.box.addWidget(item)
        else:
            self.box.addLayout(item)
        return item


def scrollable(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    widget.setObjectName("scrollBody")
    area.setWidget(widget)
    return area


def confirm(parent, text):
    box = QMessageBox(QMessageBox.Question, "PDF Studio", text, parent=parent)
    yes = box.addButton(tr("Yes"), QMessageBox.YesRole)
    box.addButton(tr("Cancel"), QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def warn(parent, text):
    box = QMessageBox(QMessageBox.Warning, "PDF Studio", tr_error(text), parent=parent)
    box.addButton(tr("Close"), QMessageBox.AcceptRole)
    box.exec()


def file_filter(types):
    return f"{tr('Supported files')} ({' '.join('*' + t for t in types)})"


class FileList(QWidget):
    """Drag-and-drop file picker with ordering."""
    changed = Signal()

    def __init__(self, types, multi=True, height=130):
        super().__init__()
        self.types, self.multi = types, multi
        self.setAcceptDrops(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setMinimumHeight(height)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.model().rowsMoved.connect(lambda *a: self.changed.emit())
        box.addWidget(self.list)
        self.hint = label("", "muted", wrap=True)
        box.addLayout(row(button(tr("Add files"), "file-plus", slot=self.browse),
                          button("", "arrow-up", slot=lambda: self.move(-1), tip=tr("Move up")),
                          button("", "arrow-down", slot=lambda: self.move(1), tip=tr("Move down")),
                          button("", "trash-2", slot=self.remove, tip=tr("Remove from list")), None))
        box.addWidget(self.hint)
        self._hint()

    def _hint(self):
        self.hint.setText(tr("Drop files here or use Add files") if not self.list.count()
                          else f"{tr('Files')}: {self.list.count()}")

    def browse(self):
        if self.multi:
            paths, _ = QFileDialog.getOpenFileNames(self, tr("Add files"), "", file_filter(self.types))
        else:
            path, _ = QFileDialog.getOpenFileName(self, tr("Add files"), "", file_filter(self.types))
            paths = [path] if path else []
        self.add(paths)

    def add(self, paths):
        paths = [p for p in paths if Path(p).suffix.lower() in self.types and os.path.isfile(p)]
        if not paths:
            return
        if not self.multi:
            self.list.clear()
            paths = paths[:1]
        for p in paths:
            item = QListWidgetItem(icon("image" if Path(p).suffix.lower() in IMAGES else "file-text"),
                                   f"{Path(p).name}   ({human_size(os.path.getsize(p))})")
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self.list.addItem(item)
        self._hint()
        self.changed.emit()

    def files(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def remove(self):
        for item in self.list.selectedItems() or ([self.list.item(0)] if self.list.count() == 1 else []):
            self.list.takeItem(self.list.row(item))
        self._hint()
        self.changed.emit()

    def move(self, step):
        i = self.list.currentRow()
        j = i + step
        if 0 <= i and 0 <= j < self.list.count():
            self.list.insertItem(j, self.list.takeItem(i))
            self.list.setCurrentRow(j)
            self.changed.emit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()


class PathField(QWidget):
    def __init__(self, value="", folder=False, types=IMAGES):
        super().__init__()
        self.folder, self.types = folder, types
        self.edit = QLineEdit(value)
        self.edit.setLayoutDirection(Qt.LeftToRight)
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.edit)
        box.addWidget(button("", "folder-open", slot=self.browse, tip=tr("Browse")))

    def browse(self):
        if self.folder:
            path = QFileDialog.getExistingDirectory(self, tr("Choose folder"), self.edit.text())
        else:
            path = QFileDialog.getOpenFileName(self, tr("Choose file"), "", file_filter(self.types))[0]
        if path:
            self.edit.setText(path)

    def value(self):
        return self.edit.text().strip()


class ParamForm(QWidget):
    """Builds inputs from an operation's parameter declarations."""

    def __init__(self, params, values=None, skip=()):
        super().__init__()
        values = values or {}
        self.getters = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        for p in params:
            if p.key in skip:
                continue
            v = values.get(p.key, p.default)
            if p.kind == "bool":
                w = QCheckBox(tr(p.label))
                w.setChecked(bool(v))
                self.getters[p.key] = w.isChecked
                box.addWidget(w)
                continue
            box.addWidget(label(tr(p.label), "muted", wrap=True))
            if p.kind == "choice":
                w = QComboBox()
                for value, text in p.options:
                    w.addItem(tr(text), value)
                w.setCurrentIndex(max(0, w.findData(v)))
                self.getters[p.key] = w.currentData
            elif p.kind in ("int", "float"):
                w = QSpinBox() if p.kind == "int" else QDoubleSpinBox()
                w.setRange(0 if p.kind == "float" else 1, 100000)
                w.setValue(int(v) if p.kind == "int" else float(v))
                self.getters[p.key] = w.value
            elif p.kind == "multiline":
                w = QPlainTextEdit(str(v))
                w.setMaximumHeight(90)
                self.getters[p.key] = w.toPlainText
            elif p.kind == "file":
                w = PathField(str(v))
                self.getters[p.key] = w.value
            elif p.kind == "color":
                w = button(str(v), "palette")
                w.setProperty("color", str(v))

                def pick(_=False, b=w):
                    c = QColorDialog.getColor(parent=self)
                    if c.isValid():
                        b.setProperty("color", c.name())
                        b.setText(c.name())
                w.clicked.connect(pick)
                self.getters[p.key] = lambda b=w: b.property("color")
            else:
                w = QLineEdit(str(v))
                if p.kind == "password":
                    w.setEchoMode(QLineEdit.Password)
                self.getters[p.key] = w.text
            box.addWidget(w)

    def values(self):
        return {k: g() for k, g in self.getters.items()}


class JobPanel(QWidget):
    """Progress, cancel, outputs and text result for one running operation."""

    def __init__(self, ctx, show_text=True):
        super().__init__()
        self.ctx, self.show_text = ctx, show_text
        self.job = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.status = label("", "muted", wrap=True)
        self.cancel = button(tr("Cancel"), "x", slot=self._cancel)
        box.addWidget(self.bar)
        box.addLayout(row(self.status, None, self.cancel))
        self.outputs = QListWidget()
        self.outputs.setMaximumHeight(110)
        self.outputs.itemDoubleClicked.connect(lambda i: open_path(i.data(Qt.UserRole)))
        self.folder = button(tr("Open Output Folder"), "folder-open", slot=self._open_folder)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(160)
        for w in (self.outputs, self.text):
            box.addWidget(w)
        box.addLayout(row(self.folder, None))
        self.reset()

    def reset(self):
        for w in (self.bar, self.cancel, self.outputs, self.folder, self.text):
            w.hide()
        self.outputs.clear()
        self.text.clear()
        self.status.setText("")

    def busy(self):
        return self.job is not None and not self.job.finished

    def start(self, job, title, sources, on_done=None):
        self.reset()
        self.job = job
        self.bar.setValue(0)
        self.bar.show()
        self.cancel.show()
        self.status.setText(tr("Working") + "...")
        self.ctx.jobs.track(job, title, sources, self._event, on_done)

    def _event(self, kind, *data):
        if kind == "progress":
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(data[0] * 1000))
            self.status.setText(f"{tr('Working')}... {int(data[0] * 100)}%  {tr(data[1])}")
            return
        self.cancel.hide()
        self.bar.hide()
        if kind == "cancelled":
            self._say(tr("Cancelled"), "warning")
        elif kind == "error":
            self._say(tr_error(data[0]), "error")
        else:
            value, notes, text = data
            self._say("\n".join([tr("Completed")] + [tr_error(n) for n in notes]), "success")
            paths = [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
            if paths:
                for p in paths:
                    item = QListWidgetItem(icon("file-check"), Path(p).name)
                    item.setData(Qt.UserRole, p)
                    item.setToolTip(p)
                    self.outputs.addItem(item)
                self.outputs.show()
                self.folder.show()
            if text and self.show_text:
                self.text.setPlainText(text)
                self.text.show()

    def _say(self, text, role):
        self.status.setObjectName(role)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(text)

    def _cancel(self):
        if self.job:
            self.ctx.jobs.cancel(self.job)

    def _open_folder(self):
        if self.outputs.count():
            open_path(str(Path(self.outputs.item(0).data(Qt.UserRole)).parent))
