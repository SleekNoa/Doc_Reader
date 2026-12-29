"""PDF validation and local review-workspace persistence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Mapping

import fitz

from config import MAX_PDF_BYTES, MANIFEST_VERSION, ensure_workspace_dir


class DocumentError(ValueError):
    """Raised when an uploaded PDF is invalid or cannot be stored."""


@dataclass(frozen=True)
class PDFInfo:
    filename: str
    size_bytes: int
    page_count: int
    sha256: str
    encrypted: bool = False


REQUIRED_DOCUMENTS = ("original", "redlines", "revised")
DOCUMENT_FILENAMES = {
    "original": "original.pdf",
    "redlines": "redlines.pdf",
    "revised": "revised.pdf",
}


def inspect_pdf(data: bytes, filename: str) -> PDFInfo:
    """Validate PDF bytes and return safe metadata; omit embedded title/path."""
    if not isinstance(data, bytes) or not data:
        raise DocumentError(f"{filename}: file is empty.")
    if len(data) > MAX_PDF_BYTES:
        limit_mb = MAX_PDF_BYTES // (1024 * 1024)
        raise DocumentError(f"{filename}: exceeds the {limit_mb} MB upload limit.")
    if not data.startswith(b"%PDF-"):
        raise DocumentError(f"{filename}: does not have a valid PDF file signature.")

    try:
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise DocumentError(
                    f"{filename}: password-protected PDFs are not supported yet."
                )
            if pdf.page_count < 1:
                raise DocumentError(f"{filename}: PDF contains no pages.")
            page_count = pdf.page_count
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(f"{filename}: PDF could not be opened or is damaged.") from exc

    return PDFInfo(
        filename=Path(filename).name,
        size_bytes=len(data),
        page_count=page_count,
        sha256=hashlib.sha256(data).hexdigest(),
        encrypted=False,
    )


def _safe_project_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (value or "").strip())
    return cleaned.strip("._-")[:60] or "drawing_review"


def create_review_workspace(
    documents: Mapping[str, tuple[str, bytes]],
    project_name: str = "drawing_review",
) -> Path:
    """Validate and atomically save the three required PDFs and manifest."""
    missing = [key for key in REQUIRED_DOCUMENTS if key not in documents]
    if missing:
        raise DocumentError("Missing required documents: " + ", ".join(missing))

    infos = {
        key: inspect_pdf(documents[key][1], documents[key][0])
        for key in REQUIRED_DOCUMENTS
    }
    workspace_root = ensure_workspace_dir()
    project_id = f"{_safe_project_name(project_name)}_{uuid.uuid4().hex[:8]}"
    final_dir = workspace_root / project_id
    staging_dir = workspace_root / f".{project_id}.tmp"

    try:
        staging_dir.mkdir(parents=False, exist_ok=False)
        saved_documents = {}
        for key in REQUIRED_DOCUMENTS:
            output_name = DOCUMENT_FILENAMES[key]
            (staging_dir / output_name).write_bytes(documents[key][1])
            saved_documents[key] = {
                "path": output_name,
                **asdict(infos[key]),
            }

        manifest = {
            "manifest_version": MANIFEST_VERSION,
            "project_id": project_id,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "documents": saved_documents,
            "processing_status": "uploaded",
        }
        (staging_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        staging_dir.rename(final_dir)
    except Exception as exc:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if isinstance(exc, DocumentError):
            raise
        raise DocumentError(f"Could not create review workspace: {exc}") from exc
    return final_dir