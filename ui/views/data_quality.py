"""Data Quality workspace."""

import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_kpi_row,
    render_kv_grid,
    render_page_header,
    render_section_header,
)
from ui.components.charts import (
    render_classification_donut,
    render_issue_breakdown_chart,
    render_quality_scores_chart,
)
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    format_timestamp,
    list_dataset_tables,
    load_dataset_split_csvs,
    load_profiling_reports,
    load_quality_reports,
    preview_sqlite_table,
)


def render():
    """Render the Data Quality workspace."""
    quality_reports = load_quality_reports()
    profiling_reports = load_profiling_reports()
    all_datasets = sorted(set(quality_reports.keys()) | set(profiling_reports.keys()))

    render_page_header(
        title="Data Quality",
        subtitle="Inspect validation rules, 0–100 quality scoring, statistical column profiling, and record-level outcomes.",
        env_label="QUALITY ENGINE",
        env_value=f"{len(all_datasets)} Profiled Datasets",
    )

    if not all_datasets:
        st.info("No quality or profiling reports found in reports/. Run the pipeline to generate quality telemetry.")
        return

    selected_ds = st.selectbox("Select Dataset to Inspect", options=all_datasets, index=0)
    q_rep = quality_reports.get(selected_ds, {})
    p_rep = profiling_reports.get(selected_ds, {})

    qs = q_rep.get("quality_summary", {})
    dqs = qs.get("dataset_quality_summary", {})
    p_sum = p_rep.get("dataset_summary", {})
    t_sum = q_rep.get("transformation_summary", {})
    issue_sum = qs.get("issue_summary", {})

    total_rec = int(qs.get("total_records") or p_sum.get("total_records") or 0)
    valid_rec = int(qs.get("valid_records") or 0)
    warn_rec = int(qs.get("warning_records") or 0)
    rej_rec = int(qs.get("rejected_records") or 0)
    valid_pct = (valid_rec / total_rec * 100) if total_rec > 0 else 0.0

    score = dqs.get("dataset_quality_score")
    grade = dqs.get("dataset_quality_grade", "UNSCORED")
    completeness = p_sum.get("completeness_score")
    if completeness is None:
        completeness = qs.get("missing_value_summary", {}).get("completeness_score")

    val_cfg = qs.get("validation_configuration", {})
    enabled_validators = sum(
        1 for v in val_cfg.values() if isinstance(v, dict) and v.get("enabled")
    )

    render_kpi_row(
        [
            {
                "label": "Quality Score",
                "value": f"{float(score):.1f} / 100" if score is not None else "N/A",
                "delta": grade,
                "delta_tone": "success" if (score or 0) >= 85 else ("warning" if (score or 0) >= 60 else "danger"),
                "subtext": f"Min {dqs.get('minimum_score', '—')} · Max {dqs.get('maximum_score', '—')}",
                "accent": "#16A34A" if (score or 0) >= 85 else "#D97706",
            },
            {
                "label": "Total Records",
                "value": f"{total_rec:,}",
                "delta": f"{valid_pct:.1f}% valid",
                "delta_tone": "success" if valid_pct >= 80 else "warning",
                "subtext": f"V: {valid_rec:,} · W: {warn_rec:,} · R: {rej_rec:,}",
                "accent": "#2563EB",
            },
            {
                "label": "Completeness",
                "value": f"{float(completeness):.1f}%" if completeness is not None else "N/A",
                "delta": f"{p_sum.get('total_columns', len(p_rep.get('column_profiles', {})))} cols",
                "delta_tone": "info",
                "subtext": f"Missing cells: {p_sum.get('missing_cells', qs.get('missing_value_summary', {}).get('missing_cells', 0))}",
                "accent": "#0EA5E9",
            },
            {
                "label": "Total Issues",
                "value": f"{issue_sum.get('total_issues', 0):,}",
                "delta": f"{issue_sum.get('total_affected_records', 0)} rows",
                "delta_tone": "warning" if issue_sum.get("total_issues", 0) else "success",
                "subtext": "Across active validators",
                "accent": "#D97706",
            },
            {
                "label": "Conversion Rate",
                "value": (
                    f"{t_sum['conversion_success_rate_percent']:.1f}%"
                    if t_sum.get("conversion_success_rate_percent") is not None
                    else "N/A"
                ),
                "delta": f"{enabled_validators or 7} validators",
                "delta_tone": "neutral",
                "subtext": f"Generated cols: {t_sum.get('generated_columns', 0)}",
                "accent": "#8B5CF6",
            },
        ]
    )

    st.write("")

    # Charts Row: Record Classification + Issue Breakdown + Cross-Dataset Quality Comparison
    c1, c2, c3 = st.columns([0.95, 1.05, 1.2], gap="medium")

    with c1:
        render_section_header("Classification Split", selected_ds)
        render_classification_donut(valid_rec, warn_rec, rej_rec, title_total="Records")

    with c2:
        render_section_header("Validation Issue Codes", "Frequency by issue type")
        render_issue_breakdown_chart(issue_sum.get("issue_code_counts", {}))

    with c3:
        render_section_header("Dataset Quality Benchmark", "Scores across all scored datasets")
        comp_rows = []
        for ds_name, rep in quality_reports.items():
            ds_score = rep.get("quality_summary", {}).get("dataset_quality_summary", {}).get("dataset_quality_score")
            ds_grade = rep.get("quality_summary", {}).get("dataset_quality_summary", {}).get("dataset_quality_grade", "—")
            if ds_score is not None:
                comp_rows.append({"Dataset": ds_name, "Quality Score": float(ds_score), "Grade": ds_grade})
        render_quality_scores_chart(comp_rows)

    st.write("")

    tab_cols, tab_validators, tab_records, tab_db = st.tabs(
        ["Column Profiling & Schema", "Validation Sub-Summaries", "Record-Level Quality & Splits", "Loaded SQLite Table"]
    )

    with tab_cols:
        col_profiles = p_rep.get("column_profiles", {})
        missing_cols = qs.get("missing_value_summary", {}).get("column_summary", {})
        conv_cols = qs.get("conversion_summary", {}).get("column_summary", {})
        col_names = list(col_profiles.keys()) or list(missing_cols.keys())

        if col_names:
            rows = []
            for cname in col_names:
                prof = col_profiles.get(cname, {})
                miss = missing_cols.get(cname, {})
                conv = conv_cols.get(cname, {})
                samples = prof.get("sample_values", [])
                rows.append(
                    {
                        "Column": cname,
                        "Detected Type": prof.get("data_type", conv.get("data_type", "—")),
                        "Non-Null": prof.get("non_null_count", "—"),
                        "Missing %": prof.get("missing_percentage", miss.get("missing_percentage", 0.0)),
                        "Unique": prof.get("unique_count", "—"),
                        "Uniqueness %": prof.get("uniqueness_percentage", "—"),
                        "Conv Failures": conv.get("failed_conversions", 0),
                        "Sample Values": ", ".join(str(s) for s in samples[:3]) if samples else "—",
                    }
                )
            render_dataframe(pd.DataFrame(rows), hide_index=True)
        else:
            st.info("No column-level profiling metadata available for this dataset.")

        observations = p_rep.get("quality_observations", [])
        if observations:
            render_section_header("Automated Profiling Observations", f"{len(observations)} detected")
            render_dataframe(pd.DataFrame(observations), hide_index=True)

    with tab_validators:
        if qs:
            render_kv_grid(
                [
                    ("Missing Value Rows", qs.get("missing_value_rows", 0)),
                    ("Duplicate Rows", qs.get("duplicate_rows", 0)),
                    ("Empty Rows", qs.get("empty_rows", 0)),
                    ("Conversion Failure Rows", qs.get("conversion_failure_rows", 0)),
                    ("Numeric Outlier Rows", qs.get("numeric_outlier_rows", 0)),
                    ("Numeric Range Violations", qs.get("numeric_range_violation_rows", 0)),
                    ("Invalid Date Rows", qs.get("invalid_date_rows", 0)),
                    ("Future / Chronology Violations", f"{qs.get('future_date_rows', 0)} / {qs.get('chronology_violation_rows', 0)}"),
                    ("Invalid Email Rows", qs.get("invalid_email_rows", 0)),
                    ("Invalid Phone Rows", qs.get("invalid_phone_rows", 0)),
                    ("Report Generated", format_timestamp(q_rep.get("generated_at"))),
                    ("Classification Match Rate", f"{qs.get('classification_audit', {}).get('classification_match_rate', '—')}%"),
                ]
            )
            num_profiles = p_rep.get("profiling_sections", {}).get("numeric_profiles", {})
            if num_profiles:
                render_section_header("Numeric Distribution Statistics", "Mean, Median, IQR, Std Dev")
                num_rows = []
                for col_name, stats in num_profiles.items():
                    num_rows.append(
                        {
                            "Column": col_name,
                            "Count": stats.get("valid_count"),
                            "Mean": round(stats["mean"], 3) if stats.get("mean") is not None else None,
                            "Median": stats.get("median"),
                            "Min": stats.get("minimum"),
                            "Max": stats.get("maximum"),
                            "Std Dev": round(stats["standard_deviation"], 3) if stats.get("standard_deviation") is not None else None,
                            "IQR": stats.get("iqr"),
                        }
                    )
                render_dataframe(pd.DataFrame(num_rows), hide_index=True)
        else:
            st.info("No quality validation summary available for this dataset.")

    with tab_records:
        rec_details = qs.get("record_quality_details", [])
        if rec_details:
            render_section_header("Record-Level Quality Scoring", f"{len(rec_details)} records")
            rec_rows = []
            for item in rec_details[:200]:
                reasons = [r.get("code") for r in item.get("quality_reasons", [])]
                rec_rows.append(
                    {
                        "Row": item.get("row_position"),
                        "Status": item.get("quality_status"),
                        "Score": item.get("quality_score"),
                        "Grade": item.get("quality_grade"),
                        "Total Penalty": item.get("total_penalty"),
                        "Issues": ", ".join(reasons) if reasons else "NONE",
                    }
                )
            render_dataframe(pd.DataFrame(rec_rows), hide_index=True)

        splits = load_dataset_split_csvs(selected_ds)
        split_choice = st.radio(
            "Inspect Classified CSV Output",
            options=["valid", "warnings", "rejected"],
            horizontal=True,
            format_func=lambda k: f"{k.title()} ({splits[k]['total_rows']} rows)",
        )
        chosen_split = splits[split_choice]
        if not chosen_split["df"].empty:
            render_dataframe(chosen_split["df"], hide_index=True)
        else:
            st.info(f"No rows in {split_choice} CSV for '{selected_ds}'.")

    with tab_db:
        tables = {t["table_name"]: t["row_count"] for t in list_dataset_tables()}
        if selected_ds in tables:
            st.caption(f"SQLite table `{selected_ds}` · {tables[selected_ds]:,} persisted rows")
            df_db = preview_sqlite_table(selected_ds, limit=200)
            render_dataframe(df_db, hide_index=True)
        else:
            st.info(f"No table named '{selected_ds}' found in data/universal_pipeline.db.")
