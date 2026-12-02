"""Unit tests for the Streamlit UI read-only data loader and runner utilities."""

import importlib
import sys
import types
from pathlib import Path

import pytest


@pytest.fixture
def ui_modules(monkeypatch):
    """Import ui.services modules with a minimal Streamlit stub if needed."""
    inserted = False
    if "streamlit" not in sys.modules:
        stub = types.ModuleType("streamlit")

        def cache_data(ttl=None):
            def decorator(func):
                return func
            return decorator

        stub.cache_data = cache_data
        stub.session_state = {}
        monkeypatch.setitem(sys.modules, "streamlit", stub)
        inserted = True

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        monkeypatch.syspath_prepend(str(root))

    data_loader = importlib.import_module("ui.services.data_loader")
    pipeline_runner = importlib.import_module("ui.services.pipeline_runner")

    yield data_loader, pipeline_runner

    if inserted:
        for mod_name in list(sys.modules):
            if mod_name == "ui" or mod_name.startswith("ui."):
                sys.modules.pop(mod_name, None)


def test_format_helpers(ui_modules):
    data_loader, _ = ui_modules
    assert data_loader.format_duration(0.25) == "250 ms"
    assert data_loader.format_duration(12.345) == "12.35 s"
    assert data_loader.format_duration(125) == "2m 5.0s"
    assert data_loader.format_duration(None) == "N/A"
    assert data_loader.format_bytes(512) == "512 B"
    assert data_loader.format_bytes(2048) == "2.0 KB"
    assert data_loader.format_timestamp(None) == "Not available"


def test_read_only_loaders_against_project_data(ui_modules):
    data_loader, _ = ui_modules

    batches = data_loader.load_batch_reports()
    assert isinstance(batches, list)

    quality = data_loader.load_quality_reports()
    assert isinstance(quality, dict)

    profiling = data_loader.load_profiling_reports()
    assert isinstance(profiling, dict)

    raw_inv = data_loader.load_raw_inventory()
    assert isinstance(raw_inv, list)

    stats = data_loader.load_execution_statistics()
    assert set(stats.keys()) >= {
        "total_executions",
        "successful_executions",
        "failed_executions",
        "success_rate",
    }

    tables = data_loader.list_dataset_tables()
    assert all(t["table_name"] not in data_loader.TELEMETRY_TABLES for t in tables)

    # Non-existent or telemetry table must be refused safely by preview_sqlite_table
    assert data_loader.preview_sqlite_table("pipeline_execution_history").empty
    assert data_loader.preview_sqlite_table("nonexistent_table_xyz").empty


def test_sanitize_csv_filename(ui_modules):
    _, pipeline_runner = ui_modules
    assert pipeline_runner.sanitize_csv_filename("../../evil name!.csv") == "evil_name.csv"
    assert pipeline_runner.sanitize_csv_filename("sales_2026.CSV") == "sales_2026.csv"
    assert pipeline_runner.sanitize_csv_filename("...") == "uploaded_dataset.csv"


def test_charts_use_light_theme_and_compact_batch_labels(monkeypatch):
    """Verify Plotly light-mode styling (plotly_white + #FFFFFF) and non-crowded batch labels."""
    captured_figs = []
    captured_plotly_kwargs = []

    class _FakeFigure:
        def __init__(self, data=None):
            self.data = list(data) if data else []
            self.layout = {}
            self.xaxis = {}
            self.yaxis = {}

        def add_bar(self, **kwargs):
            self.data.append(("bar", kwargs))

        def add_trace(self, trace):
            self.data.append(trace)

        def update_layout(self, **kwargs):
            self.layout.update(kwargs)

        def update_xaxes(self, **kwargs):
            self.xaxis.update(kwargs)

        def update_yaxes(self, **kwargs):
            self.yaxis.update(kwargs)

    fake_go = types.ModuleType("plotly.graph_objects")
    fake_go.Figure = _FakeFigure
    fake_go.Bar = lambda **kw: ("bar", kw)
    fake_go.Pie = lambda **kw: ("pie", kw)
    fake_go.Scatter = lambda **kw: ("scatter", kw)

    fake_plotly = types.ModuleType("plotly")
    fake_plotly.graph_objects = fake_go

    fake_st = types.ModuleType("streamlit")
    fake_st.cache_data = lambda ttl=None: (lambda fn: fn)
    fake_st.session_state = {}
    fake_st.info = lambda *a, **kw: None
    fake_st.success = lambda *a, **kw: None
    fake_st.bar_chart = lambda *a, **kw: None

    def _fake_plotly_chart(fig, use_container_width=True, theme=None):
        captured_figs.append(fig)
        captured_plotly_kwargs.append({"theme": theme, "use_container_width": use_container_width})

    fake_st.plotly_chart = _fake_plotly_chart
    fake_st.altair_chart = lambda *a, **kw: None
    fake_st.dataframe = lambda *a, **kw: None

    monkeypatch.setitem(sys.modules, "streamlit", fake_st)
    monkeypatch.setitem(sys.modules, "plotly", fake_plotly)
    monkeypatch.setitem(sys.modules, "plotly.graph_objects", fake_go)

    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)


