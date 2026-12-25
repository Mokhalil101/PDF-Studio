"""Overlay content and annotations. None of these rewrite existing page text."""
import pymupdf

from app.utils.validators import IMAGES, UserError, check_file, parse_pages
from .common import draw_text, open_pdf, save_pdf

POSITIONS = ["top-left", "top-center", "top-right", "center",
             "bottom-left", "bottom-center", "bottom-right"]


def place(page_rect, w, h, position, margin=36):
    W, H = page_rect.width, page_rect.height
    x = {"left": margin, "right": W - w - margin}.get(position.split("-")[-1], (W - w) / 2)
    y = margin if position.startswith("top") else H - h - margin if position.startswith("bottom") else (H - h) / 2
    return pymupdf.Rect(x, y, x + w, y + h)


def _each(files, p, outdir, ctx, tag, fn):
    doc = open_pdf(files[0], p.get("password", ""))
    pages = parse_pages(p.get("pages", ""), doc.page_count)
    for i, n in enumerate(pages):
        fn(doc, doc[n], i)
        ctx.progress((i + 1) / len(pages) * 0.9)
    return [save_pdf(doc, outdir, files[0], tag)]


def add_text(files, p, outdir, ctx):
    text = p.get("text", "").strip()
    if not text:
        raise UserError("Enter the text to add")
    size = float(p.get("size", 14))

    def fn(doc, page, i):
        w = page.rect.width - 72
        h = size * 2.0 * (text.count("\n") + 2)
        pos = p.get("position", "top-left")
        draw_text(page, place(page.rect, w, h, pos), text, size, p.get("color", "#000000"),
                  align={"left": "left", "right": "right"}.get(pos.split("-")[-1], "center"))
    return _each(files, p, outdir, ctx, "text", fn)


def add_image(files, p, outdir, ctx, tag="image"):
    img = p.get("image", "")
    if not img:
        raise UserError("Choose an image")
    check_file(img, IMAGES)
    pix = pymupdf.Pixmap(img)
    ratio = pix.height / pix.width
    width = float(p.get("width", 160))

    def fn(doc, page, i):
        r = place(page.rect, width, width * ratio, p.get("position", "bottom-right"))
        page.insert_image(r * page.derotation_matrix, filename=img, rotate=(-page.rotation) % 360)
    return _each(files, p, outdir, ctx, tag, fn)


def add_shape(files, p, outdir, ctx):
    kind = p.get("shape", "rectangle")
    color = pymupdf.utils.getColor("black")
    hexc = p.get("color", "#2457D6").lstrip("#")
    try:
        color = tuple(int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        raise UserError("Color must look like #2457D6") from None
    w, h = float(p.get("width", 160)), float(p.get("height", 80))

    def fn(doc, page, i):
        r = place(page.rect, w, h, p.get("position", "center")) * page.derotation_matrix
        if kind == "ellipse":
            page.draw_oval(r, color=color, width=2)
        elif kind == "line":
            page.draw_line(r.tl, r.br, color=color, width=2)
        else:
            page.draw_rect(r, color=color, width=2)
    return _each(files, p, outdir, ctx, "shape", fn)


def highlight(files, p, outdir, ctx):
    term = p.get("term", "").strip()
    if not term:
        raise UserError("Enter the text to highlight")
    hits = []

    def fn(doc, page, i):
        quads = page.search_for(term, quads=True)
        if quads:
            page.add_highlight_annot(quads).update()
            hits.extend(quads)
    doc_out = _each(files, p, outdir, ctx, "highlighted", fn)
    if not hits:
        import os
        os.remove(doc_out[0])
        raise UserError("The text was not found. Scanned pages need OCR first")
    ctx.note(f"{len(hits)} matches highlighted")
    return doc_out


def add_comment(files, p, outdir, ctx):
    text = p.get("text", "").strip()
    if not text:
        raise UserError("Enter the comment")

    def fn(doc, page, i):
        r = place(page.rect, 20, 20, p.get("position", "top-right"))
        annot = page.add_text_annot(r.tl * page.derotation_matrix, text)
        annot.set_info(title="PDF Studio")
        annot.update()
    return _each(files, p, outdir, ctx, "commented", fn)


def add_stamp(files, p, outdir, ctx):
    """Annotation: a boxed free-text note that other readers can move or delete."""
    text = p.get("text", "").strip()
    if not text:
        raise UserError("Enter the annotation text")

    def fn(doc, page, i):
        r = place(page.rect, 200, 50, p.get("position", "top-right"))
        page.add_freetext_annot(r * page.derotation_matrix, text, fontsize=12,
                                fill_color=(1, 0.97, 0.8), rotate=page.rotation).update()
    return _each(files, p, outdir, ctx, "annotated", fn)


def page_numbers(files, p, outdir, ctx):
    fmt = p.get("format", "{n}") or "{n}"
    start = int(p.get("start", 1))
    total = [0]

    def fn(doc, page, i):
        total[0] = total[0] or len(parse_pages(p.get("pages", ""), doc.page_count)) + start - 1
        label = fmt.replace("{n}", str(start + i)).replace("{total}", str(total[0]))
        r = place(page.rect, 200, 24, p.get("position", "bottom-center"), 20)
        side = p.get("position", "bottom-center").split("-")[-1]
        draw_text(page, r, label, 11, "#333333", align=side if side != "center" else "center")
    return _each(files, p, outdir, ctx, "numbered", fn)


def watermark(files, p, outdir, ctx):
    text = p.get("text", "").strip()
    if not text:
        raise UserError("Enter the watermark text")
    opacity = min(1.0, max(0.03, float(p.get("opacity", 20)) / 100))

    def fn(doc, page, i):
        W, H = page.rect.width, page.rect.height
        size = max(18, min(96, W * 1.3 / max(len(text), 6)))
        r = pymupdf.Rect(W * .08, H / 2 - size, W * .92, H / 2 + size)
        draw_text(page, r, text, size, p.get("color", "#808080"), "center", opacity)
    return _each(files, p, outdir, ctx, "watermarked", fn)
