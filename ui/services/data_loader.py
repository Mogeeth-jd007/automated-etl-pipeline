"""Read-only data access layer for the Universal ETL Streamlit dashboard."""

from contextlib import closing
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3

import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REJECTED_DIR = DATA_DIR / "rejected"
REPORT_DIR = ROOT / "reports"
LOG_FILE = ROOT / "logs" / "pipeline.log"
DB_PATH = DATA_DIR / "universal_pipeline.db"
CONFIG_PATH = ROOT / "config.json"

ORDERED_STAGES = [
    "EXTRACT",
    "TRANSFORM",
    "SCORING_CONFIGURATION",
    "VALIDATION",
    "DATABASE_LOAD",
    "REPORT_GENERATION",
    "DATASET_PROFILING",
]

TELEMETRY_TABLES = {
    "pipeline_execution_history",
    "pipeline_stage_history",
    "pipeline_retry_history",
    "file_processing_history",
}


def format_timestamp(value):
    """Format an ISO-8601 timestamp into a readable local datetime string."""
    if not value:
        return "Not available"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone().strftime("%d %b %Y, %I:%M %p")
    except (ValueError, TypeError):
        return str(value)


def format_duration(value):
    """Format seconds into compact human-readable duration."""
    if value is None:
        return "N/A"
    try:
        seconds = float(value)
        if seconds < 1:
            return f"{seconds * 1000:.0f} ms"
        if seconds < 60:
            return f"{seconds:.2f} s"
        minutes = int(seconds // 60)
        rem = seconds % 60
        return f"{minutes}m {rem:.1f}s"
    except (ValueError, TypeError):
        return "N/A"


def format_bytes(num_bytes):
    """Format byte counts into KB/MB."""
    try:
        size = float(num_bytes)
    except (ValueError, TypeError):
        return "0 B"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} GB"


def _connect_readonly(db_path=DB_PATH):
    """Open SQLite database strictly in read-only URI mode."""
    path = Path(db_path)
    if not path.is_file():
        return None
    uri = f"{path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn, table_name):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _compute_sha256(file_path):
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


@st.cache_data(ttl=15)
def load_pipeline_config():
    """Load config.json safely."""
    if not CONFIG_PATH.is_file():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@st.cache_data(ttl=15)
def load_batch_reports():
    """Load all batch execution JSON reports newest-first."""
    reports = []
    if not REPORT_DIR.exists():
        return reports
    for file_path in REPORT_DIR.glob("batch_execution_*.json"):
        try:
            report = json.loads(file_path.read_text(encoding="utf-8"))
            report["_report_file"] = file_path.name
            report["_report_path"] = str(file_path)
            report["_modified"] = file_path.stat().st_mtime
            reports.append(report)
        except (OSError, json.JSONDecodeError):
            continue
    return sorted(reports, key=lambda item: item.get("_modified", 0), reverse=True)


@st.cache_data(ttl=15)
def load_quality_reports():
    """Load all dataset quality JSON reports newest-first."""
    reports = {}
    if not REPORT_DIR.exists():
        return reports
    for file_path in sorted(REPORT_DIR.glob("*_quality_report.json")):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            dataset = str(data.get("dataset") or file_path.stem.replace("_quality_report", ""))
            data["_report_file"] = file_path.name
            data["_report_path"] = str(file_path)
            data["_modified"] = file_path.stat().st_mtime
            reports[dataset] = data
        except (OSError, json.JSONDecodeError):
            continue
    return dict(sorted(reports.items(), key=lambda kv: kv[1].get("_modified", 0), reverse=True))


@st.cache_data(ttl=15)
def load_profiling_reports():
    """Load all dataset profiling JSON reports newest-first."""
    reports = {}
    if not REPORT_DIR.exists():
        return reports
    for file_path in sorted(REPORT_DIR.glob("*_profiling_report.json")):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            dataset = str(data.get("dataset") or file_path.stem.replace("_profiling_report", ""))
            data["_report_file"] = file_path.name
            data["_report_path"] = str(file_path)
            data["_modified"] = file_path.stat().st_mtime
            reports[dataset] = data
        except (OSError, json.JSONDecodeError):
            continue
    return dict(sorted(reports.items(), key=lambda kv: kv[1].get("_modified", 0), reverse=True))


@st.cache_data(ttl=15)
def load_retry_monitoring_report():
    """Load retry_monitoring_report.json if present."""
    path = REPORT_DIR / "retry_monitoring_report.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@st.cache_data(ttl=15)
