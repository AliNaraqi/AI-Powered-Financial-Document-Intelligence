"""Request validation without Pydantic/FastAPI installs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any


SUPPORTED_TICKERS = {"AAPL", "MSFT"}
SUPPORTED_METRICS = {
    "revenue",
    "net_income",
    "operating_income",
    "gross_profit",
    "assets",
    "liabilities",
    "equity",
    "operating_cash_flow",
    "free_cash_flow",
    "gross_margin",
    "operating_margin",
    "net_margin",
    "current_ratio",
    "debt_to_equity",
    "revenue_growth",
    "roa",
    "roe",
}


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    def to_dict(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message}}


def _parse_year(value: str | int) -> int:
    text = str(value).upper().replace("FY", "").strip()
    if not text.isdigit():
        raise ApiError(400, "invalid_period", f"Invalid fiscal period '{value}'.")
    year = int(text)
    if year < 2021 or year > 2026:
        raise ApiError(400, "invalid_period", f"Period '{value}' is outside indexed coverage.")
    return year


def _parse_as_of(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ApiError(400, "invalid_as_of", "as_of must be YYYY-MM-DD.") from exc


def parse_tickers(values: list[str] | None) -> list[str]:
    if not values:
        raise ApiError(400, "missing_companies", "Provide at least one company ticker.")
    tickers = [value.upper().strip() for value in values]
    bad = [ticker for ticker in tickers if ticker not in SUPPORTED_TICKERS]
    if bad:
        raise ApiError(
            400,
            "unsupported_company",
            f"Unsupported companies {bad}. Pilot supports AAPL and MSFT.",
        )
    return tickers


def parse_metrics(values: list[str] | None) -> list[str]:
    if not values:
        return ["revenue", "net_income"]
    metrics = [value.strip().lower() for value in values]
    bad = [metric for metric in metrics if metric not in SUPPORTED_METRICS]
    if bad:
        raise ApiError(400, "unsupported_metric", f"Unsupported metrics {bad}.")
    return metrics


def parse_periods(values: list[str | int] | None) -> list[int]:
    if not values:
        return [2024, 2025]
    return [_parse_year(value) for value in values]


@dataclass
class ChatRequest:
    question: str
    companies: list[str] = field(default_factory=list)
    periods: list[int] = field(default_factory=list)
    as_of: date | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ChatRequest":
        question = str(payload.get("question") or "").strip()
        if not question:
            raise ApiError(400, "missing_question", "question is required.")
        if len(question) > 2000:
            raise ApiError(400, "question_too_large", "question exceeds 2000 characters.")
        companies = payload.get("companies") or []
        periods = payload.get("periods") or []
        return cls(
            question=question,
            companies=[value.upper() for value in companies] if companies else [],
            periods=parse_periods(periods) if periods else [],
            as_of=_parse_as_of(payload.get("as_of")),
        )


@dataclass
class CompareRequest:
    companies: list[str]
    metrics: list[str]
    periods: list[int]
    as_of: date | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CompareRequest":
        return cls(
            companies=parse_tickers(payload.get("companies")),
            metrics=parse_metrics(payload.get("metrics")),
            periods=parse_periods(payload.get("periods")),
            as_of=_parse_as_of(payload.get("as_of")),
        )


@dataclass
class SearchRequest:
    query: str
    companies: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    periods: list[int] = field(default_factory=list)
    as_of: date | None = None
    limit: int = 5

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SearchRequest":
        query = str(payload.get("query") or payload.get("question") or "").strip()
        if not query:
            raise ApiError(400, "missing_query", "query is required.")
        if len(query) > 2000:
            raise ApiError(400, "query_too_large", "query exceeds 2000 characters.")
        companies = payload.get("companies") or []
        if companies:
            companies = parse_tickers(companies)
        periods = payload.get("periods") or []
        limit = int(payload.get("limit") or 5)
        if limit < 1 or limit > 20:
            raise ApiError(400, "invalid_limit", "limit must be between 1 and 20.")
        return cls(
            query=query,
            companies=companies,
            sections=[str(value) for value in (payload.get("sections") or [])],
            periods=parse_periods(periods) if periods else [],
            as_of=_parse_as_of(payload.get("as_of")),
            limit=limit,
        )


def to_jsonable(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if dataclasses_is_dataclass(value):
        return {key: to_jsonable(item) for key, item in asdict(value).items()}
    return value


def dataclasses_is_dataclass(value: Any) -> bool:
    from dataclasses import is_dataclass

    return is_dataclass(value) and not isinstance(value, type)
