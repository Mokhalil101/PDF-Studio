"""Document conversion. PDF-to-Office output is a reconstruction, not a perfect copy."""
import io
import shutil
import tempfile
from pathlib import Path

import pymupdf

from app.engines.pdf_engine.common import is_rtl, open_pdf, save_pdf
from app.utils.file_utils import find_tool, run_hidden, unique_path
from app.utils.validators import HTML, IMAGES, SHEET, SLIDES, WORD, UserError, check_file, parse_pages
from config.settings import RESOURCES


def clean_xml(text: str) -> str:
    return "".join(c for c in text if c in "\t\n" or ord(c) >= 32)


def add_paragraph(doc, text, size=None, bold=False):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.shared import Pt
    para = doc.add_paragraph()
    run = para.add_run(clean_xml(text))
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    if is_rtl(text):
        para._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        run._r.get_or_add_rPr().append(OxmlElement("w:rtl"))
        para.alignment = WD_ALIGN_PARAGRAPH.LEFT   # "left" means start in a bidi paragraph
    return para


def _page_items(page):
    """Tables, text blocks and images of a page in reading order."""
    tables = list(page.find_tables().tables)
    boxes = [pymupdf.Rect(t.bbox) for t in tables]
    items = [(b.y0, b.x0, "table", t.extract()) for t, b in zip(tables, boxes)]
    for block in page.get_text("dict", sort=True)["blocks"]:
        r = pymupdf.Rect(block["bbox"])
        if any(r.intersects(b) and (r & b).get_area() > r.get_area() * .5 for b in boxes):
            continue
        if block["type"] == 1:
            items.append((r.y0, r.x0, "image", (block["image"], r.width)))
        else:
            spans = [s for line in block["lines"] for s in line["spans"]]
            text = " ".join("".join(s["text"] for s in line["spans"]).strip() for line in block["lines"]).strip()
            if text:
                size = max(s["size"] for s in spans)
                items.append((r.y0, r.x0, "text", (text, size, all(s["flags"] & 16 for s in spans))))
    return sorted(items, key=lambda i: (round(i[0]), i[1]))


def _scanned_warning(doc, ctx):
    if not any(page.get_text().strip() for page in doc):
        ctx.note("No text layer found (scanned document). Run OCR first for editable text")


def pdf_to_docx(files, p, outdir, ctx):
    import docx
    from docx.shared import Pt
    src = open_pdf(files[0], p.get("password", ""))
    _scanned_warning(src, ctx)
    out = docx.Document()
    sec = out.sections[0]
    r = src[0].rect
    sec.page_width, sec.page_height = Pt(r.width), Pt(r.height)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Pt(48)
    for n, page in enumerate(src):
        if n:
            out.add_page_break()
        for _, _, kind, data in _page_items(page):
            if kind == "text":
                add_paragraph(out, data[0], min(max(data[1], 7), 36), data[2])
            elif kind == "image":
                try:
                    from PIL import Image
                    buf = io.BytesIO()
                    Image.open(io.BytesIO(data[0])).convert("RGB").save(buf, "PNG")
                    out.add_picture(buf, width=Pt(min(data[1], r.width - 96)))
                except Exception:
                    ctx.note("An image in an unsupported format was skipped")
            elif data and data[0]:
                table = out.add_table(rows=len(data), cols=len(data[0]), style="Table Grid")
                for i, row in enumerate(data):
                    for j, cell in enumerate(row):
                        table.cell(i, j).text = clean_xml(cell or "")
        ctx.progress((n + 1) / src.page_count)
    target = unique_path(outdir, Path(files[0]).stem, ".docx")
    out.save(target)
    ctx.note("Text, tables and images are reflowed; complex layouts will differ from the PDF")
    return [target]


def _number(value):
    s = (value or "").strip()
    try:
        plain = s.replace(",", "")
        if plain.lstrip("-").startswith("0") and not plain.lstrip("-").startswith("0.") and len(plain) > 1:
            return s        # keep leading zeros (IDs, phone numbers)
        if len(plain) > 15:
            return s
        return float(plain) if "." in plain else int(plain)
    except ValueError:
        return s


def pdf_to_xlsx(files, p, outdir, ctx):
    import openpyxl
    src = open_pdf(files[0], p.get("password", ""))
    _scanned_warning(src, ctx)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    count = 0
    for n, page in enumerate(src):
        for t, table in enumerate(page.find_tables().tables):
            ws = wb.create_sheet(f"P{n + 1} T{t + 1}")
            for row in table.extract():
                ws.append([_number(clean_xml(c or "")) for c in row])
            for row in ws.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        cell.data_type = "s"       # never create formulas from PDF text
            count += 1
        ctx.progress((n + 1) / src.page_count)
    if not count:
        ws = wb.create_sheet("Text")
        for page in src:
            for line in page.get_text(sort=True).splitlines():
                if line.strip():
                    ws.append([clean_xml(line)])
                    ws.cell(ws.max_row, 1).data_type = "s"
        ctx.note("No ruled tables detected; page text was written one line per row")
    else:
        ctx.note(f"{count} tables exported")
    target = unique_path(outdir, Path(files[0]).stem, ".xlsx")
    wb.save(target)
    return [target]


