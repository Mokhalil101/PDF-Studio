"""Merge, split and page-level operations."""
import pymupdf

from app.utils.validators import UserError, parse_pages
from .common import open_pdf, save_pdf


def merge(files, p, outdir, ctx):
    if len(files) < 2:
        raise UserError("Select at least two PDF files to merge")
    out = pymupdf.open()
    toc = []
    for i, f in enumerate(files):
        src = open_pdf(f, p.get("password", ""))
        start = out.page_count
        out.insert_pdf(src)
        from pathlib import Path
        toc.append([1, Path(f).stem, start + 1])
        toc.extend([[lvl + 1, title, page + start] for lvl, title, page in src.get_toc() if page > 0])
        src.close()
        ctx.progress((i + 1) / len(files))
    try:
        out.set_toc(toc)
    except ValueError:
        pass  # irregular source outlines are not worth failing the merge
    return [save_pdf(out, outdir, files[0], "merged")]


def split(files, p, outdir, ctx):
    doc = open_pdf(files[0], p.get("password", ""))
    if p.get("mode") == "ranges":
        groups = [parse_pages(g, doc.page_count, True) for g in p.get("ranges", "").split(";") if g.strip()]
        if not groups:
            raise UserError("Enter ranges separated by semicolons, for example 1-3;4-6")
    else:
        n = max(1, int(p.get("every", 1)))
        groups = [list(range(i, min(i + n, doc.page_count))) for i in range(0, doc.page_count, n)]
    outputs = []
    for i, pages in enumerate(groups):
        part = pymupdf.open()
        for n in pages:
            part.insert_pdf(doc, from_page=n, to_page=n)
        outputs.append(save_pdf(part, outdir, files[0], f"part{i + 1}"))
        ctx.progress((i + 1) / len(groups))
    return outputs


def _select(files, p, outdir, ctx, order, tag):
    doc = open_pdf(files[0], p.get("password", ""))
    pages = order(doc)
    if not pages:
        raise UserError("The result would have no pages")
    doc.select(pages)
    ctx.progress(0.8)
    return [save_pdf(doc, outdir, files[0], tag)]


def extract(files, p, outdir, ctx):
    return _select(files, p, outdir, ctx,
                   lambda d: parse_pages(p.get("pages", ""), d.page_count, True), "extracted")


def delete(files, p, outdir, ctx):
    def order(d):
        if not p.get("pages", "").strip():
            raise UserError("Enter the pages to delete")
        drop = set(parse_pages(p["pages"], d.page_count))
        return [i for i in range(d.page_count) if i not in drop]
    return _select(files, p, outdir, ctx, order, "deleted")


def reorder(files, p, outdir, ctx):
    def order(d):
        if not p.get("order", "").strip():
            raise UserError("Enter the new page order, for example 3,1,2")
        first = parse_pages(p["order"], d.page_count, True)
        return first + [i for i in range(d.page_count) if i not in set(first)]
    return _select(files, p, outdir, ctx, order, "reordered")


def duplicate(files, p, outdir, ctx):
    def order(d):
        chosen = set(parse_pages(p.get("pages", ""), d.page_count))
        copies = max(1, int(p.get("copies", 1)))
        out = []
        for i in range(d.page_count):
            out.extend([i] * (copies + 1 if i in chosen else 1))
        return out
    return _select(files, p, outdir, ctx, order, "duplicated")


def organize(files, p, outdir, ctx):
    """p['layout'] is a list of (page_index, extra_rotation) produced by the visual organizer."""
    doc = open_pdf(files[0], p.get("password", ""))
    layout = p.get("layout") or []
    if not layout:
        raise UserError("Arrange the pages first")
    doc.select([i for i, _ in layout])
    for page, (_, rot) in zip(doc, layout):
        if rot:
            page.set_rotation((page.rotation + rot) % 360)
    return [save_pdf(doc, outdir, files[0], "organized")]


def rotate(files, p, outdir, ctx):
    doc = open_pdf(files[0], p.get("password", ""))
    angle = int(p.get("angle", 90))
    if angle % 90:
        raise UserError("Rotation must be a multiple of 90 degrees")
    for n in parse_pages(p.get("pages", ""), doc.page_count):
        doc[n].set_rotation((doc[n].rotation + angle) % 360)
    return [save_pdf(doc, outdir, files[0], "rotated")]


def crop(files, p, outdir, ctx):
    doc = open_pdf(files[0], p.get("password", ""))
    l, t, r, b = (max(0.0, float(p.get(k, 0))) * 72 / 25.4 for k in ("left", "top", "right", "bottom"))
    for n in parse_pages(p.get("pages", ""), doc.page_count):
        page = doc[n]
        vis = page.rect
        new = pymupdf.Rect(l, t, vis.width - r, vis.height - b)
        if new.width < 10 or new.height < 10:
            raise UserError("Crop margins are larger than the page")
        box = new * page.derotation_matrix
        cb = page.cropbox
        box = pymupdf.Rect(box.x0 + cb.x0, box.y0 + cb.y0, box.x1 + cb.x0, box.y1 + cb.y0)
        page.set_cropbox(box & page.mediabox)
    return [save_pdf(doc, outdir, files[0], "cropped")]
