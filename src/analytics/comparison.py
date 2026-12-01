"""Cross-company comparison and single-company time series."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from analytics.financial_metrics import get_financial_metric
from analytics.growth import calculate_cagr, calculate_growth_rate
from analytics.ratios import average_balance, calculate_financial_ratio, free_cash_flow
from analytics.types import CalculationResult, MetricResult
@dataclass(frozen=True)
class ComparisonCell:
    ticker: str
    metric: str
    fiscal_year: int
    value: Decimal | None
    unit: str | None
    period_end: date | None
    fact_id: int | None
    status: str
    warning: str | None = None


@dataclass(frozen=True)
class ComparisonTable:
    metrics: list[str]
    periods: list[int]
    companies: list[str]
    cells: list[ComparisonCell]
    calculations: list[CalculationResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "metrics": self.metrics,
            "periods": self.periods,
            "companies": self.companies,
            "cells": [
                {
                    "ticker": cell.ticker,
                    "metric": cell.metric,
                    "fiscal_year": cell.fiscal_year,
                    "value": None if cell.value is None else format(cell.value, "f"),
                    "unit": cell.unit,
                    "period_end": None if cell.period_end is None else cell.period_end.isoformat(),
                    "fact_id": cell.fact_id,
                    "status": cell.status,
                    "warning": cell.warning,
                }
                for cell in self.cells
            ],
            "calculations": [item.to_dict() for item in self.calculations],
            "warnings": list(self.warnings),
        }


DERIVED_METRICS = {
    "gross_margin",
    "operating_margin",
    "net_margin",
    "current_ratio",
    "debt_to_equity",
    "roa",
    "roe",
    "free_cash_flow",
    "revenue_growth",
}


def _cell_from_metric(result: MetricResult) -> ComparisonCell:
    return ComparisonCell(
        ticker=result.ticker,
        metric=result.metric,
        fiscal_year=result.fiscal_year,
        value=result.value,
        unit=result.unit,
        period_end=result.period_end,
        fact_id=result.fact_id,
        status=result.status,
        warning=result.warning,
    )


def _derived_metric(
    session: Session,
    *,
    ticker: str,
    metric: str,
    year: int,
    as_of: date | None,
) -> tuple[ComparisonCell, list[CalculationResult], list[str]]:
    calcs: list[CalculationResult] = []
    warnings: list[str] = []

    def fact(name: str) -> MetricResult:
        return get_financial_metric(session, company=ticker, metric=name, period=year, as_of=as_of)

    if metric == "free_cash_flow":
        ocf = fact("operating_cash_flow")
        capex = fact("capital_expenditures")
        if ocf.value is None or capex.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="USD",
                    period_end=ocf.period_end or capex.period_end,
                    fact_id=None,
                    status="missing",
                    warning="Need operating cash flow and capital expenditures.",
                ),
                calcs,
                warnings,
            )
        calc = free_cash_flow(
            ocf.value,
            capex.value,
            fact_ids=[item for item in (ocf.fact_id, capex.fact_id) if item is not None],
        )
        calcs.append(calc)
        return (
            ComparisonCell(
                ticker=ticker,
                metric=metric,
                fiscal_year=year,
                value=calc.result,
                unit="USD",
                period_end=ocf.period_end,
                fact_id=None,
                status=calc.status,
                warning=calc.warning,
            ),
            calcs,
            warnings,
        )

    if metric == "revenue_growth":
        current = fact("revenue")
        previous = get_financial_metric(
            session, company=ticker, metric="revenue", period=year - 1, as_of=as_of
        )
        if current.value is None or previous.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="ratio",
                    period_end=current.period_end,
                    fact_id=None,
                    status="missing",
                    warning=f"Need revenue for FY{year - 1} and FY{year}.",
                ),
                calcs,
                warnings,
            )
        calc = calculate_growth_rate(
            current.value,
            previous.value,
            fact_ids=[item for item in (current.fact_id, previous.fact_id) if item is not None],
        )
        calcs.append(calc)
        return (
            ComparisonCell(
                ticker=ticker,
                metric=metric,
                fiscal_year=year,
                value=calc.result,
                unit="ratio",
                period_end=current.period_end,
                fact_id=None,
                status=calc.status,
                warning=calc.warning,
            ),
            calcs,
            warnings,
        )

    facts: dict[str, Decimal] = {}
    fact_ids: list[int] = []
    period_end: date | None = None
    if metric in {"gross_margin", "operating_margin", "net_margin"}:
        mapping = {
            "gross_margin": ("gross_profit", "revenue"),
            "operating_margin": ("operating_income", "revenue"),
            "net_margin": ("net_income", "revenue"),
        }
        num_name, den_name = mapping[metric]
        numerator = fact(num_name)
        denominator = fact(den_name)
        if numerator.value is None or denominator.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="ratio",
                    period_end=None,
                    fact_id=None,
                    status="missing",
                    warning=f"Need {num_name} and {den_name}.",
                ),
                calcs,
                warnings,
            )
        facts = {num_name: numerator.value, den_name: denominator.value}
        fact_ids = [item for item in (numerator.fact_id, denominator.fact_id) if item is not None]
        period_end = numerator.period_end
    elif metric == "current_ratio":
        assets = fact("current_assets")
        liabilities = fact("current_liabilities")
        if assets.value is None or liabilities.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="ratio",
                    period_end=None,
                    fact_id=None,
                    status="missing",
                    warning="Need current assets and current liabilities.",
                ),
                calcs,
                warnings,
            )
        facts = {
            "current_assets": assets.value,
            "current_liabilities": liabilities.value,
        }
        fact_ids = [item for item in (assets.fact_id, liabilities.fact_id) if item is not None]
        period_end = assets.period_end
    elif metric == "debt_to_equity":
        debt = fact("total_debt")
        equity = fact("equity")
        if debt.value is None or equity.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="ratio",
                    period_end=None,
                    fact_id=None,
                    status="missing",
                    warning="Need total debt and equity. Missing values are not estimated.",
                ),
                calcs,
                warnings,
            )
        facts = {"total_debt": debt.value, "equity": equity.value}
        fact_ids = [item for item in (debt.fact_id, equity.fact_id) if item is not None]
        period_end = debt.period_end
    elif metric in {"roa", "roe"}:
        income = fact("net_income")
        balance_name = "assets" if metric == "roa" else "equity"
        closing = fact(balance_name)
        opening = get_financial_metric(
            session, company=ticker, metric=balance_name, period=year - 1, as_of=as_of
        )
        if income.value is None or closing.value is None or opening.value is None:
            return (
                ComparisonCell(
                    ticker=ticker,
                    metric=metric,
                    fiscal_year=year,
                    value=None,
                    unit="ratio",
                    period_end=None,
                    fact_id=None,
                    status="missing",
                    warning=f"Need net income plus opening and closing {balance_name}.",
                ),
                calcs,
                warnings,
            )
        average = average_balance(opening.value, closing.value)
        key = "average_assets" if metric == "roa" else "average_equity"
        facts = {"net_income": income.value, key: average}
        fact_ids = [
            item
            for item in (income.fact_id, opening.fact_id, closing.fact_id)
            if item is not None
        ]
        period_end = income.period_end
    else:
        return (
            ComparisonCell(
                ticker=ticker,
                metric=metric,
                fiscal_year=year,
                value=None,
                unit=None,
                period_end=None,
                fact_id=None,
                status="missing",
                warning=f"Unsupported derived metric '{metric}'.",
            ),
            calcs,
            warnings,
        )

    calc = calculate_financial_ratio(metric, facts, fact_ids=fact_ids)
    calcs.append(calc)
    return (
        ComparisonCell(
            ticker=ticker,
            metric=metric,
            fiscal_year=year,
            value=calc.result,
            unit="ratio",
            period_end=period_end,
            fact_id=None,
            status=calc.status,
            warning=calc.warning,
        ),
        calcs,
        warnings,
    )


def compare_companies(
    session: Session,
    *,
    companies: list[str],
    metrics: list[str],
    periods: list[int],
    as_of: date | None = None,
) -> ComparisonTable:
    cells: list[ComparisonCell] = []
    calculations: list[CalculationResult] = []
    warnings: list[str] = []
    period_ends: dict[tuple[str, int], date] = {}

    for ticker in companies:
        for metric in metrics:
            for year in periods:
                if metric in DERIVED_METRICS:
                    cell, calcs, local_warnings = _derived_metric(
                        session,
                        ticker=ticker.upper(),
                        metric=metric,
                        year=year,
                        as_of=as_of,
                    )
                    cells.append(cell)
                    calculations.extend(calcs)
                    warnings.extend(local_warnings)
                else:
                    result = get_financial_metric(
                        session,
                        company=ticker,
                        metric=metric,
                        period=year,
                        as_of=as_of,
                    )
                    cell = _cell_from_metric(result)
                    cells.append(cell)
                    if result.period_end is not None:
                        period_ends[(ticker.upper(), year)] = result.period_end

    for year in periods:
        ends = [
            (ticker, period_ends[(ticker.upper(), year)])
            for ticker in companies
            if (ticker.upper(), year) in period_ends
        ]
        for index, (left_ticker, left_end) in enumerate(ends):
            for right_ticker, right_end in ends[index + 1 :]:
                gap = abs((left_end - right_end).days)
                if gap > 45:
                    warnings.append(
                        f"FY{year} period ends differ by {gap} days "
                        f"({left_ticker} {left_end} vs {right_ticker} {right_end})."
                    )
    return ComparisonTable(
        metrics=metrics,
        periods=periods,
        companies=[ticker.upper() for ticker in companies],
        cells=cells,
        calculations=calculations,
        warnings=warnings,
    )


def trend_series(
    session: Session,
    *,
    company: str,
    metric: str,
    periods: list[int],
    as_of: date | None = None,
) -> ComparisonTable:
    table = compare_companies(
        session,
        companies=[company],
        metrics=[metric],
        periods=periods,
        as_of=as_of,
    )
    calculations = list(table.calculations)
    warnings = list(table.warnings)
    if metric not in DERIVED_METRICS and len(periods) >= 2:
        first = next(
            (
                cell
                for cell in table.cells
                if cell.fiscal_year == min(periods) and cell.value is not None
            ),
            None,
        )
        last = next(
            (
                cell
                for cell in table.cells
                if cell.fiscal_year == max(periods) and cell.value is not None
            ),
            None,
        )
        if first and last:
            elapsed = max(periods) - min(periods)
            calc = calculate_cagr(
                first.value,
                last.value,
                elapsed,
                fact_ids=[item for item in (first.fact_id, last.fact_id) if item is not None],
            )
            calculations.append(calc)
            if calc.warning:
                warnings.append(calc.warning)
    return ComparisonTable(
        metrics=table.metrics,
        periods=table.periods,
        companies=table.companies,
        cells=table.cells,
        calculations=calculations,
        warnings=warnings,
    )
