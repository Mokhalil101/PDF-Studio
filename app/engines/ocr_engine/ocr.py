"""Local OCR through the Tesseract executable."""
import csv
import io
import os
import re
import tempfile
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from app.engines.image_engine.enhance import enhance
from app.engines.pdf_engine.common import open_pdf, save_pdf
from app.utils.file_utils import find_tool, run_hidden, unique_path
from app.utils.validators import IMAGES, PDF, UserError, check_file, parse_pages
from config.settings import RESOURCES

DPI = 300
BUNDLED = RESOURCES / "tessdata"


def data_args(lang: str) -> list:
    """Use the shipped language data when it covers everything requested."""
    wanted = lang.split("+") + ["osd"]
    if all((BUNDLED / f"{name}.traineddata").is_file() for name in wanted):
        return ["--tessdata-dir", str(BUNDLED)]
    return []


def tesseract_path(override=""):
    exe = find_tool("tesseract", override)
    if not exe:
        raise UserError("Tesseract OCR is not installed. Install it and set its path in Settings")
    return exe


def languages(override="") -> list:
    try:
        r = run_hidden([tesseract_path(override), "--list-langs"], timeout=30)
    except (UserError, OSError):
        return []
    out = (r.stdout + r.stderr).decode("utf-8", "replace").splitlines()
    found = {x.strip() for x in out if re.fullmatch(r"[a-z_]{3,}", x.strip())}
    found |= {f.stem for f in BUNDLED.glob("*.traineddata")}
    return sorted(found)


def _run(exe, args):
    r = run_hidden([exe, *args], timeout=600)
    if r.returncode:
        raise UserError("Tesseract failed: " + r.stderr.decode("utf-8", "replace")[-200:])
    return r


def _orientation(exe, png) -> int:
    """Clockwise degrees needed to make the page upright (0 if unsure)."""
    r = run_hidden([exe, png, "stdout", *data_args("osd"), "--psm", "0"], timeout=120)
    out = r.stdout.decode("utf-8", "replace")
    rot = re.search(r"Rotate: (\d+)", out)
    conf = re.search(r"Orientation confidence: ([\d.]+)", out)
    return int(rot.group(1)) if rot and conf and float(conf.group(1)) >= 2 else 0


def recognize(exe, img, lang, opts, work):
    """OCR one BGR image. Returns dict(text, confidence, image, geometry_changed, textpdf)."""
    png = str(Path(work) / "page.png")
    rot = 0
    if opts.get("orientation", True):
        cv2.imwrite(png, img)
        rot = _orientation(exe, png)
        if rot:
            img = cv2.rotate(img, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                                   270: cv2.ROTATE_90_COUNTERCLOCKWISE}[rot])
    gray, skew = enhance(img, opts.get("deskew", True), opts.get("denoise", False), opts.get("contrast", False))
    cv2.imwrite(png, gray)
    base = str(Path(work) / "out")
    _run(exe, [png, base, *data_args(lang), "-l", lang, "--dpi", str(DPI), "-c", "textonly_pdf=1",
               "-c", "tessedit_create_pdf=1", "-c", "tessedit_create_txt=1", "-c", "tessedit_create_tsv=1"])
    text = Path(base + ".txt").read_text(encoding="utf-8").strip()
    rows = csv.DictReader(io.StringIO(Path(base + ".tsv").read_text(encoding="utf-8")),
                          delimiter="\t", quoting=csv.QUOTE_NONE)
    confs = [float(r["conf"]) for r in rows if (r.get("text") or "").strip() and float(r["conf"]) >= 0]
    return {"text": text, "confidence": sum(confs) / len(confs) if confs else 0.0, "image": gray,
            "changed": bool(rot or skew), "textpdf": Path(base + ".pdf").read_bytes()}


def _pix_to_bgr(pix):
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def ocr(files, p, outdir, ctx):
    exe = tesseract_path(p.get("tesseract_path", ""))
    lang = p.get("language", "eng+ara")
    missing = set(lang.split("+")) - set(languages(exe))
    if missing:
        raise UserError(f"Missing Tesseract language data: {', '.join(sorted(missing))}")
    src = check_file(files[0], PDF + IMAGES)
    is_pdf = src.lower().endswith(".pdf")
    fmt = p.get("output", "searchable")
    doc = open_pdf(src, p.get("password", "")) if is_pdf else None
    if doc:
        pages = parse_pages(p.get("pages", ""), doc.page_count)
    else:
        data = np.fromfile(src, np.uint8)        # handles non-ASCII Windows paths
        still = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if still is None:
            raise UserError("The image could not be read")
        pages = [0]
    results, out = [], pymupdf.open()
    with tempfile.TemporaryDirectory(prefix="pdfstudio-ocr-") as work:
        for i, n in enumerate(pages):
            ctx.progress(i / len(pages), f"Page {n + 1}")
            img = _pix_to_bgr(doc[n].get_pixmap(dpi=DPI, colorspace=pymupdf.csRGB, alpha=False)) if doc else still
            res = recognize(exe, img, lang, p, work)
            results.append((n, res["text"], res["confidence"]))
            if fmt == "searchable":
                layer = pymupdf.open("pdf", res["textpdf"])
                had_text = bool(doc and doc[n].get_text().strip())
                if doc and (had_text or not res["changed"]):
                    out.insert_pdf(doc, from_page=n, to_page=n)
                    page = out[-1]
                    if not had_text:           # never add a duplicate text layer
                        page.show_pdf_page(page.rect * page.derotation_matrix, layer, 0,
                                           rotate=page.rotation)
                else:
                    r = layer[0].rect
                    page = out.new_page(width=r.width, height=r.height)
                    jpg = cv2.imencode(".jpg", res["image"], [cv2.IMWRITE_JPEG_QUALITY, 82])[1]
                    page.insert_image(page.rect, stream=jpg.tobytes())
                    page.show_pdf_page(page.rect, layer, 0)
    mean = sum(r[2] for r in results) / len(results)
    ctx.note(f"Average OCR confidence: {mean:.0f}%")
    text = "\n\n".join(f"--- Page {n + 1} (confidence {c:.0f}%) ---\n{t}" for n, t, c in results)
    ctx.text(text)
    stem = Path(src).stem
    if fmt == "searchable":
        return [save_pdf(out, outdir, src, "ocr")]
    if fmt == "docx":
        import docx
        from app.engines.conversion_engine.convert import add_paragraph
        d = docx.Document()
        for k, (_, t, _) in enumerate(results):
            if k:
                d.add_page_break()
            for line in t.splitlines():
                add_paragraph(d, line)
        target = unique_path(outdir, stem + "_ocr", ".docx")
        d.save(target)
        return [target]
    target = unique_path(outdir, stem + "_ocr", ".txt")
    Path(target).write_text(text, encoding="utf-8-sig" if os.name == "nt" else "utf-8")
    return [target]
