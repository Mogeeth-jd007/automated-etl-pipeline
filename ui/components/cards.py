"""Reusable enterprise UI components for the Streamlit dashboard."""

import html
from pathlib import Path
import streamlit as st


CSS_PATH = Path(__file__).resolve().parents[1] / "assets" / "styles.css"

STATUS_TONES = {
    "SUCCESS": "success",
    "VALID": "success",
    "EXCELLENT": "success",
    "GOOD": "info",
    "COMPLETED": "success",
    "PROCESSED": "success",
    "WARNING": "warning",
    "COMPLETED_WITH_ERRORS": "warning",
    "FAIR": "warning",
    "RETRYING": "warning",
    "PENDING": "warning",
    "FAILED": "danger",
    "REJECTED": "danger",
    "POOR": "danger",
    "CRITICAL": "danger",
    "EXHAUSTED": "danger",
    "NOT_RETRYABLE": "danger",
    "RUNNING": "info",
    "SKIPPED_DUPLICATE": "info",
    "SKIPPED": "info",
}


def inject_styles():
    """Load the centralized stylesheet into the Streamlit page."""
    if CSS_PATH.is_file():
        css = CSS_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def status_badge_html(status):
    """Render an inline HTML status pill for known pipeline/quality states."""
    raw = str(status or "UNKNOWN")
    tone = STATUS_TONES.get(raw.upper(), "neutral")
    safe_text = html.escape(raw.replace("_", " "))
    return f'<span class="status-badge badge-{tone}">{safe_text}</span>'


