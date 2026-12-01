"""Streamlit entrypoint.

Optional. The local dashboard already runs through `python -m api.server`
without installing Streamlit on the Mac.
"""

from __future__ import annotations

try:
    import streamlit as st
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Streamlit is not installed. Open http://127.0.0.1:8000/dashboard via `python -m api.server`."
    ) from exc

st.set_page_config(page_title="FinSight", layout="wide")
st.title("FinSight")
st.write(
    "Use the pages in the sidebar for Overview, Comparison, Assistant, and Filings. "
    "Or open the zero-install dashboard at the local API `/dashboard` route."
)
