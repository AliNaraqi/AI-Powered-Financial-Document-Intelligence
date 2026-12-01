"""Read-only fact selection for analytics. Selection is by date interval, not FY label alone."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, and_, select
from sqlalchemy.orm import Session

from database.models import Company, FinancialFact, Filing, MetricDefinition


@dataclass(frozen=True)
class FactRecord:
    fact_id: int
    company_id: int
    ticker: str
    metric_name: str
    value: Decimal
    unit: str
    period_start: date | None
    period_end: date
    fiscal_year: int
    fiscal_period: str
    period_basis: str
    form: str
    filed_at: date
    accession: str
    xbrl_tag: str
    mapping_priority: int
    source_url: str | None


INCOME_METRICS = (
    "revenue",
    "cost_of_revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "research_and_development",
    "selling_general_and_admin",
    "earnings_per_share_diluted",
)

BALANCE_METRICS = (
    "assets",
    "liabilities",
    "equity",
    "cash_and_equivalents",
    "current_assets",
    "current_liabilities",
    "total_debt",
)

CASH_FLOW_METRICS = (
    "operating_cash_flow",
    "investing_cash_flow",
    "financing_cash_flow",
    "capital_expenditures",
)


def _base_query() -> Select:
    return (
        select(
            FinancialFact.fact_id,
            FinancialFact.company_id,
            Company.ticker,
            MetricDefinition.metric_name,
            FinancialFact.value,
            FinancialFact.unit,
            FinancialFact.period_start,
            FinancialFact.period_end,
            FinancialFact.fiscal_year,
            FinancialFact.fiscal_period,
            FinancialFact.period_basis,
            FinancialFact.form,
            FinancialFact.filed_at,
            FinancialFact.accession,
            FinancialFact.xbrl_tag,
            FinancialFact.mapping_priority,
            Filing.source_url,
        )
        .join(Company, Company.company_id == FinancialFact.company_id)
        .join(MetricDefinition, MetricDefinition.metric_id == FinancialFact.metric_id)
        .outerjoin(Filing, Filing.filing_id == FinancialFact.filing_id)
        .where(FinancialFact.reported_or_derived == "reported")
    )


def _to_record(row) -> FactRecord:
    return FactRecord(
        fact_id=row.fact_id,
        company_id=row.company_id,
        ticker=row.ticker,
        metric_name=row.metric_name,
        value=Decimal(row.value),
        unit=row.unit,
        period_start=row.period_start,
        period_end=row.period_end,
        fiscal_year=row.fiscal_year,
        fiscal_period=row.fiscal_period,
        period_basis=row.period_basis,
        form=row.form,
        filed_at=row.filed_at,
        accession=row.accession,
        xbrl_tag=row.xbrl_tag,
        mapping_priority=row.mapping_priority,
        source_url=row.source_url,
    )


def _outranks(candidate: FactRecord, current: FactRecord) -> bool:
    if candidate.filed_at != current.filed_at:
        return candidate.filed_at > current.filed_at
    if candidate.mapping_priority != current.mapping_priority:
        return candidate.mapping_priority < current.mapping_priority
    return candidate.fact_id > current.fact_id


def _pick_latest(rows: list[FactRecord]) -> list[FactRecord]:
    chosen: dict[tuple, FactRecord] = {}
    for row in rows:
        key = (
            row.company_id,
            row.metric_name,
            row.period_basis,
            row.period_start,
            row.period_end,
            row.unit,
        )
        current = chosen.get(key)
        if current is None or _outranks(row, current):
            chosen[key] = row
    return list(chosen.values())


def list_companies(session: Session) -> list[Company]:
    return list(session.scalars(select(Company).order_by(Company.ticker)))


def get_company(session: Session, ticker: str) -> Company | None:
    return session.scalar(select(Company).where(Company.ticker == ticker.upper()))


def fetch_facts(
    session: Session,
    *,
    ticker: str,
    metric_names: list[str] | tuple[str, ...] | None = None,
    fiscal_years: list[int] | None = None,
    period_basis: str | None = None,
    fiscal_period: str | None = None,
    as_of: date | None = None,
) -> list[FactRecord]:
    query = _base_query().where(Company.ticker == ticker.upper())
    if metric_names:
        query = query.where(MetricDefinition.metric_name.in_(list(metric_names)))
    if fiscal_years:
        query = query.where(FinancialFact.fiscal_year.in_(fiscal_years))
    if period_basis:
        query = query.where(FinancialFact.period_basis == period_basis)
    if fiscal_period:
        query = query.where(FinancialFact.fiscal_period == fiscal_period)
    if as_of is not None:
        query = query.where(FinancialFact.filed_at <= as_of)
    rows = [_to_record(row) for row in session.execute(query).all()]
    return _pick_latest(rows)


def fetch_annual_fact(
    session: Session,
    *,
    ticker: str,
    metric_name: str,
    fiscal_year: int,
    as_of: date | None = None,
) -> FactRecord | None:
    metric = session.scalar(
        select(MetricDefinition).where(MetricDefinition.metric_name == metric_name)
    )
    if metric is None:
        return None
    basis = "instant" if metric.period_type == "instant" else "annual"
    rows = fetch_facts(
        session,
        ticker=ticker,
        metric_names=[metric_name],
        fiscal_years=[fiscal_year],
        period_basis=basis,
        fiscal_period="FY",
        as_of=as_of,
    )
    if not rows:
        return None
    return max(rows, key=lambda row: (row.period_end, row.filed_at, -row.mapping_priority))


def fetch_statement_facts(
    session: Session,
    *,
    ticker: str,
    metric_names: tuple[str, ...],
    fiscal_year: int,
    as_of: date | None = None,
) -> dict[str, FactRecord | None]:
    return {
        name: fetch_annual_fact(
            session,
            ticker=ticker,
            metric_name=name,
            fiscal_year=fiscal_year,
            as_of=as_of,
        )
        for name in metric_names
    }


def periods_compatible(left: FactRecord, right: FactRecord, *, max_day_gap: int = 45) -> bool:
    """Company fiscal calendars may differ. Warn when ends are far apart."""

    return abs((left.period_end - right.period_end).days) <= max_day_gap
