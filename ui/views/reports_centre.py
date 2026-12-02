"""Reports Centre workspace."""

from pathlib import Path
import pandas as pd
import streamlit as st

from ui.components.cards import (
    render_kpi_row,
    render_page_header,
    render_section_header,
)
from ui.components.charts import render_benchmark_scaling_chart
from ui.components.compat import render_dataframe
from ui.services.data_loader import (
    PROCESSED_DIR,
    REJECTED_DIR,
    format_bytes,
    list_all_reports,
    load_performance_reports,
    read_report_json,
)


def render():
    """Render the Reports Centre workspace."""
    reports = list_all_reports()
    perf = load_performance_reports()
    comparison = perf.get("comparison", {})

    total_reports = len(reports)
    quality_cnt = sum(1 for r in reports if r["category"] in {"Data Quality", "Dataset Profiling"})
    batch_cnt = sum(1 for r in reports if r["category"] == "Batch Execution")
    bench_cnt = sum(1 for r in reports if r["category"] == "Performance Benchmark")

    render_page_header(
        title="Reports Centre",
        subtitle="Browse, inspect, and export JSON quality, profiling, batch execution, retry, and benchmark artifacts.",
        env_label="ARTIFACT STORE",
        env_value="reports/ & data/processed/",
    )

    render_kpi_row(
        [
            {
                "label": "Total JSON Reports",
                "value": f"{total_reports:,}",
                "delta": format_bytes(sum(r["size_bytes"] for r in reports)),
                "delta_tone": "info",
                "subtext": "Stored in reports/",
                "accent": "#2563EB",
            },
            {
                "label": "Quality & Profiling",
                "value": f"{quality_cnt:,}",
                "delta": "Dataset analytics",
                "delta_tone": "success",
                "subtext": "Quality + profiling JSONs",
                "accent": "#16A34A",
            },
            {
                "label": "Batch Reports",
                "value": f"{batch_cnt:,}",
                "delta": "Execution summaries",
                "delta_tone": "neutral",
                "subtext": "batch_execution_*.json",
                "accent": "#0EA5E9",
            },
            {
                "label": "Benchmarks",
                "value": f"{bench_cnt:,}",
                "delta": (
                    f"{comparison.get('performance_findings', {}).get('highest_throughput', {}).get('files_per_second', '—')} files/s peak"
                    if comparison
                    else "Scale tests"
                ),
                "delta_tone": "info",
                "subtext": "Performance comparison & runs",
                "accent": "#8B5CF6",
            },
        ]
    )

    st.write("")

    tab_browser, tab_bench, tab_exports = st.tabs(
        ["JSON Report Browser", "Performance Benchmarks", "Processed & Rejected CSV Exports"]
    )

    with tab_browser:
        if not reports:
            st.info("No JSON reports found in reports/.")
        else:
            c1, c2 = st.columns([1, 1.5])
            categories = ["All"] + sorted({r["category"] for r in reports})
            cat_filter = c1.selectbox("Report Category", options=categories)
            name_query = c2.text_input("Filter Filename", placeholder="e.g. retail_sales, batch_execution, retry...")

            filtered = reports
            if cat_filter != "All":
                filtered = [r for r in filtered if r["category"] == cat_filter]
            if name_query.strip():
                q = name_query.strip().lower()
                filtered = [r for r in filtered if q in r["file_name"].lower()]

            render_dataframe(
                pd.DataFrame(
                    [
                        {
                            "File Name": r["file_name"],
                            "Category": r["category"],
                            "Size": r["size_human"],
                            "Modified": r["modified_at"],
                        }
                        for r in filtered
                    ]
                ),
                hide_index=True,
                height=220,
            )

            if filtered:
                st.write("")
                selected_name = st.selectbox(
                    "Open Report Inspector",
                    options=[r["file_name"] for r in filtered],
                )
                target = next((r for r in filtered if r["file_name"] == selected_name), None)
                if target:
                    payload, raw_text = read_report_json(target["path"])
                    h_left, h_right = st.columns([3, 1])
                    h_left.caption(f"File: `{target['file_name']}` · Category: {target['category']} · Size: {target['size_human']}")
                    h_right.download_button(
                        label="Download JSON",
                        data=raw_text,
                        file_name=target["file_name"],
                        mime="application/json",
                    )
                    if payload is not None:
                        st.json(payload, expanded=False)
                    else:
                        st.code(raw_text, language="json")

    with tab_bench:
        comp_results = comparison.get("comparison_results", [])
        findings = comparison.get("performance_findings", {})
        if comp_results:
            render_section_header("Benchmark Scaling Curve", "Execution time vs throughput across file scales")
            render_benchmark_scaling_chart(comp_results)
            if findings:
                st.caption(
                    f"Tested {findings.get('total_files_tested', 0):,} files ({findings.get('total_records_tested', 0):,} records) · "
                    f"Overall success rate: {findings.get('overall_success_rate_percentage', 0)}% · "
                    f"Peak throughput: {findings.get('highest_throughput', {}).get('files_per_second', '—')} files/s"
                )
            render_dataframe(pd.DataFrame(comp_results), hide_index=True)
        else:
            st.info("No performance_comparison_report.json found in reports/.")

    with tab_exports:
        csv_paths = []
        for folder, label in [(PROCESSED_DIR, "Processed"), (REJECTED_DIR, "Rejected")]:
            if folder.exists():
                for p in sorted(folder.glob("*.csv"), key=lambda x: x.name.casefold()):
                    if p.is_file():
                        csv_paths.append(
                            {
                                "File Name": p.name,
                                "Folder": label,
                                "Size": format_bytes(p.stat().st_size),
                                "path": str(p),
                            }
                        )
        if csv_paths:
            render_dataframe(
                pd.DataFrame(
                    [{"File Name": c["File Name"], "Folder": c["Folder"], "Size": c["Size"]} for c in csv_paths]
                ),
                hide_index=True,
                height=240,
            )
            chosen_csv = st.selectbox("Select Output CSV to Download", options=[c["File Name"] for c in csv_paths])
            match = next((c for c in csv_paths if c["File Name"] == chosen_csv), None)
            if match:
                csv_bytes = Path(match["path"]).read_bytes()
                st.download_button(
                    label=f"Download {match['File Name']}",
                    data=csv_bytes,
                    file_name=match["File Name"],
                    mime="text/csv",
                )
        else:
            st.info("No processed or rejected CSV artifacts found.")
