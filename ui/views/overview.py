"""Operations Overview workspace."""

import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_dataset_quality_table,
    render_distribution_bars,
    render_kpi_row,
    render_kv_grid,
    render_page_header,
    render_section_header,
)
from ui.components.charts import (
    render_batch_outcome_trend,
    render_classification_donut,
)
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    format_duration,
    format_timestamp,
    list_dataset_tables,
    load_batch_reports,
    load_execution_statistics,
    load_quality_reports,
    load_raw_inventory,
)


def render():
    """Render the Operations Overview workspace."""
    batch_reports = load_batch_reports()
    raw_inventory = load_raw_inventory()
    exec_stats = load_execution_statistics()
    quality_reports = load_quality_reports()
    dataset_tables = list_dataset_tables()

    latest = batch_reports[0] if batch_reports else None
    latest_status = latest.get("status", "NO_RUNS") if latest else "NO_RUNS"

    render_page_header(
        title="Operations Overview",
        subtitle="Executive telemetry across ingestion, execution health, batch throughput, and dataset quality.",
        env_label="REPORTING SOURCE",
        env_value="SQLite Telemetry + JSON Reports",
        badge_status=latest_status if latest else None,
    )

    scores = []
    for rep in quality_reports.values():
        dq = rep.get("quality_summary", {}).get("dataset_quality_summary", {})
        if dq.get("dataset_quality_score") is not None:
            scores.append(float(dq["dataset_quality_score"]))
    avg_quality = (sum(scores) / len(scores)) if scores else None

    pending_raw = sum(1 for item in raw_inventory if item["registry_status"] != "PROCESSED")

    render_kpi_row(
        [
            {
                "label": "Incoming CSVs",
                "value": f"{len(raw_inventory):,}",
                "delta": f"{pending_raw} pending" if pending_raw else "All synced",
                "delta_tone": "warning" if pending_raw else "success",
                "subtext": "Files in data/raw/",
                "accent": "#2563EB",
            },
            {
                "label": "Recorded Batches",
                "value": f"{len(batch_reports):,}",
                "delta": latest_status if latest else "None",
                "delta_tone": "success" if latest_status == "SUCCESS" else "warning",
                "subtext": "Batch execution reports",
                "accent": "#0EA5E9",
            },
            {
                "label": "Pipeline Runs",
                "value": f"{exec_stats['total_executions']:,}",
                "delta": f"{exec_stats['success_rate']:.1f}% pass",
                "delta_tone": "success" if exec_stats["success_rate"] >= 80 else "warning",
                "subtext": f"{exec_stats['failed_executions']} failed · avg {format_duration(exec_stats['average_success_duration'])}",
                "accent": "#16A34A",
            },
            {
                "label": "Avg Quality Score",
                "value": f"{avg_quality:.1f}" if avg_quality is not None else "N/A",
                "delta": f"{len(scores)} scored" if scores else "Unscored",
                "delta_tone": "success" if (avg_quality or 0) >= 85 else "warning",
                "subtext": "Across profiled datasets",
                "accent": "#8B5CF6",
            },
            {
                "label": "Records Evaluated",
                "value": f"{exec_stats['total_records']:,}",
                "delta": f"{exec_stats['rejected_records']:,} rejected",
                "delta_tone": "danger" if exec_stats["rejected_records"] > 0 else "success",
                "subtext": f"{exec_stats['valid_records']:,} valid · {exec_stats['warning_records']:,} warning",
                "accent": "#D97706",
            },
            {
                "label": "SQLite Tables",
                "value": f"{len(dataset_tables):,}",
                "delta": f"{sum(t['row_count'] for t in dataset_tables):,} rows",
                "delta_tone": "info",
                "subtext": "universal_pipeline.db",
                "accent": "#0F172A",
            },
        ]
    )

    st.write("")

    # Row 1: Batch Trend + Record Classification Donut
    col_trend, col_donut = st.columns([1.45, 1], gap="medium")

    with col_trend:
        render_section_header("Batch Outcome Trend", "Recent batch runs (Successful / Skipped / Failed)")
        render_batch_outcome_trend(batch_reports)

    with col_donut:
        render_section_header("Cumulative Record Classification", "All tracked pipeline executions")
        render_classification_donut(
            exec_stats["valid_records"],
            exec_stats["warning_records"],
            exec_stats["rejected_records"],
            title_total="Records",
        )

    st.write("")

    # Row 2: Latest Batch Execution Details + Latest Batch Distribution + Quality Leaderboard
    col_latest, col_dist, col_qual = st.columns([1.05, 0.85, 1.35], gap="medium")

    with col_latest:
        render_section_header("Latest Batch Execution", "Most recent batch summary")
        if latest:
            render_kv_grid(
                [
                    ("Batch ID", latest.get("batch_id", "N/A")),
                    ("Status", latest.get("status", "UNKNOWN")),
                    ("Files Discovered", latest.get("total_files", 0)),
                    ("Duration", format_duration(latest.get("duration_seconds", 0))),
                    ("Started", format_timestamp(latest.get("started_at"))),
                    ("Completed", format_timestamp(latest.get("completed_at"))),
                ]
            )
        else:
            st.info("No batch execution reports are available.")

    with col_dist:
        render_section_header("Latest Batch Distribution", "File outcome breakdown")
        if latest:
            total_files = int(latest.get("total_files", 0) or 0)
            render_distribution_bars(
                [
                    ("Successful", int(latest.get("successful", 0) or 0), "#16A34A"),
                    ("Duplicates Skipped", int(latest.get("skipped", 0) or 0), "#2563EB"),
                    ("Failed", int(latest.get("failed", 0) or 0), "#DC2626"),
                ],
                total=total_files,
            )
        else:
            st.info("Batch distribution will appear after a batch run.")

    with col_qual:
        render_section_header("Dataset Quality Snapshot", "Latest quality reports")
        if quality_reports:
            q_rows = []
            for ds_name, rep in list(quality_reports.items())[:8]:
                qs = rep.get("quality_summary", {})
                dqs = qs.get("dataset_quality_summary", {})
                q_rows.append(
                    {
                        "Dataset": ds_name,
                        "Score": dqs.get("dataset_quality_score"),
                        "Grade": dqs.get("dataset_quality_grade", "—"),
                        "Valid": qs.get("valid_records", 0),
                        "Warn": qs.get("warning_records", 0),
                        "Rej": qs.get("rejected_records", 0),
                    }
                )
            render_dataset_quality_table(q_rows)
        else:
            st.info("No quality reports found.")

    st.write("")

    # Row 3: Tabbed tables
    tab_batches, tab_files = st.tabs(["Recent Batch Executions", "Latest Batch File Results"])

    with tab_batches:
        if batch_reports:
            history = [
                {
                    "Batch ID": rep.get("batch_id", "N/A"),
                    "Status": rep.get("status", "UNKNOWN"),
                    "Files": rep.get("total_files", 0),
                    "Successful": rep.get("successful", 0),
                    "Skipped": rep.get("skipped", 0),
                    "Failed": rep.get("failed", 0),
                    "Duration": format_duration(rep.get("duration_seconds", 0)),
                    "Completed": format_timestamp(rep.get("completed_at")),
                }
                for rep in batch_reports[:12]
            ]
            render_dataframe(pd.DataFrame(history), hide_index=True)
        else:
            st.info("No batch execution history found.")

    with tab_files:
        if latest and latest.get("results"):
            file_rows = [
                {
                    "File": item.get("file", "Unknown"),
                    "Status": item.get("status", "UNKNOWN"),
                    "Execution ID": item.get("execution_id") or "—",
                    "Error": item.get("error") or "—",
                }
                for item in latest["results"]
            ]
            render_dataframe(pd.DataFrame(file_rows), hide_index=True)
        else:
            st.info("No file processing details in the latest batch.")
