"""Safe UI triggers for ingesting CSVs and executing the existing Universal ETL engine."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import re
import sys

import streamlit as st

from .data_loader import RAW_DIR, ROOT


SRC_DIR = ROOT / "src"


def _ensure_src_on_path():
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))


def sanitize_csv_filename(filename):
    """Sanitize an uploaded filename to a safe .csv basename."""
    base = Path(str(filename)).name
    stem = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(base).stem).strip("._")
    if not stem:
        stem = "uploaded_dataset"
    return f"{stem}.csv"


def save_uploaded_csv(uploaded_file, overwrite=False):
    """Save an uploaded Streamlit CSV file into data/raw/."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_csv_filename(uploaded_file.name)
    target = RAW_DIR / safe_name

    if target.exists() and not overwrite:
        return {
            "saved": False,
            "exists": True,
            "file_name": safe_name,
            "path": str(target),
            "message": f"'{safe_name}' already exists in data/raw/. Enable overwrite to replace it.",
        }

    target.write_bytes(uploaded_file.getbuffer())
    st.cache_data.clear()
    return {
        "saved": True,
        "exists": False,
        "file_name": safe_name,
        "path": str(target),
        "message": f"Saved '{safe_name}' to data/raw/.",
    }


def trigger_single_pipeline(file_name):
    """Run the existing universal ETL pipeline on a single file in data/raw/."""
    _ensure_src_on_path()
    from universal.universal_pipeline import run_universal_pipeline

    buffer = io.StringIO()
    try:
        with redirect_stdout(buffer):
            result = run_universal_pipeline(file_name)
        st.cache_data.clear()
        return {
            "ok": True,
            "result": result,
            "stdout": buffer.getvalue(),
        }
    except Exception as exc:
        st.cache_data.clear()
        return {
            "ok": False,
            "error": str(exc),
            "exception_type": type(exc).__name__,
            "stdout": buffer.getvalue(),
        }


def trigger_batch_pipeline():
    """Run the existing universal batch processor across data/raw/."""
    _ensure_src_on_path()
    from universal.batch_processor import run_batch_pipeline

    buffer = io.StringIO()
    try:
        with redirect_stdout(buffer):
            result = run_batch_pipeline()
        st.cache_data.clear()
        return {
            "ok": True,
            "result": result,
            "stdout": buffer.getvalue(),
        }
    except Exception as exc:
        st.cache_data.clear()
        return {
            "ok": False,
            "error": str(exc),
            "exception_type": type(exc).__name__,
            "stdout": buffer.getvalue(),
        }
