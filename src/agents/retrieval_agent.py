"""Document retrieval node."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from agents.state import AgentState
from agents.tools import tool_search


def document_retrieval_agent(session: Session):
    def _run(state: AgentState) -> dict[str, Any]:
        if not state.needs_retrieval:
            return {}
        payload = tool_search(
            session,
            question=state.question,
            companies=state.companies or None,
            sections=state.sections or None,
            periods=state.periods or None,
            as_of=state.as_of,
        )
        evidence = list(payload.get("passages") or [])
        warnings = list(state.warnings) + list(payload.get("warnings") or [])
        if not evidence:
            warnings.append("No disclosure passages matched the filters.")
        tools = list(state.tools_used) + ["search_disclosures"]
        results = dict(state.tool_results)
        results["retrieval"] = payload
        return {
            "tool_results": results,
            "evidence": evidence,
            "tools_used": tools,
            "warnings": warnings,
        }

    return _run
