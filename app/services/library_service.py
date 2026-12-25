"""Document library. It references files where they are; nothing is moved or deleted."""
import os
import shutil
from pathlib import Path

import pymupdf

from app.services.search_service import normalize, tokens
from app.utils.file_utils import sha256, unique_path
from app.utils.validators import HTML, IMAGES, PDF, SHEET, SLIDES, WORD, UserError
from config.settings import data_dir

SUPPORTED = PDF + WORD + SHEET + SLIDES + HTML + IMAGES + (".txt",)


def _inspect(path):
    """(page_count, searchable text). Text is capped to keep the index small."""
    if not path.lower().endswith((".pdf", ".txt")):
        return 0, ""
    try:
        with pymupdf.open(path) as doc:
            if doc.needs_pass:
                return 0, ""
            text, size = [], 0
            for page in doc:
                t = page.get_text()
                text.append(t)
                size += len(t)
                if size > 400_000:
                    break
            return doc.page_count, "\n".join(text)
    except Exception:
        return 0, ""


class LibraryService:
    def __init__(self, db):
        self.db = db

    def add(self, path, folder="", category="", index=True):
        path = str(Path(path).resolve())
        if Path(path).suffix.lower() not in SUPPORTED or not os.path.isfile(path):
            raise UserError(f"Unsupported or missing file: {Path(path).name}")
        found = self.db.query("SELECT id FROM documents WHERE path=?", (path,))
        if found:
            return found[0]["id"]
        pages, text = _inspect(path)
        doc_id = self.db.execute(
            "INSERT INTO documents(path,name,folder,category,size,pages,sha256) VALUES(?,?,?,?,?,?,?)",
            (path, Path(path).name, folder, category, os.path.getsize(path), pages, sha256(path)))
        body = normalize(Path(path).name + "\n" + (text if index else ""))
        self.db.execute("INSERT INTO doc_text(body,doc_id) VALUES(?,?)", (body, doc_id))
        return doc_id

    def import_copy(self, path, folder=""):
        """Explicit import: copy into managed storage and reference the copy."""
        p = Path(path)
        target = unique_path(data_dir() / "library", p.stem, p.suffix)
        shutil.copy2(path, target)
        return self.add(target, folder)

    def touch(self, path):
        self.db.execute("UPDATE documents SET opened=datetime('now','localtime') WHERE path=?",
                        (str(Path(path).resolve()),))

    def list(self, search="", folder=None, category=None, favorites=False, recent=False, limit=1000):
        sql, args = "SELECT * FROM documents d WHERE 1=1", []
        words = tokens(search)
        if words:
            # prefix match; the Arabic article is stripped from the query, so also try it attached
            expr = " AND ".join(f'("{w}"* OR "ال{w}"*)' for w in words)
            sql += " AND d.id IN (SELECT doc_id FROM doc_text WHERE doc_text MATCH ?)"
            args.append(expr)
        for column, value in (("folder", folder), ("category", category)):
            if value:
                sql += f" AND {column}=?"
                args.append(value)
        if favorites:
            sql += " AND favorite=1"
        sql += " ORDER BY " + ("COALESCE(opened, added) DESC" if recent else "added DESC, id DESC") + " LIMIT ?"
        rows = self.db.query(sql, (*args, limit))
        for r in rows:
            r["missing"] = not os.path.isfile(r["path"])
        return rows

    def values(self, column):
        assert column in ("folder", "category")
        return [r["v"] for r in self.db.query(
            f"SELECT DISTINCT {column} v FROM documents WHERE {column}<>'' ORDER BY v")]

    def update(self, doc_id, **fields):
        for key, value in fields.items():
            if key not in ("folder", "category", "favorite"):
                raise KeyError(key)
            self.db.execute(f"UPDATE documents SET {key}=? WHERE id=?", (value, doc_id))

    def relocate(self, doc_id, new_path):
        self.db.execute("UPDATE documents SET path=?, name=? WHERE id=?",
                        (str(Path(new_path).resolve()), Path(new_path).name, doc_id))

    def remove(self, doc_id):
        """Forget the entry only. The file on disk is untouched."""
        self.db.execute("DELETE FROM doc_text WHERE doc_id=?", (doc_id,))
        self.db.execute("DELETE FROM documents WHERE id=?", (doc_id,))

    def duplicates(self):
        groups = {}
        for r in self.list():
            if not r["missing"]:
                groups.setdefault(sha256(r["path"]), []).append(r)
        return [g for g in groups.values() if len(g) > 1]


def metadata(path, password=""):
    from app.engines.pdf_engine.common import open_pdf
    with open_pdf(path, password) as doc:
        return {k: doc.metadata.get(k) or "" for k in ("title", "author", "subject", "keywords")}


def save_metadata(path, values, outdir, password=""):
    """Write edited metadata into a new copy."""
    from app.engines.pdf_engine.common import open_pdf, save_pdf
    doc = open_pdf(path, password)
    merged = dict(doc.metadata)
    merged.update(values)
    doc.del_xml_metadata()
    doc.set_metadata({k: v for k, v in merged.items() if k not in ("format", "encryption")})
    return save_pdf(doc, outdir, path, "metadata")


def index_job(ctx, db_path, paths, folder=""):
    from app.database.database import Database
    service = LibraryService(Database(db_path))
    added, failed = 0, 0
    for i, p in enumerate(paths):
        try:
            service.add(p, folder)
            added += 1
        except (UserError, OSError):
            failed += 1
        ctx.progress((i + 1) / len(paths))
    if failed:
        ctx.note(f"{failed} files could not be added")
    return []
