"""Declarative catalogue of file operations. The UI, batch processor and workflows all use it."""
import importlib
from dataclasses import dataclass, field

from app.utils.validators import HTML, IMAGES, PDF, SHEET, SLIDES, WORD


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    kind: str = "text"      # text multiline int float choice bool password file color
    default: object = ""
    options: tuple = ()     # ((value, label), ...)


@dataclass(frozen=True)
class Op:
    id: str
    label: str
    group: str
    func: str
    icon: str
    description: str
    accepts: tuple = PDF
    multi: bool = False             # consumes all files in one run
    chain: bool = False             # PDF in, one PDF out: usable in workflows
    params: tuple = field(default_factory=tuple)


def pages(label="Pages (blank = all, e.g. 1-3,7)"):
    return Param("pages", label)


def position(default):
    return Param("position", "Position", "choice", default, tuple(
        (v, v.replace("-", " ").capitalize()) for v in
        ("top-left", "top-center", "top-right", "center", "bottom-left", "bottom-center", "bottom-right")))


PW = Param("password", "Document password (if protected)", "password")
LEVEL = Param("level", "Compression level", "choice", "balanced",
              (("light", "Light"), ("balanced", "Balanced"), ("strong", "Strong")))
P = "app.engines.pdf_engine."
C = "app.engines.compression_engine.compress:"
V = "app.engines.conversion_engine.convert:"

