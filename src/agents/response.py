"""Deterministic response generator. No paid LLM; only verified tool outputs."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from agents.state import AgentState


def _fmt_money(value: str | None) -> str:
    if value is None:
        return "n/a"
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        return str(value)
    if abs(amount) >= Decimal("1000000000"):
        return f"${amount / Decimal('1000000000'):,.2f}B"
    if abs(amount) >= Decimal("1000000"):
        return f"${amount / Decimal('1000000'):,.2f}M"
    return f"${amount:,.2f}"


def _fmt_ratio(value: str | None) -> str:
    if value is None:
        return "n/a"
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        return str(value)
    return f"{amount * Decimal('100'):.2f}%"


def response_generator(state: AgentState) -> dict[str, Any]:
    lines: list[str] = []
    if state.intent == "unsupported":
        lines.append(
            "I can only answer pilot questions about AAPL and MSFT using reported "
            "SEC facts and indexed disclosures. Rephrase with a supported company, "
            "metric, or risk/MD&A question."
        )
    elif state.verification_status == "insufficient_evidence":
        lines.append(
            "I do not have enough verified evidence to answer that question. "
            "No unsupported number or citation was invented."
        )
    else:
        lines.append(f"Intent: {state.intent}. Verification: {state.verification_status}.")
        lines.append("")
        lines.append("Financial findings")
        money_metrics = {
            "revenue",
            "net_income",
            "operating_income",
            "gross_profit",
            "assets",
            "liabilities",
            "equity",
            "operating_cash_flow",
            "free_cash_flow",
            "capital_expenditures",
        }
        ratio_metrics = {
            "gross_margin",
            "operating_margin",
            "net_margin",
            "current_ratio",
            "debt_to_equity",
            "revenue_growth",
            "roa",
            "roe",
        }
        printed = 0
        for key, value in state.tool_results.items():
            if key.startswith("metric:") and isinstance(value, dict) and value.get("status") == "ok":
                metric = value.get("metric")
                shown = (
                    _fmt_ratio(value.get("value"))
                    if metric in ratio_metrics
                    else _fmt_money(value.get("value"))
                    if metric in money_metrics
                    else value.get("value")
                )
                lines.append(
                    f"- {value.get('ticker')} FY{value.get('fiscal_year')} {metric}: {shown} "
                    f"(fact_id={value.get('fact_id')}, accession={value.get('accession')})"
                )
                printed += 1
            if key in {"compare", "derived_compare"} and isinstance(value, dict):
                for cell in value.get("cells") or []:
                    if cell.get("status") != "ok":
                        continue
                    metric = cell.get("metric")
                    shown = (
                        _fmt_ratio(cell.get("value"))
                        if metric in ratio_metrics or metric.endswith("margin") or metric.endswith("growth")
                        else _fmt_money(cell.get("value"))
                        if metric in money_metrics
                        else cell.get("value")
                    )
                    lines.append(
                        f"- {cell.get('ticker')} FY{cell.get('fiscal_year')} {metric}: {shown} "
                        f"(fact_id={cell.get('fact_id')})"
                    )
                    printed += 1
        if printed == 0 and state.needs_financial:
            lines.append("- No reported financial rows were available.")

        if state.calculations:
            lines.append("")
            lines.append("Calculations")
            for calc in state.calculations:
                if calc.get("result") is None:
                    lines.append(
                        f"- {calc.get('formula')}: abstained ({calc.get('warning')})"
                    )
                else:
                    result = calc.get("result")
                    shown = (
                        _fmt_ratio(result)
                        if "margin" in str(calc.get("formula"))
                        or "growth" in str(calc.get("formula"))
                        or "CAGR" in str(calc.get("formula")).upper()
                        or "^" in str(calc.get("formula"))
                        else result
                    )
                    if "^" in str(calc.get("formula")):
                        shown = _fmt_ratio(result)
                    lines.append(
                        f"- {calc.get('formula')} = {shown} "
                        f"(calculation_id={calc.get('calculation_id')}, inputs={calc.get('fact_ids')})"
                    )

        if state.evidence:
            lines.append("")
            lines.append("Disclosure evidence")
            for item in state.evidence[:5]:
                lines.append(
                    f"- [{item.get('rank')}] {item.get('ticker')} {item.get('form')} "
                    f"{item.get('section')} accession={item.get('accession')} "
                    f"passage_id={item.get('passage_id')}"
                )
                lines.append(f"  {item.get('excerpt')}")
                lines.append(f"  source: {item.get('source_url')}")

    if state.warnings:
        lines.append("")
        lines.append("Warnings")
        for warning in state.warnings:
            lines.append(f"- {warning}")

    return {
        "answer": "\n".join(lines).strip(),
        "tools_used": list(state.tools_used) + ["response_generator"],
    }
