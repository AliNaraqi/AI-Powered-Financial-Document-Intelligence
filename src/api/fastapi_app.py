
from __future__ import annotations

from typing import Any

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from api import services
from api.schemas import ApiError
from database.connection import make_engine
from pathlib import Path


def create_app():
    try:
        from fastapi import FastAPI, HTTPException, Query
        from fastapi.responses import HTMLResponse
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "FastAPI is not installed. Use `python -m api.server` for the local stdlib API."
        ) from exc

    root = Path(__file__).resolve()
    for parent in root.parents:
        if (parent / "pyproject.toml").exists():
            load_dotenv(parent / ".env")
            dashboard = (parent / "app" / "dashboard.html").read_text(encoding="utf-8")
            break
    else:
        dashboard = "<p>FinSight</p>"

    engine = make_engine()
    app = FastAPI(title="FinSight API", version="0.5.0")

    def _session() -> Session:
        return Session(engine)

    def _raise(exc: ApiError) -> None:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()["error"])

    @app.get("/", response_class=HTMLResponse)
    @app.get("/dashboard", response_class=HTMLResponse)
    def home() -> str:
        return dashboard

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return services.health()

    @app.get("/api/v1/companies")
    def companies() -> dict[str, Any]:
        with _session() as session:
            return services.companies(session)

    @app.get("/api/v1/companies/{ticker}/financials")
    def financials(
        ticker: str,
        period: str = "2024",
        statement: str = "income",
        as_of: str | None = None,
    ) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.company_financials(
                    session, ticker, period=period, statement=statement, as_of=as_of
                )
        except ApiError as exc:
            _raise(exc)
            raise

    @app.get("/api/v1/companies/{ticker}/ratios")
    def ratios(
        ticker: str,
        periods: str = "2024,2025",
        metrics: str | None = None,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.company_ratios(
                    session,
                    ticker,
                    periods=periods.split(","),
                    metrics=None if not metrics else metrics.split(","),
                    as_of=as_of,
                )
        except ApiError as exc:
            _raise(exc)
            raise

    @app.post("/api/v1/compare")
    def compare(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.compare(session, payload)
        except ApiError as exc:
            _raise(exc)
            raise

    @app.post("/api/v1/search")
    def search(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.search(session, payload)
        except ApiError as exc:
            _raise(exc)
            raise

    @app.post("/api/v1/chat")
    def chat(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.chat(session, payload)
        except ApiError as exc:
            _raise(exc)
            raise

    @app.get("/api/v1/filings")
    def filings(
        ticker: str | None = None,
        form: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.list_filings(session, ticker=ticker, form=form, limit=limit)
        except ApiError as exc:
            _raise(exc)
            raise

    @app.get("/api/v1/filings/{filing_id}")
    def filing_detail(filing_id: int) -> dict[str, Any]:
        try:
            with _session() as session:
                return services.filing_detail(session, filing_id)
        except ApiError as exc:
            _raise(exc)
            raise

    return app
