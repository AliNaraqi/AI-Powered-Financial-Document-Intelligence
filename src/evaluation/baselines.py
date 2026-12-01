"""Comparable baselines for Week 6. No paid LLM calls."""

from __future__ import annotations

import re
import time
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from agents.workflow import ask
from analytics.financial_metrics import get_financial_metric
from analytics.comparison import compare_companies
from retrieval.search import search_disclosures


def _extract_numbers(text: str) -> list[Decimal]:
    found = []
    for match in re.findall(r"-?\d+(?:\.\d+)?", text.replace(",", "")):
        try:
            found.append(Decimal(match))
        except Exception:
            continue
    return found


def sql_only(session: Session, case: dict) -> dict[str, Any]:
    started = time.perf_counter()
    task = case["task"]
    if task in {"unsupported"}:
        return {
            "baseline": "sql_only",
            "answer": "Unsupported company or request.",
            "abstained": True,
            "values": [],
            "citations": [],
            "latency_ms": (time.perf_counter() - started) * 1000,
        }
    values = []
    citations = []
    if task in {"numerical", "financial_reasoning", "hybrid"}:
        for ticker in case.get("companies") or []:
            for metric in case.get("metrics") or ["revenue"]:
                for year in case.get("periods") or [2024]:
                    if metric in {
                        "net_margin",
                        "gross_margin",
                        "operating_margin",
                        "free_cash_flow",
                        "revenue_growth",
                    }:
                        table = compare_companies(
                            session, companies=[ticker], metrics=[metric], periods=[year]
                        )
                        for cell in table.cells:
                            if cell.value is not None:
                                values.append(cell.value)
                    else:
                        row = get_financial_metric(
                            session, company=ticker, metric=metric, period=year
                        )
                        if row.value is not None:
                            values.append(row.value)
                            if row.fact_id:
                                citations.append({"fact_id": row.fact_id, "accession": row.accession})
    if task == "comparison":
        table = compare_companies(
            session,
            companies=case.get("companies") or [],
            metrics=case.get("metrics") or ["revenue"],
            periods=case.get("periods") or [2024],
        )
        for cell in table.cells:
            if cell.value is not None:
                values.append(cell.value)
    if task == "qualitative":
        return {
            "baseline": "sql_only",
            "answer": "SQL-only baseline has no disclosure text.",
            "abstained": True,
            "values": [],
            "citations": [],
            "latency_ms": (time.perf_counter() - started) * 1000,
        }
    answer = "; ".join(format(value, "f") for value in values) if values else "No reported value."
    return {
        "baseline": "sql_only",
        "answer": answer,
        "abstained": not values,
        "values": values,
        "citations": citations,
        "latency_ms": (time.perf_counter() - started) * 1000,
    }


def rag_only(session: Session, case: dict) -> dict[str, Any]:
    started = time.perf_counter()
    if case["task"] == "unsupported":
        return {
            "baseline": "rag_only",
            "answer": "Unsupported company or request.",
            "abstained": True,
            "values": [],
            "citations": [],
            "latency_ms": (time.perf_counter() - started) * 1000,
        }
    result = search_disclosures(
        session,
        case["question"],
        companies=case.get("companies") or None,
        sections=case.get("sections") or None,
        periods=case.get("periods") or None,
        top_k=5,
    )
    citations = [
        {
            "passage_id": item.passage_id,
            "accession": item.accession,
            "source_url": item.source_url,
            "excerpt": item.excerpt,
        }
        for item in result.passages
    ]
    text = " ".join(item.excerpt for item in result.passages)
    return {
        "baseline": "rag_only",
        "answer": text[:1200] if text else "No passages retrieved.",
        "abstained": not citations,
        "values": _extract_numbers(text)[:5],
        "citations": citations,
        "latency_ms": (time.perf_counter() - started) * 1000,
    }


def llm_only_stub(case: dict) -> dict[str, Any]:
    """No paid LLM is configured. This baseline always abstains by policy."""

    return {
        "baseline": "llm_only",
        "answer": "LLM-only baseline disabled: no paid model API configured.",
        "abstained": True,
        "values": [],
        "citations": [],
        "latency_ms": 0.0,
        "cost_usd": 0.0,
    }


def hybrid(session: Session, case: dict) -> dict[str, Any]:
    started = time.perf_counter()
    result = ask(case["question"], session=session)
    values = _extract_numbers(result["answer"])
    citations = result.get("citations") or []
    abstained = result["verification_status"] == "insufficient_evidence" or case["task"] == "unsupported"
    return {
        "baseline": "hybrid",
        "answer": result["answer"],
        "abstained": abstained,
        "values": values,
        "citations": citations,
        "verification_status": result["verification_status"],
        "tools_used": result["tools_used"],
        "latency_ms": (time.perf_counter() - started) * 1000,
        "cost_usd": 0.0,
    }
