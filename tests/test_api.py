
from __future__ import annotations

import pytest

from api.schemas import ApiError, ChatRequest, CompareRequest
from api import services


def test_request_validation():
    with pytest.raises(ApiError):
        ChatRequest.from_dict({"question": ""})
    with pytest.raises(ApiError):
        CompareRequest.from_dict({"companies": ["TSLA"], "metrics": ["revenue"], "periods": [2024]})
    req = CompareRequest.from_dict(
        {"companies": ["aapl", "msft"], "metrics": ["net_margin"], "periods": ["FY2024"]}
    )
    assert req.companies == ["AAPL", "MSFT"]
    assert req.periods == [2024]


def test_live_api_services(seeded_session):
    session = seeded_session
    assert services.health(session)["status"] == "ok"
    companies = services.companies(session)
    assert {row["ticker"] for row in companies["companies"]} == {"AAPL", "MSFT"}

    financials = services.company_financials(session, "AAPL", period=2024, statement="income")
    assert financials["lines"]["revenue"]["value"] == "391035000000.000000"

    compare = services.compare(
        session,
        {
            "companies": ["AAPL", "MSFT"],
            "metrics": ["net_margin"],
            "periods": [2024],
        },
    )
    assert len(compare["cells"]) == 2

    search = services.search(
        session,
        {"query": "supply chain", "companies": ["AAPL"], "sections": ["risk_factors"], "limit": 3},
    )
    assert search["passages"]
    assert search["passages"][0]["source_url"]

    chat = services.chat(session, {"question": "What was Apple revenue in FY2024?"})
    assert chat["verification_status"] in {"verified", "partially_verified"}
    assert "391" in chat["answer"]

    filings = services.list_filings(session, ticker="AAPL", limit=5)
    assert filings["filings"]
    detail = services.filing_detail(session, filings["filings"][0]["filing_id"])
    assert detail["accession"]

    metrics = services.metrics_snapshot(session)
    assert metrics["companies"] == 2
    assert metrics["filings"] >= 1
