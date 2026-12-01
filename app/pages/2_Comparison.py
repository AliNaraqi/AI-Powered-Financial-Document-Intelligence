"""Streamlit comparison page (optional install)."""

from __future__ import annotations

try:
    import streamlit as st
    import pandas as pd
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Streamlit is not installed.") from exc

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from api import services
from database.connection import make_engine

load_dotenv()
st.title("Company comparison")
companies = st.multiselect("Companies", ["AAPL", "MSFT"], default=["AAPL", "MSFT"])
metrics = st.multiselect(
    "Metrics",
    ["revenue", "net_margin", "free_cash_flow", "revenue_growth"],
    default=["revenue", "net_margin"],
)
periods = st.multiselect("Years", [2021, 2022, 2023, 2024, 2025], default=[2024, 2025])

if st.button("Compare") and companies and metrics and periods:
    engine = make_engine()
    with Session(engine) as session:
        table = services.compare(
            session,
            {"companies": companies, "metrics": metrics, "periods": periods},
        )
    engine.dispose()
    frame = pd.DataFrame(table["cells"])
    st.dataframe(frame, use_container_width=True)
    st.download_button(
        "Download CSV",
        frame.to_csv(index=False),
        file_name="finsight-compare.csv",
        mime="text/csv",
    )
    if table.get("warnings"):
        st.warning(" · ".join(table["warnings"]))
