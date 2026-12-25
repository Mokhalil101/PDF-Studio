"""Shared PDF open/save helpers."""
import os
from pathlib import Path

import pymupdf

from app.utils.file_utils import unique_path
from app.utils.validators import PDF, UserError, check_file
from config.settings import RESOURCES

pymupdf.TOOLS.mupdf_display_errors(False)


def open_pdf(path: str, password: str = ""):
    check_file(path, PDF)
    try:
        doc = pymupdf.open(path)
    except Exception:
        raise UserError(f"The file is damaged or not a PDF: {Path(path).name}") from None
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise UserError(f"Password required or incorrect: {Path(path).name}")
    if not doc.is_pdf or doc.page_count == 0:
        doc.close()
        raise UserError(f"The document has no readable pages: {Path(path).name}")
    return doc


def save_pdf(doc, outdir: str, src: str, tag: str, **kw) -> str:
    """Write to a new, non-existing file via a temporary name."""
    out = unique_path(outdir, f"{Path(src).stem}_{tag}" if tag else Path(src).stem, ".pdf")
    part = out + ".part"
    opts = {"garbage": 3, "deflate": True}
    opts.update(kw)
    try:
        doc.save(part, **opts)
        os.replace(part, out)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return out


def _font_css():
    return "".join(
        f"@font-face {{font-family: {fam}; src: url({name});}}"
        for fam, name in (("inter", "Inter-Regular.otf"), ("plex", "IBMPlexSansArabic-Regular.ttf")))


def is_rtl(text: str) -> bool:
    return any("\u0590" <= c <= "\u08ff" or "\ufb50" <= c <= "\ufefc" for c in text)


def draw_text(page, rect, text: str, size=12, color="#000000", align="", opacity=1.0, rotate=0):
    """Overlay shaped text (Arabic and Latin) inside a rectangle given in visual coordinates."""
    import html
    rtl = is_rtl(text)
    align = align or ("right" if rtl else "left")
    body = f'<div dir="{"rtl" if rtl else "ltr"}">{html.escape(text).replace(chr(10), "<br>")}</div>'
    css = _font_css() + (f"div {{font-family: {'plex' if rtl else 'inter'}; font-size: {size}px;"
                         f" color: {color}; text-align: {align};}}")
    rect = pymupdf.Rect(rect) * page.derotation_matrix
    page.insert_htmlbox(rect, body, css=css, archive=pymupdf.Archive(str(RESOURCES / "fonts")),
                        opacity=opacity, rotate=(page.rotation + rotate) % 360)
