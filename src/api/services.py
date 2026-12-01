"""Shared API services over PostgreSQL, analytics, retrieval, and the agent graph."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.workflow import ask
from analytics.comparison import compare_companies
from analytics.financial_metrics import (
    get_balance_sheet,
    get_cash_flow,
    get_financial_metric,
    get_income_statement,
)
from api.schemas import (
    SUPPORTED_TICKERS,
    ApiError,
    ChatRequest,
    CompareRequest,
    SearchRequest,
    parse_metrics,
    parse_periods,
    parse_tickers,
    to_jsonable,
)
from database.models import Company, Filing, Passage
from database.queries import list_companies
from retrieval.search import search_disclosures


RATIO_METRICS = [
    "gross_margin",
    "operating_margin",
    "net_margin",
    "current_ratio",
    "debt_to_equity",
    "free_cash_flow",
    "revenue_growth",
]


SERVICE_VERSION = "0.7.0"


def health(session: Session | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": "ok",
        "service": "finsight-api",
        "version": SERVICE_VERSION,
    }
    if session is not None:
        try:
            session.execute(select(1))
            company_count = len(list_companies(session))
            payload["database"] = "ok"
            payload["companies"] = company_count
        except Exception as exc:  # noqa: BLE001
            payload["status"] = "degraded"
            payload["database"] = "error"
            payload["error"] = str(exc)
    return payload


def readiness(session: Session) -> dict[str, Any]:
    check = health(session)
    if check.get("database") != "ok":
        raise ApiError(503, "not_ready", "Database is not ready.")
    return check


def metrics_snapshot(session: Session) -> dict[str, Any]:
    from sqlalchemy import func

    companies = list_companies(session)
    filings = session.scalar(select(func.count()).select_from(Filing)) or 0
    passages = session.scalar(select(func.count()).select_from(Passage)) or 0
    return {
        "service": "finsight-api",
        "version": SERVICE_VERSION,
        "companies": len(companies),
        "filings": int(filings),
        "passages": int(passages),
    }


def companies(session: Session) -> dict[str, Any]:
    rows = list_companies(session)
    items = []
    for row in rows:
        if row.ticker not in SUPPORTED_TICKERS:
            continue
        years = session.scalars(
            select(Filing.fiscal_year)
            .where(Filing.company_id == row.company_id, Filing.fiscal_year.is_not(None))
            .distinct()
            .order_by(Filing.fiscal_year)
        ).all()
        items.append(
            {
                "ticker": row.ticker,
                "cik": row.cik,
                "company_name": row.company_name,
                "industry": row.industry,
                "fiscal_years": years,
            }
        )
    return {"companies": items}


def company_financials(
    session: Session,
    ticker: str,
    *,
    period: str | int,
    statement: str = "income",
    as_of: str | None = None,
) -> dict[str, Any]:
    ticker = parse_tickers([ticker])[0]
    year = parse_periods([period])[0]
    as_of_date = date.fromisoformat(as_of) if as_of else None
    if statement == "income":
        result = get_income_statement(session, ticker, year, as_of=as_of_date)
    elif statement == "balance":
        result = get_balance_sheet(session, ticker, year, as_of=as_of_date)
    elif statement == "cash":
        result = get_cash_flow(session, ticker, year, as_of=as_of_date)
    else:
        raise ApiError(400, "invalid_statement", "statement must be income, balance, or cash.")
    return to_jsonable(result)


def company_ratios(
    session: Session,
    ticker: str,
    *,
    periods: list[str | int] | None = None,
    metrics: list[str] | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    ticker = parse_tickers([ticker])[0]
    years = parse_periods(periods)
    chosen = parse_metrics(metrics or RATIO_METRICS)
    as_of_date = date.fromisoformat(as_of) if as_of else None
    table = compare_companies(
        session,
        companies=[ticker],
        metrics=chosen,
        periods=years,
        as_of=as_of_date,
    )
    return to_jsonable(table)


def compare(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    request = CompareRequest.from_dict(payload)
    table = compare_companies(
        session,
        companies=request.companies,
        metrics=request.metrics,
        periods=request.periods,
        as_of=request.as_of,
    )
    return to_jsonable(table)


def search(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    request = SearchRequest.from_dict(payload)
    result = search_disclosures(
        session,
        request.query,
        companies=request.companies or None,
        sections=request.sections or None,
        periods=request.periods or None,
        as_of=request.as_of,
        top_k=request.limit,
    )
    return to_jsonable(result)


def chat(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    request = ChatRequest.from_dict(payload)
    question = request.question
    if request.companies:
        bad = [ticker for ticker in request.companies if ticker not in SUPPORTED_TICKERS]
        if bad:
            raise ApiError(
                400,
                "unsupported_company",
                f"Unsupported companies {bad}. Pilot supports AAPL and MSFT.",
            )
    result = ask(question, as_of=request.as_of, session=session)
    return {
        "request_id": result["request_id"],
        "answer": result["answer"],
        "companies": result["companies"],
        "period": (
            f"FY{min(result['periods'])}–FY{max(result['periods'])}"
            if result["periods"]
            else None
        ),
        "financial_metrics": [],
        "calculations": result["calculations"],
        "citations": result["citations"],
        "tools_used": result["tools_used"],
        "verification_status": result["verification_status"],
        "warnings": result["warnings"],
        "intent": result["intent"],
        "metrics": result["metrics"],
        "periods": result["periods"],
    }


def filing_detail(session: Session, filing_id: int) -> dict[str, Any]:
    row = session.execute(
        select(Filing, Company)
        .join(Company, Company.company_id == Filing.company_id)
        .where(Filing.filing_id == filing_id)
    ).first()
    if row is None:
        raise ApiError(404, "filing_not_found", f"Filing {filing_id} was not found.")
    filing, company = row
    sections = session.execute(
        select(Passage.section, Passage.passage_id, Passage.source_anchor)
        .where(Passage.filing_id == filing_id)
        .order_by(Passage.section, Passage.chunk_index)
    ).all()
    return {
        "filing_id": filing.filing_id,
        "ticker": company.ticker,
        "company_name": company.company_name,
        "accession": filing.accession,
        "form": filing.form,
        "period_end": None if filing.period_end is None else filing.period_end.isoformat(),
        "filed_at": None if filing.filed_at is None else filing.filed_at.isoformat(),
        "fiscal_year": filing.fiscal_year,
        "source_url": filing.source_url,
        "primary_document": filing.primary_document,
        "passages": [
            {
                "passage_id": item.passage_id,
                "section": item.section,
                "source_anchor": item.source_anchor,
            }
            for item in sections
        ],
    }


def list_filings(
    session: Session,
    *,
    ticker: str | None = None,
    form: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    if limit < 1 or limit > 200:
        raise ApiError(400, "invalid_limit", "limit must be between 1 and 200.")
    query = (
        select(Filing, Company)
        .join(Company, Company.company_id == Filing.company_id)
        .order_by(Filing.filed_at.desc())
        .limit(limit)
    )
    if ticker:
        query = query.where(Company.ticker == parse_tickers([ticker])[0])
    if form:
        query = query.where(Filing.form == form)
    rows = session.execute(query).all()
    return {
        "filings": [
            {
                "filing_id": filing.filing_id,
                "ticker": company.ticker,
                "accession": filing.accession,
                "form": filing.form,
                "period_end": None if filing.period_end is None else filing.period_end.isoformat(),
                "filed_at": None if filing.filed_at is None else filing.filed_at.isoformat(),
                "fiscal_year": filing.fiscal_year,
                "source_url": filing.source_url,
            }
            for filing, company in rows
        ]
    }


def metric_series(
    session: Session,
    *,
    ticker: str,
    metric: str,
    periods: list[int],
) -> dict[str, Any]:
    ticker = parse_tickers([ticker])[0]
    metric = parse_metrics([metric])[0]
    points = []
    for year in periods:
        row = get_financial_metric(session, company=ticker, metric=metric, period=year)
        points.append(row.to_dict())
    return {"ticker": ticker, "metric": metric, "points": points}
