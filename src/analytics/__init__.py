"""Deterministic financial calculations for Week 2."""

from analytics.comparison import compare_companies, trend_series
from analytics.financial_metrics import (
    get_balance_sheet,
    get_cash_flow,
    get_financial_metric,
    get_income_statement,
)
from analytics.growth import calculate_cagr, calculate_growth_rate
from analytics.ratios import calculate_financial_ratio, free_cash_flow

__all__ = [
    "calculate_cagr",
    "calculate_financial_ratio",
    "calculate_growth_rate",
    "compare_companies",
    "free_cash_flow",
    "get_balance_sheet",
    "get_cash_flow",
    "get_financial_metric",
    "get_income_statement",
    "trend_series",
]
