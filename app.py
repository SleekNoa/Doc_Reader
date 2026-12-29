"""Local Streamlit interface for PDF drawing revision review."""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from config import APP_NAME, MAX_PDF_MB, WORKSPACE_DIR
from document_io import DocumentError, REQUIRED_DOCUMENTS, create_review_workspace, inspect_pdf
from drawing_processor import process_review
from redline_interpretation import interpret_redline_pdf

st.set_page_config(page_title=APP_NAME, page_icon="📐", layout="wide")
st.title("Drawing Review")
st.caption("Local PDF intake, drawing identity checks, visual comparison, and redline interpretation.")

st.info(
    "This stage checks likely drawing identity, highlights visual differences, "
    "and interprets redline instructions. It does not yet verify engineering correctness."
)

st.subheader("Create a review")
st.write("Upload the original, redlined, and revised drawing PDFs.")

with st.form("review_upload_form", clear_on_submit=False):
    project_name = st.text_input("Review name", value="drawing_review")
    col1, col2, col3 = st.columns(3)
    with col1:
        original_file = st.file_uploader("1. Original drawing", type=["pdf"], key="original_pdf")
    with col2:
        redline_file = st.file_uploader("2. Redlined drawing", type=["pdf"], key="redlines_pdf")
    with col3:
        revised_file = st.file_uploader("3. Revised drawing", type=["pdf"], key="revised_pdf")
    submitted = st.form_submit_button(
        "Validate PDFs and create review workspace",
        type="primary",
        use_container_width=True,
    )

if submitted:
    uploads = {"original": original_file, "redlines": redline_file, "revised": revised_file}
    missing = [key for key, value in uploads.items() if value is None]
    if missing:
        st.error("Please provide all three PDFs. Missing: " + ", ".join(missing))
    else:
        try:
            payloads = {key: (upload.name, upload.getvalue()) for key, upload in uploads.items()}
            infos = {
                key: inspect_pdf(data, filename)
                for key, (filename, data) in payloads.items()
            }
            workspace = create_review_workspace(payloads, project_name)
            st.session_state["last_workspace_path"] = str(workspace)
            st.success("Review workspace created successfully.")
            for key in REQUIRED_DOCUMENTS:
                info = infos[key]
                st.write(
                    f"**{key.capitalize()}**: {info.filename} · {info.page_count} page(s) · "
                    f"{info.size_bytes / 1024:.1f} KB · SHA-256 `{info.sha256[:12]}…`"
                )
        except DocumentError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Unexpected application error: {exc}")

