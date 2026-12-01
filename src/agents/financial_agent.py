"""Financial data node."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from agents.state import AgentState
from agents.tools import tool_compare, tool_get_metric, tool_income_statement


def financial_data_agent(session: Session):
    def _run(state: AgentState) -> dict[str, Any]:
        if not state.needs_financial:
            return {}
        results: dict[str, Any] = dict(state.tool_results)
        tools = list(state.tools_used)
        warnings = list(state.warnings)

        if state.intent in {"comparison", "comprehensive"} or len(state.companies) > 1:
            table = tool_compare(
                session,
                companies=state.companies,
                metrics=state.metrics or ["revenue"],
                periods=state.periods,
                as_of=state.as_of,
            )
            results["compare"] = table
            tools.append("compare_companies")
            warnings.extend(table.get("warnings") or [])
            return {
                "tool_results": results,
                "tools_used": tools,
                "warnings": warnings,
                "calculations": list(state.calculations) + list(table.get("calculations") or []),
            }

        # One shared SQLAlchemy session is not safe for threaded concurrent reads.
        fetched: dict[str, Any] = {}
        for company in state.companies:
            for metric in state.metrics or ["revenue"]:
                for period in state.periods:
                    key = f"metric:{company}:{metric}:{period}"
                    fetched[key] = tool_get_metric(
                        session, company=company, metric=metric, period=period, as_of=state.as_of
                    )
            if state.intent in {"numerical", "hybrid", "comprehensive"}:
                for period in state.periods:
                    key = f"income:{company}:{period}"
                    fetched[key] = tool_income_statement(
                        session, company=company, period=period, as_of=state.as_of
                    )

        results.update(fetched)
        tools.append("get_financial_metric")
        if any(key.startswith("income:") for key in fetched):
            tools.append("get_income_statement")
        for value in fetched.values():
            if isinstance(value, dict) and value.get("warning"):
                warnings.append(str(value["warning"]))
            if isinstance(value, dict) and value.get("warnings"):
                warnings.extend(value["warnings"])
        return {"tool_results": results, "tools_used": tools, "warnings": warnings}

    return _run
