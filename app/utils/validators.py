"""Input validation shared by engines and UI."""
from pathlib import Path

PDF = (".pdf",)
IMAGES = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
WORD = (".docx", ".doc", ".odt", ".rtf")
SHEET = (".xlsx", ".xls", ".ods", ".csv")
SLIDES = (".pptx", ".ppt", ".odp")
HTML = (".html", ".htm")


class UserError(Exception):
    """An error whose message is safe and meaningful to show to the user."""


def check_file(path: str, types) -> str:
    p = Path(path)
    if not p.is_file():
        raise UserError(f"File not found: {p.name}")
    if p.suffix.lower() not in types:
        raise UserError(f"Unsupported file type: {p.name}")
    if p.stat().st_size == 0:
        raise UserError(f"File is empty: {p.name}")
    return str(p)


def parse_pages(spec: str, count: int, keep_order: bool = False) -> list:
    """'1-3,7,9-' -> zero-based page indexes. Empty or 'all' selects every page."""
    spec = (spec or "").strip().lower().replace("،", ",")
    if spec in ("", "all"):
        return list(range(count))
    out = []
    for part in filter(None, (s.strip() for s in spec.split(","))):
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                a = int(a) if a else 1
                b = int(b) if b else count
            else:
                a = b = int(part)
        except ValueError:
            raise UserError(f"Invalid page range: {part}") from None
        if not (1 <= a <= count and 1 <= b <= count):
            raise UserError(f"Page range {part} is outside 1-{count}")
        step = 1 if b >= a else -1
        out.extend(range(a - 1, b - 1 + step, step))
    if not out:
        raise UserError("No pages selected")
    return out if keep_order else sorted(set(out))
