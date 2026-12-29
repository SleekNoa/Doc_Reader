"""Redline extraction, local interpretation, and report persistence."""

from datetime import datetime, timezone
from pathlib import Path
import json

from redline_extractor import extract_redline_content
from local_interpreter import interpret_with_ollama


def interpret_redline_pdf(
    redline_pdf: str | Path,
    workspace_path: str | Path,
    model: str | None = None,
) -> dict:
    redline_pdf = Path(redline_pdf).resolve()
    workspace = Path(workspace_path).resolve()

    if not redline_pdf.is_file():
        raise FileNotFoundError(f"Redline PDF not found: {redline_pdf}")

    extracted = extract_redline_content(redline_pdf)

    # Save extraction separately so the source material remains available
    # even if local model interpretation fails.
    output_dir = workspace / "processing"
    output_dir.mkdir(parents=True, exist_ok=True)

    extraction_path = output_dir / "redline_extraction.json"
    extraction_path.write_text(
        json.dumps(extracted, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    interpreted = interpret_with_ollama(
        extracted_content=extracted,
        model=model,
    )

    report = {
        "report_version": 1,
        "processed_utc": datetime.now(timezone.utc).isoformat(),
        "source_pdf": redline_pdf.name,
        "processing_mode": "local",
        "extraction_summary": {
            "page_count": extracted["page_count"],
            "text_blocks": extracted["total_text_blocks"],
            "annotations": extracted["total_annotations"],
            "status": extracted["extraction_status"],
        },
        "interpretation": interpreted,
        "limitations": [
            "Only selectable PDF text and PDF annotations are processed.",
            "Scanned and handwritten redlines are not interpreted in this version.",
            "Model interpretations require human review.",
            "Extracted requirements are not verified against the revised drawing.",
        ],
    }

    report_path = output_dir / "redline_interpretation.json"
    report["report_path"] = str(report_path)

    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return report