def load_performance_reports():
    """Load performance comparison and benchmark reports."""
    comparison = {}
    benchmarks = []
    if not REPORT_DIR.exists():
        return {"comparison": comparison, "benchmarks": benchmarks}

    comp_path = REPORT_DIR / "performance_comparison_report.json"
    if comp_path.is_file():
        try:
            comparison = json.loads(comp_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            comparison = {}

    for path in sorted(REPORT_DIR.glob("performance_benchmark_*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["_report_file"] = path.name
            benchmarks.append(payload)
        except (OSError, json.JSONDecodeError):
            continue

    return {"comparison": comparison, "benchmarks": benchmarks}


@st.cache_data(ttl=15)
def load_execution_history(limit=250):
    """Query pipeline_execution_history read-only."""
    conn = _connect_readonly()
    if conn is None:
        return []
    try:
        with closing(conn):
            if not _table_exists(conn, "pipeline_execution_history"):
                return []
            rows = conn.execute(
                "SELECT * FROM pipeline_execution_history ORDER BY start_time DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


@st.cache_data(ttl=15)
def load_execution_statistics():
    """Compute aggregate statistics from pipeline_execution_history."""
    conn = _connect_readonly()
    empty = {
        "total_executions": 0,
        "successful_executions": 0,
        "failed_executions": 0,
        "running_executions": 0,
        "success_rate": 0.0,
        "average_success_duration": 0.0,
        "total_records": 0,
        "valid_records": 0,
        "warning_records": 0,
        "rejected_records": 0,
    }
    if conn is None:
        return empty
    try:
        with closing(conn):
            if not _table_exists(conn, "pipeline_execution_history"):
                return empty
            row = conn.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'SUCCESS' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'RUNNING' THEN 1 ELSE 0 END),
                    AVG(CASE WHEN status = 'SUCCESS' THEN duration_seconds END),
                    COALESCE(SUM(total_records), 0),
                    COALESCE(SUM(valid_records), 0),
                    COALESCE(SUM(warning_records), 0),
                    COALESCE(SUM(rejected_records), 0)
                FROM pipeline_execution_history
                """
            ).fetchone()
            total = row[0] or 0
            succ = row[1] or 0
            fail = row[2] or 0
            run = row[3] or 0
            completed = succ + fail
            return {
                "total_executions": total,
                "successful_executions": succ,
                "failed_executions": fail,
                "running_executions": run,
                "success_rate": round(succ / completed * 100, 1) if completed else 0.0,
                "average_success_duration": float(row[4] or 0.0),
                "total_records": int(row[5] or 0),
                "valid_records": int(row[6] or 0),
                "warning_records": int(row[7] or 0),
                "rejected_records": int(row[8] or 0),
            }
    except sqlite3.Error:
        return empty


@st.cache_data(ttl=15)
def load_stage_history_for_execution(execution_id):
    """Query pipeline_stage_history for one execution_id."""
    if not execution_id:
        return []
    conn = _connect_readonly()
    if conn is None:
        return []
    try:
        with closing(conn):
            if not _table_exists(conn, "pipeline_stage_history"):
                return []
            rows = conn.execute(
                """
                SELECT * FROM pipeline_stage_history
                WHERE execution_id = ?
                ORDER BY start_time, rowid
                """,
                (execution_id,),
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


@st.cache_data(ttl=15)
def load_retry_history(limit=200):
    """Query pipeline_retry_history read-only."""
    conn = _connect_readonly()
    if conn is None:
        return []
    try:
        with closing(conn):
            if not _table_exists(conn, "pipeline_retry_history"):
                return []
            rows = conn.execute(
                "SELECT * FROM pipeline_retry_history ORDER BY retry_timestamp DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


@st.cache_data(ttl=15)
def load_file_registry():
    """Query file_processing_history read-only."""
    conn = _connect_readonly()
    if conn is None:
        return []
    try:
        with closing(conn):
            if not _table_exists(conn, "file_processing_history"):
                return []
            rows = conn.execute(
                "SELECT * FROM file_processing_history ORDER BY processed_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


@st.cache_data(ttl=15)
def load_raw_inventory():
    """Inspect all CSV files in data/raw/ and correlate with file_processing_history."""
    if not RAW_DIR.exists():
        return []

    registry = load_file_registry()
    by_hash = {item.get("file_hash"): item for item in registry if item.get("file_hash")}

    inventory = []
    for path in sorted(RAW_DIR.glob("*.csv"), key=lambda p: p.name.casefold()):
        if not path.is_file():
            continue
        stat = path.stat()
        try:
            file_hash = _compute_sha256(path)
        except OSError:
            file_hash = ""
        reg = by_hash.get(file_hash)
        inventory.append(
            {
                "file_name": path.name,
                "dataset": path.stem,
                "path": str(path),
                "size_bytes": stat.st_size,
                "size_human": format_bytes(stat.st_size),
                "modified_ts": stat.st_mtime,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %I:%M %p"),
                "sha256": file_hash,
                "registry_status": "PROCESSED" if reg else "NEW / PENDING",
                "execution_id": reg.get("execution_id") if reg else None,
                "records_processed": reg.get("records_processed") if reg else None,
                "processed_at": reg.get("processed_at") if reg else None,
            }
        )
    return inventory


@st.cache_data(ttl=15)
def load_csv_preview(file_path, max_rows=200):
    """Read up to max_rows from a CSV file safely for UI preview."""
    path = Path(file_path)
    if not path.is_file():
        return pd.DataFrame(), 0
    try:
        df = pd.read_csv(path, nrows=max_rows)
        with open(path, "rb") as fh:
            line_count = max(0, sum(1 for _ in fh) - 1)
        return df, line_count
    except Exception:
        return pd.DataFrame(), 0


@st.cache_data(ttl=15)
def list_dataset_tables():
    """List non-telemetry SQLite dataset tables and row counts."""
    conn = _connect_readonly()
    if conn is None:
        return []
    result = []
    try:
        with closing(conn):
            names = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
            ]
            for name in names:
                if name in TELEMETRY_TABLES:
                    continue
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                result.append({"table_name": name, "row_count": int(cnt)})
    except sqlite3.Error:
        return []
    return result


@st.cache_data(ttl=15)
def preview_sqlite_table(table_name, limit=150):
    """Safely preview rows from a whitelisted SQLite dataset table."""
    available = {item["table_name"] for item in list_dataset_tables()}
    if table_name not in available:
        return pd.DataFrame()
    conn = _connect_readonly()
    if conn is None:
        return pd.DataFrame()
    try:
        with closing(conn):
            return pd.read_sql_query(
                f'SELECT * FROM "{table_name}" LIMIT ?',
                conn,
                params=(int(limit),),
            )
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=15)
def load_dataset_split_csvs(dataset_name, max_rows=200):
    """Load valid, warnings, and rejected CSV splits for a dataset."""
    splits = {}
    targets = {
        "valid": PROCESSED_DIR / f"{dataset_name}_valid.csv",
        "warnings": PROCESSED_DIR / f"{dataset_name}_warnings.csv",
        "rejected": REJECTED_DIR / f"{dataset_name}_rejected.csv",
    }
    for key, path in targets.items():
        if path.is_file():
            df, total = load_csv_preview(str(path), max_rows=max_rows)
            splits[key] = {"df": df, "total_rows": total, "path": str(path)}
        else:
            splits[key] = {"df": pd.DataFrame(), "total_rows": 0, "path": str(path)}
    return splits


@st.cache_data(ttl=15)
def list_all_reports():
    """Inventory all JSON reports in reports/ with metadata."""
    items = []
    if not REPORT_DIR.exists():
        return items
    for path in sorted(REPORT_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        name = path.name
        if name.startswith("batch_execution_"):
            category = "Batch Execution"
        elif name.endswith("_quality_report.json"):
            category = "Data Quality"
        elif name.endswith("_profiling_report.json"):
            category = "Dataset Profiling"
        elif name.startswith("performance_"):
            category = "Performance Benchmark"
        elif name == "retry_monitoring_report.json":
            category = "Retry Monitoring"
        else:
            category = "Other"

        stat = path.stat()
        items.append(
            {
                "file_name": name,
                "category": category,
                "size_bytes": stat.st_size,
                "size_human": format_bytes(stat.st_size),
                "modified_ts": stat.st_mtime,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %I:%M %p"),
                "path": str(path),
            }
        )
    return items


def read_report_json(file_path):
    """Read a JSON report file for inspection or download."""
    path = Path(file_path)
    if not path.is_file():
        return None, ""
    raw_text = path.read_text(encoding="utf-8")
    try:
        return json.loads(raw_text), raw_text
    except json.JSONDecodeError:
        return None, raw_text


@st.cache_data(ttl=10)
def tail_pipeline_log(max_lines=120):
    """Read the last N lines of logs/pipeline.log without loading the entire file."""
    if not LOG_FILE.is_file():
        return []
    try:
        size = LOG_FILE.stat().st_size
        chunk_size = min(size, 65536)
        with open(LOG_FILE, "rb") as fh:
            fh.seek(max(0, size - chunk_size))
            data = fh.read().decode("utf-8", errors="replace")
        lines = data.splitlines()
        if size > chunk_size and lines:
            lines = lines[1:]
        return lines[-max_lines:]
    except OSError:
        return []
