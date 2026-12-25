"""Encryption, redaction, metadata and signature verification."""
import pymupdf

from app.utils.validators import UserError, parse_pages
from .common import open_pdf, save_pdf
from . import edit


def _permissions(p):
    perm = pymupdf.PDF_PERM_ACCESSIBILITY
    if p.get("allow_print", True):
        perm |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if p.get("allow_copy", False):
        perm |= pymupdf.PDF_PERM_COPY
    if p.get("allow_modify", False):
        perm |= pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE
    if p.get("allow_annotate", False):
        perm |= pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    return int(perm)


def protect(files, p, outdir, ctx):
    user, owner = p.get("new_password", ""), p.get("owner_password", "")
    if not user and not owner:
        raise UserError("Enter an open password or an owner password")
    if user and len(user) < 4:
        raise UserError("Use a password of at least 4 characters")
    doc = open_pdf(files[0], p.get("password", ""))
    import secrets
    return [save_pdf(doc, outdir, files[0], "protected", encryption=pymupdf.PDF_ENCRYPT_AES_256,
                     user_pw=user, owner_pw=owner or secrets.token_urlsafe(18),
                     permissions=_permissions(p))]


def unlock(files, p, outdir, ctx):
    """Requires a valid password; this does not crack or bypass protection."""
    if not p.get("password"):
        raise UserError("Enter the current password of the document")
    probe = pymupdf.open(files[0])
    encrypted = bool(probe.needs_pass or probe.metadata.get("encryption"))
    if not encrypted:
        raise UserError("This document is not protected")
    rc = probe.authenticate(p["password"])
    # 2 or 6 = user password only, 4 or 6 = owner password
    if not rc:
        raise UserError("Incorrect password")
    restricted = probe.permissions & pymupdf.PDF_PERM_MODIFY == 0
    if restricted and not rc & 4:
        raise UserError("Removing restrictions requires the owner password")
    return [save_pdf(probe, outdir, files[0], "unlocked", encryption=pymupdf.PDF_ENCRYPT_NONE)]


def strip_metadata(files, p, outdir, ctx):
    doc = open_pdf(files[0], p.get("password", ""))
    doc.set_metadata({})
    doc.del_xml_metadata()
    return [save_pdf(doc, outdir, files[0], "no-metadata", garbage=4, clean=True)]


def redact(files, p, outdir, ctx):
    """Permanently remove text, image pixels and vector art under each match."""
    terms = [t.strip() for t in p.get("terms", "").splitlines() if t.strip()]
    areas = p.get("areas") or []          # [(page, x0, y0, x1, y1)] in page coordinates
    if not terms and not areas:
        raise UserError("Enter at least one word or phrase to redact")
    doc = open_pdf(files[0], p.get("password", ""))
    pages = set(parse_pages(p.get("pages", ""), doc.page_count))
    count = 0
    for n, page in enumerate(doc):
        boxes = [pymupdf.Rect(a[1:]) for a in areas if a[0] == n]
        if n in pages:
            for t in terms:
                boxes += page.search_for(t)
        # annotations can hold copies of the sensitive text
        for annot in list(page.annots() or []):
            content = annot.info.get("content", "").lower()
            if any(t.lower() in content for t in terms) or any(annot.rect.intersects(b) for b in boxes):
                page.delete_annot(annot)
        for b in boxes:
            page.add_redact_annot(b, fill=(0, 0, 0))
        if boxes:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
            count += len(boxes)
        ctx.progress((n + 1) / doc.page_count * 0.9)
    if not count:
        raise UserError("Nothing matched. Scanned pages need OCR before text can be redacted")
    # hidden copies: metadata, outline titles, attachments
    doc.set_metadata({})
    doc.del_xml_metadata()
    doc.set_toc([])
    for name in list(doc.embfile_names()):
        doc.embfile_del(name)
    doc.scrub(metadata=True, xml_metadata=True, attached_files=True, embedded_files=True,
              hidden_text=False, redactions=False, javascript=True, thumbnails=True,
              reset_fields=False, reset_responses=True, remove_links=False, clean_pages=True)
    ctx.note(f"{count} areas permanently redacted. Outline, metadata and attachments removed")
    return [save_pdf(doc, outdir, files[0], "redacted", garbage=4, clean=True)]


def visual_signature(files, p, outdir, ctx):
    ctx.note("A visual signature is only a picture. It is not a cryptographic digital signature")
    return edit.add_image(files, p, outdir, ctx, tag="signed-visual")


def verify_signatures(files, p, outdir, ctx):
    """Check integrity of embedded digital signatures (no trust-chain or revocation check)."""
    from pathlib import Path
    from app.utils.file_utils import unique_path
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext

    lines = [f"Signature report: {Path(files[0]).name}", ""]
    with open(files[0], "rb") as fh:
        try:
            reader = PdfFileReader(fh, strict=False)
            if reader.encrypted:
                if not p.get("password"):
                    raise UserError("Enter the document password")
                reader.decrypt(p["password"])
            sigs = reader.embedded_signatures
        except UserError:
            raise
        except Exception as exc:
            raise UserError(f"Could not read the document signatures ({type(exc).__name__})") from None
        if not sigs:
            lines.append("No cryptographic digital signatures were found.")
        for i, sig in enumerate(sigs, 1):
            try:
                st = validate_pdf_signature(sig, ValidationContext(allow_fetching=False))
                signer = st.signing_cert.subject.human_friendly
                lines += [f"Signature {i}: {sig.field_name}", f"  Signer (as stated in certificate): {signer}",
                          f"  Signed content intact: {'yes' if st.intact else 'NO'}",
                          f"  Cryptographically valid: {'yes' if st.valid else 'NO'}",
                          f"  Certificate trusted by this computer: {'yes' if st.trusted else 'not verified'}",
                          f"  Coverage: {st.coverage.name if st.coverage else 'unknown'}", ""]
            except Exception as exc:
                lines += [f"Signature {i}: could not be validated ({type(exc).__name__})", ""]
    lines += ["", "Revocation is not checked. This report is not a statement of legal validity."]
    report = "\n".join(lines)
    out = unique_path(outdir, Path(files[0]).stem + "_signatures", ".txt")
    Path(out).write_text(report, encoding="utf-8")
    ctx.text(report)
    return [out]
