"""Local-only redline interpretation using an Ollama model."""

import json
import os
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class LocalModelError(RuntimeError):
    """Raised when local model inference fails."""


def interpret_with_ollama(
    extracted_content: dict,
    model: str | None = None,
    base_url: str | None = None,
    timeout: int = 180,
) -> dict:
    model = model or os.environ.get(
        "DRAWING_REVIEW_MODEL", "qwen2.5:3b"
    )
    base_url = (
        base_url or os.environ.get(
            "DRAWING_REVIEW_OLLAMA_URL", "http://127.0.0.1:11434"
        )
    ).rstrip("/")

    source_items = []

    for page in extracted_content.get("pages", []):
        for item in page.get("text_items", []):
            source_items.append({
                "source_id": item["source_id"],
                "page": page["page"],
                "type": "pdf_text",
                "text": item["text"],
                "bbox": item["bbox"],
            })

        for item in page.get("annotations", []):
            source_items.append({
                "source_id": item["source_id"],
                "page": page["page"],
                "type": "pdf_annotation",
                "text": " ".join(
                    value for value in (
                        item.get("title", ""),
                        item.get("subject", ""),
                        item.get("content", ""),
                    ) if value
                ),
                "bbox": item["bbox"],
            })

    if not source_items:
        raise LocalModelError(
            "No selectable text or PDF annotations were extracted. "
            "This drawing may require OCR."
        )

    # Limit the amount of source material sent in one inference request.
    source_json = json.dumps(source_items, ensure_ascii=False)
    if len(source_json) > 24000:
        raise LocalModelError(
            "Extracted redline content exceeds the current interpretation "
            "limit. Process smaller page groups in a future version."
        )

    system_prompt = """
You are an engineering drawing redline interpretation assistant.

Interpret only the supplied extracted drawing content.
Do not invent dimensions, units, features, or instructions.
Do not assume that every number is a drawing requirement.
Distinguish actual change instructions from general notes, title blocks,
revision history, dimensions, and unrelated drawing content.

Return valid JSON only, using this structure:

{
  "requirements": [
    {
      "requirement_id": "R001",
      "instruction": "Concise description of the requested change",
      "action": "add | remove | modify | relocate | replace | inspect | unclear",
      "feature": "Feature or component being changed",
      "property": "Property being changed, if applicable",
      "original_value": null,
      "requested_value": null,
      "unit": null,
      "location_description": "Drawing location, if identifiable",
      "source_ids": ["P1-T1"],
      "confidence": 0.0,
      "interpretation_notes": "Uncertainties or assumptions"
    }
  ],
  "unclassified_items": [
    {
      "source_id": "P1-T2",
      "reason": "Why this content was not classified as a requirement"
    }
  ],
  "overall_notes": []
}

Rules:
- Use null when a value or unit is not explicitly available.
- Preserve the source wording in the instruction where practical.
- Do not convert units unless the source explicitly does so.
- Do not combine unrelated instructions into one requirement.
- Every requirement must cite one or more supplied source_ids.
- Confidence must be between 0 and 1.
- If no clear instructions exist, return an empty requirements list.
- This is interpretation, not engineering approval.
"""

    user_prompt = (
        "Interpret the following extracted redline content. "
        "Use only the supplied source items:\n\n" + source_json
    )

    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "options": {
            "temperature": 0,
        },
    }

    request = Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise LocalModelError(
            f"Ollama returned HTTP {exc.code}. Confirm the model is installed "
            "and the local Ollama service is running."
        ) from exc
    except URLError as exc:
        raise LocalModelError(
            "Could not connect to local Ollama at "
            f"{base_url}. Start Ollama and try again."
        ) from exc
    except TimeoutError as exc:
        raise LocalModelError(
            "Local model inference timed out. Try again or use a smaller model."
        ) from exc
    except Exception as exc:
        raise LocalModelError(
            f"Local model request failed: {exc}"
        ) from exc

    content = result.get("message", {}).get("content", "")

    try:
        interpreted = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LocalModelError(
            "The local model did not return valid JSON. Try again."
        ) from exc

    if not isinstance(interpreted, dict):
        raise LocalModelError("The model returned an unexpected JSON structure.")

    requirements = interpreted.get("requirements")
    if not isinstance(requirements, list):
        raise LocalModelError(
            "The model response is missing the requirements list."
        )

    # Validate and normalize the returned requirement records.
    normalized = []

    for index, requirement in enumerate(requirements, start=1):
        if not isinstance(requirement, dict):
            continue

        source_ids = requirement.get("source_ids", [])
        if not isinstance(source_ids, list):
            source_ids = []

        try:
            confidence = float(requirement.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0

        normalized.append({
            "requirement_id": str(
                requirement.get("requirement_id") or f"R{index:03d}"
            ),
            "instruction": str(requirement.get("instruction") or ""),
            "action": str(requirement.get("action") or "unclear").lower(),
            "feature": requirement.get("feature"),
            "property": requirement.get("property"),
            "original_value": requirement.get("original_value"),
            "requested_value": requirement.get("requested_value"),
            "unit": requirement.get("unit"),
            "location_description": requirement.get("location_description"),
            "source_ids": [str(value) for value in source_ids],
            "confidence": max(0.0, min(1.0, confidence)),
            "interpretation_notes": str(
                requirement.get("interpretation_notes") or ""
            ),
        })

    interpreted["requirements"] = normalized
    interpreted["model"] = model
    interpreted["processing_location"] = "localhost"
    return interpreted