import fitz

from redline_extractor import extract_redline_content


def create_test_pdf(path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "CHANGE HOLE DIAMETER FROM 0.250 TO 0.312 INCHES"
    )
    doc.save(path)
    doc.close()


def test_extract_redline_text(tmp_path):
    pdf_path = tmp_path / "redline.pdf"
    create_test_pdf(pdf_path)

    result = extract_redline_content(pdf_path)

    assert result["page_count"] == 1
    assert result["total_text_blocks"] >= 1
    assert result["extraction_status"] == "content_found"

    extracted_text = " ".join(
        item["text"]
        for page in result["pages"]
        for item in page["text_items"]
    )

    assert "0.250" in extracted_text
    assert "0.312" in extracted_text


def test_empty_text_pdf_is_detected(tmp_path):
    pdf_path = tmp_path / "blank.pdf"

    doc = fitz.open()
    doc.new_page()
    doc.save(pdf_path)
    doc.close()

    result = extract_redline_content(pdf_path)

    assert result["extraction_status"] == (
        "no_selectable_text_or_annotations"
    )