"""Consistent local PDF page rendering and image-difference measurement."""
from __future__ import annotations

from pathlib import Path
import fitz
from PIL import Image, ImageChops, ImageStat


def render_pdf_pages(pdf_path: str | Path, output_dir: str | Path, dpi: int = 144) -> list[Path]:
    """Render every PDF page to PNG at a consistent resolution."""
    pdf_path = Path(pdf_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_paths = []
    scale = dpi / 72.0

    with fitz.open(pdf_path) as pdf:
        for index, page in enumerate(pdf):
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            output = output_dir / f"page_{index + 1:03d}.png"
            pix.save(output)
            output_paths.append(output)
    return output_paths


def compare_page_images(
    first_path: str | Path,
    second_path: str | Path,
    difference_path: str | Path,
    pixel_threshold: int = 28,
) -> dict:
    """Compare two rendered pages; report a visual-change ratio, not correctness."""
    first_path, second_path = Path(first_path), Path(second_path)
    difference_path = Path(difference_path)
    difference_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(first_path) as first_img, Image.open(second_path) as second_img:
        first = first_img.convert("RGB")
        second = second_img.convert("RGB")
        dimensions_match = first.size == second.size
        if not dimensions_match:
            second = second.resize(first.size, Image.Resampling.LANCZOS)

        diff = ImageChops.difference(first, second)
        # Convert each pixel's channel differences to a single intensity.
        gray = diff.convert("L")
        mask = gray.point(lambda value: 255 if value > pixel_threshold else 0)
        changed_pixels = sum(mask.histogram()[1:])
        total_pixels = first.width * first.height
        ratio = changed_pixels / total_pixels if total_pixels else 0.0

        # A contrast-enhanced visual aid, not an annotated engineering markup.
        diff.save(difference_path)

    return {
        "first_page": first_path.name,
        "second_page": second_path.name,
        "dimensions_match": dimensions_match,
        "width": first.width,
        "height": first.height,
        "changed_pixel_ratio": round(ratio, 6),
        "changed_pixel_percent": round(ratio * 100, 3),
        "difference_image": str(difference_path),
        "interpretation": (
            "Visual content differs above the configured pixel threshold."
            if ratio > 0.0005
            else "No substantial pixel-level difference detected at this rendering resolution."
        ),
    }