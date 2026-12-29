# Drawing Review

A local Windows application for organizing and performing an initial comparison of three engineering drawing PDFs:

1. Original drawing before changes
2. Redlined drawing containing requested changes
3. Revised drawing after changes

## Current capabilities

- Validates PDF files and stores them in a local review workspace.
- Records SHA-256 hashes to distinguish byte-identical files.
- Extracts likely drawing-number candidates from selectable PDF text and the embedded PDF title basename.
- Flags a potential identity mismatch when candidate identifiers do not overlap.
- Renders pages at a consistent resolution.
- Compares original vs redlines and original vs revised at the pixel level.
- Saves `processing/analysis_report.json` and visual difference images.
- **Interprets redline instructions using a local Ollama model** (qwen2.5:3b by default).
- **Extracts structured change requirements** with action, feature, property, values, and confidence.

## Important limitations

This is an initial document-analysis layer, not an engineering verification system.

- Drawing-number extraction is heuristic. It may identify unrelated numbers in notes, dimensions, part lists, or title blocks.
- Scanned PDFs and raster-only title blocks are not OCR'd in this stage.
- Pixel differences can be caused by line weights, font rendering, scaling, or page shifts.
- Redline interpretation works only with selectable PDF text and PDF annotations. Scanned/handwritten markups require OCR.
- Model interpretations require human review.
- Extracted requirements are not yet verified against the revised drawing.
- A visual difference is not an engineering pass/fail result. Manual confirmation remains required.

## Windows installation

Open PowerShell in the project directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run this for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Ollama setup (for redline interpretation)

Install Ollama from https://ollama.com and pull the default model:

```powershell
ollama pull qwen2.5:3b
```

Start the local Ollama service:

```powershell
ollama serve
```

## Run

```powershell
streamlit run app.py
```

Upload all three PDFs, create a workspace, then select that workspace under **Process a review** and click **Analyze drawing identity and visual differences**. After analysis, you can click **Interpret redlines with local AI** to extract structured change requirements.

## Test

```powershell
python -m pytest -q
```

## Workspace layout

```text
workspace/
  drawing_review_<id>/
    original.pdf
    redlines.pdf
    revised.pdf
    manifest.json
    processing/
      analysis_report.json
      redline_extraction.json
      redline_interpretation.json
      rendered/
        original/
        redlines/
        revised/
      differences/
        original_vs_redlines/
        original_vs_revised/
```

All processing runs locally. The redline interpretation uses a local Ollama model with no cloud AI calls.