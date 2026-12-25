import os

import pymupdf
import pytest
from PIL import Image

from app.utils.validators import UserError, parse_pages
from conftest import make_pdf


def texts(path, password=""):
    with pymupdf.open(path) as d:
        if password:
            assert d.authenticate(password)
        return [p.get_text().strip() for p in d]


def test_page_ranges():
    assert parse_pages("1-3,5", 6) == [0, 1, 2, 4]
    assert parse_pages("3-1", 3, keep_order=True) == [2, 1, 0]
    for bad in ("0", "7", "a", "1-9"):
        with pytest.raises(UserError):
            parse_pages(bad, 6)


def test_merge_split_extract_delete(run, tmp_path, pdf):
    other = make_pdf(tmp_path / "b.pdf", 2)
    assert len(texts(run("merge", [pdf, other])[0])) == 5
    assert len(run("split", pdf, every=2)) == 2
    assert [len(texts(p)) for p in run("split", pdf, mode="ranges", ranges="1;2-3")] == [1, 2]
    assert texts(run("extract", pdf, pages="3,1")[0]) == ["Page 3 alpha bravo", "Page 1 alpha bravo"]
    assert len(texts(run("delete", pdf, pages="2")[0])) == 2
    assert texts(run("reorder", pdf, order="3")[0])[0].startswith("Page 3")
    assert len(texts(run("duplicate", pdf, pages="1", copies=2)[0])) == 5
    assert len(texts(run("organize", pdf, layout=[(2, 90), (0, 0)])[0])) == 2


def test_rotate_and_crop(run, pdf):
    with pymupdf.open(run("rotate", pdf, angle=90, pages="1")[0]) as d:
        assert (d[0].rotation, d[1].rotation) == (90, 0)
    with pymupdf.open(run("crop", pdf, left=10, right=10, top=0, bottom=0)[0]) as d:
        assert d[0].rect.width == pytest.approx(595 - 20 * 72 / 25.4, abs=1)


def test_originals_untouched_and_no_overwrite(run, pdf):
    before = open(pdf, "rb").read()
    a, b = run("rotate", pdf)[0], run("rotate", pdf)[0]
    assert a != b and os.path.exists(a) and os.path.exists(b)
    assert open(pdf, "rb").read() == before


def test_compression_and_large_document(run, tmp_path):
    img = tmp_path / "noise.png"
    Image.effect_noise((2000, 2000), 60).convert("RGB").save(img)
    src = run("images_pdf", img)[0]
    small = run("compress", src, level="strong")[0]
    assert os.path.getsize(small) < os.path.getsize(src) / 2
    large = make_pdf(tmp_path / "large.pdf", 600)
    assert len(texts(run("page_numbers", large, pages="1-600")[0])) == 600


def test_editing_overlays(run, tmp_path, pdf):
    assert "HELLO" in texts(run("add_text", pdf, text="HELLO")[0])[0]
    assert "1 / 3" in texts(run("page_numbers", pdf)[0])[0]
    assert "SECRETMARK" in texts(run("watermark", pdf, text="SECRETMARK")[0])[1]
    with pymupdf.open(run("highlight", pdf, term="alpha")[0]) as d:
        assert len(list(d[0].annots())) == 1
    with pymupdf.open(run("comment", pdf, text="note")[0]) as d:
        assert list(d[0].annots())[0].info["content"] == "note"
    assert run("annotate", pdf, text="box") and run("add_shape", pdf, shape="ellipse")
    img = tmp_path / "s.png"
    Image.new("RGB", (100, 40), "blue").save(img)
    with pymupdf.open(run("add_image", pdf, image=str(img))[0]) as d:
        assert d[0].get_images()
    with pytest.raises(UserError):
        run("highlight", pdf, term="zzz")


def test_metadata(run, tmp_path):
    src = tmp_path / "m.pdf"
    d = pymupdf.open()
    d.new_page()
    d.set_metadata({"author": "Someone", "title": "T"})
    d.save(src)
    with pymupdf.open(run("metadata", src)[0]) as out:
        assert not out.metadata["author"] and not out.metadata["title"]


def test_password_protect_and_unlock(run, pdf):
    locked = run("protect", pdf, new_password="s3cret!", owner_password="owner-pw")[0]
    with pymupdf.open(locked) as d:
        assert d.needs_pass
    with pytest.raises(UserError):
        run("rotate", locked)
    with pytest.raises(UserError):
        run("unlock", locked, password="wrong")
    with pytest.raises(UserError):
        run("unlock", locked, password="s3cret!")     # restrictions need the owner password
    with pymupdf.open(run("unlock", locked, password="owner-pw")[0]) as d:
        assert not d.needs_pass


def test_redaction_removes_content(run, tmp_path):
    src = tmp_path / "r.pdf"
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 72), "Account TOPSECRET123 belongs to Bob")
    p.add_text_annot((300, 300), "TOPSECRET123")
    d.set_metadata({"title": "TOPSECRET123"})
    d.set_toc([[1, "TOPSECRET123", 1]])
    d.save(src)
    out = run("redact", src, terms="TOPSECRET123")[0]
    assert "TOPSECRET123" not in texts(out)[0] and "belongs to Bob" in texts(out)[0]
    with pymupdf.open(out) as doc:
        blob = b"".join(doc.xref_stream(x) or b"" for x in range(1, doc.xref_length()))
        objects = "".join(doc.xref_object(x) for x in range(1, doc.xref_length()))
    assert b"TOPSECRET123" not in blob and "TOPSECRET123" not in objects
    with pytest.raises(UserError):
        run("redact", src, terms="nothing-here")


def test_compare_and_signature_report(run, tmp_path, pdf):
    changed = make_pdf(tmp_path / "c.pdf", 3, "Page {n} alpha charlie")
    report, old, new = run("compare", [pdf, changed])
    assert "charlie" in open(report, encoding="utf-8").read() and old and new
    assert "No cryptographic" in open(run("verify", pdf)[0], encoding="utf-8").read()


def test_signed_document_verification(run, tmp_path, pdf):
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test Signer")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - dt.timedelta(1)).not_valid_after(now + dt.timedelta(1))
            .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), True)
            .sign(key, hashes.SHA256()))
    (tmp_path / "k.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (tmp_path / "c.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    signer = signers.SimpleSigner.load(str(tmp_path / "k.pem"), str(tmp_path / "c.pem"))
    signed = tmp_path / "signed.pdf"
    with open(pdf, "rb") as fh, open(signed, "wb") as out:
        signers.sign_pdf(IncrementalPdfFileWriter(fh), signers.PdfSignatureMetadata(field_name="Sig1"),
                         signer=signer, output=out)
    report = open(run("verify", signed)[0], encoding="utf-8").read()
    assert "Test Signer" in report and "Signed content intact: yes" in report
    assert "trusted by this computer: not verified" in report


def test_errors(run, tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf at all")
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    truncated = tmp_path / "trunc.pdf"
    truncated.write_bytes(b"%PDF-1.7\n1 0 obj <<")
    for f in (bad, empty, truncated, tmp_path / "missing.pdf"):
        with pytest.raises(UserError):
            run("rotate", f)


def test_arabic_overlay_is_extractable(arabic_pdf):
    text = texts(arabic_pdf)[0]
    import unicodedata
    assert "التقرير" in unicodedata.normalize("NFKC", text), text
