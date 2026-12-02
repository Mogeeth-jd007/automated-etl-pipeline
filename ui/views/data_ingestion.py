"""Data Ingestion workspace."""

import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_kpi_row,
    render_page_header,
    render_section_header,
)
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    format_bytes,
    format_timestamp,
    load_csv_preview,
    load_file_registry,
    load_raw_inventory,
)
from ui.services.pipeline_runner import (
    save_uploaded_csv,
    trigger_batch_pipeline,
    trigger_single_pipeline,
)


def render():
    """Render the Data Ingestion workspace."""
    inventory = load_raw_inventory()
    registry = load_file_registry()

    total_files = len(inventory)
    processed_count = sum(1 for i in inventory if i["registry_status"] == "PROCESSED")
    pending_count = total_files - processed_count
    total_size = sum(i["size_bytes"] for i in inventory)

    render_page_header(
        title="Data Ingestion",
        subtitle="Inspect incoming CSV datasets, verify SHA-256 deduplication status, upload new files, and trigger ETL runs.",
        env_label="RAW LANDING ZONE",
        env_value="data/raw/*.csv",
    )

    render_kpi_row(
        [
            {
                "label": "Raw CSV Files",
                "value": f"{total_files:,}",
                "delta": "Active landing zone",
                "delta_tone": "info",
                "subtext": "Discovered in data/raw/",
                "accent": "#2563EB",
            },
            {
                "label": "Registry Matched",
                "value": f"{processed_count:,}",
                "delta": "Deduplicated",
                "delta_tone": "success",
                "subtext": "SHA-256 already processed",
                "accent": "#16A34A",
            },
            {
                "label": "New / Pending",
                "value": f"{pending_count:,}",
                "delta": "Ready to ingest" if pending_count else "Up to date",
                "delta_tone": "warning" if pending_count else "success",
                "subtext": "Not yet in processing registry",
                "accent": "#D97706",
            },
            {
                "label": "Landing Volume",
                "value": format_bytes(total_size),
                "delta": f"{len(registry)} historical hashes",
                "delta_tone": "neutral",
                "subtext": "Total raw CSV payload",
                "accent": "#0F172A",
            },
        ]
    )

    st.write("")

    # Upload + Run Controls
    col_upload, col_run = st.columns([1.05, 1], gap="medium")

    with col_upload:
        render_section_header("Upload Incoming CSV", "Stage a CSV file into data/raw/")
        with st.container(border=True):
            uploaded = st.file_uploader(
                "Choose a CSV dataset",
                type=["csv"],
                accept_multiple_files=False,
                help="Uploaded files are sanitized and saved to data/raw/ without modifying existing ETL logic.",
            )
            overwrite = st.checkbox("Overwrite if filename already exists in data/raw/", value=False)
            if uploaded is not None:
                if st.button("Save CSV to Landing Zone", type="primary", key="btn_save_upload"):
                    res = save_uploaded_csv(uploaded, overwrite=overwrite)
                    if res["saved"]:
                        st.success(res["message"])
                        st.rerun()
                    else:
                        st.warning(res["message"])

    with col_run:
        render_section_header("Pipeline Execution Triggers", "Invoke Universal ETL Engine on staged files")
        with st.container(border=True):
            file_names = [item["file_name"] for item in inventory]
            selected_file = st.selectbox(
                "Target CSV file for single-file execution",
                options=file_names if file_names else ["(No CSV files found)"],
                disabled=not bool(file_names),
            )
            b1, b2 = st.columns(2)
            run_single = b1.button(
                "Run Selected File",
                type="primary",
                disabled=not bool(file_names),
                key="btn_run_single",
            )
            run_batch = b2.button(
                "Run Full Batch (data/raw)",
                disabled=not bool(file_names),
                key="btn_run_batch",
            )

            if run_single and file_names:
                with st.spinner(f"Executing universal ETL pipeline on {selected_file}..."):
                    outcome = trigger_single_pipeline(selected_file)
                st.session_state["last_ingestion_run"] = ("single", selected_file, outcome)
                st.rerun()

            if run_batch and file_names:
                with st.spinner("Executing batch processor across data/raw/..."):
                    outcome = trigger_batch_pipeline()
                st.session_state["last_ingestion_run"] = ("batch", "data/raw", outcome)
                st.rerun()

    # Display latest trigger result if present
    last_run = st.session_state.get("last_ingestion_run")
    if last_run:
        mode, target_label, outcome = last_run
        st.write("")
        if outcome.get("ok"):
            res = outcome.get("result") or {}
            status = res.get("status", "COMPLETED")
            if status == "SKIPPED_DUPLICATE":
                st.info(f"[{mode.upper()}] {target_label} -> SKIPPED_DUPLICATE (unchanged SHA-256 fingerprint).")
            else:
                st.success(f"[{mode.upper()}] {target_label} finished with status: {status}")
        else:
            st.error(
                f"[{mode.upper()}] {target_label} failed ({outcome.get('exception_type', 'Error')}): "
                f"{outcome.get('error', 'Unknown error')}"
            )
        if outcome.get("stdout"):
            with st.expander("View Execution Console Output", expanded=False):
                st.code(outcome["stdout"], language="text")

    st.write("")

    # Inventory + Registry Tabs
    tab_inv, tab_reg, tab_preview = st.tabs(
        ["Raw Directory Inventory", "File Processing Registry", "Raw CSV Preview"]
    )

    with tab_inv:
        if inventory:
            df_inv = pd.DataFrame(
                [
                    {
                        "File Name": item["file_name"],
                        "Dataset": item["dataset"],
                        "Size": item["size_human"],
                        "Registry Status": item["registry_status"],
                        "Records Processed": item["records_processed"] if item["records_processed"] is not None else "—",
                        "SHA-256 (Prefix)": item["sha256"][:16] + "..." if item["sha256"] else "—",
                        "Modified": item["modified_at"],
                    }
                    for item in inventory
                ]
            )
            render_dataframe(df_inv, hide_index=True)
        else:
            st.info("No CSV files currently exist in data/raw/.")

    with tab_reg:
        if registry:
            df_reg = pd.DataFrame(
                [
                    {
                        "File Name": r.get("file_name"),
                        "Dataset": r.get("dataset_name"),
                        "Records": r.get("records_processed"),
                        "Execution ID": r.get("execution_id"),
                        "SHA-256": (r.get("file_hash") or "")[:20] + "...",
                        "Processed At": format_timestamp(r.get("processed_at")),
                    }
                    for r in registry
                ]
            )
            render_dataframe(df_reg, hide_index=True)
        else:
            st.info("No entries found in file_processing_history.")

    with tab_preview:
        if inventory:
            chosen = st.selectbox(
                "Inspect Raw CSV Contents",
                options=[i["file_name"] for i in inventory],
                key="raw_preview_select",
            )
            match = next((i for i in inventory if i["file_name"] == chosen), None)
            if match:
                df_prev, total_rows = load_csv_preview(match["path"], max_rows=100)
                st.caption(
                    f"Showing up to 100 of {total_rows:,} rows · {len(df_prev.columns)} columns · Size: {match['size_human']}"
                )
                render_dataframe(df_prev, hide_index=True)
        else:
            st.info("Upload or place a CSV in data/raw/ to preview it.")
