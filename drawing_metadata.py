"""Extract likely drawing identifiers from PDF text and safe metadata fields.

This is heuristic identification, not authoritative title-block recognition.
"""
from __future__ import annotations

from pathlib import Path
import re
import fitz

# Candidates are deliberately conservative: identifiers need a digit and may
# contain letters, digits, and common drawing-number separators.
IDENTIFIER_RE = re.compile(
    r"(?<![A-Z0-9])(?=[A-Z0-9._/-]{3,30}(?![A-Z0-9]))"
    r"(?=[A-Z0-9._/-]*\d)[A-Z][A-Z0-9]*(?:[-_./][A-Z0-9]+){0,5}|"
    r"(?<![A-Z0-9])\d{5,12}(?![A-Z0-9])",
    re.IGNORECASE,
)
GENERIC_WORDS = {
    "REV", "REVISION", "SHEET", "PAGE", "DRAWING", "DWG", "DATE",
    "SCALE", "SIZE", "TITLE", "APPROVED", "CHECKED", "DESIGNED",
}


def _metadata_basename(value: str | None) -> str:
    """Strip directories from embedded titles to avoid exposing local paths."""
    if not value:
        return ""
    return re.split(r"[\\/]", str(value))[-1]


def _candidates(text: str) -> list[str]:
    found = []
    for match in IDENTIFIER_RE.finditer(text.upper()):
        candidate = match.group(0).strip(" ._-/")
        if candidate in GENERIC_WORDS or len(candidate) < 3:
            continue
        if any(ch.isdigit() for ch in candidate):
            found.append(candidate)
    # Stable order, unique case-insensitively.
    return list(dict.fromkeys(found))


def extract_drawing_identity(pdf_path: str | Path) -> dict:
    """Return likely identifiers from page text and metadata basename."""
    path = Path(pdf_path)
    try:
        with fitz.open(path) as pdf:
            page_text = "\n".join(page.get_text("text") for page in pdf)
            metadata = pdf.metadata or {}
            safe_title = _metadata_basename(metadata.get("title"))
    except Exception as exc:
        raise ValueError(f"Could not inspect drawing identity in {path.name}: {exc}") from exc

    text_ids = _candidates(page_text)
    metadata_ids = _candidates(safe_title)
    combined = list(dict.fromkeys(text_ids + metadata_ids))
    return {
        "filename": path.name,
        "text_candidates": text_ids[:30],
        "metadata_candidates": metadata_ids[:10],
        "candidates": combined[:40],
        "metadata_title_basename": safe_title[:120] or None,
        "extraction_method": "PDF text and embedded title basename; heuristic",
    }


def compare_drawing_identities(identities: dict[str, dict]) -> dict:
    """Compare candidate sets and report a warning rather than assuming a match."""
    candidate_sets = {
        role: {value.casefold() for value in item.get("candidates", [])}
        for role, item in identities.items()
    }
    populated = {role: values for role, values in candidate_sets.items() if values}

    if len(populated) < 2:
        status = "insufficient_data"
        explanation = (
            "Not enough drawing-number candidates were extracted to compare all "
            "documents. Confirm the drawing identity manually."
        )
        shared = sorted(set.intersection(*populated.values())) if populated else []
    else:
        shared = sorted(set.intersection(*populated.values()))
        if shared:
            status = "candidate_match"
            explanation = (
                "At least one candidate identifier appears in every document. "
                "This is a likely match, not proof that the documents are the same drawing."
            )
        elif len(populated) == len(identities):
            status = "potential_mismatch"
            explanation = (
                "The extracted drawing-number candidates do not overlap. The files may "
                "refer to different drawings, or the heuristic may have missed the "
                "correct title-block identifier. Confirm before relying on comparisons."
            )
        else:
            status = "insufficient_data"
            explanation = (
                "Some documents have candidates but at least one does not. "
                "Confirm the drawing identity manually."
            )

    return {
        "status": status,
        "shared_candidates": shared,
        "documents": {
            role: sorted(values) for role, values in candidate_sets.items()
        },
        "explanation": explanation,
        "requires_user_confirmation": status != "candidate_match",
    }