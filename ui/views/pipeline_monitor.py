"""Pipeline Monitor workspace."""

import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_kpi_row,
    render_kv_grid,
    render_page_header,
    render_section_header,
    render_stage_pipeline_strip,
)
from ui.components.charts import render_stage_duration_chart
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    ORDERED_STAGES,
    format_duration,
    format_timestamp,
    load_execution_history,
    load_execution_statistics,
    load_retry_history,
    load_retry_monitoring_report,
    load_stage_history_for_execution,
    tail_pipeline_log,
)


def render():
    """Render the Pipeline Monitor workspace."""
    executions = load_execution_history(limit=100)
    stats = load_execution_statistics()
    retry_report = load_retry_monitoring_report()
    retry_history = load_retry_history(limit=150)

    render_page_header(
        title="Pipeline Monitor",
        subtitle="Stage-by-stage execution waterfall, retry resilience telemetry, failure diagnostics, and live engine logs.",
        env_label="MONITORED STAGES",
        env_value="7 Universal ETL Stages",
    )

    render_kpi_row(
        [
            {
                "label": "Total Executions",
                "value": f"{stats['total_executions']:,}",
                "delta": f"{stats['running_executions']} active",
                "delta_tone": "info" if stats["running_executions"] else "neutral",
                "subtext": "Tracked in universal_pipeline.db",
                "accent": "#2563EB",
            },
            {
                "label": "Successful Runs",
                "value": f"{stats['successful_executions']:,}",
                "delta": f"{stats['success_rate']:.1f}%",
                "delta_tone": "success",
                "subtext": "Completed without fatal errors",
                "accent": "#16A34A",
            },
            {
                "label": "Failed Runs",
                "value": f"{stats['failed_executions']:,}",
                "delta": "Needs review" if stats["failed_executions"] else "Clean",
                "delta_tone": "danger" if stats["failed_executions"] else "success",
                "subtext": "Full stage tracebacks captured",
                "accent": "#DC2626",
            },
            {
                "label": "Avg Success Duration",
                "value": format_duration(stats["average_success_duration"]),
                "delta": "Per execution",
                "delta_tone": "neutral",
                "subtext": "End-to-end stage latency",
                "accent": "#0EA5E9",
            },
            {
                "label": "Retry Attempts",
                "value": f"{len(retry_history):,}",
                "delta": f"{retry_report.get('successful_recoveries', 0)} recovered",
                "delta_tone": "warning" if retry_history else "neutral",
                "subtext": f"Exhausted: {retry_report.get('exhausted_attempts', 0)} · Non-retryable: {retry_report.get('non_retryable_attempts', 0)}",
                "accent": "#D97706",
            },
        ]
    )

    st.write("")

    if executions:
        labels = [
            f"{e['dataset_name']} | {e['status']} | {format_timestamp(e.get('start_time'))} ({e['execution_id'][:8]})"
            for e in executions
        ]
        selected_idx = st.selectbox(
            "Inspect Pipeline Execution",
            options=list(range(len(executions))),
            format_func=lambda idx: labels[idx],
        )
        selected_exec = executions[selected_idx]
        stages = load_stage_history_for_execution(selected_exec["execution_id"])

        render_section_header(
            "Stage Execution Waterfall",
            f"Execution {selected_exec['execution_id']} · Status: {selected_exec['status']}",
        )
        render_stage_pipeline_strip(stages, ORDERED_STAGES)

        col_chart, col_meta = st.columns([1.25, 1], gap="medium")

        with col_chart:
            render_section_header("Stage Duration Breakdown", "Seconds spent per pipeline stage")
            render_stage_duration_chart(stages)

        with col_meta:
            render_section_header("Execution Diagnostics", "Metadata & record counts")
            render_kv_grid(
                [
                    ("Dataset", selected_exec.get("dataset_name", "—")),
                    ("Status", selected_exec.get("status", "—")),
                    ("Current / Last Stage", selected_exec.get("current_stage") or "—"),
                    ("Failed Stage", selected_exec.get("failed_stage") or "None"),
                    ("Duration", format_duration(selected_exec.get("duration_seconds"))),
                    (
                        "Record Split (V/W/R)",
                        f"{selected_exec.get('valid_records', 0)} / "
                        f"{selected_exec.get('warning_records', 0)} / "
                        f"{selected_exec.get('rejected_records', 0)}",
                    ),
                    ("Started", format_timestamp(selected_exec.get("start_time"))),
                    ("Completed", format_timestamp(selected_exec.get("end_time"))),
                ]
            )
            if selected_exec.get("status") == "FAILED":
                st.error(
                    f"**{selected_exec.get('exception_type', 'Exception')}** at stage "
                    f"`{selected_exec.get('failed_stage', 'UNKNOWN')}`: {selected_exec.get('error_message', '')}"
                )
                if selected_exec.get("traceback_details"):
                    with st.expander("View Persisted Failure Traceback"):
                        st.code(selected_exec["traceback_details"], language="python")
    else:
        st.info("No execution records found in pipeline_execution_history.")
        stages = []

    st.write("")

    tab_stages, tab_retry, tab_logs = st.tabs(
        ["Stage History Table", "Retry & Recovery Telemetry", "Pipeline Engine Logs"]
    )

    with tab_stages:
        if stages:
            df_stages = pd.DataFrame(
                [
                    {
                        "Stage": s.get("stage_name"),
                        "Status": s.get("status"),
                        "Duration": format_duration(s.get("duration_seconds")),
                        "Started": format_timestamp(s.get("start_time")),
                        "Completed": format_timestamp(s.get("end_time")),
                        "Exception": s.get("exception_type") or "—",
                        "Error": s.get("error_message") or "—",
                    }
                    for s in stages
                ]
            )
            render_dataframe(df_stages, hide_index=True)
        else:
            st.info("No stage records for the selected execution.")

    with tab_retry:
        stage_stats = retry_report.get("stage_statistics", {})
        if stage_stats:
            render_section_header("Stage Retry Summary", "From retry_monitoring_report.json")
            stat_rows = [{"Stage": k, **v} for k, v in stage_stats.items()]
            render_dataframe(pd.DataFrame(stat_rows), hide_index=True)
        if retry_history:
            render_section_header("Recent Retry Events", "From pipeline_retry_history")
            df_retry = pd.DataFrame(
                [
                    {
                        "Stage": r.get("stage_name"),
                        "Attempt": r.get("attempt_number"),
                        "Outcome": r.get("outcome"),
                        "Exception": r.get("exception_type") or "—",
                        "Delay (s)": r.get("retry_delay_seconds"),
                        "Execution ID": (r.get("execution_id") or "UNLINKED")[:12],
                        "Timestamp": format_timestamp(r.get("retry_timestamp")),
                        "Error": r.get("error_message") or "—",
                    }
                    for r in retry_history[:100]
                ]
            )
            render_dataframe(df_retry, hide_index=True)
        else:
            st.info("No retry attempts recorded.")

    with tab_logs:
        c1, c2 = st.columns([1, 2])
        line_count = c1.slider("Lines to tail", min_value=30, max_value=300, value=100, step=10)
        level_filter = c2.text_input("Filter log lines (e.g. ERROR, WARNING, EXTRACT)", value="")
        lines = tail_pipeline_log(max_lines=line_count)
        if level_filter.strip():
            needle = level_filter.strip().lower()
            lines = [ln for ln in lines if needle in ln.lower()]
        if lines:
            st.code("\n".join(lines), language="text")
        else:
            st.info("No matching log lines found in logs/pipeline.log.")
