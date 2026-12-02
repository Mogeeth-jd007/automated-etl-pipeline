"""Execution History workspace."""

import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_kpi_row,
    render_kv_grid,
    render_page_header,
    render_section_header,
)
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    format_duration,
    format_timestamp,
    load_batch_reports,
    load_execution_history,
    load_execution_statistics,
    load_stage_history_for_execution,
)


def render():
    """Render the Execution History workspace."""
    executions = load_execution_history(limit=250)
    stats = load_execution_statistics()
    batch_reports = load_batch_reports()

    render_page_header(
        title="Execution History",
        subtitle="Audit historical per-file and batch ETL runs with stage timings, record counts, and failure tracebacks.",
        env_label="AUDIT LEDGER",
        env_value="SQLite + Batch JSON Archive",
    )

    render_kpi_row(
        [
            {
                "label": "Total Executions",
                "value": f"{stats['total_executions']:,}",
                "delta": f"{stats['success_rate']:.1f}% pass",
                "delta_tone": "success" if stats["success_rate"] >= 80 else "warning",
                "subtext": "Per-file tracked executions",
                "accent": "#2563EB",
            },
            {
                "label": "Successful",
                "value": f"{stats['successful_executions']:,}",
                "delta": "Completed",
                "delta_tone": "success",
                "subtext": f"Avg {format_duration(stats['average_success_duration'])}",
                "accent": "#16A34A",
            },
            {
                "label": "Failed",
                "value": f"{stats['failed_executions']:,}",
                "delta": "Diagnosed" if stats["failed_executions"] else "Zero failures",
                "delta_tone": "danger" if stats["failed_executions"] else "success",
                "subtext": "Includes stage error capture",
                "accent": "#DC2626",
            },
            {
                "label": "Records Processed",
                "value": f"{stats['total_records']:,}",
                "delta": f"{stats['valid_records']:,} valid",
                "delta_tone": "info",
                "subtext": f"{stats['warning_records']:,} warn · {stats['rejected_records']:,} rej",
                "accent": "#8B5CF6",
            },
            {
                "label": "Batch Runs",
                "value": f"{len(batch_reports):,}",
                "delta": "Permanent JSON",
                "delta_tone": "neutral",
                "subtext": "reports/batch_execution_*.json",
                "accent": "#0F172A",
            },
        ]
    )

    st.write("")

    tab_exec, tab_batch = st.tabs(["Per-File Execution Ledger", "Batch Execution Archive"])

    with tab_exec:
        if not executions:
            st.info("No execution history records found in data/universal_pipeline.db.")
        else:
            f1, f2, f3 = st.columns([1, 1, 1.5])
            status_filter = f1.selectbox("Status", options=["ALL", "SUCCESS", "FAILED", "RUNNING"])
            datasets = ["ALL"] + sorted({str(e.get("dataset_name", "")) for e in executions if e.get("dataset_name")})
            dataset_filter = f2.selectbox("Dataset", options=datasets)
            search_query = f3.text_input("Search Execution ID / File", placeholder="e.g. retail or 4bfd...")

            filtered = executions
            if status_filter != "ALL":
                filtered = [e for e in filtered if str(e.get("status", "")).upper() == status_filter]
            if dataset_filter != "ALL":
                filtered = [e for e in filtered if e.get("dataset_name") == dataset_filter]
            if search_query.strip():
                q = search_query.strip().lower()
                filtered = [
                    e
                    for e in filtered
                    if q in str(e.get("execution_id", "")).lower()
                    or q in str(e.get("input_file", "")).lower()
                    or q in str(e.get("dataset_name", "")).lower()
                ]

            st.caption(f"Showing {len(filtered)} of {len(executions)} executions")
            df_exec = pd.DataFrame(
                [
                    {
                        "Execution ID": e.get("execution_id"),
                        "Dataset": e.get("dataset_name"),
                        "Status": e.get("status"),
                        "Duration": format_duration(e.get("duration_seconds")),
                        "Total": e.get("total_records", 0),
                        "Valid": e.get("valid_records", 0),
                        "Warning": e.get("warning_records", 0),
                        "Rejected": e.get("rejected_records", 0),
                        "Failed Stage": e.get("failed_stage") or "—",
                        "Started": format_timestamp(e.get("start_time")),
                    }
                    for e in filtered
                ]
            )
            render_dataframe(df_exec, hide_index=True)

            if filtered:
                st.write("")
                render_section_header("Execution Inspector", "Inspect stage timings & error tracebacks")
                chosen_id = st.selectbox(
                    "Select Execution ID",
                    options=[e["execution_id"] for e in filtered],
                    format_func=lambda eid: next(
                        (f"{e['dataset_name']} · {e['status']} · {eid}" for e in filtered if e["execution_id"] == eid),
                        eid,
                    ),
                )
                detail = next((e for e in filtered if e["execution_id"] == chosen_id), None)
                if detail:
                    c_left, c_right = st.columns([1, 1.3], gap="medium")
                    with c_left:
                        render_kv_grid(
                            [
                                ("Execution ID", detail.get("execution_id")),
                                ("Dataset", detail.get("dataset_name")),
                                ("Status", detail.get("status")),
                                ("Input File", detail.get("input_file")),
                                ("Start Time", format_timestamp(detail.get("start_time"))),
                                ("End Time", format_timestamp(detail.get("end_time"))),
                                ("Duration", format_duration(detail.get("duration_seconds"))),
                                ("Failed Stage", detail.get("failed_stage") or "None"),
                            ]
                        )
                        if detail.get("status") == "FAILED":
                            st.error(
                                f"{detail.get('exception_type', 'Error')}: {detail.get('error_message', '')}"
                            )
                            if detail.get("traceback_details"):
                                with st.expander("Full Python Traceback"):
                                    st.code(detail["traceback_details"], language="python")
                    with c_right:
                        stages = load_stage_history_for_execution(chosen_id)
                        if stages:
                            render_dataframe(
                                pd.DataFrame(
                                    [
                                        {
                                            "Stage": s.get("stage_name"),
                                            "Status": s.get("status"),
                                            "Duration": format_duration(s.get("duration_seconds")),
                                            "Error": s.get("error_message") or "—",
                                        }
                                        for s in stages
                                    ]
                                ),
                                hide_index=True,
                            )
                        else:
                            st.info("No stage history recorded for this execution.")

    with tab_batch:
        if not batch_reports:
            st.info("No batch execution reports found.")
        else:
            b_status = st.selectbox(
                "Filter Batch Status",
                options=["ALL", "SUCCESS", "COMPLETED_WITH_ERRORS", "RUNNING"],
            )
            b_filtered = batch_reports
            if b_status != "ALL":
                b_filtered = [b for b in b_filtered if str(b.get("status", "")).upper() == b_status]

            df_batches = pd.DataFrame(
                [
                    {
                        "Batch ID": b.get("batch_id"),
                        "Status": b.get("status"),
                        "Total Files": b.get("total_files", 0),
                        "Successful": b.get("successful", 0),
                        "Skipped": b.get("skipped", 0),
                        "Failed": b.get("failed", 0),
                        "Duration": format_duration(b.get("duration_seconds")),
                        "Completed": format_timestamp(b.get("completed_at")),
                    }
                    for b in b_filtered
                ]
            )
            render_dataframe(df_batches, hide_index=True)

            if b_filtered:
                chosen_batch_id = st.selectbox(
                    "Inspect Batch File Outcomes",
                    options=[b.get("batch_id") for b in b_filtered],
                )
                batch_obj = next((b for b in b_filtered if b.get("batch_id") == chosen_batch_id), None)
                if batch_obj and batch_obj.get("results"):
                    render_dataframe(pd.DataFrame(batch_obj["results"]), hide_index=True)
