"""Chart builders using Plotly (when available) with Altair/Streamlit fallbacks."""

import pandas as pd
import streamlit as st

from .compat import render_altair, render_plotly

try:
    import plotly.graph_objects as go
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

try:
    import altair as alt
    HAS_ALTAIR = True
except ImportError:
    HAS_ALTAIR = False


PALETTE = {
    "primary": "#2563EB",
    "success": "#16A34A",
    "warning": "#D97706",
    "danger": "#DC2626",
    "slate": "#64748B",
    "navy": "#0F172A",
    "text": "#334155",
    "muted": "#64748B",
    "axis_line": "#CBD5E1",
    "grid": "#E2E8F0",
    "surface": "#FFFFFF",
}

FONT_FAMILY = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"


def _apply_plotly_layout(fig, height=290, show_legend=True):
    """Apply consistent plotly_white styling for light workspace integration."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=14, r=16, t=34 if show_legend else 16, b=18),
        paper_bgcolor=PALETTE["surface"],
        plot_bgcolor=PALETTE["surface"],
        font=dict(family=FONT_FAMILY, size=12, color=PALETTE["text"]),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=11.5, color=PALETTE["text"]),
            itemsizing="constant",
        ),
        hoverlabel=dict(
            bgcolor=PALETTE["navy"],
            bordercolor=PALETTE["navy"],
            font=dict(family=FONT_FAMILY, size=12, color="#FFFFFF"),
        ),
        xaxis=dict(
            showgrid=False,
            linecolor=PALETTE["axis_line"],
            tickfont=dict(size=11, color=PALETTE["muted"]),
            title_font=dict(size=11.5, color=PALETTE["text"]),
            automargin=True,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=PALETTE["grid"],
            gridwidth=1,
            zeroline=True,
            zerolinecolor=PALETTE["axis_line"],
            linecolor=PALETTE["axis_line"],
            tickfont=dict(size=11, color=PALETTE["muted"]),
            title_font=dict(size=11.5, color=PALETTE["text"]),
            automargin=True,
        ),
    )
    return fig


def _style_altair_light(chart, height=270):
    """Apply consistent clean white styling to Altair fallback charts."""
    return (
        chart.properties(height=height)
        .configure(background=PALETTE["surface"], font=FONT_FAMILY)
        .configure_view(fill=PALETTE["surface"], stroke=None, strokeWidth=0)
        .configure_axis(
            labelColor=PALETTE["muted"],
            titleColor=PALETTE["text"],
            gridColor=PALETTE["grid"],
            domainColor=PALETTE["axis_line"],
            tickColor=PALETTE["axis_line"],
            labelFontSize=11,
            titleFontSize=11.5,
        )
        .configure_legend(
            labelColor=PALETTE["text"],
            titleColor=PALETTE["text"],
            labelFontSize=11.5,
            orient="top",
        )
    )


def render_batch_outcome_trend(batch_reports):
    """Stacked bar chart of Successful, Skipped, Failed across recent batches."""
    if not batch_reports:
        st.info("No batch execution data available to chart.")
        return

    ordered = list(reversed(batch_reports[:12]))
    rows = []
    for idx, rep in enumerate(ordered, start=1):
        full_id = str(rep.get("batch_id", "N/A"))
        short_id = full_id[:6] if full_id != "N/A" else f"B{idx}"
        completed = str(rep.get("completed_at") or rep.get("started_at") or "")[:16].replace("T", " ")
        rows.append(
            {
                "Label": f"B{idx}",
                "Batch ID": full_id,
                "Short": short_id,
                "Timestamp": completed or "N/A",
                "Successful": int(rep.get("successful", 0) or 0),
                "Skipped": int(rep.get("skipped", 0) or 0),
                "Failed": int(rep.get("failed", 0) or 0),
            }
        )
    df = pd.DataFrame(rows)

    if HAS_PLOTLY:
        fig = go.Figure()
        custom = list(zip(df["Batch ID"], df["Timestamp"]))
        for col, color in [
            ("Successful", PALETTE["success"]),
            ("Skipped", PALETTE["primary"]),
            ("Failed", PALETTE["danger"]),
        ]:
            fig.add_bar(
                name=col,
                x=df["Label"],
                y=df[col],
                marker_color=color,
                customdata=custom,
                hovertemplate=(
                    "<b>%{x}</b> · %{customdata[0]}<br>"
                    "Time: %{customdata[1]}<br>"
                    f"{col}: %{{y:,}} files<extra></extra>"
                ),
            )
        _apply_plotly_layout(fig, height=290, show_legend=True)
        fig.update_layout(barmode="stack", bargap=0.34)
        fig.update_xaxes(
            type="category",
            title_text=f"Recent Batches (B1 oldest → B{len(df)} latest)",
            tickangle=0,
        )
        fig.update_yaxes(title_text="Files", rangemode="tozero", tickformat="d")
        render_plotly(fig)
    elif HAS_ALTAIR:
        melted = df.melt(
            id_vars=["Label", "Batch ID", "Timestamp"],
            value_vars=["Successful", "Skipped", "Failed"],
            var_name="Outcome",
            value_name="Files",
        )
        color_scale = alt.Scale(
            domain=["Successful", "Skipped", "Failed"],
            range=[PALETTE["success"], PALETTE["primary"], PALETTE["danger"]],
        )
        chart = (
            alt.Chart(melted)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X(
                    "Label:N",
                    sort=None,
                    axis=alt.Axis(
                        labelAngle=0,
                        title=f"Recent Batches (B1 → B{len(df)})",
                    ),
                ),
                y=alt.Y("Files:Q", title="Files"),
                color=alt.Color("Outcome:N", scale=color_scale, legend=alt.Legend(orient="top")),
                tooltip=["Label", "Batch ID", "Timestamp", "Outcome", "Files"],
            )
        )
        render_altair(_style_altair_light(chart, height=280))
    else:
        st.bar_chart(df.set_index("Label")[["Successful", "Skipped", "Failed"]])


def render_classification_donut(valid_count, warning_count, rejected_count, title_total="Records"):
    """Donut chart for Valid / Warning / Rejected distribution."""
    total = int(valid_count) + int(warning_count) + int(rejected_count)
    if total == 0:
        st.info("No classified records available.")
        return

    labels = ["Valid", "Warning", "Rejected"]
    values = [int(valid_count), int(warning_count), int(rejected_count)]
    colors = [PALETTE["success"], PALETTE["warning"], PALETTE["danger"]]

    if HAS_PLOTLY:
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=labels,
                    values=values,
                    hole=0.64,
                    sort=False,
                    marker=dict(colors=colors, line=dict(color=PALETTE["surface"], width=2.5)),
                    textinfo="percent",
                    textfont=dict(size=11.5, color="#FFFFFF", family=FONT_FAMILY),
                    hovertemplate="<b>%{label}</b><br>%{value:,} records (%{percent})<extra></extra>",
                )
            ]
        )
        fig.update_layout(
            template="plotly_white",
            height=290,
            margin=dict(l=12, r=12, t=16, b=36),
            paper_bgcolor=PALETTE["surface"],
            plot_bgcolor=PALETTE["surface"],
            font=dict(family=FONT_FAMILY, size=12, color=PALETTE["text"]),
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.04,
                xanchor="center",
                x=0.5,
                bgcolor="rgba(255,255,255,0)",
                font=dict(size=11.5, color=PALETTE["text"]),
            ),
            hoverlabel=dict(
                bgcolor=PALETTE["navy"],
                bordercolor=PALETTE["navy"],
                font=dict(family=FONT_FAMILY, size=12, color="#FFFFFF"),
            ),
            annotations=[
                dict(
                    text=f"<b>{total:,}</b><br><span style='font-size:11px;color:#64748B'>{title_total}</span>",
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=18, color=PALETTE["navy"], family=FONT_FAMILY),
                )
            ],
        )
        render_plotly(fig)
    elif HAS_ALTAIR:
        df = pd.DataFrame({"Category": labels, "Count": values})
        color_scale = alt.Scale(domain=labels, range=colors)
        chart = (
            alt.Chart(df)
            .mark_arc(innerRadius=56, outerRadius=94, stroke="#FFFFFF", strokeWidth=2)
            .encode(
                theta=alt.Theta("Count:Q"),
                color=alt.Color("Category:N", scale=color_scale, legend=alt.Legend(orient="bottom")),
                tooltip=["Category", "Count"],
            )
        )
        render_altair(_style_altair_light(chart, height=275))
    else:
        st.bar_chart(pd.DataFrame({"Count": values}, index=labels))


def render_stage_duration_chart(stages):
    """Horizontal bar chart of stage execution durations."""
    if not stages:
        st.info("No stage timing records available for this execution.")
        return

    df = pd.DataFrame(
        [
            {
                "Stage": str(s.get("stage_name", "UNKNOWN")).replace("_", " "),
                "Duration (s)": round(float(s.get("duration_seconds") or 0.0), 4),
                "Status": str(s.get("status", "UNKNOWN")),
            }
            for s in stages
        ]
    )

    color_map = {
        "SUCCESS": PALETTE["primary"],
        "FAILED": PALETTE["danger"],
        "RUNNING": PALETTE["warning"],
    }

    if HAS_PLOTLY:
        fig = go.Figure(
            go.Bar(
                y=df["Stage"],
                x=df["Duration (s)"],
                orientation="h",
                marker_color=[color_map.get(s, PALETTE["slate"]) for s in df["Status"]],
                text=[f"{v:.3f}s" for v in df["Duration (s)"]],
                textposition="outside",
                textfont=dict(size=11, color=PALETTE["text"]),
                hovertemplate="<b>%{y}</b><br>Duration: %{x:.4f}s<br>Status: %{customdata}<extra></extra>",
                customdata=df["Status"],
            )
        )
        _apply_plotly_layout(fig, height=290, show_legend=False)
        max_dur = max(float(df["Duration (s)"].max() or 0.0), 0.01)
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(
            title_text="Duration (seconds)",
            range=[0, max_dur * 1.22],
            showgrid=True,
            gridcolor=PALETTE["grid"],
        )
        render_plotly(fig)
    elif HAS_ALTAIR:
        chart = (
            alt.Chart(df)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("Stage:N", sort=None, title=None),
                x=alt.X("Duration (s):Q", title="Duration (seconds)"),
                color=alt.Color(
                    "Status:N",
                    scale=alt.Scale(
                        domain=["SUCCESS", "FAILED", "RUNNING"],
                        range=[PALETTE["primary"], PALETTE["danger"], PALETTE["warning"]],
                    ),
                ),
                tooltip=["Stage", "Status", "Duration (s)"],
            )
        )
        render_altair(_style_altair_light(chart, height=275))
    else:
        st.bar_chart(df.set_index("Stage")["Duration (s)"])


def render_quality_scores_chart(dataset_rows):
    """Horizontal bar chart comparing dataset quality scores across datasets."""
    if not dataset_rows:
        st.info("No dataset quality scores available.")
        return

    df = pd.DataFrame(dataset_rows).sort_values("Quality Score", ascending=True)

    def _score_color(score):
        if score >= 90:
            return PALETTE["success"]
        if score >= 75:
            return PALETTE["primary"]
        if score >= 60:
            return PALETTE["warning"]
        return PALETTE["danger"]

    if HAS_PLOTLY:
        fig = go.Figure(
            go.Bar(
                y=df["Dataset"],
                x=df["Quality Score"],
                orientation="h",
                marker_color=[_score_color(v) for v in df["Quality Score"]],
                text=[f"{v:.1f}" for v in df["Quality Score"]],
                textposition="outside",
                textfont=dict(size=11, color=PALETTE["text"]),
                customdata=df["Grade"],
                hovertemplate="<b>%{y}</b><br>Score: %{x:.1f} / 100<br>Grade: %{customdata}<extra></extra>",
            )
        )
        _apply_plotly_layout(fig, height=max(260, 28 * len(df) + 50), show_legend=False)
        fig.update_yaxes(showgrid=False)
        fig.update_xaxes(
            range=[0, 112],
            title_text="Dataset Quality Score (0–100)",
            showgrid=True,
            gridcolor=PALETTE["grid"],
        )
        render_plotly(fig)
    elif HAS_ALTAIR:
        chart = (
            alt.Chart(df)
            .mark_bar(cornerRadiusTopRight=3, cornerRadiusBottomRight=3)
            .encode(
                y=alt.Y("Dataset:N", sort="-x", title=None),
                x=alt.X("Quality Score:Q", scale=alt.Scale(domain=[0, 100]), title="Quality Score"),
                color=alt.value(PALETTE["primary"]),
                tooltip=["Dataset", "Quality Score", "Grade"],
            )
        )
        render_altair(_style_altair_light(chart, height=max(240, 26 * len(df) + 40)))
    else:
        st.bar_chart(df.set_index("Dataset")["Quality Score"])


def render_issue_breakdown_chart(issue_counts):
    """Horizontal bar chart of validation issue code frequencies."""
    if not issue_counts:
        st.success("Zero validation issues recorded for this dataset.")
        return

    df = pd.DataFrame(
        [{"Issue Code": k, "Count": int(v)} for k, v in issue_counts.items()]
    ).sort_values("Count", ascending=True)

    if HAS_PLOTLY:
        fig = go.Figure(
            go.Bar(
                y=df["Issue Code"],
                x=df["Count"],
                orientation="h",
                marker_color=PALETTE["warning"],
                text=df["Count"],
                textposition="outside",
                textfont=dict(size=11, color=PALETTE["text"]),
                hovertemplate="<b>%{y}</b><br>Occurrences: %{x:,}<extra></extra>",
            )
        )
        _apply_plotly_layout(fig, height=max(260, 34 * len(df) + 55), show_legend=False)
        max_cnt = max(int(df["Count"].max() or 0), 1)
        fig.update_yaxes(showgrid=False)
        fig.update_xaxes(
            title_text="Occurrences",
            range=[0, max_cnt * 1.22],
            showgrid=True,
            gridcolor=PALETTE["grid"],
            tickformat="d",
        )
        render_plotly(fig)
    elif HAS_ALTAIR:
        chart = (
            alt.Chart(df)
            .mark_bar(color=PALETTE["warning"], cornerRadiusTopRight=3, cornerRadiusBottomRight=3)
            .encode(
                y=alt.Y("Issue Code:N", sort="-x", title=None),
                x=alt.X("Count:Q", title="Occurrences"),
                tooltip=["Issue Code", "Count"],
            )
        )
        render_altair(_style_altair_light(chart, height=max(240, 32 * len(df) + 45)))
    else:
        st.bar_chart(df.set_index("Issue Code")["Count"])


def render_benchmark_scaling_chart(comparison_results):
    """Render benchmark execution time & throughput across file-count scales."""
    if not comparison_results:
        st.info("No benchmark comparison data available.")
        return

    df = pd.DataFrame(comparison_results)
    df["Scale"] = df["file_count"].astype(str) + " files"

    if HAS_PLOTLY:
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                name="Execution Time (s)",
                x=df["Scale"],
                y=df["execution_time_seconds"],
                marker_color=PALETTE["primary"],
                yaxis="y",
                hovertemplate="%{x}<br>Execution Time: %{y:.2f}s<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                name="Throughput (files/s)",
                x=df["Scale"],
                y=df["throughput_files_per_second"],
                mode="lines+markers",
                line=dict(color=PALETTE["success"], width=3),
                marker=dict(size=8, color=PALETTE["success"]),
                yaxis="y2",
                hovertemplate="%{x}<br>Throughput: %{y:.2f} files/s<extra></extra>",
            )
        )
        _apply_plotly_layout(fig, height=285, show_legend=True)
        fig.update_layout(
            bargap=0.45,
            yaxis=dict(
                title="Execution Time (s)",
                gridcolor=PALETTE["grid"],
                tickfont=dict(size=11, color=PALETTE["muted"]),
                title_font=dict(size=11.5, color=PALETTE["text"]),
            ),
            yaxis2=dict(
                title="Throughput (files/s)",
                overlaying="y",
                side="right",
                showgrid=False,
                tickfont=dict(size=11, color=PALETTE["muted"]),
                title_font=dict(size=11.5, color=PALETTE["text"]),
            ),
        )
        render_plotly(fig)
    elif HAS_ALTAIR:
        chart = (
            alt.Chart(df)
            .mark_bar(color=PALETTE["primary"], cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("Scale:N", sort=None, axis=alt.Axis(labelAngle=0, title="Scale")),
                y=alt.Y("execution_time_seconds:Q", title="Execution Time (s)"),
                tooltip=[
                    "Scale",
                    "total_records",
                    "execution_time_seconds",
                    "throughput_files_per_second",
                    "peak_memory_mb",
                ],
            )
        )
        render_altair(_style_altair_light(chart, height=260))
    else:
        st.bar_chart(df.set_index("Scale")["execution_time_seconds"])
