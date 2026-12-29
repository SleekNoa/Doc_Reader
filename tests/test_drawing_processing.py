import fitz

from drawing_metadata import extract_drawing_identity, compare_drawing_identities
from page_renderer import render_pdf_pages, compare_page_images
from drawing_processor import process_review
from document_io import create_review_workspace


def make_pdf(path, text, title=None, line=None):
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 72), text, fontsize=12)
    if line:
        page.draw_line((72, 150), line, color=(0, 0, 0), width=2)
    if title:
        doc.set_metadata({"title": title})
    doc.save(path)
    doc.close()


def test_identity_extraction_uses_text_and_metadata_basename(tmp_path):
    path = tmp_path / "drawing.pdf"
    make_pdf(path, "C901-101-15", r"C:\private\C901-101-15.dwg")
    result = extract_drawing_identity(path)
    assert "C901-101-15" in result["candidates"]
    assert result["metadata_title_basename"] == "C901-101-15.dwg"


def test_identity_mismatch_is_flagged():
    identities = {
        "original": {"candidates": ["142301"]},
        "redlines": {"candidates": ["C901-101-15"]},
        "revised": {"candidates": ["C901-101-15"]},
    }
    result = compare_drawing_identities(identities)
    assert result["status"] == "potential_mismatch"
    assert result["requires_user_confirmation"] is True


def test_visual_comparison_detects_change(tmp_path):
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    make_pdf(first, "C901-101-15", line=None)
    make_pdf(second, "C901-101-15", line=(300, 150))
    first_png = render_pdf_pages(first, tmp_path / "render1")[0]
    second_png = render_pdf_pages(second, tmp_path / "render2")[0]
    result = compare_page_images(first_png, second_png, tmp_path / "diff.png")
    assert result["changed_pixel_ratio"] > 0
    assert (tmp_path / "diff.png").is_file()


def test_process_review_creates_report(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "WORKSPACE_DIR", tmp_path / "workspace")
    payloads = {}
    for role, label in [
        ("original", "142301"),
        ("redlines", "C901-101-15"),
        ("revised", "C901-101-15"),
    ]:
        temp_pdf = tmp_path / f"{role}.pdf"
        make_pdf(temp_pdf, label, f"{label}.dwg")
        payloads[role] = (temp_pdf.name, temp_pdf.read_bytes())
    workspace = create_review_workspace(payloads, "integration")
    report = process_review(workspace)
    assert report["drawing_identity"]["comparison"]["status"] == "potential_mismatch"
    assert (workspace / "processing" / "analysis_report.json").is_file()
    assert report["visual_comparisons"]["original_vs_revised"]["pages_compared"] == 1