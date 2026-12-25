"""PDF reader and editor with lazy page rendering."""
from collections import OrderedDict
from pathlib import Path

import pymupdf
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QRubberBand, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from app.core.language_manager import tr
from app.services.document_service import DocumentSession
from app.utils.validators import IMAGES, UserError
from app.ui.components.widgets import button, confirm, file_filter, label, row, warn

MODES = [("select", "text-cursor", "Select text"), ("highlight", "highlighter", "Highlight"),
         ("underline", "underline", "Underline"), ("note", "message-square", "Add comment"),
         ("annot", "pencil", "Edit annotation"), ("text", "type", "Add text (overlay)"),
         ("replace", "replace", "Replace text (remove and overlay)"), ("rect", "square", "Rectangle"),
         ("ellipse", "circle", "Ellipse"), ("image", "image-plus", "Image or visual signature"),
         ("redact", "square-slash", "Redact permanently")]


def pixmap(page, scale, ratio=1.0):
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale * ratio, scale * ratio), alpha=False)
    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
    img.setDevicePixelRatio(ratio)
    return QPixmap.fromImage(img)


class PageView(QLabel):
    area = Signal(int, object)      # page, (x0, y0, x1, y1) in page points
    point = Signal(int, object)

    def __init__(self, number):
        super().__init__()
        self.number, self.scale, self.hits = number, 1.0, []
        self.band = QRubberBand(QRubberBand.Rectangle, self)
        self.origin = None
        self.setStyleSheet("background: white; border: 1px solid #C9D1DF;")

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hits:
            p = QPainter(self)
            for r in self.hits:
                p.fillRect(QRect(int(r.x0 * self.scale), int(r.y0 * self.scale),
                                 int(r.width * self.scale), int(r.height * self.scale)), QColor(255, 196, 0, 90))

    def mousePressEvent(self, e):
        self.origin = e.position().toPoint()
        self.band.setGeometry(QRect(self.origin, QSize()))
        self.band.show()

    def mouseMoveEvent(self, e):
        if self.origin is not None:
            self.band.setGeometry(QRect(self.origin, e.position().toPoint()).normalized())

    def mouseReleaseEvent(self, e):
        if self.origin is None:
            return
        r = QRect(self.origin, e.position().toPoint()).normalized()
        self.origin = None
        self.band.hide()
        s = self.scale
        if r.width() < 4 and r.height() < 4:
            self.point.emit(self.number, (r.x() / s, r.y() / s))
        else:
            self.area.emit(self.number, (r.left() / s, r.top() / s, r.right() / s, r.bottom() / s))


class EditorPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.session = None
        self.views, self.cache = [], OrderedDict()
        self.zoom, self.fit, self.mode = 1.0, "width", "select"
        self.hits, self.hit_index = [], -1

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        self.page_box = QSpinBox()
        self.page_box.setMinimum(1)
        self.page_box.setButtonSymbols(QSpinBox.NoButtons)
        self.page_box.setFixedWidth(64)
        self.page_box.setKeyboardTracking(False)
        self.page_box.valueChanged.connect(lambda v: self.go(v - 1))
        self.page_total = label("/ 0")
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(tr("Search in document"))
        self.search_box.setMaximumWidth(220)
        self.search_box.returnPressed.connect(self.search)
        self.search_info = label("", "muted")
        root.addLayout(row(
            button(tr("Open"), "folder-open", slot=self.browse), button(tr("Save a copy"), "save", primary=True, slot=self.save_copy),
            button("", "save-all", slot=self.save_as, tip=tr("Save as")),
            button("", "undo-2", slot=self.undo, tip=tr("Undo")), button("", "redo-2", slot=self.redo, tip=tr("Redo")),
            None, button("", "chevron-up", slot=lambda: self.go(self.current() - 1), tip=tr("Previous page")),
            self.page_box, self.page_total,
            button("", "chevron-down", slot=lambda: self.go(self.current() + 1), tip=tr("Next page")),
            button("", "zoom-out", slot=lambda: self.set_zoom(self.zoom / 1.2), tip=tr("Zoom out")),
            button("", "zoom-in", slot=lambda: self.set_zoom(self.zoom * 1.2), tip=tr("Zoom in")),
            button("", "move-horizontal", slot=lambda: self.set_fit("width"), tip=tr("Fit width")),
            button("", "maximize", slot=lambda: self.set_fit("page"), tip=tr("Fit page")),
            None, self.search_box, self.search_info))
        group = QButtonGroup(self)
        tools = []
        for mode, ic, tip in MODES:
            b = button("", ic, tip=tr(tip))
            b.setCheckable(True)
            b.setChecked(mode == "select")
            b.clicked.connect(lambda _=False, m=mode: setattr(self, "mode", m))
            group.addButton(b)
            tools.append(b)
        self.info = label(tr("Open a PDF to start reading"), "muted")
        root.addLayout(row(*tools, None, self.info))

        self.thumbs = QListWidget()
        self.thumbs.setFixedWidth(150)
        self.thumbs.setIconSize(QSize(96, 124))
        self.thumbs.currentRowChanged.connect(lambda i: self.go(i) if i >= 0 else None)
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda _: self.timer.start())
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setLayoutDirection(Qt.LeftToRight)     # page coordinates are never mirrored
        self.canvas = QWidget()
        self.canvas.setObjectName("scrollBody")
        self.pages_box = QVBoxLayout(self.canvas)
        self.pages_box.setSpacing(12)
        self.pages_box.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.scroll.setWidget(self.canvas)
        self.scroll.verticalScrollBar().valueChanged.connect(self._scrolled)
        root.addLayout(row(self.thumbs, self.scroll, spacing=12), 1)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.render_visible)
        for keys, fn in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo),
                         (QKeySequence.Save, self.save_copy), (QKeySequence.Find, self.search_box.setFocus)):
            QShortcut(keys, self, activated=fn, context=Qt.WidgetWithChildrenShortcut)
        if ctx.state.get("session"):
            self.session = ctx.state["session"]
            self.rebuild()

    # --- document ---
    def browse(self):
        path = QFileDialog.getOpenFileName(self, tr("Open"), "", file_filter((".pdf",)))[0]
        if path:
            self.open(path)

    def open(self, path):
        if not self.may_discard():
            return
        password = ""
        while True:
            try:
                session = DocumentSession(path, password)
                break
            except UserError as exc:
                if "Password" not in str(exc):
                    warn(self, str(exc))
                    return
                password, ok = QInputDialog.getText(self, "PDF Studio", tr("Document password"), QLineEdit.Password)
                if not ok:
                    return
        self.session = self.ctx.state["session"] = session
        self.ctx.library.touch(path)
        self.rebuild()

    def may_discard(self):
        return not (self.session and self.session.dirty) or confirm(self, tr("Discard unsaved changes?"))

    def rebuild(self):
        """Create placeholders for every page; pixels are drawn only when visible."""
        keep = self.current()
        for v in self.views:
            v.hide()
            self.pages_box.removeWidget(v)
            v.deleteLater()
        self.views, self.cache = [], OrderedDict()
        self.hits, self.hit_index = [], -1
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        doc = self.session.doc
        for i in range(doc.page_count):
            v = PageView(i)
            v.area.connect(self.on_area)
            v.point.connect(self.on_point)
            self.pages_box.addWidget(v, 0, Qt.AlignHCenter)
            self.views.append(v)
            item = QListWidgetItem(str(i + 1))
            item.setSizeHint(QSize(120, 140))
            self.thumbs.addItem(item)
        self.thumbs.blockSignals(False)
        self.page_box.setMaximum(doc.page_count)
        self.page_total.setText(f"/ {doc.page_count}")
        self.info.setText(Path(self.session.path).name + (" *" if self.session.dirty else ""))
        self.layout_pages()
        QTimer.singleShot(0, lambda: self.go(min(keep, doc.page_count - 1)))

    def scale_for(self, i):
        rect = self.session.doc[i].rect
        vp = self.scroll.viewport().size()
        if self.fit == "width":
            return max(.1, (vp.width() - 40) / rect.width)
        if self.fit == "page":
            return max(.1, min((vp.width() - 40) / rect.width, (vp.height() - 24) / rect.height))
        return self.zoom

    def layout_pages(self):
        if not self.session:
            return
        self.cache.clear()
        for i, v in enumerate(self.views):
            v.scale = self.scale_for(i)
            r = self.session.doc[i].rect
            v.clear()
            v.setFixedSize(int(r.width * v.scale), int(r.height * v.scale))
        if self.views:
            self.zoom = self.views[0].scale
        self.timer.start()

    def render_visible(self):
        if not self.session:
            return
        self.pages_box.activate()
        self.canvas.adjustSize()
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        for v in self.views:
            if v.y() + v.height() >= top - 200 and v.y() <= bottom + 200:
                if v.number not in self.cache:
                    self.cache[v.number] = pixmap(self.session.doc[v.number], v.scale, self.devicePixelRatioF())
                    v.setPixmap(self.cache[v.number])
                self.cache.move_to_end(v.number)
        while len(self.cache) > 12:
            n, _ = self.cache.popitem(last=False)
            self.views[n].clear()
        for i in range(self.thumbs.count()):
            item = self.thumbs.item(i)
            if item.icon().isNull() and self.thumbs.visualItemRect(item).intersects(self.thumbs.viewport().rect()):
                page = self.session.doc[i]
                item.setIcon(QIcon(pixmap(page, 124 / max(page.rect.height, page.rect.width))))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.session and self.fit:
            self.layout_pages()

    def showEvent(self, e):
        super().showEvent(e)
        if self.session:
            QTimer.singleShot(0, self.layout_pages)

    # --- navigation ---
    def current(self):
        top = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() // 3
        for v in self.views:
            if v.y() + v.height() >= top:
                return v.number
        return 0

    def go(self, i):
        if self.views and 0 <= i < len(self.views):
            self.scroll.verticalScrollBar().setValue(self.views[i].y() - 8)
            self.timer.start()

    def _scrolled(self):
        self.timer.start()
        i = self.current()
        for w, value in ((self.page_box, i + 1), ):
            w.blockSignals(True)
            w.setValue(value)
            w.blockSignals(False)
        self.thumbs.blockSignals(True)
        self.thumbs.setCurrentRow(i)
        self.thumbs.blockSignals(False)

    def set_zoom(self, z):
        self.fit, self.zoom = "", min(6.0, max(.2, z))
        self.layout_pages()

    def set_fit(self, fit):
        self.fit = fit
        self.layout_pages()

    def search(self):
        term = self.search_box.text().strip()
        if not self.session or not term:
            return
        if getattr(self, "_term", None) != term or not self.hits:
            self._term, self.hits, self.hit_index = term, [], -1
            for i, page in enumerate(self.session.doc):
                found = page.search_for(term)
                self.views[i].hits = [r * page.rotation_matrix for r in found]
                self.views[i].update()
                self.hits += [(i, r) for r in self.views[i].hits]
        if not self.hits:
            self.search_info.setText(tr("No matches"))
            return
        self.hit_index = (self.hit_index + 1) % len(self.hits)
        page, rect = self.hits[self.hit_index]
        self.scroll.verticalScrollBar().setValue(int(self.views[page].y() + rect.y0 * self.views[page].scale - 100))
        self.search_info.setText(f"{self.hit_index + 1} / {len(self.hits)}")

    # --- editing ---
    def _edit(self, fn):
        try:
            fn()
        except UserError as exc:
            warn(self, str(exc))
            return
        except Exception as exc:
            warn(self, f"Processing failed: {type(exc).__name__}")
            return
        self.rebuild()

    def on_area(self, n, rect):
        s, m = self.session, self.mode
        if m == "select":
            text = s.text_in(n, rect)
            if text:
                QGuiApplication.clipboard().setText(text)
                self.ctx.state["selection"] = text
                self.info.setText(tr("Selected text copied"))
            return
        if m in ("highlight", "underline"):
            self._edit(lambda: s.mark(n, rect, m))
        elif m in ("text", "replace"):
            initial = s.text_in(n, rect) if m == "replace" else ""
            text, ok = QInputDialog.getMultiLineText(self, "PDF Studio", tr(
                "New text (the old text is removed and new text is overlaid)" if m == "replace"
                else "Text to overlay"), initial)
            if ok and (text or m == "replace"):
                size = max(8, min(28, (rect[3] - rect[1]) * .7)) if m == "replace" else 14
                self._edit(lambda: (s.replace_text if m == "replace" else s.add_text)(n, rect, text, size))
        elif m in ("rect", "ellipse"):
            self._edit(lambda: s.add_shape(n, rect, m))
        elif m == "image":
            path = QFileDialog.getOpenFileName(self, tr("Choose file"), "", file_filter(IMAGES))[0]
            if path:
                self._edit(lambda: s.add_image(n, rect, path))
        elif m == "redact" and confirm(self, tr("Permanently remove everything in this area? Use Save a copy to keep the original.")):
            self._edit(lambda: s.redact(n, rect))

    def on_point(self, n, point):
        s = self.session
        if self.mode == "note":
            text, ok = QInputDialog.getMultiLineText(self, "PDF Studio", tr("Comment"))
            if ok and text:
                self._edit(lambda: s.add_note(n, point, text))
        elif self.mode == "annot":
            found = s.annotation_at(n, point)
            if not found:
                return
            xref, kind, content = found
            text, ok = QInputDialog.getMultiLineText(
                self, "PDF Studio", f"{kind}: " + tr("edit the text, or clear it to delete the annotation"), content)
            if ok:
                self._edit(lambda: s.edit_annotation(n, xref, text) if text else s.delete_annotation(n, xref))

    def undo(self):
        if self.session:
            self.session.undo()
            self.rebuild()

    def redo(self):
        if self.session:
            self.session.redo()
            self.rebuild()

    def save_copy(self):
        if not self.session:
            return
        try:
            out = self.session.save_copy(self.ctx.settings.output_dir())
        except Exception as exc:
            warn(self, f"Processing failed: {type(exc).__name__}")
            return
        self.ctx.history.record("Save edited copy", [self.session.path], [out], "success", 0)
        self.ctx.jobs.notify(f"{tr('Saved')}: {Path(out).name}")
        self.info.setText(f"{tr('Saved')}: {out}")

    def save_as(self):
        if not self.session:
            return
        # the system dialog itself asks before replacing an existing file
        target = QFileDialog.getSaveFileName(self, tr("Save as"), self.session.path, file_filter((".pdf",)))[0]
        if not target:
            return
        try:
            self.session.save_as(target, overwrite=True)
        except Exception as exc:
            warn(self, f"Processing failed: {type(exc).__name__}")
            return
        self.ctx.history.record("Save edited copy", [self.session.path], [target], "success", 0)
        self.info.setText(f"{tr('Saved')}: {target}")
