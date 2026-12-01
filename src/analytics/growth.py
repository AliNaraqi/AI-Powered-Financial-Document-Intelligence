"""Growth and CAGR. Missing or invalid bases return a warning, not a made-up number."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from hashlib import sha1

from analytics.types import CalculationResult


ZERO = Decimal("0")


def _cid(*parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    return sha1(raw.encode("utf-8")).hexdigest()[:16]


def calculate_growth_rate(
    current: Decimal,
    previous: Decimal,
    *,
    fact_ids: list[int] | None = None,
    unit: str = "ratio",
) -> CalculationResult:
    ids = list(fact_ids or [])
    formula = "(current - previous) / previous"
    if previous == ZERO:
        return CalculationResult(
            calculation_id=_cid("growth", current, previous, *ids),
            formula=formula,
            result=None,
            unit=unit,
            inputs={"current": current, "previous": previous},
            fact_ids=ids,
            status="abstain",
            warning="Growth is undefined when the previous period is zero.",
        )
    if previous < ZERO:
        result = (current - previous) / previous
        return CalculationResult(
            calculation_id=_cid("growth", current, previous, *ids),
            formula=formula,
            result=result,
            unit=unit,
            inputs={"current": current, "previous": previous},
            fact_ids=ids,
            status="warning",
            warning="Previous period is negative. Growth can be misleading.",
        )
    return CalculationResult(
        calculation_id=_cid("growth", current, previous, *ids),
        formula=formula,
        result=(current - previous) / previous,
        unit=unit,
        inputs={"current": current, "previous": previous},
        fact_ids=ids,
    )


def calculate_cagr(
    start: Decimal,
    end: Decimal,
    periods: int,
    *,
    fact_ids: list[int] | None = None,
    unit: str = "ratio",
) -> CalculationResult:
    ids = list(fact_ids or [])
    formula = "(end / start) ^ (1 / periods) - 1"
    if periods <= 0:
        return CalculationResult(
            calculation_id=_cid("cagr", start, end, periods, *ids),
            formula=formula,
            result=None,
            unit=unit,
            inputs={"start": start, "end": end, "periods": Decimal(periods)},
            fact_ids=ids,
            status="abstain",
            warning="CAGR needs a positive number of elapsed annual intervals.",
        )
    if start <= ZERO:
        return CalculationResult(
            calculation_id=_cid("cagr", start, end, periods, *ids),
            formula=formula,
            result=None,
            unit=unit,
            inputs={"start": start, "end": end, "periods": Decimal(periods)},
            fact_ids=ids,
            status="abstain",
            warning="CAGR needs a positive beginning value.",
        )
    if end < ZERO:
        return CalculationResult(
            calculation_id=_cid("cagr", start, end, periods, *ids),
            formula=formula,
            result=None,
            unit=unit,
            inputs={"start": start, "end": end, "periods": Decimal(periods)},
            fact_ids=ids,
            status="abstain",
            warning="CAGR is undefined for a negative ending value.",
        )
    try:
        ratio = end / start
        result = ratio ** (Decimal(1) / Decimal(periods)) - Decimal(1)
    except (InvalidOperation, ValueError):
        return CalculationResult(
            calculation_id=_cid("cagr", start, end, periods, *ids),
            formula=formula,
            result=None,
            unit=unit,
            inputs={"start": start, "end": end, "periods": Decimal(periods)},
            fact_ids=ids,
            status="abstain",
            warning="CAGR could not be calculated for these inputs.",
        )
    return CalculationResult(
        calculation_id=_cid("cagr", start, end, periods, *ids),
        formula=formula,
        result=result,
        unit=unit,
        inputs={"start": start, "end": end, "periods": Decimal(periods)},
        fact_ids=ids,
    )
