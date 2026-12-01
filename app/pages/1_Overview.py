"""Streamlit company overview page (optional install)."""

from __future__ import annotations

try:
    import streamlit as st
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Streamlit is not installed.") from exc

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from api import services
from database.connection import make_engine

load_dotenv()
st.title("Company overview")
ticker = st.selectbox("Company", ["AAPL", "MSFT"])
year = st.selectbox("Fiscal year", [2021, 2022, 2023, 2024, 2025], index=3)
statement = st.selectbox("Statement", ["income", "balance", "cash"])

engine = make_engine()
with Session(engine) as session:
    financials = services.company_financials(session, ticker, period=year, statement=statement)
    ratios = services.company_ratios(
        session, ticker, periods=[year], metrics=["net_margin", "free_cash_flow"]
    )
engine.dispose()

cols = st.columns(4)
rev = financials["lines"].get("revenue", {})
net = financials["lines"].get("net_income", {})
margin = next((c for c in ratios["cells"] if c["metric"] == "net_margin"), {})
fcf = next((c for c in ratios["cells"] if c["metric"] == "free_cash_flow"), {})
cols[0].metric("Revenue", rev.get("value") or "—")
cols[1].metric("Net income", net.get("value") or "—")
cols[2].metric("Net margin", margin.get("value") or "—")
cols[3].metric("Free cash flow", fcf.get("value") or "—")
st.dataframe(financials["lines"], use_container_width=True)
