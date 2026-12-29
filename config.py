"""Application configuration shared by the UI and processing modules."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
WORKSPACE_DIR = Path(
    os.environ.get("DRAWING_REVIEW_WORKSPACE", PROJECT_ROOT / "workspace")
).expanduser().resolve()

MAX_PDF_MB = int(os.environ.get("DRAWING_REVIEW_MAX_PDF_MB", "100"))
MAX_PDF_BYTES = MAX_PDF_MB * 1024 * 1024

APP_NAME = "Drawing Review"
MANIFEST_VERSION = 2


def ensure_workspace_dir() -> Path:
    """Create and return the local workspace directory."""
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    return WORKSPACE_DIR
