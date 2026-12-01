
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from database.connection import make_engine, prepare_database
from database.models import Base, FinancialFact
from ingestion.filing_parser import parse_filing_sections
from ingestion.pipeline import upsert_facts, upsert_reference_data
from ingestion.xbrl_extractor import (
    MetricSpec,
    classify_period,
    extract_facts,
    latest_vintage,
)


METRICS = [
    MetricSpec("revenue", "income_statement", "duration", "USD", ("Revenues", "SalesRevenueNet")),
    MetricSpec("assets", "balance_sheet", "instant", "USD", ("Assets",)),
    MetricSpec("cost_of_revenue", "income_statement", "duration", "USD", ("CostOfRevenue",)),
    MetricSpec(
        "free_cash_flow",
        "cash_flow",
        "duration",
        "USD",
        (),
        derived=True,
        formula="operating_cash_flow - capital_expenditures",
    ),
]


def _row(start, end, val, accn, fy, fp, form, filed):
    item = {
        "end": end,
        "val": val,
        "accn": accn,
        "fy": fy,
        "fp": fp,
        "form": form,
        "filed": filed,
    }
    if start:
        item["start"] = start
    return item


def _facts():
    return {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            _row("2023-01-01", "2023-12-31", 100, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01"),
                            _row("2023-01-01", "2023-12-31", 110, "0001-24-000009", 2023, "FY", "10-K", "2025-02-01"),
                            _row("2023-01-01", "2023-06-30", 40, "0001-23-000010", 2023, "Q2", "10-Q", "2023-08-01"),
                            _row("2023-04-01", "2023-06-30", 25, "0001-23-000010", 2023, "Q2", "10-Q", "2023-08-01"),
                            _row("2023-01-01", "2023-12-31", 100, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01"),
                        ]
                    }
                },
                "Assets": {
                    "units": {
                        "USD": [
                            _row(None, "2023-12-31", 500, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01"),
                        ]
                    }
                },
                "CostOfRevenue": {"units": {"EUR": [_row("2023-01-01", "2023-12-31", 9, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01")]}},
                "CustomOnly": {"units": {"USD": [_row("2023-01-01", "2023-12-31", 1, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01")]}},
            }
        }
    }


def test_period_classes_separate_quarter_ytd_and_snapshot():
    assert classify_period(date(2023, 4, 1), date(2023, 6, 30), "Q2") == "quarter"
    assert classify_period(date(2023, 1, 1), date(2023, 6, 30), "Q2") == "ytd"
    assert classify_period(date(2023, 1, 1), date(2023, 12, 31), "FY") == "annual"
    assert classify_period(None, date(2023, 12, 31), "FY") == "instant"


def test_extract_keeps_vintages_and_skips_unmapped_or_wrong_unit():
    facts, warnings = extract_facts(
        _facts(),
        METRICS,
        taxonomy="us-gaap",
        mapping_version="test",
        fiscal_years={2023},
        forms={"10-K", "10-Q", "10-K/A", "10-Q/A"},
    )
    revenue = [fact for fact in facts if fact.metric_name == "revenue"]
    assert len(revenue) == 4
    assert {fact.period_basis for fact in revenue} == {"annual", "quarter", "ytd"}
    assert any(fact.metric_name == "assets" and fact.period_basis == "instant" for fact in facts)
    assert all(fact.metric_name != "free_cash_flow" for fact in facts)
    assert any(warning.startswith("unit_mismatch:cost_of_revenue") for warning in warnings)
    annual = [fact for fact in latest_vintage(facts) if fact.metric_name == "revenue" and fact.period_basis == "annual"]
    assert len(annual) == 1
    assert annual[0].value == Decimal("110")
    assert annual[0].filed_at == date(2025, 2, 1)


def test_prior_year_column_is_not_labeled_with_the_filing_year():
    payload = _facts()
    payload["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(
        _row("2022-01-01", "2022-12-31", 80, "0001-23-000001", 2023, "FY", "10-K", "2024-02-01")
    )
    facts, _warnings = extract_facts(
        payload,
        METRICS,
        taxonomy="us-gaap",
        mapping_version="test",
        fiscal_years={2022, 2023},
        forms={"10-K", "10-Q", "10-K/A", "10-Q/A"},
    )
    annual = {
        fact.period_end: fact.fiscal_year
        for fact in facts
        if fact.metric_name == "revenue" and fact.period_basis == "annual"
    }
    assert annual[date(2022, 12, 31)] == 2022
    assert annual[date(2023, 12, 31)] == 2023


def test_parser_keeps_the_longest_item_body():
    html = """
    <html><body>
    <p>Item 1. Business</p><p>Table of contents only.</p>
    <p>Item 1A. Risk Factors</p><p>Short.</p>
    <p>Item 1. Business</p>
    <p>Apple designs consumer electronics and services for a global customer base.</p>
    <p>Item 7. Management Discussion</p>
    <p>Revenue increased because of higher product sales across the installed base.</p>
    </body></html>
    """
    sections = {section.section: section.text for section in parse_filing_sections(html, "10-K")}
    assert "consumer electronics" in sections["business"]
    assert "Revenue increased" in sections["mda"]


def test_repeated_upsert_does_not_duplicate_facts():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP VIEW IF EXISTS v_financial_facts_latest"))
    Base.metadata.drop_all(engine)
    prepare_database(engine)
    facts, _warnings = extract_facts(
        _facts(),
        METRICS,
        taxonomy="us-gaap",
        mapping_version="test",
        fiscal_years={2023},
        forms={"10-K", "10-Q", "10-K/A", "10-Q/A"},
    )
    with Session(engine) as session:
        metric_ids = upsert_reference_data(session, METRICS, "us-gaap", "test")
        company_id = _company(session)
        first = upsert_facts(
            session,
            company_id=company_id,
            cik="0000000001",
            metric_ids=metric_ids,
            facts=facts,
        )
        session.commit()
    with Session(engine) as session:
        second = upsert_facts(
            session,
            company_id=company_id,
            cik="0000000001",
            metric_ids=metric_ids,
            facts=facts,
        )
        session.commit()
        count = session.scalar(select(func.count()).select_from(FinancialFact))
    engine.dispose()
    assert first == count
    assert second == 0


def _company(session: Session) -> int:
    from database.models import Company

    company = Company(cik="0000000001", ticker="TEST", company_name="Test Co")
    session.add(company)
    session.flush()
    return company.company_id
