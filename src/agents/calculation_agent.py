"""Calculation node for CAGR and derived metrics."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from agents.state import AgentState
from agents.tools import tool_compare, tool_trend


def calculation_agent(session: Session):
    def _run(state: AgentState) -> dict[str, Any]:
        if not state.needs_calculation:
            return {}
        results = dict(state.tool_results)
        calculations = list(state.calculations)
        tools = list(state.tools_used)
        warnings = list(state.warnings)

        wants_cagr = bool(re.search(r"\bcagr\b", state.question, flags=re.I))
        derived = [
            metric
            for metric in state.metrics
            if metric
            in {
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
        ]

        if wants_cagr:
            metric = "revenue" if "revenue" in state.metrics or not state.metrics else state.metrics[0]
            for company in state.companies:
                table = tool_trend(
                    session,
                    company=company,
                    metric=metric,
                    periods=state.periods,
                    as_of=state.as_of,
                )
                results[f"trend:{company}:{metric}"] = table
                calculations.extend(table.get("calculations") or [])
                warnings.extend(table.get("warnings") or [])
            tools.append("trend_series")

        if derived and "compare" not in results:
            table = tool_compare(
                session,
                companies=state.companies,
                metrics=derived,
                periods=state.periods,
                as_of=state.as_of,
            )
            results["derived_compare"] = table
            calculations.extend(table.get("calculations") or [])
            warnings.extend(table.get("warnings") or [])
            tools.append("compare_companies")

        return {
            "tool_results": results,
            "calculations": calculations,
            "tools_used": tools,
            "warnings": warnings,
        }

    return _run
