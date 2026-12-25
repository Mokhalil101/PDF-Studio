"""Tool grids and the generic run panel used by PDF Tools, Converter, OCR and Sign & Protect."""
import pymupdf
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPixmap, QTransform
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QListView, QListWidget, QListWidgetItem,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from app.core.language_manager import tr, tr_error
from app.engines.registry import OPS
from app.utils.validators import UserError
from app.utils.workers import operation_job
from app.ui.components.icons import icon
from app.ui.components.widgets import (Card, FileList, JobPanel, ParamForm, PathField, button, label, row,
                                       scrollable, warn)

GROUPS = {"organize": "File Organization", "optimize": "Optimization", "edit": "Editing",
          "protect": "Security", "convert": "Conversion"}


def tool_card(op, slot, compact=False):
    b = QPushButton()
    b.setObjectName("toolCard")
    b.setCursor(Qt.PointingHandCursor)
    b.setAccessibleName(tr(op.label))
    lay = QVBoxLayout(b)
    lay.setContentsMargins(16, 14, 16, 14)
    pic = label("")
    pic.setPixmap(icon(op.icon, "primary").pixmap(24, 24))
    title = label(tr(op.label), "h3", wrap=True)
    lay.addWidget(pic)
    lay.addWidget(title)
    if not compact:
        lay.addWidget(label(tr(op.description), "muted", wrap=True))
    for w in b.findChildren(QWidget):
        w.setAttribute(Qt.WA_TransparentForMouseEvents)
    b.setStyleSheet(f"QPushButton#toolCard {{ min-height: {92 if compact else 134}px; }}")   # QSS wins over setMinimumHeight
    b.clicked.connect(lambda _=False: slot(op.id))
    return b


