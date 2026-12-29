"""Extract selectable text and PDF annotations from a redlined drawing."""

from pathlib import Path
import fitz


def extract_redline_content(pdf_path: str | Path) -> dict:
    pdf_path = Path(pdf_path)

    if not pdf_path.is_file():
        raise FileNotFoundError(f"Redline PDF not found: {pdf_path}")

    pages = []
    total_text_blocks = 0
    total_annotations = 0

    with fitz.open(pdf_path) as pdf:
        for page_index, page in enumerate(pdf):
            page_number = page_index + 1
            text_items = []
            annotations = []

            for block_index, block in enumerate(page.get_text("blocks")):
                if len(block) < 5:
                    continue

                x0, y0, x1, y1, text = block[:5]

                if not isinstance(text, str) or not text.strip():
                    continue

                text_items.append({
                    "source_id": f"P{page_number}-T{block_index + 1}",
                    "text": text.strip(),
                    "bbox": [
                        round(x0, 2), round(y0, 2),
                        round(x1, 2), round(y1, 2)
                    ],
                })

            for annot_index, annot in enumerate(page.annots() or []):
                info = annot.info or {}
                content = (info.get("content") or "").strip()
                title = (info.get("title") or "").strip()
                subject = (info.get("subject") or "").strip()

                if not any((content, title, subject)):
                    continue

                rect = annot.rect
                annotations.append({
                    "source_id": f"P{page_number}-A{annot_index + 1}",
                    "content": content,
                    "title": title,
                    "subject": subject,
                    "bbox": [
                        round(rect.x0, 2), round(rect.y0, 2),
                        round(rect.x1, 2), round(rect.y1, 2)
                    ],
                })

            total_text_blocks += len(text_items)
            total_annotations += len(annotations)

            pages.append({
                "page": page_number,
                "width": round(page.rect.width, 2),
                "height": round(page.rect.height, 2),
                "text_items": text_items,
                "annotations": annotations,
            })

    return {
        "filename": pdf_path.name,
        "page_count": len(pages),
        "total_text_blocks": total_text_blocks,
        "total_annotations": total_annotations,
        "pages": pages,
        "extraction_status": (
            "content_found"
            if total_text_blocks or total_annotations
            else "no_selectable_text_or_annotations"
        ),
    }