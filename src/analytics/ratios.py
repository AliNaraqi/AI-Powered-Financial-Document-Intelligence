"""Profitability, liquidity, leverage, and free cash flow."""

from __future__ import annotations

from decimal import Decimal
from hashlib import sha1

from analytics.types import CalculationResult


ZERO = Decimal("0")

RATIO_FORMULAS = {
    "gross_margin": ("gross_profit", "revenue"),
    "operating_margin": ("operating_income", "revenue"),
    "net_margin": ("net_income", "revenue"),
    "current_ratio": ("current_assets", "current_liabilities"),
    "debt_to_equity": ("total_debt", "equity"),
    "roa": ("net_income", "average_assets"),
    "roe": ("net_income", "average_equity"),
}


def _cid(*parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    return sha1(raw.encode("utf-8")).hexdigest()[:16]


def calculate_financial_ratio(
    metric: str,
    facts: dict[str, Decimal],
    *,
    fact_ids: list[int] | None = None,
) -> CalculationResult:
    ids = list(fact_ids or [])
    if metric not in RATIO_FORMULAS:
        return CalculationResult(
            calculation_id=_cid("ratio", metric, *ids),
            formula=metric,
            result=None,
            unit="ratio",
            inputs=dict(facts),
            fact_ids=ids,
            status="abstain",
            warning=f"Unsupported ratio '{metric}'.",
        )
    numerator_key, denominator_key = RATIO_FORMULAS[metric]
    if numerator_key not in facts or denominator_key not in facts:
        return CalculationResult(
            calculation_id=_cid("ratio", metric, *ids),
            formula=f"{numerator_key} / {denominator_key}",
            result=None,
            unit="ratio",
            inputs=dict(facts),
            fact_ids=ids,
            status="abstain",
            warning=f"Missing inputs for {metric}.",
        )
    numerator = facts[numerator_key]
    denominator = facts[denominator_key]
    if denominator == ZERO:
        return CalculationResult(
            calculation_id=_cid("ratio", metric, *ids),
            formula=f"{numerator_key} / {denominator_key}",
            result=None,
            unit="ratio",
            inputs={numerator_key: numerator, denominator_key: denominator},
            fact_ids=ids,
            status="abstain",
            warning=f"{metric} is undefined when {denominator_key} is zero.",
        )
    if denominator < ZERO and metric in {"debt_to_equity", "roe", "roa"}:
        result = numerator / denominator
        return CalculationResult(
            calculation_id=_cid("ratio", metric, *ids),
            formula=f"{numerator_key} / {denominator_key}",
            result=result,
            unit="ratio",
            inputs={numerator_key: numerator, denominator_key: denominator},
            fact_ids=ids,
            status="warning",
            warning=f"{denominator_key} is negative. {metric} can be misleading.",
        )
    return CalculationResult(
        calculation_id=_cid("ratio", metric, *ids),
        formula=f"{numerator_key} / {denominator_key}",
        result=numerator / denominator,
        unit="ratio",
        inputs={numerator_key: numerator, denominator_key: denominator},
        fact_ids=ids,
    )


def free_cash_flow(
    operating_cash_flow: Decimal,
    capital_expenditures: Decimal,
    *,
    fact_ids: list[int] | None = None,
) -> CalculationResult:
    """FCF = operating cash flow − positive capital expenditure outflow.

    CapEx is stored as a positive outflow from SEC tags such as
    PaymentsToAcquirePropertyPlantAndEquipment. A negative CapEx value is
    treated as an inflow and subtracted as a negative number only after a
    warning, so the sign stays explicit.
    """

    ids = list(fact_ids or [])
    formula = "operating_cash_flow - capital_expenditures"
    warning = None
    status = "ok"
    capex = capital_expenditures
    if capital_expenditures < ZERO:
        warning = "Capital expenditures were negative. Check the reported sign."
        status = "warning"
    result = operating_cash_flow - capex
    return CalculationResult(
        calculation_id=_cid("fcf", operating_cash_flow, capital_expenditures, *ids),
        formula=formula,
        result=result,
        unit="USD",
        inputs={
            "operating_cash_flow": operating_cash_flow,
            "capital_expenditures": capital_expenditures,
        },
        fact_ids=ids,
        status=status,
        warning=warning,
    )


def average_balance(opening: Decimal, closing: Decimal) -> Decimal:
    return (opening + closing) / Decimal(2)
