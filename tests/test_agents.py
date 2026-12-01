
from __future__ import annotations

from agents.planner import plan_question
from agents.workflow import ask, build_workflow


def test_planner_routes_major_intents():
    numerical = plan_question("What was Apple revenue in FY2024?")
    assert numerical.intent == "numerical"
    assert numerical.companies == ["AAPL"]
    assert "revenue" in numerical.metrics
    assert numerical.needs_financial and not numerical.needs_retrieval

    qualitative = plan_question("What risks does Microsoft disclose?")
    assert qualitative.intent == "qualitative"
    assert qualitative.companies == ["MSFT"]
    assert qualitative.needs_retrieval and not qualitative.needs_financial

    comparison = plan_question("Compare Apple and Microsoft revenue for FY2024 and FY2025")
    assert comparison.intent == "comparison"
    assert comparison.companies == ["AAPL", "MSFT"]

    hybrid = plan_question("Why did Apple revenue change in FY2025?")
    assert hybrid.intent == "hybrid"
    assert hybrid.needs_financial and hybrid.needs_retrieval

    unsupported = plan_question("What is Tesla gross margin?")
    assert unsupported.intent == "unsupported"


def test_live_graph_numerical_and_qualitative(seeded_session):
    session = seeded_session
    app = build_workflow(session)
    numerical = app.invoke({"question": "What was Apple revenue in FY2024?"})
    assert numerical.intent == "numerical"
    assert numerical.verification_status in {"verified", "partially_verified"}
    assert "391" in numerical.answer or "391.04" in numerical.answer
    assert "fact_id=" in numerical.answer
    assert "get_financial_metric" in numerical.tools_used

    qualitative = app.invoke(
        {"question": "What risks does Apple disclose about supply chain?"}
    )
    assert qualitative.intent == "qualitative"
    assert qualitative.evidence
    assert qualitative.evidence[0]["accession"]
    assert qualitative.evidence[0]["source_url"]
    assert qualitative.verification_status in {"verified", "partially_verified"}

    unsupported = ask("What is Tesla gross margin?", session=session)
    assert unsupported["verification_status"] == "insufficient_evidence"
    assert "supported" in unsupported["answer"].lower() or "pilot" in unsupported["answer"].lower()


def test_live_comparison_uses_calculations(seeded_session):
    result = ask("Compare Apple and Microsoft net margin for FY2024", session=seeded_session)
    assert result["intent"] == "comparison"
    assert set(result["companies"]) == {"AAPL", "MSFT"}
    assert result["verification_status"] in {"verified", "partially_verified"}
    assert "net_margin" in result["answer"]
