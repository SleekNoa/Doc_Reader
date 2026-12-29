"""Run local identity extraction, rendering, and visual comparisons."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

from drawing_metadata import extract_drawing_identity, compare_drawing_identities
from page_renderer import render_pdf_pages, compare_page_images


def process_review(workspace_path: str | Path, dpi: int = 144) -> dict:
    """Process a saved review workspace and write a machine-readable report."""
    workspace = Path(workspace_path).resolve()
    manifest_path = workspace / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Review manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    documents = manifest.get("documents", {})
    # Remove legacy PDF metadata titles, which can contain the source computer's
    # full local file path. The title basename is extracted separately by the
    # identity module and is not written back into the manifest.
    for document_info in documents.values():
        if isinstance(document_info, dict):
            document_info.pop("title", None)
    roles = ("original", "redlines", "revised")
    pdf_paths = {}
    for role in roles:
        relative = documents.get(role, {}).get("path")
        if not relative:
            raise ValueError(f"Manifest is missing the {role} PDF entry.")
        candidate = (workspace / relative).resolve()
        if workspace not in candidate.parents or not candidate.is_file():
            raise ValueError(f"Missing or invalid {role} PDF path in manifest.")
        pdf_paths[role] = candidate

    output_dir = workspace / "processing"
    render_root = output_dir / "rendered"
    render_paths = {
        role: render_pdf_pages(path, render_root / role, dpi=dpi)
        for role, path in pdf_paths.items()
    }

    identities = {
        role: extract_drawing_identity(path) for role, path in pdf_paths.items()
    }
    identity_check = compare_drawing_identities(identities)

    comparisons = {}
    pairs = (
        ("original_vs_redlines", "original", "redlines"),
        ("original_vs_revised", "original", "revised"),
    )
    for pair_name, left_role, right_role in pairs:
        left_pages = render_paths[left_role]
        right_pages = render_paths[right_role]
        page_results = []
        for index in range(min(len(left_pages), len(right_pages))):
            diff_path = output_dir / "differences" / pair_name / f"page_{index + 1:03d}.png"
            page_results.append(
                compare_page_images(left_pages[index], right_pages[index], diff_path)
            )
        comparisons[pair_name] = {
            "left_document": left_role,
            "right_document": right_role,
            "left_page_count": len(left_pages),
            "right_page_count": len(right_pages),
            "page_count_matches": len(left_pages) == len(right_pages),
            "pages_compared": len(page_results),
            "pages": page_results,
            "note": (
                "Pixel differences identify visual changes only. They do not determine "
                "whether a redline requirement was correctly implemented."
            ),
        }

    report = {
        "report_version": 1,
        "processed_utc": datetime.now(timezone.utc).isoformat(),
        "project_id": manifest.get("project_id"),
        "processing_mode": "local",
        "drawing_identity": {
            "documents": identities,
            "comparison": identity_check,
        },
        "visual_comparisons": comparisons,
        "limitations": [
            "Drawing-number extraction is heuristic and may miss title-block layouts.",
            "PDF text extraction does not perform OCR on scanned or raster-only drawings.",
            "Page-level pixel comparison does not understand engineering intent or geometry.",
            "A visual difference is not proof that a requested change is correct.",
            "No automatic engineering approval or pass/fail decision is made.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "analysis_report.json"
    report["report_path"] = str(report_path)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    manifest["processing_status"] = "processed"
    manifest["analysis_report"] = "processing/analysis_report.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return report