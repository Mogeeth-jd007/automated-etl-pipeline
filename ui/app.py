"""Main entrypoint for the Universal Automated ETL Operations Console."""

from pathlib import Path
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ui.components.cards import inject_styles
from ui.services.data_loader import (
    load_execution_statistics,
    load_pipeline_config,
    load_raw_inventory,
)
from ui.views import (
    data_ingestion,
    data_quality,
    execution_history,
    overview,
    pipeline_monitor,
    reports_centre,
)


st.set_page_config(
    page_title="Universal ETL | Operations Console",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()

WORKSPACES = {
    "Operations Overview": overview.render,
    "Data Ingestion": data_ingestion.render,
    "Pipeline Monitor": pipeline_monitor.render,
    "Data Quality": data_quality.render,
    "Execution History": execution_history.render,
    "Reports Centre": reports_centre.render,
}


def render_sidebar():
    """Render the persistent dark navy navigation sidebar."""
    cfg = load_pipeline_config()
    stats = load_execution_statistics()
    raw_files = load_raw_inventory()
    retry_cfg = cfg.get("retry", {})

    with st.sidebar:
        st.markdown(
            """
            <div class="sidebar-brand-wrap">
                <div class="brand">
                    <span class="brand-badge">UE</span>
                    <span>UNIVERSAL ETL</span>
                </div>
                <div class="brand-caption">Data Operations Console</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.divider()
        st.markdown('<div class="sidebar-section-label">Workspaces</div>', unsafe_allow_html=True)

        selected_page = st.radio(
            "Workspace Navigation",
            options=list(WORKSPACES.keys()),
            index=0,
            label_visibility="collapsed",
        )

        st.divider()
        st.markdown('<div class="sidebar-section-label">Platform Telemetry</div>', unsafe_allow_html=True)

        st.markdown(
            f"""
            <div class="sidebar-meta-card">
                <div class="sidebar-meta-row">
                    <span class="sidebar-meta-key">Storage</span>
                    <span class="sidebar-meta-val">SQLite (Read-Only UI)</span>
                </div>
                <div class="sidebar-meta-row">
                    <span class="sidebar-meta-key">Landing CSVs</span>
                    <span class="sidebar-meta-val">{len(raw_files)} files</span>
                </div>
                <div class="sidebar-meta-row">
                    <span class="sidebar-meta-key">Tracked Runs</span>
                    <span class="sidebar-meta-val">{stats['total_executions']} ({stats['success_rate']:.0f}% pass)</span>
                </div>
                <div class="sidebar-meta-row">
                    <span class="sidebar-meta-key">Retry Policy</span>
                    <span class="sidebar-meta-val">{"Enabled" if retry_cfg.get("enabled", True) else "Disabled"} (max {retry_cfg.get("max_attempts", 3)})</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.write("")
        if st.button("Refresh Telemetry", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        st.divider()
        st.caption("Universal Automated ETL Engine · Streamlit Console")

    return selected_page


def main():
    """Render the active workspace view."""
    page = render_sidebar()
    renderer = WORKSPACES.get(page, overview.render)
    renderer()

    st.divider()
    st.caption("UNIVERSAL AUTOMATED ETL PIPELINE  |  ENTERPRISE OPERATIONS CONSOLE")


if __name__ == "__main__":
    main()
