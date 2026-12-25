"""Editable document session for the reader, with snapshot-based undo and redo."""
import os
from pathlib import Path

import pymupdf

from app.engines.pdf_engine.common import draw_text, open_pdf, save_pdf
from app.utils.validators import UserError

MAX_STEPS = 20
MAX_BYTES = 250 * 1024 * 1024


class DocumentSession:
    def __init__(self, path, password=""):
        self.path, self.password = path, password
        self.doc = open_pdf(path, password)
        self.undo_stack, self.redo_stack = [], []
        self.dirty = False

    def _snapshot(self):
        return self.doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE)

    def _restore(self, data):
        self.doc.close()
        self.doc = pymupdf.open("pdf", data)

    def apply(self, change):
        """Run change(doc) with undo support."""
        before = self._snapshot()
        try:
            change(self.doc)
        except Exception:
            self._restore(before)
            raise
        self.undo_stack.append(before)
        self.redo_stack.clear()
        while len(self.undo_stack) > MAX_STEPS or (len(self.undo_stack) > 1
                                                    and sum(map(len, self.undo_stack)) > MAX_BYTES):
            self.undo_stack.pop(0)
        self.dirty = True

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self._snapshot())
            self._restore(self.undo_stack.pop())
            self.dirty = True

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self._snapshot())
            self._restore(self.redo_stack.pop())
            self.dirty = True

    # --- edits (coordinates are visual page coordinates in points) ---
    def _raw(self, page, rect):
        return pymupdf.Rect(rect) * page.derotation_matrix

    def words_in(self, n, rect):
        page = self.doc[n]
        r = self._raw(page, rect)
        return [w for w in page.get_text("words", sort=True) if pymupdf.Rect(w[:4]).intersects(r)]

    def text_in(self, n, rect):
        lines = {}
        for w in self.words_in(n, rect):
            lines.setdefault((w[5], w[6]), []).append(w[4])
        return "\n".join(" ".join(v) for v in lines.values())

    def mark(self, n, rect, kind="highlight"):
        words = self.words_in(n, rect)
        if not words:
            raise UserError("No text in the selected area")

        def change(doc):
            page = doc[n]
            fn = page.add_underline_annot if kind == "underline" else page.add_highlight_annot
            fn([pymupdf.Rect(w[:4]) for w in words]).update()
        self.apply(change)

    def add_text(self, n, rect, text, size=14, color="#000000"):
        self.apply(lambda d: draw_text(d[n], rect, text, size, color))

    def add_note(self, n, point, text):
        def change(doc):
            page = doc[n]
            page.add_text_annot(pymupdf.Point(point) * page.derotation_matrix, text).update()
        self.apply(change)

    def add_shape(self, n, rect, kind="rect"):
        def change(doc):
            page = doc[n]
            r = self._raw(page, rect)
            annot = page.add_circle_annot(r) if kind == "ellipse" else page.add_rect_annot(r)
            annot.set_colors(stroke=(.14, .34, .84))
            annot.update()
        self.apply(change)

    def add_image(self, n, rect, image):
        def change(doc):
            page = doc[n]
            page.insert_image(self._raw(page, rect), filename=image, rotate=(-page.rotation) % 360)
        self.apply(change)

    def redact(self, n, rect):
        def change(doc):
            page = doc[n]
            r = self._raw(page, rect)
            for annot in list(page.annots() or []):
                if annot.rect.intersects(r):
                    page.delete_annot(annot)
            page.add_redact_annot(r, fill=(0, 0, 0))
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
        self.apply(change)

    def replace_text(self, n, rect, text, size=12):
        """Remove the text under rect and overlay new text. This is not native reflowing editing."""
        def change(doc):
            page = doc[n]
            page.add_redact_annot(self._raw(page, rect), fill=(1, 1, 1))
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
            if text:
                r = pymupdf.Rect(rect)
                draw_text(page, (r.x0, r.y0, r.x1 + 4, r.y1 + size * .6), text, size)
        self.apply(change)

    def annotation_at(self, n, point):
        page = self.doc[n]
        p = pymupdf.Point(point) * page.derotation_matrix
        for annot in page.annots() or []:
            if p in annot.rect:
                return annot.xref, annot.type[1], annot.info.get("content", "")
        return None

    def delete_annotation(self, n, xref):
        def change(doc):
            page = doc[n]
            page.delete_annot(page.load_annot(xref))
        self.apply(change)

    def edit_annotation(self, n, xref, content):
        def change(doc):
            page = doc[n]
            annot = page.load_annot(xref)
            annot.set_info(content=content)
            annot.update()
        self.apply(change)

    def save_copy(self, outdir):
        out = save_pdf(self.doc, outdir, self.path, "edited", garbage=4)
        self.dirty = False
        return out

    def save_as(self, target, overwrite=False):
        if os.path.exists(target) and not overwrite:
            raise UserError("The file already exists")
        part = str(target) + ".part"
        opts = dict(garbage=4, deflate=True)
        if self.password and Path(target) == Path(self.path):
            opts.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=self.password, owner_pw=self.password)
        self.doc.save(part, **opts)
        os.replace(part, target)
        self.dirty = False
