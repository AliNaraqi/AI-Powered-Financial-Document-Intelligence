"""Evidence verifier. Only tool-backed claims may pass."""

from __future__ import annotations

from typing import Any

from agents.state import AgentState


def _metric_rows(tool_results: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key, value in tool_results.items():
        if key.startswith("metric:") and isinstance(value, dict):
            rows.append(value)
        if key in {"compare", "derived_compare"} and isinstance(value, dict):
            rows.extend(value.get("cells") or [])
        if key.startswith("trend:") and isinstance(value, dict):
            rows.extend(value.get("cells") or [])
        if key.startswith("income:") and isinstance(value, dict):
            for line in (value.get("lines") or {}).values():
                rows.append(line)
    return rows


def evidence_verifier(state: AgentState) -> dict[str, Any]:
    warnings = list(state.warnings)
    status = "verified"
    ok_facts = 0
    missing_facts = 0

    for row in _metric_rows(state.tool_results):
        if row.get("status") == "ok" and row.get("value") is not None:
            ok_facts += 1
        elif row.get("status") in {"missing", "abstain"} or (
            "value" in row and row.get("value") is None
        ):
            missing_facts += 1
            if row.get("warning"):
                warnings.append(str(row["warning"]))

    if state.needs_retrieval and not state.evidence:
        status = "insufficient_evidence"
        warnings.append("Qualitative request lacked retrieval evidence.")
    if state.needs_financial and ok_facts == 0 and state.intent != "qualitative":
        status = "insufficient_evidence"
        warnings.append("Numerical request lacked usable reported facts.")
    if state.needs_financial and ok_facts and missing_facts:
        if status == "verified":
            status = "partially_verified"
        warnings.append("Some requested metrics or periods were missing.")
    if state.intent == "unsupported":
        status = "insufficient_evidence"
        warnings.append("Question is outside the supported pilot tools.")

    for item in state.evidence:
        if not item.get("accession") or not item.get("source_url"):
            if status == "verified":
                status = "partially_verified"
            warnings.append(f"Passage {item.get('passage_id')} is missing provenance fields.")

    for calc in state.calculations:
        if calc.get("status") in {"abstain", "warning"} and calc.get("warning"):
            warnings.append(str(calc["warning"]))
            if status == "verified":
                status = "partially_verified"

    update: dict[str, Any] = {
        "verification_status": status,
        "warnings": list(dict.fromkeys(warnings)),
        "tools_used": list(state.tools_used) + ["evidence_verifier"],
    }
    if (
        status == "insufficient_evidence"
        and state.retry_count < state.max_retries
        and state.needs_retrieval
    ):
        update["retry_count"] = state.retry_count + 1
        update["sections"] = []
    return update


def route_after_verify(state: AgentState) -> str:
    if (
        state.verification_status == "insufficient_evidence"
        and state.retry_count > 0
        and state.retry_count <= state.max_retries
        and state.needs_retrieval
        and not state.sections
        and state.tools_used.count("search_disclosures") <= state.retry_count
    ):
        return "retry_retrieval"
    return "respond"
