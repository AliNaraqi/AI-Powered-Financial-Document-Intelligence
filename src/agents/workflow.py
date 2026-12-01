"""Compile and run the Week-4 orchestration graph."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from agents.calculation_agent import calculation_agent
from agents.financial_agent import financial_data_agent
from agents.graph_runtime import END, StateGraph
from agents.planner import query_planner
from agents.response import response_generator
from agents.retrieval_agent import document_retrieval_agent
from agents.state import AgentState
from agents.verifier import evidence_verifier, route_after_verify
from database.connection import make_engine


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def build_workflow(session: Session):
    graph = StateGraph(AgentState)
    graph.add_node("query_planner", query_planner)
    graph.add_node("financial_data_agent", financial_data_agent(session))
    graph.add_node("calculation_agent", calculation_agent(session))
    graph.add_node("document_retrieval_agent", document_retrieval_agent(session))
    graph.add_node("evidence_verifier", evidence_verifier)
    graph.add_node("response_generator", response_generator)

    graph.set_entry_point("query_planner")
    graph.add_edge("query_planner", "financial_data_agent")
    graph.add_edge("financial_data_agent", "calculation_agent")
    graph.add_edge("calculation_agent", "document_retrieval_agent")
    graph.add_edge("document_retrieval_agent", "evidence_verifier")
    graph.add_conditional_edges(
        "evidence_verifier",
        route_after_verify,
        {
            "retry_retrieval": "document_retrieval_agent",
            "respond": "response_generator",
        },
    )
    graph.add_edge("response_generator", END)
    return graph.compile()


def ask(
    question: str,
    *,
    as_of: date | None = None,
    session: Session | None = None,
) -> dict:
    root = project_root()
    load_dotenv(root / ".env")
    owns_session = session is None
    engine = None
    if owns_session:
        engine = make_engine()
        session = Session(engine)
    assert session is not None
    try:
        app = build_workflow(session)
        state = app.invoke(
            {
                "question": question,
                "as_of": as_of,
                "request_id": str(uuid.uuid4()),
            }
        )
        return {
            "request_id": state.request_id,
            "question": state.question,
            "intent": state.intent,
            "companies": state.companies,
            "metrics": state.metrics,
            "periods": state.periods,
            "answer": state.answer,
            "citations": state.evidence,
            "calculations": state.calculations,
            "tools_used": state.tools_used,
            "verification_status": state.verification_status,
            "warnings": state.warnings,
        }
    finally:
        if owns_session:
            session.close()
            if engine is not None:
                engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the FinSight orchestration graph.")
    parser.add_argument("question", nargs="?", help="Question to ask")
    parser.add_argument("--json", action="store_true", help="Print the full JSON payload")
    args = parser.parse_args(argv)
    question = args.question or "What was Apple revenue in FY2024?"
    result = ask(question)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(result["answer"])
        print()
        print("verification:", result["verification_status"])
        print("tools:", ", ".join(result["tools_used"]))


if __name__ == "__main__":
    main()