class Organizer(QListWidget):
    """Drag thumbnails to reorder; rotate or remove before saving a copy."""

    def __init__(self):
        super().__init__()
        self.setViewMode(QListView.IconMode)
        self.setIconSize(QSize(100, 130))
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setMovement(QListView.Snap)
        self.setResizeMode(QListView.Adjust)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setMinimumHeight(320)

    def load(self, path, password=""):
        from app.engines.pdf_engine.common import open_pdf
        self.clear()
        with open_pdf(path, password) as doc:
            if doc.page_count > 300:
                raise UserError("The visual organizer supports up to 300 pages. Use the page tools instead")
            for i, page in enumerate(doc):
                pix = page.get_pixmap(matrix=pymupdf.Matrix(.22, .22), alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                item = QListWidgetItem(QIcon(QPixmap.fromImage(img)), str(i + 1))
                item.setData(Qt.UserRole, [i, 0])
                self.addItem(item)

    def rotate(self):
        for item in self.selectedItems():
            index, angle = item.data(Qt.UserRole)
            item.setData(Qt.UserRole, [index, (angle + 90) % 360])
            pm = item.icon().pixmap(self.iconSize()).transformed(QTransform().rotate(90))
            item.setIcon(QIcon(pm))

    def remove(self):
        for item in self.selectedItems():
            self.takeItem(self.row(item))

    def layout_spec(self):
        return [tuple(self.item(i).data(Qt.UserRole)) for i in range(self.count())]


class ToolPanel(QWidget):
    def __init__(self, ctx, op_id, on_back=None):
        super().__init__()
        self.ctx, self.op = ctx, OPS[op_id]
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(32, 24, 32, 32)
        box.setSpacing(16)
        head = []
        if on_back:
            head.append(button(tr("Back"), "arrow-left" if body.layoutDirection() == Qt.LeftToRight
                               and not ctx.settings.get("language") == "ar" else "arrow-right", slot=on_back))
        fav = button("", "star", tip=tr("Favorite"))
        fav.setCheckable(True)
        fav.setChecked(op_id in ctx.settings.get("favorites"))
        fav.toggled.connect(self._favorite)
        head += [label(tr(self.op.label), "h2"), None, fav]
        box.addLayout(row(*head))
        box.addWidget(label(tr(self.op.description), "muted", wrap=True))

        files = Card(tr("Files"))
        self.files = files.add(FileList(self.op.accepts, self.op.multi or self.op.id in BATCHABLE))
        box.addWidget(files)

        options = Card(tr("Options"))
        self.form = options.add(ParamForm(self.op.params))
        self.organizer = None
        if op_id == "organize":
            self.organizer = options.add(Organizer())
            options.add(row(button(tr("Load pages"), "refresh-cw", slot=self._load),
                            button(tr("Rotate"), "rotate-cw", slot=self.organizer.rotate),
                            button(tr("Delete"), "trash-2", slot=self.organizer.remove), None))
            self.files.changed.connect(self._load)
        options.add(label(tr("Output folder"), "muted"))
        self.outdir = options.add(PathField(ctx.settings.output_dir(), folder=True))
        box.addWidget(options)

        self.run = button(tr("Run"), "play", primary=True, slot=self.start)
        box.addLayout(row(self.run, None))
        self.panel = JobPanel(ctx)
        box.addWidget(self.panel)
        box.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(body))

    def _favorite(self, on):
        favs = [f for f in self.ctx.settings.get("favorites") if f != self.op.id]
        self.ctx.settings.set("favorites", favs + ([self.op.id] if on else []))

    def _load(self):
        if self.files.files():
            try:
                self.organizer.load(self.files.files()[0], self.form.values().get("password", ""))
            except UserError as exc:
                warn(self, str(exc))

    def start(self):
        files = self.files.files()
        if not files:
            warn(self, "Add at least one file")
            return
        if self.panel.busy():
            return
        params = self.ctx.engine_params(self.form.values())
        if self.organizer is not None:
            params["layout"] = self.organizer.layout_spec()
        outdir = self.outdir.value() or self.ctx.settings.output_dir()
        try:
            if len(files) > 1 and not self.op.multi:
                from app.utils.workers import Job
                steps = [{"op": self.op.id, "params": params}]
                job = Job("app.automation.batch_processor:batch_job",
                          dict(steps=steps, files=files, outdir=outdir))
                self.panel.start(job, self.op.label, files, self._batch_done)
            else:
                self.panel.start(operation_job(self.op.id, files, params, outdir), self.op.label, files)
        except OSError:
            warn(self, "The output folder cannot be used")

    def _batch_done(self, results, notes, text):
        from pathlib import Path
        lines = [f"{Path(r['source']).name}: {Path(r['output']).name if r['output'] else tr_error(r['error'])}" for r in results]
        self.panel.text.setPlainText("\n".join(lines))
        self.panel.text.show()
        for r in results:
            if r["output"]:
                item = QListWidgetItem(Path(r["output"]).name)
                item.setData(Qt.UserRole, r["output"])
                self.panel.outputs.addItem(item)
        if self.panel.outputs.count():
            self.panel.outputs.show()
            self.panel.folder.show()


BATCHABLE = {"rotate", "crop", "compress", "optimize_images", "reduce", "metadata", "watermark",
             "page_numbers", "protect"}


class ToolsPage(QWidget):
    def __init__(self, ctx, groups, intro=""):
        super().__init__()
        self.ctx = ctx
        self.stack = QStackedWidget()
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(32, 32, 32, 32)
        box.setSpacing(16)
        if intro:
            box.addWidget(label(tr(intro), "muted", wrap=True))
        for group in groups:
            box.addWidget(label(tr(GROUPS[group]), "h2"))
            grid = QGridLayout()
            grid.setSpacing(16)
            ops = [o for o in OPS.values() if o.group == group]
            for i, op in enumerate(ops):
                grid.addWidget(tool_card(op, self.open_tool), i // 4, i % 4)
            for c in range(4):
                grid.setColumnStretch(c, 1)
            box.addLayout(grid)
        box.addStretch(1)
        self.stack.addWidget(scrollable(body))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.stack)

    def open_tool(self, op_id, files=()):
        while self.stack.count() > 1:
            w = self.stack.widget(1)
            if w.panel.busy() and w.op.id == op_id:
                self.stack.setCurrentIndex(1)
                return w
            self.stack.removeWidget(w)
            w.deleteLater()
        panel = ToolPanel(self.ctx, op_id, on_back=lambda: self.stack.setCurrentIndex(0))
        panel.files.add(list(files))
        self.stack.addWidget(panel)
        self.stack.setCurrentIndex(1)
        return panel
