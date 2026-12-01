"""Shared result shapes for analytics. Every number keeps its fact IDs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class CalculationResult:
    calculation_id: str
    formula: str
    result: Decimal | None
    unit: str
    inputs: dict[str, Decimal]
    fact_ids: list[int]
    rounding: str = "DECIMAL_exact"
    status: str = "ok"
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["result"] = None if self.result is None else format(self.result, "f")
        payload["inputs"] = {key: format(value, "f") for key, value in self.inputs.items()}
        return payload


@dataclass(frozen=True)
class MetricResult:
    ticker: str
    metric: str
    fiscal_year: int
    value: Decimal | None
    unit: str | None
    period_start: date | None
    period_end: date | None
    fact_id: int | None
    accession: str | None
    source_url: str | None
    status: str
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["value"] = None if self.value is None else format(self.value, "f")
        payload["period_start"] = None if self.period_start is None else self.period_start.isoformat()
        payload["period_end"] = None if self.period_end is None else self.period_end.isoformat()
        return payload


@dataclass(frozen=True)
class StatementResult:
    ticker: str
    statement: str
    fiscal_year: int
    period_end: date | None
    lines: dict[str, MetricResult]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "statement": self.statement,
            "fiscal_year": self.fiscal_year,
            "period_end": None if self.period_end is None else self.period_end.isoformat(),
            "lines": {name: line.to_dict() for name, line in self.lines.items()},
            "warnings": list(self.warnings),
        }
