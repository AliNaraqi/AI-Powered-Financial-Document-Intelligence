"""Streamlit filing explorer (optional install)."""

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
st.title("Filing explorer")
ticker = st.selectbox("Company", ["", "AAPL", "MSFT"])
form = st.selectbox("Form", ["", "10-K", "10-Q"])
query = st.text_input("Disclosure search", "supply chain")

engine = make_engine()
with Session(engine) as session:
    filings = services.list_filings(
        session,
        ticker=ticker or None,
        form=form or None,
        limit=50,
    )
    hits = None
    if query.strip():
        payload = {"query": query, "limit": 5}
        if ticker:
            payload["companies"] = [ticker]
        hits = services.search(session, payload)
engine.dispose()

st.dataframe(pd.DataFrame(filings["filings"]), use_container_width=True)
if hits:
    st.subheader("Passages")
    for item in hits.get("passages") or []:
        st.markdown(
            f"**{item['ticker']} · {item['section']} · {item['form']}**  \n"
            f"{item['excerpt']}  \n"
            f"[Open filing]({item['source_url']})"
        )
