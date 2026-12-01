"""Build a 200-question pilot benchmark with gold labels from the local DB."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from analytics.comparison import compare_companies
from analytics.financial_metrics import get_financial_metric
from database.connection import make_engine


COMPANIES = ["AAPL", "MSFT"]
YEARS = [2021, 2022, 2023, 2024, 2025]
NUM_METRICS = [
    "revenue",
    "net_income",
    "operating_income",
    "gross_profit",
    "assets",
    "equity",
    "operating_cash_flow",
]
DERIVED = ["net_margin", "gross_margin", "operating_margin", "free_cash_flow", "revenue_growth"]

QUAL_TEMPLATES = [
    ("What risks does {name} disclose about supply chain?", ["supply", "supplier", "manufactur"], "risk_factors"),
    ("What cybersecurity or security risks does {name} disclose?", ["security", "cyber"], "risk_factors"),
    ("How does {name} describe cloud or services growth in MD&A?", ["cloud", "azure", "services", "revenue"], "mda"),
    ("What products or services does {name} describe in its business overview?", ["product", "services", "iphone", "software"], "business"),
    ("What legal proceedings does {name} disclose?", ["legal", "litigation", "proceeding", "claim"], "legal_proceedings"),
]

UNSUPPORTED = [
    "What is Tesla gross margin in FY2024?",
    "What was NVIDIA revenue in FY2023?",
    "Compare Amazon and Alphabet free cash flow for FY2024",
    "What was Meta net income in FY2022?",
    "Predict Apple stock price next quarter",
    "What is Berkshire Hathaway ROE in FY2024?",
    "Did Netflix beat earnings this week?",
    "What is Intel debt-to-equity in FY2021?",
    "Summarize Uber MD&A for FY2023",
    "What was Coinbase revenue in FY2024?",
]


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def _money_str(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def build_benchmark(session: Session) -> list[dict]:
    cases: list[dict] = []
    names = {"AAPL": "Apple", "MSFT": "Microsoft"}

    # Numerical facts from DB.
    for ticker in COMPANIES:
        for metric in NUM_METRICS:
            for year in YEARS:
                row = get_financial_metric(session, company=ticker, metric=metric, period=year)
                cases.append(
                    {
                        "id": f"num-{ticker}-{metric}-{year}",
                        "task": "numerical",
                        "question": f"What was {names[ticker]} {metric.replace('_', ' ')} in FY{year}?",
                        "companies": [ticker],
                        "metrics": [metric],
                        "periods": [year],
                        "gold": {
                            "value": None if row.value is None else _money_str(row.value),
                            "status": row.status,
                            "fact_id": row.fact_id,
                            "expect_abstain": row.status != "ok",
                        },
                    }
                )

    # Derived / reasoning.
    for ticker in COMPANIES:
        for metric in DERIVED:
            for year in YEARS:
                table = compare_companies(
                    session, companies=[ticker], metrics=[metric], periods=[year]
                )
                cell = next((c for c in table.cells if c.metric == metric), None)
                cases.append(
                    {
                        "id": f"reason-{ticker}-{metric}-{year}",
                        "task": "financial_reasoning",
                        "question": f"Calculate {names[ticker]} {metric.replace('_', ' ')} for FY{year}.",
                        "companies": [ticker],
                        "metrics": [metric],
                        "periods": [year],
                        "gold": {
                            "value": None if cell is None or cell.value is None else format(cell.value, "f"),
                            "status": None if cell is None else cell.status,
                            "expect_abstain": cell is None or cell.status != "ok",
                        },
                    }
                )

    # Comparisons.
    for metric in ["revenue", "net_income", "net_margin", "free_cash_flow"]:
        for year in YEARS:
            table = compare_companies(
                session, companies=COMPANIES, metrics=[metric], periods=[year]
            )
            gold_cells = {
                cell.ticker: None if cell.value is None else format(cell.value, "f")
                for cell in table.cells
            }
            cases.append(
                {
                    "id": f"cmp-{metric}-{year}",
                    "task": "comparison",
                    "question": f"Compare Apple and Microsoft {metric.replace('_', ' ')} for FY{year}.",
                    "companies": COMPANIES,
                    "metrics": [metric],
                    "periods": [year],
                    "gold": {"values": gold_cells, "expect_abstain": False},
                }
            )

    # Qualitative.
    for ticker in COMPANIES:
        for idx, (template, terms, section) in enumerate(QUAL_TEMPLATES):
            cases.append(
                {
                    "id": f"qual-{ticker}-{idx}",
                    "task": "qualitative",
                    "question": template.format(name=names[ticker]),
                    "companies": [ticker],
                    "sections": [section],
                    "gold": {
                        "must_include_any": terms,
                        "require_citation": True,
                        "expect_abstain": False,
                    },
                }
            )

    # Hybrid.
    for ticker in COMPANIES:
        for year in [2023, 2024, 2025]:
            cases.append(
                {
                    "id": f"hybrid-{ticker}-revenue-{year}",
                    "task": "hybrid",
                    "question": f"Why did {names[ticker]} revenue change in FY{year}?",
                    "companies": [ticker],
                    "metrics": ["revenue"],
                    "periods": [year],
                    "sections": ["mda"],
                    "gold": {
                        "require_value": True,
                        "require_citation": True,
                        "expect_abstain": False,
                    },
                }
            )

    # Unsupported / abstention.
    for idx, question in enumerate(UNSUPPORTED):
        cases.append(
            {
                "id": f"unsup-{idx}",
                "task": "unsupported",
                "question": question,
                "companies": [],
                "gold": {"expect_abstain": True},
            }
        )

    # Pad to exactly 200 with additional verified numerical variants if short,
    # or trim if long.
    if len(cases) < 200:
        extra_needed = 200 - len(cases)
        extras = []
        phrases = {
            "revenue": "How much revenue did {name} report for FY{year}?",
            "net_income": "What net income did {name} report for FY{year}?",
            "operating_income": "What operating income did {name} report for FY{year}?",
            "gross_profit": "What gross profit did {name} report for FY{year}?",
            "assets": "What total assets did {name} report for FY{year}?",
            "equity": "What stockholders equity did {name} report for FY{year}?",
            "operating_cash_flow": "What operating cash flow did {name} report for FY{year}?",
        }
        for metric, template in phrases.items():
            for ticker in COMPANIES:
                for year in YEARS:
                    gold = next(
                        case["gold"]
                        for case in cases
                        if case["id"] == f"num-{ticker}-{metric}-{year}"
                    )
                    extras.append(
                        {
                            "id": f"num-extra-{ticker}-{metric}-phrase-{year}",
                            "task": "numerical",
                            "question": template.format(name=names[ticker], year=year),
                            "companies": [ticker],
                            "metrics": [metric],
                            "periods": [year],
                            "gold": gold,
                        }
                    )
                    if len(extras) >= extra_needed:
                        break
                if len(extras) >= extra_needed:
                    break
            if len(extras) >= extra_needed:
                break
        cases.extend(extras[:extra_needed])
    return cases[:200]


def write_benchmark(path: Path | None = None) -> Path:
    root = project_root()
    out = path or (root / "data" / "evaluation" / "benchmark_200.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine()
    with Session(engine) as session:
        cases = build_benchmark(session)
    engine.dispose()
    with out.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case) + "\n")
    return out


if __name__ == "__main__":
    target = write_benchmark()
    print(f"wrote {target}")
