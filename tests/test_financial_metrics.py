
from __future__ import annotations

from decimal import Decimal

from analytics.comparison import compare_companies, trend_series
from analytics.financial_metrics import get_financial_metric, get_income_statement
from analytics.growth import calculate_cagr, calculate_growth_rate
from analytics.ratios import calculate_financial_ratio, free_cash_flow


def test_growth_handles_zero_and_negative_bases():
    zero = calculate_growth_rate(Decimal("10"), Decimal("0"))
    assert zero.status == "abstain"
    assert zero.result is None

    negative = calculate_growth_rate(Decimal("10"), Decimal("-5"))
    assert negative.status == "warning"
    assert negative.result == Decimal("-3")

    normal = calculate_growth_rate(Decimal("110"), Decimal("100"))
    assert normal.status == "ok"
    assert normal.result == Decimal("0.1")


def test_cagr_and_margins_are_exact():
    cagr = calculate_cagr(Decimal("100"), Decimal("146.41"), 4)
    assert cagr.status == "ok"
    assert abs(cagr.result - Decimal("0.1")) < Decimal("0.0000001")

    bad = calculate_cagr(Decimal("0"), Decimal("10"), 4)
    assert bad.status == "abstain"

    margin = calculate_financial_ratio(
        "gross_margin",
        {"gross_profit": Decimal("40"), "revenue": Decimal("100")},
    )
    assert margin.result == Decimal("0.4")

    divide_by_zero = calculate_financial_ratio(
        "current_ratio",
        {"current_assets": Decimal("10"), "current_liabilities": Decimal("0")},
    )
    assert divide_by_zero.status == "abstain"


def test_free_cash_flow_subtracts_capex_outflow():
    result = free_cash_flow(Decimal("100"), Decimal("25"))
    assert result.result == Decimal("75")
    assert result.status == "ok"


def test_live_pilot_queries_are_traceable(seeded_session):
    session = seeded_session
    revenue = get_financial_metric(session, company="AAPL", metric="revenue", period=2024)
    assert revenue.status == "ok"
    assert revenue.fact_id is not None
    assert revenue.value == Decimal("391035000000")

    income = get_income_statement(session, "AAPL", 2024)
    assert income.lines["revenue"].value == Decimal("391035000000")
    assert income.lines["net_income"].value == Decimal("93736000000")

    table = compare_companies(
        session,
        companies=["AAPL", "MSFT"],
        metrics=["revenue", "net_margin", "free_cash_flow", "debt_to_equity"],
        periods=[2024, 2025],
    )
    aapl_margin = next(
        cell
        for cell in table.cells
        if cell.ticker == "AAPL" and cell.metric == "net_margin" and cell.fiscal_year == 2024
    )
    assert aapl_margin.status == "ok"
    assert aapl_margin.value is not None
    assert abs(aapl_margin.value - (Decimal("93736000000") / Decimal("391035000000"))) < Decimal(
        "0.0000001"
    )

    debt = next(
        cell
        for cell in table.cells
        if cell.ticker == "AAPL" and cell.metric == "debt_to_equity" and cell.fiscal_year == 2024
    )
    assert debt.status == "missing"

    trend = trend_series(
        session,
        company="MSFT",
        metric="revenue",
        periods=[2021, 2022, 2023, 2024, 2025],
    )
    assert any(calc.formula.startswith("(end / start)") for calc in trend.calculations)
