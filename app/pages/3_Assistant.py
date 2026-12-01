"""Streamlit assistant page (optional install)."""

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
st.title("AI assistant")
question = st.text_area(
    "Question",
    "Compare Apple and Microsoft net margin for FY2024",
)
if st.button("Ask") and question.strip():
    engine = make_engine()
    with Session(engine) as session:
        result = services.chat(session, {"question": question})
    engine.dispose()
    st.write(result["answer"])
    st.caption(
        f"verification={result['verification_status']} · tools={', '.join(result['tools_used'])}"
    )
    if result.get("citations"):
        st.subheader("Citations")
        st.json(result["citations"])
    if result.get("warnings"):
        st.warning(" · ".join(result["warnings"]))
