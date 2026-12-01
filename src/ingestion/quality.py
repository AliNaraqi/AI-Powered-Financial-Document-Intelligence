"""Checks that flag gaps instead of changing reported facts."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Company, FinancialFact, MetricDefinition, QualityFlag
from ingestion.xbrl_extractor import MetricSpec


def _tolerance(amount: Decimal) -> Decimal:
    return max(Decimal("1000000"), abs(amount) * Decimal("0.005"))


def record_flags(
    session: Session,
    *,
    run_id: str,
    ticker: str,
    company_id: int,
    metrics: list[MetricSpec],
    fiscal_years: list[int],
    extractor_warnings: list[str],
) -> list[QualityFlag]:
    flags: list[QualityFlag] = []
    warning_counts: dict[str, int] = defaultdict(int)
    for warning in extractor_warnings:
        warning_counts[warning.split(":", 1)[0]] += 1
    for code, count in sorted(warning_counts.items()):
        flags.append(
            QualityFlag(
                run_id=run_id,
                ticker=ticker,
                code=code,
                detail=f"{count} fact rows",
            )
        )

    rows = session.execute(
        select(
            MetricDefinition.metric_name,
            MetricDefinition.period_type,
            FinancialFact.fiscal_year,
            FinancialFact.period_end,
            FinancialFact.period_basis,
            FinancialFact.fiscal_period,
            FinancialFact.value,
            FinancialFact.xbrl_tag,
            FinancialFact.accession,
            FinancialFact.filed_at,
            FinancialFact.mapping_priority,
        )
        .join(MetricDefinition, MetricDefinition.metric_id == FinancialFact.metric_id)
        .where(
            FinancialFact.company_id == company_id,
            FinancialFact.reported_or_derived == "reported",
        )
    ).all()

    latest: dict[tuple, object] = {}
    for row in rows:
        key = (row.metric_name, row.period_basis, row.period_end, row.fiscal_year)
        current = latest.get(key)
        if current is None or (row.mapping_priority, -row.filed_at.toordinal()) < (
            current.mapping_priority,
            -current.filed_at.toordinal(),
        ):
            latest[key] = row

    by_metric_year: dict[tuple[str, int], list] = defaultdict(list)
    for row in latest.values():
        by_metric_year[(row.metric_name, row.fiscal_year)].append(row)

    reported = [metric for metric in metrics if not metric.derived]
    for metric in reported:
        wanted_basis = "instant" if metric.period_type == "instant" else "annual"
        for year in fiscal_years:
            matches = [
                row
                for row in by_metric_year.get((metric.name, year), [])
                if row.period_basis == wanted_basis and row.fiscal_period == "FY"
            ]
            if not matches:
                flags.append(
                    QualityFlag(
                        run_id=run_id,
                        ticker=ticker,
                        code="missing_annual_fact",
                        fiscal_year=year,
                        metric_name=metric.name,
                        detail=(
                            "No reported FY fact matched the mapping registry. "
                            "The value was not estimated."
                        ),
                    )
                )
                continue
            ends = {row.period_end for row in matches}
            if len(ends) > 1:
                flags.append(
                    QualityFlag(
                        run_id=run_id,
                        ticker=ticker,
                        code="multiple_annual_intervals",
                        fiscal_year=year,
                        metric_name=metric.name,
                        detail="More than one FY period end remained after vintage selection.",
                    )
                )

    def annual_value(metric_name: str, year: int) -> tuple[Decimal, object] | None:
        metric = next(item for item in reported if item.name == metric_name)
        basis = "instant" if metric.period_type == "instant" else "annual"
        matches = [
            row
            for row in by_metric_year.get((metric_name, year), [])
            if row.period_basis == basis and row.fiscal_period == "FY"
        ]
        if not matches:
            return None
        chosen = max(matches, key=lambda row: row.period_end)
        return chosen.value, chosen

    for year in fiscal_years:
        assets = annual_value("assets", year)
        liabilities = annual_value("liabilities", year)
        equity = annual_value("equity", year)
        if assets and liabilities and equity:
            gap = assets[0] - (liabilities[0] + equity[0])
            if abs(gap) > _tolerance(assets[0]):
                flags.append(
                    QualityFlag(
                        run_id=run_id,
                        ticker=ticker,
                        code="reconciliation_mismatch",
                        fiscal_year=year,
                        metric_name="assets",
                        detail=(
                            f"Assets minus liabilities minus equity = {gap}. "
                            "Original facts were left unchanged."
                        ),
                    )
                )
        revenue = annual_value("revenue", year)
        cost = annual_value("cost_of_revenue", year)
        gross = annual_value("gross_profit", year)
        if revenue and cost and gross:
            gap = gross[0] - (revenue[0] - cost[0])
            if abs(gap) > _tolerance(revenue[0]):
                flags.append(
                    QualityFlag(
                        run_id=run_id,
                        ticker=ticker,
                        code="reconciliation_mismatch",
                        fiscal_year=year,
                        metric_name="gross_profit",
                        detail=(
                            f"Gross profit minus revenue plus cost of revenue = {gap}. "
                            "Original facts were left unchanged."
                        ),
                    )
                )

    company = session.get(Company, company_id)
    if company is None:
        raise RuntimeError(f"Missing company row {company_id}")
    session.add_all(flags)
    return flags
