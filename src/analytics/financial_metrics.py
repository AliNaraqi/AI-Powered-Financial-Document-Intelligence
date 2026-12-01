"""Typed metric and statement lookups against PostgreSQL."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from analytics.types import MetricResult, StatementResult
from database.queries import (
    BALANCE_METRICS,
    CASH_FLOW_METRICS,
    INCOME_METRICS,
    FactRecord,
    fetch_annual_fact,
    fetch_statement_facts,
    get_company,
)


def _missing(ticker: str, metric: str, fiscal_year: int, warning: str) -> MetricResult:
    return MetricResult(
        ticker=ticker,
        metric=metric,
        fiscal_year=fiscal_year,
        value=None,
        unit=None,
        period_start=None,
        period_end=None,
        fact_id=None,
        accession=None,
        source_url=None,
        status="missing",
        warning=warning,
    )


def _from_fact(fact: FactRecord) -> MetricResult:
    return MetricResult(
        ticker=fact.ticker,
        metric=fact.metric_name,
        fiscal_year=fact.fiscal_year,
        value=fact.value,
        unit=fact.unit,
        period_start=fact.period_start,
        period_end=fact.period_end,
        fact_id=fact.fact_id,
        accession=fact.accession,
        source_url=fact.source_url,
        status="ok",
    )


def get_financial_metric(
    session: Session,
    *,
    company: str,
    metric: str,
    period: int,
    as_of: date | None = None,
) -> MetricResult:
    ticker = company.upper()
    if get_company(session, ticker) is None:
        return _missing(ticker, metric, period, f"Unknown company '{ticker}'.")
    fact = fetch_annual_fact(
        session,
        ticker=ticker,
        metric_name=metric,
        fiscal_year=period,
        as_of=as_of,
    )
    if fact is None:
        return _missing(
            ticker,
            metric,
            period,
            f"No reported FY {period} value for {metric}. Value was not estimated.",
        )
    return _from_fact(fact)


def _statement(
    session: Session,
    *,
    ticker: str,
    statement: str,
    metric_names: tuple[str, ...],
    period: int,
    as_of: date | None,
) -> StatementResult:
    ticker = ticker.upper()
    if get_company(session, ticker) is None:
        lines = {
            name: _missing(ticker, name, period, f"Unknown company '{ticker}'.")
            for name in metric_names
        }
        return StatementResult(
            ticker=ticker,
            statement=statement,
            fiscal_year=period,
            period_end=None,
            lines=lines,
            warnings=[f"Unknown company '{ticker}'."],
        )
    facts = fetch_statement_facts(
        session,
        ticker=ticker,
        metric_names=metric_names,
        fiscal_year=period,
        as_of=as_of,
    )
    lines: dict[str, MetricResult] = {}
    warnings: list[str] = []
    ends: list[date] = []
    for name in metric_names:
        fact = facts[name]
        if fact is None:
            lines[name] = _missing(
                ticker,
                name,
                period,
                f"No reported FY {period} value for {name}. Value was not estimated.",
            )
            warnings.append(f"missing:{name}")
            continue
        lines[name] = _from_fact(fact)
        ends.append(fact.period_end)
    period_end = max(ends) if ends else None
    if len(set(ends)) > 1:
        warnings.append("statement_lines_use_more_than_one_period_end")
    return StatementResult(
        ticker=ticker,
        statement=statement,
        fiscal_year=period,
        period_end=period_end,
        lines=lines,
        warnings=warnings,
    )


def get_income_statement(
    session: Session,
    company: str,
    period: int,
    as_of: date | None = None,
) -> StatementResult:
    return _statement(
        session,
        ticker=company,
        statement="income_statement",
        metric_names=INCOME_METRICS,
        period=period,
        as_of=as_of,
    )


def get_balance_sheet(
    session: Session,
    company: str,
    period: int,
    as_of: date | None = None,
) -> StatementResult:
    return _statement(
        session,
        ticker=company,
        statement="balance_sheet",
        metric_names=BALANCE_METRICS,
        period=period,
        as_of=as_of,
    )


def get_cash_flow(
    session: Session,
    company: str,
    period: int,
    as_of: date | None = None,
) -> StatementResult:
    return _statement(
        session,
        ticker=company,
        statement="cash_flow",
        metric_names=CASH_FLOW_METRICS,
        period=period,
        as_of=as_of,
    )
