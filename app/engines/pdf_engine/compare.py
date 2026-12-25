"""Offline text comparison of two PDFs with highlighted copies and an HTML report."""
import difflib
import html
from pathlib import Path

from app.utils.file_utils import unique_path
from app.utils.validators import UserError
from .common import open_pdf, save_pdf


def _words(doc):
    return [(n, w[:4], w[4]) for n, page in enumerate(doc) for w in page.get_text("words", sort=True)]


def compare(files, p, outdir, ctx):
    if len(files) != 2:
        raise UserError("Select exactly two PDF files: original first, revised second")
    a, b = (open_pdf(f, p.get("password", "")) for f in files)
    wa, wb = _words(a), _words(b)
    if not wa and not wb:
        raise UserError("Neither file has a text layer. Run OCR first")
    ctx.progress(0.2)
    sm = difflib.SequenceMatcher(None, [w[2] for w in wa], [w[2] for w in wb], autojunk=False)
    rows, counts = [], {"replace": 0, "delete": 0, "insert": 0}
    marks = {id(a): [], id(b): []}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        counts[tag] += 1
        marks[id(a)] += [(w[0], w[1], (1, .6, .6)) for w in wa[i1:i2]]
        marks[id(b)] += [(w[0], w[1], (.6, 1, .6)) for w in wb[j1:j2]]
        page = (wb[j1][0] if j1 < len(wb) else wa[min(i1, len(wa) - 1)][0]) + 1
        rows.append(f"<tr><td>{page}</td><td>{tag}</td><td dir='auto' class='d'>"
                    f"{html.escape(' '.join(w[2] for w in wa[i1:i2]))}</td><td dir='auto' class='i'>"
                    f"{html.escape(' '.join(w[2] for w in wb[j1:j2]))}</td></tr>")
    for doc in (a, b):
        for n, box, color in marks[id(doc)]:
            page = doc[n]            # the page must outlive its annotation
            annot = page.add_highlight_annot(box)
            annot.set_colors(stroke=color)
            annot.update()
    ctx.progress(0.8)
    summary = (f"Changed blocks: {counts['replace']}, deleted: {counts['delete']}, "
               f"inserted: {counts['insert']}, similarity: {sm.ratio() * 100:.1f}%")
    report = unique_path(outdir, f"{Path(files[0]).stem}_vs_{Path(files[1]).stem}", ".html")
    Path(report).write_text(
        "<!doctype html><meta charset='utf-8'><title>Comparison</title><style>body{font-family:sans-serif}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:6px;vertical-align:top}"
        ".d{background:#fdecec}.i{background:#eaf8ee}</style>"
        f"<h1>Document comparison</h1><p>{html.escape(summary)}</p><p>Text only: layout, images and "
        "formatting changes are not detected.</p><table><tr><th>Page</th><th>Change</th><th>Original</th>"
        f"<th>Revised</th></tr>{''.join(rows)}</table>", encoding="utf-8")
    ctx.text(summary)
    return [report, save_pdf(a, outdir, files[0], "removed-marked"), save_pdf(b, outdir, files[1], "added-marked")]
