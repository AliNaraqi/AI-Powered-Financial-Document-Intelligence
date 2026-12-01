"""Typed rule-based query planner. No paid LLM."""

from __future__ import annotations

import re
from dataclasses import dataclass

from agents.state import AgentState


COMPANY_ALIASES = {
    "apple": "AAPL",
    "aapl": "AAPL",
    "microsoft": "MSFT",
    "msft": "MSFT",
}

METRIC_PATTERNS = {
    "revenue": [r"\brevenue\b", r"\bnet sales\b"],
    "net_income": [r"\bnet income\b", r"\bearnings\b(?!\s+per share)"],
    "operating_income": [r"\boperating income\b"],
    "gross_profit": [r"\bgross profit\b"],
    "assets": [r"\bassets\b", r"\btotal assets\b"],
    "liabilities": [r"\bliabilities\b"],
    "equity": [r"\bequity\b", r"\bshareholders'? equity\b"],
    "operating_cash_flow": [r"\boperating cash flow\b", r"\bcash from operations\b"],
    "free_cash_flow": [r"\bfree cash flow\b", r"\bfcf\b"],
    "gross_margin": [r"\bgross margin\b"],
    "operating_margin": [r"\boperating margin\b"],
    "net_margin": [r"\bnet margin\b", r"\bprofit margin\b"],
    "current_ratio": [r"\bcurrent ratio\b"],
    "debt_to_equity": [r"\bdebt[- ]to[- ]equity\b", r"\bd/e\b"],
    "revenue_growth": [r"\brevenue growth\b", r"\bgrowth in revenue\b"],
    "roa": [r"\broa\b", r"\breturn on assets\b"],
    "roe": [r"\broe\b", r"\breturn on equity\b"],
}

SECTION_PATTERNS = {
    "risk_factors": [r"\brisk(?:s| factors)?\b", r"\buncertainty\b"],
    "mda": [r"\bmd&a\b", r"\bmanagement.?s discussion\b", r"\bwhy did\b", r"\bexplain\b"],
    "business": [r"\bbusiness overview\b", r"\bproducts?\b", r"\bservices?\b"],
    "legal_proceedings": [r"\blegal proceedings?\b", r"\blitigation\b"],
}


@dataclass(frozen=True)
class Plan:
    intent: str
    companies: list[str]
    metrics: list[str]
    periods: list[int]
    sections: list[str]
    needs_financial: bool
    needs_retrieval: bool
    needs_calculation: bool
    warnings: list[str]


def _companies(question: str) -> list[str]:
    found: list[str] = []
    lower = question.lower()
    for alias, ticker in COMPANY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower) and ticker not in found:
            found.append(ticker)
    return found


def _metrics(question: str) -> list[str]:
    found: list[str] = []
    lower = question.lower()
    for metric, patterns in METRIC_PATTERNS.items():
        if any(re.search(pattern, lower) for pattern in patterns) and metric not in found:
            found.append(metric)
    return found


def _periods(question: str) -> list[int]:
    years = [int(year) for year in re.findall(r"\b(?:FY)?(20[2-3][0-9])\b", question, flags=re.I)]
    # Unique, preserve order.
    ordered: list[int] = []
    for year in years:
        if year not in ordered:
            ordered.append(year)
    range_match = re.search(
        r"\b(?:FY)?(20[2-3][0-9])\s*[-–to]+\s*(?:FY)?(20[2-3][0-9])\b",
        question,
        flags=re.I,
    )
    if range_match:
        start, end = int(range_match.group(1)), int(range_match.group(2))
        if start <= end:
            ordered = list(range(start, end + 1))
    return ordered


def _sections(question: str) -> list[str]:
    found: list[str] = []
    lower = question.lower()
    for section, patterns in SECTION_PATTERNS.items():
        if any(re.search(pattern, lower) for pattern in patterns) and section not in found:
            found.append(section)
    return found


def classify_intent(question: str, companies: list[str], metrics: list[str]) -> str:
    lower = question.lower()
    qualitative = bool(
        re.search(r"\brisk|\bdisclos|\bmd&a|\blitigation|\boverview|\bexplain why|\bwhy did", lower)
    )
    comparison = bool(re.search(r"\bcompar|\bversus\b|\bvs\.?\b", lower)) or len(companies) >= 2
    reasoning = bool(re.search(r"\bcagr\b|\bgrowth\b|\bmargin\b|\bratio\b|\bcalculate\b", lower))
    numerical = bool(metrics) or bool(re.search(r"\brevenue\b|\bnet income\b|\bhow much\b|\bwhat was\b", lower))
    comprehensive = bool(re.search(r"\banalyze\b|\bperformance\b|\boverall\b", lower))

    if comprehensive:
        return "comprehensive"
    if qualitative and (numerical or reasoning or comparison):
        return "hybrid"
    if qualitative and not numerical and not reasoning:
        return "qualitative"
    if comparison:
        return "comparison"
    if reasoning:
        return "financial_reasoning"
    if numerical:
        return "numerical"
    if qualitative:
        return "qualitative"
    return "unsupported"


def plan_question(question: str) -> Plan:
    companies = _companies(question)
    metrics = _metrics(question)
    periods = _periods(question)
    sections = _sections(question)
    intent = classify_intent(question, companies, metrics)
    warnings: list[str] = []

    if not periods and intent in {"numerical", "comparison", "financial_reasoning", "hybrid", "comprehensive"}:
        periods = [2024, 2025]
        warnings.append("No fiscal year found; defaulting to FY2024–FY2025.")
    if not metrics and intent in {"numerical", "comparison", "financial_reasoning", "comprehensive"}:
        metrics = ["revenue", "net_income"]
        warnings.append("No metric found; defaulting to revenue and net_income.")
    if not companies and intent != "unsupported":
        warnings.append("No supported company found. Supported pilot companies are AAPL and MSFT.")
        intent = "unsupported"
    if intent == "qualitative" and not sections:
        sections = ["risk_factors", "mda"]
    if intent == "hybrid" and not sections:
        sections = ["mda", "risk_factors"]

    needs_financial = intent in {
        "numerical",
        "comparison",
        "financial_reasoning",
        "hybrid",
        "comprehensive",
    }
    needs_retrieval = intent in {"qualitative", "hybrid", "comprehensive"}
    needs_calculation = intent in {
        "comparison",
        "financial_reasoning",
        "hybrid",
        "comprehensive",
    } or any(
        metric in {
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
        for metric in metrics
    ) or bool(re.search(r"\bcagr\b", question, flags=re.I))

    if intent == "unsupported":
        needs_financial = False
        needs_retrieval = False
        needs_calculation = False

    return Plan(
        intent=intent,
        companies=companies,
        metrics=metrics,
        periods=periods,
        sections=sections,
        needs_financial=needs_financial,
        needs_retrieval=needs_retrieval,
        needs_calculation=needs_calculation,
        warnings=warnings,
    )


def query_planner(state: AgentState) -> dict:
    plan = plan_question(state.question)
    return {
        "intent": plan.intent,
        "companies": plan.companies,
        "metrics": plan.metrics,
        "periods": plan.periods,
        "sections": plan.sections,
        "needs_financial": plan.needs_financial,
        "needs_retrieval": plan.needs_retrieval,
        "needs_calculation": plan.needs_calculation,
        "warnings": list(state.warnings) + plan.warnings,
        "tools_used": list(state.tools_used) + ["query_planner"],
    }
