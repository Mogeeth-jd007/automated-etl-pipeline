"""Compatibility helpers across Streamlit versions."""

import inspect
import streamlit as st


def _supports_param(callable_obj, param_name):
    """Return True if a Streamlit display widget accepts `param_name`."""
    try:
        return param_name in inspect.signature(callable_obj).parameters
    except (TypeError, ValueError):
        return False


def render_dataframe(df, **kwargs):
    """Render a DataFrame cleanly across Streamlit versions."""
    if _supports_param(st.dataframe, "width"):
        kwargs.setdefault("width", "stretch")
    else:
        kwargs.setdefault("use_container_width", True)
    return st.dataframe(df, **kwargs)


def render_altair(chart, **kwargs):
    """Render an Altair chart cleanly across Streamlit versions."""
    if _supports_param(st.altair_chart, "width"):
        kwargs.setdefault("width", "stretch")
    else:
        kwargs.setdefault("use_container_width", True)
    if _supports_param(st.altair_chart, "theme"):
        kwargs.setdefault("theme", None)
    return st.altair_chart(chart, **kwargs)


def render_plotly(fig, **kwargs):
    """Render a Plotly chart cleanly across Streamlit versions."""
    if _supports_param(st.plotly_chart, "width"):
        kwargs.setdefault("width", "stretch")
    else:
        kwargs.setdefault("use_container_width", True)
    if _supports_param(st.plotly_chart, "theme"):
        kwargs.setdefault("theme", None)
    return st.plotly_chart(fig, **kwargs)
