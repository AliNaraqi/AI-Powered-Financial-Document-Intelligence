"""Allowlisted tools used by the orchestration graph."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from analytics.comparison import compare_companies, trend_series
from analytics.financial_metrics import get_financial_metric, get_income_statement
from retrieval.search import search_disclosures


def tool_get_metric(
    session: Session,
    *,
    company: str,
    metric: str,
    period: int,
    as_of: date | None = None,
) -> dict[str, Any]:
    return get_financial_metric(
        session, company=company, metric=metric, period=period, as_of=as_of
    ).to_dict()


def tool_income_statement(
    session: Session,
    *,
    company: str,
    period: int,
    as_of: date | None = None,
) -> dict[str, Any]:
    return get_income_statement(session, company, period, as_of=as_of).to_dict()


def tool_compare(
    session: Session,
    *,
    companies: list[str],
    metrics: list[str],
    periods: list[int],
    as_of: date | None = None,
) -> dict[str, Any]:
    return compare_companies(
        session,
        companies=companies,
        metrics=metrics,
        periods=periods,
        as_of=as_of,
    ).to_dict()


def tool_trend(
    session: Session,
    *,
    company: str,
    metric: str,
    periods: list[int],
    as_of: date | None = None,
) -> dict[str, Any]:
    return trend_series(
        session,
        company=company,
        metric=metric,
        periods=periods,
        as_of=as_of,
    ).to_dict()


def tool_search(
    session: Session,
    *,
    question: str,
    companies: list[str] | None = None,
    sections: list[str] | None = None,
    periods: list[int] | None = None,
    as_of: date | None = None,
) -> dict[str, Any]:
    return search_disclosures(
        session,
        question,
        companies=companies,
        sections=sections,
        periods=periods,
        as_of=as_of,
        top_k=5,
    ).to_dict()