def test_dataset_quality_table_emits_valid_non_indented_html(monkeypatch):
    """Ensure render_dataset_quality_table passes single-block HTML without Markdown code-block indentation."""
    captured = []

    fake_st = types.ModuleType("streamlit")
    fake_st.markdown = lambda text, unsafe_allow_html=False: captured.append((text, unsafe_allow_html))
    fake_st.info = lambda *a, **kw: None
    monkeypatch.setitem(sys.modules, "streamlit", fake_st)

    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)

    cards = importlib.import_module("ui.components.cards")
    cards.render_dataset_quality_table(
        [
            {"Dataset": "retail_sales", "Score": 98.4, "Grade": "EXCELLENT", "Valid": 8, "Warn": 2, "Rej": 0},
            {"Dataset": "date_validation", "Score": None, "Grade": "—", "Valid": 8, "Warn": 2, "Rej": 0},
        ]
    )

    assert len(captured) == 1
    html_text, unsafe = captured[0]
    assert unsafe is True
    assert "\n" not in html_text
    assert '<table class="quality-table">' in html_text
    assert "retail_sales" in html_text
    assert "98.4" in html_text
    assert "UNSCORED" in html_text

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)

    charts = importlib.import_module("ui.components.charts")
    assert charts.HAS_PLOTLY is True

    sample_batches = [
        {"batch_id": f"uuid-{i}-abcdef", "successful": 2, "skipped": 1, "failed": 0, "completed_at": "2026-11-26T16:18:26"}
        for i in range(15)
    ]
    charts.render_batch_outcome_trend(sample_batches)
    charts.render_classification_donut(8, 2, 1)
    charts.render_stage_duration_chart([{"stage_name": "EXTRACT", "duration_seconds": 0.12, "status": "SUCCESS"}])
    charts.render_quality_scores_chart([{"Dataset": "retail_sales", "Quality Score": 98.4, "Grade": "EXCELLENT"}])
    charts.render_issue_breakdown_chart({"NUMERIC_OUTLIER": 2})
    charts.render_benchmark_scaling_chart(
        [{"file_count": 10, "execution_time_seconds": 5.0, "throughput_files_per_second": 2.0}]
    )

    assert len(captured_figs) == 6
    for fig, kw in zip(captured_figs, captured_plotly_kwargs):
        assert fig.layout.get("template") == "plotly_white"
        assert fig.layout.get("paper_bgcolor") == "#FFFFFF"
        assert fig.layout.get("plot_bgcolor") == "#FFFFFF"
        assert kw["theme"] is None

    batch_fig = captured_figs[0]
    first_bar_x = batch_fig.data[0][1]["x"]
    assert len(first_bar_x) == 12
    assert list(first_bar_x) == [f"B{i}" for i in range(1, 13)]
    assert batch_fig.xaxis.get("tickangle") == 0

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)


def test_dataset_quality_table_emits_valid_non_indented_html(monkeypatch):
    """Ensure render_dataset_quality_table passes single-block HTML without Markdown code-block indentation."""
    captured = []

    fake_st = types.ModuleType("streamlit")
    fake_st.markdown = lambda text, unsafe_allow_html=False: captured.append((text, unsafe_allow_html))
    fake_st.info = lambda *a, **kw: None
    monkeypatch.setitem(sys.modules, "streamlit", fake_st)

    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)

    cards = importlib.import_module("ui.components.cards")
    cards.render_dataset_quality_table(
        [
            {"Dataset": "retail_sales", "Score": 98.4, "Grade": "EXCELLENT", "Valid": 8, "Warn": 2, "Rej": 0},
            {"Dataset": "date_validation", "Score": None, "Grade": "—", "Valid": 8, "Warn": 2, "Rej": 0},
        ]
    )

    assert len(captured) == 1
    html_text, unsafe = captured[0]
    assert unsafe is True
    assert "\n" not in html_text
    assert '<table class="quality-table">' in html_text
    assert "retail_sales" in html_text
    assert "98.4" in html_text
    assert "UNSCORED" in html_text

    for mod_name in list(sys.modules):
        if mod_name == "ui" or mod_name.startswith("ui."):
            sys.modules.pop(mod_name, None)