_OPS = [
    Op("merge", "Merge PDF", "organize", P + "organize:merge", "combine", "Join files in the listed order", multi=True, params=(PW,)),
    Op("split", "Split PDF", "organize", P + "organize:split", "scissors", "Cut into several files", params=(
        Param("mode", "Split by", "choice", "every", (("every", "Every N pages"), ("ranges", "Custom ranges"))),
        Param("every", "Pages per file", "int", 1), Param("ranges", "Ranges (e.g. 1-3;4-6)"), PW)),
    Op("extract", "Extract Pages", "organize", P + "organize:extract", "file-output", "Copy pages into a new file", params=(pages("Pages to extract (e.g. 1-3,7)"), PW)),
    Op("delete", "Delete Pages", "organize", P + "organize:delete", "file-minus", "Remove pages from a copy", chain=True, params=(Param("pages", "Pages to delete"), PW)),
    Op("reorder", "Reorder Pages", "organize", P + "organize:reorder", "arrow-up-down", "Set a new page order", params=(Param("order", "New order (e.g. 3,1,2)"), PW)),
    Op("rotate", "Rotate Pages", "organize", P + "organize:rotate", "rotate-cw", "Turn pages", chain=True, params=(
        Param("angle", "Clockwise angle", "choice", 90, ((90, "90"), (180, "180"), (270, "270"))), pages(), PW)),
    Op("duplicate", "Duplicate Pages", "organize", P + "organize:duplicate", "copy", "Repeat selected pages", params=(pages(), Param("copies", "Extra copies", "int", 1), PW)),
    Op("crop", "Crop PDF", "organize", P + "organize:crop", "crop", "Trim margins (millimetres)", chain=True, params=(
        Param("left", "Left (mm)", "float", 10), Param("top", "Top (mm)", "float", 10),
        Param("right", "Right (mm)", "float", 10), Param("bottom", "Bottom (mm)", "float", 10), pages(), PW)),
    Op("organize", "Organize PDF", "organize", P + "organize:organize", "layout-grid", "Drag page thumbnails to arrange", params=(PW,)),
    Op("compress", "Compress PDF", "optimize", C + "compress", "file-archive", "Resample images and clean up", chain=True, params=(LEVEL, PW)),
    Op("optimize_images", "Optimize Images", "optimize", C + "optimize_images", "image-down", "Resample embedded images", chain=True, params=(LEVEL, PW)),
    Op("reduce", "Reduce File Size", "optimize", C + "reduce_size", "minimize-2", "Lossless structure cleanup", chain=True, params=(PW,)),
    Op("metadata", "Remove Metadata", "optimize", P + "secure:strip_metadata", "eraser", "Delete author, title and XMP data", chain=True, params=(PW,)),
    Op("add_text", "Add Text", "edit", P + "edit:add_text", "type", "Overlay new text", chain=True, params=(
        Param("text", "Text", "multiline"), Param("size", "Font size", "float", 14), Param("color", "Color", "color", "#000000"), position("top-left"), pages(), PW)),
    Op("add_image", "Add Images", "edit", P + "edit:add_image", "image-plus", "Overlay a picture", chain=True, params=(
        Param("image", "Image file", "file"), Param("width", "Width (points)", "float", 160), position("bottom-right"), pages(), PW)),
    Op("add_shape", "Add Shapes", "edit", P + "edit:add_shape", "shapes", "Draw a rectangle, ellipse or line", chain=True, params=(
        Param("shape", "Shape", "choice", "rectangle", (("rectangle", "Rectangle"), ("ellipse", "Ellipse"), ("line", "Line"))),
        Param("width", "Width (points)", "float", 160), Param("height", "Height (points)", "float", 80),
        Param("color", "Color", "color", "#2457D6"), position("center"), pages(), PW)),
    Op("highlight", "Highlight Text", "edit", P + "edit:highlight", "highlighter", "Highlight every match", chain=True, params=(Param("term", "Text to highlight"), pages(), PW)),
    Op("comment", "Add Comments", "edit", P + "edit:add_comment", "message-square", "Add a sticky note", chain=True, params=(Param("text", "Comment", "multiline"), position("top-right"), pages(), PW)),
    Op("annotate", "Add Annotations", "edit", P + "edit:add_stamp", "sticky-note", "Add a movable note box", chain=True, params=(Param("text", "Annotation text", "multiline"), position("top-right"), pages(), PW)),
    Op("page_numbers", "Add Page Numbers", "edit", P + "edit:page_numbers", "hash", "Number the pages", chain=True, params=(
        Param("format", "Format ({n} and {total})", "text", "{n} / {total}"), Param("start", "Start at", "int", 1), position("bottom-center"), pages(), PW)),
    Op("watermark", "Add Watermarks", "protect", P + "edit:watermark", "droplet", "Translucent text across pages", chain=True, params=(
        Param("text", "Watermark text", "text", "CONFIDENTIAL"), Param("opacity", "Opacity (%)", "float", 20), Param("color", "Color", "color", "#808080"), pages(), PW)),
    Op("protect", "Password Protection", "protect", P + "secure:protect", "lock", "AES-256 encryption and permissions", chain=True, params=(
        Param("new_password", "Password to open", "password"), Param("owner_password", "Owner (permissions) password", "password"),
        Param("allow_print", "Allow printing", "bool", True), Param("allow_copy", "Allow copying", "bool", False),
        Param("allow_modify", "Allow changes", "bool", False), Param("allow_annotate", "Allow annotations", "bool", False), PW)),
    Op("unlock", "Remove Password", "protect", P + "secure:unlock", "lock-open", "Requires the current password", params=(PW,)),
    Op("visual_sign", "Visual Signature", "protect", P + "secure:visual_signature", "signature", "Place a signature picture (not a digital signature)", params=(
        Param("image", "Signature image", "file"), Param("width", "Width (points)", "float", 140), position("bottom-right"), Param("pages", "Pages (blank = all)", "text", "1"), PW)),
    Op("verify", "Verify Digital Signatures", "protect", P + "secure:verify_signatures", "badge-check", "Check cryptographic integrity", params=(PW,)),
    Op("redact", "Redact Information", "protect", P + "secure:redact", "square-slash", "Permanently remove sensitive text", chain=True, params=(
        Param("terms", "Words or phrases, one per line", "multiline"), pages(), PW)),
    Op("compare", "Compare Documents", "ai", P + "compare:compare", "git-compare", "Original first, revised second", multi=True, params=(PW,)),
    Op("ocr", "OCR", "ocr", "app.engines.ocr_engine.ocr:ocr", "scan-text", "Recognize Arabic and English text", accepts=PDF + IMAGES, chain=True, params=(
        Param("language", "OCR language", "choice", "eng+ara", (("eng", "English"), ("ara", "Arabic"), ("eng+ara", "English and Arabic"))),
        Param("output", "Output format", "choice", "searchable", (("searchable", "Searchable PDF"), ("txt", "Plain text"), ("docx", "Word document"))),
        pages(), Param("orientation", "Detect orientation", "bool", True), Param("deskew", "Straighten (deskew)", "bool", True),
        Param("denoise", "Reduce noise", "bool", False), Param("contrast", "Enhance contrast", "bool", False), PW)),
    Op("pdf_docx", "PDF to DOCX", "convert", V + "pdf_to_docx", "file-text", "Editable Word document", params=(PW,)),
    Op("pdf_xlsx", "PDF to XLSX", "convert", V + "pdf_to_xlsx", "file-spreadsheet", "Extract tables to Excel", params=(PW,)),
    Op("pdf_pptx", "PDF to PPTX", "convert", V + "pdf_to_pptx", "presentation", "One slide per page", params=(
        Param("mode", "Slide content", "choice", "image", (("image", "Page pictures"), ("text", "Editable text"))), PW)),
    Op("pdf_jpg", "PDF to JPG", "convert", V + "pdf_to_jpg", "image", "Pages as JPEG", params=(Param("dpi", "Resolution (DPI)", "int", 150), pages(), PW)),
    Op("pdf_png", "PDF to PNG", "convert", V + "pdf_to_png", "image", "Pages as PNG", params=(Param("dpi", "Resolution (DPI)", "int", 150), pages(), PW)),
    Op("docx_pdf", "DOCX to PDF", "convert", V + "office_to_pdf", "file-text", "Uses LibreOffice", accepts=WORD),
    Op("xlsx_pdf", "XLSX to PDF", "convert", V + "office_to_pdf", "file-spreadsheet", "Uses LibreOffice", accepts=SHEET),
    Op("pptx_pdf", "PPTX to PDF", "convert", V + "office_to_pdf", "presentation", "Uses LibreOffice", accepts=SLIDES),
    Op("images_pdf", "Images to PDF", "convert", V + "images_to_pdf", "images", "Combine pictures into one PDF", accepts=IMAGES, multi=True, params=(
        Param("page_size", "Page size", "choice", "a4", (("a4", "A4"), ("fit", "Same as image"))),)),
    Op("html_pdf", "HTML to PDF", "convert", V + "html_to_pdf", "code", "Static HTML, no JavaScript", accepts=HTML),
]
OPS = {o.id: o for o in _OPS}


class Context:
    """Collects progress and messages from an operation."""

    def __init__(self, emit=None):
        self.emit = emit or (lambda *a: None)
        self.notes, self.texts = [], []

    def progress(self, fraction, message=""):
        self.emit("progress", float(fraction), message)

    def note(self, message):
        self.notes.append(message)

    def text(self, value):
        self.texts.append(value)


def run(op_id, files, params, outdir, ctx=None):
    op = OPS[op_id]
    ctx = ctx or Context()
    module, name = op.func.split(":")
    if not files:
        from app.utils.validators import UserError
        raise UserError("Add at least one file")
    from app.utils.validators import check_file
    for f in files:
        check_file(f, op.accepts)
    values = {p.key: p.default for p in op.params}
    values.update(params)
    return getattr(importlib.import_module(module), name)(list(files), values, outdir, ctx)
