"""Visual workflow builder and batch runner."""
import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app.automation.workflow_models import TEMPLATES, Workflow
from app.core.language_manager import tr, tr_error
from app.engines.registry import OPS
from app.utils.file_utils import open_path
from app.utils.validators import IMAGES, PDF, UserError
from app.utils.workers import Job
from app.ui.components.widgets import (Card, FileList, JobPanel, ParamForm, PathField, button, confirm, label,
                                       row, scrollable, warn)


class AutomationPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.wf = Workflow("")
        body = QWidget()
        box = QHBoxLayout(body)
        box.setContentsMargins(32, 24, 32, 24)
        box.setSpacing(16)
        side = Card(tr("Workflows"))
        side.setFixedWidth(280)
        self.list = side.add(QListWidget())
        self.list.setMinimumHeight(360)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self.choose)
        side.add(button(tr("New workflow"), "plus", slot=self.new))
        side.add(button(tr("Duplicate"), "copy", slot=self.duplicate))
        side.add(button(tr("Delete"), "trash-2", slot=self.delete))
        side.box.addStretch(1)
        box.addWidget(side)

        main = QVBoxLayout()
        builder = Card(tr("Workflow"))
        self.name = builder.add(QLineEdit())
        self.name.setPlaceholderText(tr("Workflow name"))
        self.flow = QVBoxLayout()
        builder.add(self.flow)
        self.adder = QComboBox()
        for op in OPS.values():
            if op.chain:
                self.adder.addItem(tr(op.label), op.id)
        builder.add(row(self.adder, button(tr("Add step"), "plus", slot=self.add_step), None,
                        button(tr("Save workflow"), "save", primary=True, slot=self.save)))
        main.addWidget(builder)
        run = Card(tr("Batch processing"))
        self.files = run.add(FileList(PDF + IMAGES))
        run.add(label(tr("Output folder"), "muted"))
        self.outdir = run.add(PathField(ctx.settings.output_dir(), folder=True))
        run.add(row(button(tr("Run workflow"), "play", primary=True, slot=self.run), None))
        self.panel = run.add(JobPanel(ctx))
        self.results = run.add(QTableWidget(0, 2))
        self.results.setHorizontalHeaderLabels([tr("Source file"), tr("Result")])
        self.results.horizontalHeader().setStretchLastSection(True)
        self.results.setColumnWidth(0, 260)
        self.results.setMinimumHeight(160)
        self.results.cellDoubleClicked.connect(self.open_result)
        self.results.hide()
        main.addWidget(run)
        main.addStretch(1)
        box.addLayout(main, 1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(body))
        self.reload()
        self.draw()

    def reload(self):
        self.list.clear()
        for wf in self.ctx.workflows.all():
            self._item(wf.name, wf)
        for wf in TEMPLATES:
            self._item(f"{tr('Template')}: {tr(wf.name)}", wf)

    def _item(self, text, wf):
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, wf)
        self.list.addItem(item)

    def choose(self, item):
        source = item.data(Qt.UserRole)
        self.wf = Workflow(source.name if source.id else tr(source.name), copy.deepcopy(source.steps), source.id)
        self.draw()

    def new(self):
        self.wf = Workflow("")
        self.draw()

    def draw(self):
        self.name.setText(self.wf.name)
        while self.flow.count():
            w = self.flow.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.flow.addWidget(label(tr("Import Files"), "muted"))
        for i, step in enumerate(self.wf.steps):
            node = Card(margin=10)
            op = OPS[step["op"]]
            node.add(row(label(f"{i + 1}.  {tr(op.label)}", "h3"), None,
                         button("", "settings-2", slot=lambda i=i: self.configure(i), tip=tr("Configure")),
                         button("", "arrow-up", slot=lambda i=i: self.move(i, -1), tip=tr("Move up")),
                         button("", "arrow-down", slot=lambda i=i: self.move(i, 1), tip=tr("Move down")),
                         button("", "x", slot=lambda i=i: self.drop_step(i), tip=tr("Remove step"))))
            self.flow.addWidget(node)
        self.flow.addWidget(label(tr("Export") if self.wf.steps else tr("Add steps to build the workflow"), "muted"))

    def add_step(self):
        self.wf.name = self.name.text()
        self.wf.steps.append({"op": self.adder.currentData(), "params": {}})
        self.draw()
        if self.adder.currentData() in ("watermark", "protect", "add_text", "add_image", "highlight", "redact",
                                        "delete", "comment", "annotate"):
            self.configure(len(self.wf.steps) - 1)

    def configure(self, i):
        step = self.wf.steps[i]
        dlg = QDialog(self)
        dlg.setWindowTitle(tr(OPS[step["op"]].label))
        dlg.setMinimumWidth(420)
        lay = QVBoxLayout(dlg)
        form = ParamForm(OPS[step["op"]].params, step["params"])
        lay.addWidget(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() == QDialog.Accepted:
            step["params"] = form.values()

    def move(self, i, d):
        j = i + d
        if 0 <= j < len(self.wf.steps):
            self.wf.steps[i], self.wf.steps[j] = self.wf.steps[j], self.wf.steps[i]
            self.draw()

    def drop_step(self, i):
        del self.wf.steps[i]
        self.draw()

    def save(self):
        self.wf.name = self.name.text().strip()
        try:
            self.ctx.workflows.save(self.wf)
        except UserError as exc:
            return warn(self, str(exc))
        self.reload()
        self.ctx.jobs.notify(tr("Workflow saved. Passwords are never stored"))

    def duplicate(self):
        if self.wf.steps:
            self.wf.name = self.name.text().strip() or tr("Workflow")
            try:
                self.wf = self.ctx.workflows.duplicate(self.wf)
            except UserError as exc:
                return warn(self, str(exc))
            self.reload()
            self.draw()

    def delete(self):
        if self.wf.id and confirm(self, tr("Delete this workflow?")):
            self.ctx.workflows.delete(self.wf.id)
            self.new()
            self.reload()

    def run(self):
        self.wf.name = self.name.text().strip() or tr("Workflow")
        files = self.files.files()
        try:
            self.wf.validate()
        except UserError as exc:
            return warn(self, str(exc))
        if not files:
            return warn(self, "Add at least one file")
        if self.panel.busy():
            return
        steps = [{"op": s["op"], "params": self.ctx.engine_params(s["params"])} for s in self.wf.steps]
        self.results.hide()
        self.panel.start(Job("app.automation.batch_processor:batch_job", dict(
            steps=steps, files=files, outdir=self.outdir.value() or self.ctx.settings.output_dir())),
            "Workflow", files, self.show_results)

    def show_results(self, results, notes, text):
        self.results.setRowCount(len(results))
        for i, r in enumerate(results):
            self.results.setItem(i, 0, QTableWidgetItem(Path(r["source"]).name))
            item = QTableWidgetItem(Path(r["output"]).name if r["output"] else tr_error(r["error"]))
            item.setData(Qt.UserRole, r["output"])
            self.results.setItem(i, 1, item)
        self.results.show()

    def open_result(self, r, c):
        path = self.results.item(r, 1).data(Qt.UserRole)
        if path:
            open_path(str(Path(path).parent))