def pdf_to_pptx(files, p, outdir, ctx):
    from pptx import Presentation
    from pptx.util import Pt
    src = open_pdf(files[0], p.get("password", ""))
    prs = Presentation()
    first = src[0].rect
    prs.slide_width, prs.slide_height = Pt(first.width), Pt(first.height)
    editable = p.get("mode") == "text"
    for n, page in enumerate(src):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        s = min(first.width / page.rect.width, first.height / page.rect.height)
        if editable:
            for block in page.get_text("blocks", sort=True):
                if block[6] == 0 and block[4].strip():
                    x0, y0, x1, y1 = (v * s for v in block[:4])
                    tf = slide.shapes.add_textbox(Pt(x0), Pt(y0), Pt(x1 - x0 + 8), Pt(y1 - y0 + 4)).text_frame
                    tf.word_wrap = True
                    tf.text = clean_xml(block[4].strip())
                    tf.paragraphs[0].font.size = Pt(max(8, min(32, (y1 - y0) / max(1, block[4].count("\n")) * .7)))
        else:
            pix = page.get_pixmap(dpi=150, alpha=False)
            slide.shapes.add_picture(io.BytesIO(pix.tobytes("png")), 0, 0,
                                     Pt(page.rect.width * s), Pt(page.rect.height * s))
        ctx.progress((n + 1) / src.page_count)
    target = unique_path(outdir, Path(files[0]).stem, ".pptx")
    prs.save(target)
    ctx.note("Editable text mode keeps text only" if editable
             else "Each slide is a picture of the page; text is not editable")
    return [target]


def _to_images(files, p, outdir, ctx, ext):
    src = open_pdf(files[0], p.get("password", ""))
    dpi = min(600, max(36, int(p.get("dpi", 150))))
    pages = parse_pages(p.get("pages", ""), src.page_count)
    outputs = []
    for i, n in enumerate(pages):
        pix = src[n].get_pixmap(dpi=dpi, alpha=False)
        target = unique_path(outdir, f"{Path(files[0]).stem}_page{n + 1}", ext)
        Path(target).write_bytes(pix.tobytes("jpg" if ext == ".jpg" else "png"))
        outputs.append(target)
        ctx.progress((i + 1) / len(pages))
    return outputs


def pdf_to_jpg(files, p, outdir, ctx):
    return _to_images(files, p, outdir, ctx, ".jpg")


def pdf_to_png(files, p, outdir, ctx):
    return _to_images(files, p, outdir, ctx, ".png")


def images_to_pdf(files, p, outdir, ctx):
    from PIL import Image, ImageOps
    out = pymupdf.open()
    a4 = p.get("page_size", "a4") == "a4"
    for i, f in enumerate(files):
        check_file(f, IMAGES)
        try:
            with Image.open(f) as im:
                for frame in range(getattr(im, "n_frames", 1)):
                    im.seek(frame)
                    rgb = ImageOps.exif_transpose(im).convert("RGB")
                    buf = io.BytesIO()
                    rgb.save(buf, "JPEG", quality=92)
                    w, h = rgb.width * 72 / 150, rgb.height * 72 / 150
                    if a4:
                        pw, ph = (842, 595) if w > h else (595, 842)
                        page = out.new_page(width=pw, height=ph)
                        page.insert_image(pymupdf.Rect(24, 24, pw - 24, ph - 24), stream=buf.getvalue())
                    else:
                        page = out.new_page(width=w, height=h)
                        page.insert_image(page.rect, stream=buf.getvalue())
        except (OSError, ValueError):
            raise UserError(f"The image could not be read: {Path(f).name}") from None
        ctx.progress((i + 1) / len(files))
    return [save_pdf(out, outdir, files[0], "")]


def office_to_pdf(files, p, outdir, ctx):
    src = check_file(files[0], WORD + SHEET + SLIDES)
    exe = find_tool("soffice", p.get("libreoffice_path", ""))
    if not exe:
        raise UserError("LibreOffice is not installed. Install it and set its path in Settings")
    with tempfile.TemporaryDirectory(prefix="pdfstudio-lo-") as tmp:
        # a private profile lets conversion work while LibreOffice is already open
        profile = (Path(tmp) / "profile").as_uri()
        source = Path(tmp) / ("input" + Path(src).suffix.lower())
        shutil.copy2(src, source)
        ctx.progress(0.2, "LibreOffice")
        r = run_hidden([exe, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf",
                        "--outdir", tmp, str(source)], timeout=600)
        produced = Path(tmp) / "input.pdf"
        if r.returncode or not produced.is_file():
            raise UserError("LibreOffice could not convert this file; it may be damaged or protected")
        with pymupdf.open(produced) as check:
            if not check.page_count:
                raise UserError("The converted file has no pages")
            ctx.note(f"{check.page_count} pages. Fonts missing on this computer are substituted")
        target = unique_path(outdir, Path(src).stem, ".pdf")
        shutil.move(str(produced), target)
    return [target]


def html_to_pdf(files, p, outdir, ctx):
    """Static HTML/CSS only. No JavaScript, and nothing is fetched from the network."""
    src = Path(check_file(files[0], HTML))
    markup = src.read_text(encoding="utf-8-sig", errors="replace")
    archive = pymupdf.Archive(str(src.parent))
    archive.add(str(RESOURCES / "fonts"))
    css = "@font-face {font-family: sans-serif; src: url(Inter-Regular.otf);}"
    story = pymupdf.Story(html=markup, user_css=css, archive=archive)
    target = unique_path(outdir, src.stem, ".pdf")
    page = pymupdf.paper_rect("a4")
    writer = pymupdf.DocumentWriter(target)
    more, pages = 1, 0
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(page + (48, 48, -48, -48))
        story.draw(device)
        writer.end_page()
        pages += 1
        if pages > 2000:
            raise UserError("The HTML produces too many pages")
    writer.close()
    ctx.note("Scripts, web fonts and advanced CSS layouts are not supported")
    return [target]
