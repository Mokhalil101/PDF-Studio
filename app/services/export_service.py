"""Export tabular results and text, guarding against spreadsheet formula injection."""
import csv
from pathlib import Path

from app.utils.file_utils import unique_path


def _safe(value):
    s = str(value if value is not None else "")
    return "'" + s if s[:1] in ("=", "@", "\t", "\r") or (s[:1] in "+-" and not s[1:2].isdigit()) else s


def export_rows(rows, header, outdir, stem, fmt="xlsx"):
    target = unique_path(outdir, stem, "." + fmt)
    if fmt == "csv":
        with open(target, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows([[_safe(c) for c in r] for r in rows])
    else:
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(list(header))
        for r in rows:
            ws.append([_safe(c) for c in r])
        for col, width in zip("ABCD", (18, 50, 10, 30)):
            ws.column_dimensions[col].width = width
        wb.save(target)
    return target


def export_text(text, outdir, stem, fmt="txt"):
    target = unique_path(outdir, stem, "." + fmt)
    if fmt == "docx":
        import docx
        from app.engines.conversion_engine.convert import add_paragraph
        d = docx.Document()
        for line in text.splitlines():
            add_paragraph(d, line)
        d.save(target)
    else:
        Path(target).write_text(text, encoding="utf-8")
    return target


def update_job(ctx, url):
    """Read {"version": "x.y.z"} from a user-configured https address. Nothing is downloaded or installed."""
    from app.ai.ai_provider import http_json
    from app.utils.validators import UserError
    from config.settings import APP_VERSION
    if not url.startswith("https://"):
        raise UserError("The update address must use https://")
    latest = str(http_json(url, timeout=10).get("version", ""))
    parts = lambda v: [int(x) for x in v.split(".") if x.isdigit()]
    if parts(latest) > parts(APP_VERSION):
        ctx.text(latest)
    return []
