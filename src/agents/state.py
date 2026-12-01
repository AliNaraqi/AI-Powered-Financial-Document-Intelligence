"""Shared orchestration state."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


INTENTS = (
    "numerical",
    "qualitative",
    "comparison",
    "financial_reasoning",
    "hybrid",
    "comprehensive",
    "unsupported",
)


@dataclass
class AgentState:
    question: str
    intent: str = "unsupported"
    companies: list[str] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)
    periods: list[int] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    as_of: date | None = None
    needs_financial: bool = False
    needs_retrieval: bool = False
    needs_calculation: bool = False
    tool_results: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    calculations: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 1
    verification_status: str = "not_verified"
    answer: str = ""
    request_id: str = ""
