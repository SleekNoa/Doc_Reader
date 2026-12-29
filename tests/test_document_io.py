import json
import fitz
import pytest

from document_io import DocumentError, create_review_workspace, inspect_pdf


def make_pdf_bytes(text="Test drawing", title=None):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    if title:
        doc.set_metadata({"title": title})
    data = doc.tobytes()
    doc.close()
    return data


def test_inspect_valid_pdf():
    data = make_pdf_bytes()
    info = inspect_pdf(data, "sample.pdf")
    assert info.filename == "sample.pdf"
    assert info.page_count == 1
    assert info.sha256
    assert info.encrypted is False


def test_reject_empty_file():
    with pytest.raises(DocumentError, match="empty"):
        inspect_pdf(b"", "empty.pdf")


def test_reject_non_pdf_file():
    with pytest.raises(DocumentError, match="valid PDF"):
        inspect_pdf(b"not a pdf", "fake.pdf")


def test_workspace_does_not_store_embedded_source_path(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "WORKSPACE_DIR", tmp_path)
    docs = {
        "original": ("before.pdf", make_pdf_bytes("142301", r"C:\private\142301.DWG")),
        "redlines": ("markup.pdf", make_pdf_bytes("C901-101-15", "C901-101-15.ps")),
        "revised": ("after.pdf", make_pdf_bytes("C901-101-15", "C901-101-15.ps")),
    }
    workspace = create_review_workspace(docs, "Test")
    manifest_text = (workspace / "manifest.json").read_text(encoding="utf-8")
    assert "C:\\\\private" not in manifest_text
    manifest = json.loads(manifest_text)
    assert manifest["manifest_version"] == 2
    assert manifest["documents"]["original"]["sha256"]


def test_missing_document_is_rejected():
    docs = {"original": ("before.pdf", make_pdf_bytes()), "redlines": ("markup.pdf", make_pdf_bytes())}
    with pytest.raises(DocumentError, match="Missing required documents"):
        create_review_workspace(docs)