last_workspace = st.session_state.get("last_workspace_path")
workspace_choices = []
if WORKSPACE_DIR.exists():
    workspace_choices = sorted(
        [path for path in WORKSPACE_DIR.iterdir() if path.is_dir() and (path / "manifest.json").is_file()],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

if workspace_choices:
    st.divider()
    st.subheader("Process a review")
    labels = {str(path): f"{path.name}" for path in workspace_choices}
    default = last_workspace if last_workspace in labels else str(workspace_choices[0])
    selected = st.selectbox(
        "Review workspace",
        options=list(labels.keys()),
        index=list(labels.keys()).index(default),
        format_func=lambda value: labels[value],
    )
    st.caption(f"Workspace: {selected}")
    if st.button("Analyze drawing identity and visual differences", type="primary"):
        try:
            with st.spinner("Rendering pages and comparing local PDF content..."):
                report = process_review(selected)
            st.session_state["last_analysis_report"] = report
            st.success("Initial document analysis completed.")
        except Exception as exc:
            st.error(f"Analysis failed: {exc}")

report = st.session_state.get("last_analysis_report")
if report:
    st.divider()
    st.subheader("Drawing identity check")
    identity = report["drawing_identity"]["comparison"]
    status = identity["status"]
    if status == "candidate_match":
        st.success("Candidate drawing identifiers overlap. Manual confirmation is still required.")
    elif status == "potential_mismatch":
        st.error("Potential drawing identity mismatch. Confirm the documents before proceeding.")
    else:
        st.warning("Drawing identity could not be established automatically.")
    st.write(identity["explanation"])
    for role, candidates in identity["documents"].items():
        st.write(f"**{role.capitalize()} candidates:** {', '.join(candidates) if candidates else 'None extracted'}")

    st.subheader("Visual comparisons")
    for pair_name, comparison in report["visual_comparisons"].items():
        st.markdown(f"**{comparison['left_document']} vs {comparison['right_document']}**")
        if not comparison["page_count_matches"]:
            st.warning(
                f"Page counts differ: {comparison['left_page_count']} vs "
                f"{comparison['right_page_count']}."
            )
        for page_result in comparison["pages"]:
            st.write(
                f"Page {page_result['first_page']}: "
                f"{page_result['changed_pixel_percent']:.3f}% changed pixels. "
                f"{page_result['interpretation']}"
            )
            diff_path = Path(page_result["difference_image"])
            if diff_path.is_file():
                st.image(str(diff_path), caption=f"{pair_name}: visual difference image", use_container_width=True)

    st.subheader("Analysis report")
    st.json(report)
    report_path = report.get("report_path")
    if report_path and Path(report_path).is_file():
        st.download_button(
            "Download analysis_report.json",
            data=Path(report_path).read_bytes(),
            file_name="analysis_report.json",
            mime="application/json",
        )

    st.divider()
    st.subheader("Redline interpretation")

    if st.button(
        "Interpret redlines with local AI",
        type="primary",
        key="interpret_redlines_button",
    ):
        try:
            with st.spinner("Interpreting redlines with the local model..."):
                interpretation_report = interpret_redline_pdf(
                    redline_pdf=Path(selected) / "redlines.pdf",
                    workspace_path=selected,
                )

            st.session_state["redline_interpretation"] = interpretation_report
            st.success("Redline interpretation completed.")

        except Exception as exc:
            st.error(f"Redline interpretation failed: {exc}")

    interpretation_report = st.session_state.get("redline_interpretation")

    if interpretation_report:
        interpretation = interpretation_report["interpretation"]
        requirements = interpretation.get("requirements", [])

        st.write(
            f"**Requirements identified:** {len(requirements)}"
        )

        if not requirements:
            st.warning(
                "No clear change requirements were identified. "
                "Review the extracted content and PDF quality."
            )

        for requirement in requirements:
            with st.expander(
                f"{requirement['requirement_id']}: "
                f"{requirement['instruction'] or 'Unclear instruction'}"
            ):
                st.write(f"**Action:** {requirement['action']}")
                st.write(f"**Feature:** {requirement['feature'] or 'Not identified'}")
                st.write(f"**Property:** {requirement['property'] or 'Not identified'}")
                st.write(f"**Original value:** {requirement['original_value']}")
                st.write(f"**Requested value:** {requirement['requested_value']}")
                st.write(f"**Unit:** {requirement['unit'] or 'Not identified'}")
                st.write(
                    f"**Location:** "
                    f"{requirement['location_description'] or 'Not identified'}"
                )
                st.write(f"**Source references:** {', '.join(requirement['source_ids'])}")
                st.write(f"**Confidence:** {requirement['confidence']:.0%}")
                st.write(
                    f"**Interpretation notes:** "
                    f"{requirement['interpretation_notes'] or 'None'}"
                )

        report_path = interpretation_report["report_path"]

        st.download_button(
            "Download redline interpretation report",
            data=Path(report_path).read_bytes(),
            file_name="redline_interpretation.json",
            mime="application/json",
        )

st.divider()
st.caption(
    f"Local workspace: {WORKSPACE_DIR} · Maximum PDF size: {MAX_PDF_MB} MB per file · "
    "No cloud AI; local Ollama model for interpretation."
)