def render_page_header(title, subtitle, env_label="ENVIRONMENT", env_value="Local ETL Instance", badge_status=None):
    """Render the consistent top workspace header bar."""
    badge_html = f" {status_badge_html(badge_status)}" if badge_status else ""
    st.markdown(
        f"""
        <div class="page-header-bar">
            <div>
                <div class="main-header">{html.escape(title)}{badge_html}</div>
                <div class="main-subtitle">{html.escape(subtitle)}</div>
            </div>
            <div class="env-pill-box">
                <div class="env-pill-label">{html.escape(env_label)}</div>
                <div class="env-pill-value">{html.escape(env_value)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title, caption=None):
    """Render a compact section header with optional right-aligned caption."""
    cap_html = f'<span class="section-caption">{html.escape(caption)}</span>' if caption else ""
    st.markdown(
        f"""
        <div class="section-header-wrap">
            <span class="section-title">{html.escape(title)}</span>
            {cap_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label, value, delta=None, delta_tone="neutral", subtext=None, accent="#2563EB"):
    """Render a single enterprise KPI card inside the current container."""
    delta_html = (
        f'<span class="kpi-delta kpi-delta-{html.escape(delta_tone)}">{html.escape(str(delta))}</span>'
        if delta is not None and str(delta) != ""
        else ""
    )
    sub_html = (
        f'<div class="kpi-subtext">{html.escape(str(subtext))}</div>'
        if subtext
        else ""
    )
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-card-accent" style="background:{html.escape(accent)};"></div>
            <div class="kpi-label">{html.escape(str(label))}</div>
            <div class="kpi-value-row">
                <div class="kpi-value">{html.escape(str(value))}</div>
                {delta_html}
            </div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_row(items):
    """Render a balanced horizontal row of KPI cards from a list of dicts."""
    if not items:
        return
    cols = st.columns(len(items), gap="small")
    for col, item in zip(cols, items):
        with col:
            render_kpi_card(
                label=item.get("label", ""),
                value=item.get("value", "—"),
                delta=item.get("delta"),
                delta_tone=item.get("delta_tone", "neutral"),
                subtext=item.get("subtext"),
                accent=item.get("accent", "#2563EB"),
            )


def render_distribution_bars(items, total):
    """Render compact horizontal distribution progress bars."""
    for label, value, color in items:
        pct = (value / total) * 100 if total > 0 else 0.0
        pct = max(0.0, min(pct, 100.0))
        st.markdown(
            f"""
            <div class="distribution-card">
                <div class="distribution-header">
                    <span class="distribution-label">{html.escape(str(label))}</span>
                    <span class="distribution-value">{value:,} &nbsp;·&nbsp; {pct:.1f}%</span>
                </div>
                <div class="distribution-track">
                    <div class="distribution-fill" style="width:{pct:.2f}%;background:{html.escape(color)};"></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_kv_grid(pairs):
    """Render a compact 2-column key-value summary panel."""
    cells = []
    for key, value in pairs:
        cells.append(
            f'<div class="kv-item">'
            f'<div class="kv-label">{html.escape(str(key))}</div>'
            f'<div class="kv-val">{html.escape(str(value))}</div>'
            f'</div>'
        )
    st.markdown(
        f'<div class="panel-card"><div class="kv-grid">{"".join(cells)}</div></div>',
        unsafe_allow_html=True,
    )


def render_stage_pipeline_strip(stages, ordered_stage_names):
    """Render a 7-stage pipeline execution stepper strip."""
    by_name = {s.get("stage_name"): s for s in stages}
    nodes = []
    for idx, stage_name in enumerate(ordered_stage_names, start=1):
        record = by_name.get(stage_name)
        if record:
            status = str(record.get("status", "PENDING")).upper()
            dur = record.get("duration_seconds")
            dur_str = f"{float(dur):.3f}s" if dur is not None else "—"
        else:
            status = "NOT_RUN"
            dur_str = "—"

        cls = "stage-node"
        if status == "SUCCESS":
            cls += " stage-success"
        elif status == "FAILED":
            cls += " stage-failed"
        elif status == "RUNNING":
            cls += " stage-running"

        short_name = stage_name.replace("_", " ")
        nodes.append(
            f"""
            <div class="{cls}">
                <div class="stage-node-index">STAGE {idx:02d}</div>
                <div class="stage-node-name" title="{html.escape(stage_name)}">{html.escape(short_name)}</div>
                <div class="stage-node-meta">
                    <span>{html.escape(status)}</span>
                    <span class="mono">{html.escape(dur_str)}</span>
                </div>
            </div>
            """
        )

    st.markdown(f'<div class="stage-strip">{"".join(nodes)}</div>', unsafe_allow_html=True)


def render_dataset_quality_table(rows):
    """Render a light, enterprise-styled dataset quality summary table."""
    if not rows:
        st.info("No quality reports found.")
        return

    body_rows = []
    for row in rows:
        dataset = html.escape(str(row.get("Dataset", "—")))
        raw_score = row.get("Score")
        score_str = f"{float(raw_score):.1f}" if raw_score is not None else "—"
        grade = str(row.get("Grade") or "—")
        grade_badge = (
            status_badge_html(grade)
            if grade != "—"
            else '<span class="status-badge badge-neutral">UNSCORED</span>'
        )
        valid = int(row.get("Valid", 0) or 0)
        warn = int(row.get("Warn", 0) or 0)
        rej = int(row.get("Rej", 0) or 0)
        body_rows.append(
            f'<tr>'
            f'<td class="quality-ds-name" title="{dataset}">{dataset}</td>'
            f'<td class="num"><span class="quality-score-pill">{score_str}</span></td>'
            f'<td>{grade_badge}</td>'
            f'<td class="num">{valid:,}</td>'
            f'<td class="num">{warn:,}</td>'
            f'<td class="num">{rej:,}</td>'
            f'</tr>'
        )

    table_html = (
        '<div class="quality-table-card">'
        '<div class="quality-table-scroll">'
        '<table class="quality-table">'
        '<colgroup>'
        '<col style="width:34%;">'
        '<col style="width:13%;">'
        '<col style="width:23%;">'
        '<col style="width:10%;">'
        '<col style="width:10%;">'
        '<col style="width:10%;">'
        '</colgroup>'
        '<thead><tr>'
        '<th>Dataset</th>'
        '<th class="num">Score</th>'
        '<th>Grade</th>'
        '<th class="num">Valid</th>'
        '<th class="num">Warn</th>'
        '<th class="num">Rej</th>'
        '</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        '</table>'
        '</div>'
        '</div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)
