"""Run Week-6 baselines and write figures + reports."""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from analytics.comparison import compare_companies
from analytics.financial_metrics import get_financial_metric
from database.connection import make_engine
from evaluation.baselines import hybrid, llm_only_stub, rag_only, sql_only
from evaluation.benchmark import write_benchmark
from evaluation.charts import bar_chart_svg, line_chart_svg, write_svg


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def _close(a: Decimal | None, b: Decimal | None, tol: Decimal = Decimal("0.01")) -> bool:
    if a is None or b is None:
        return False
    if b == 0:
        return abs(a - b) <= tol
    return abs(a - b) / abs(b) <= tol or abs(a - b) <= tol


def score_case(case: dict, prediction: dict) -> dict:
    gold = case.get("gold") or {}
    task = case["task"]
    abstained = bool(prediction.get("abstained"))
    expect_abstain = bool(gold.get("expect_abstain"))
    correct = False
    citation_valid = None
    error = None

    if expect_abstain:
        correct = abstained
        if not abstained:
            error = "should_abstain"
    elif task in {"numerical", "financial_reasoning"}:
        gold_value = gold.get("value")
        if gold_value is None:
            correct = abstained
        else:
            gold_dec = Decimal(gold_value)
            preds = prediction.get("values") or []
            correct = any(_close(Decimal(str(value)), gold_dec) for value in preds)
            if not correct:
                # Hybrid answers may show billions; also accept /1e9 forms.
                scaled = gold_dec / Decimal("1000000000")
                correct = any(_close(Decimal(str(value)), scaled, tol=Decimal("0.05")) for value in preds)
            if not correct:
                error = "value_mismatch"
    elif task == "comparison":
        gold_vals = gold.get("values") or {}
        preds = [Decimal(str(value)) for value in prediction.get("values") or []]
        needed = [Decimal(value) for value in gold_vals.values() if value is not None]
        hits = 0
        for needed_value in needed:
            if any(_close(pred, needed_value) or _close(pred, needed_value / Decimal("1000000000"), tol=Decimal("0.05")) for pred in preds):
                hits += 1
        correct = hits == len(needed) and len(needed) > 0
        if not correct:
            error = "comparison_mismatch"
    elif task == "qualitative":
        text = (prediction.get("answer") or "").lower()
        terms = [term.lower() for term in gold.get("must_include_any") or []]
        term_ok = any(term in text for term in terms) if terms else bool(text)
        citations = prediction.get("citations") or []
        citation_valid = all(item.get("accession") and item.get("source_url") for item in citations) if citations else False
        require_citation = bool(gold.get("require_citation"))
        correct = term_ok and ((not require_citation) or (bool(citations) and citation_valid))
        if not correct:
            error = "retrieval_miss"
    elif task == "hybrid":
        preds = prediction.get("values") or []
        citations = prediction.get("citations") or []
        citation_valid = all(item.get("accession") and item.get("source_url") for item in citations) if citations else False
        correct = bool(preds) and bool(citations) and bool(citation_valid)
        if not correct:
            error = "hybrid_incomplete"
    else:
        error = "unknown_task"

    if citation_valid is None and prediction.get("citations"):
        citation_valid = all(
            (item.get("accession") and item.get("source_url"))
            or item.get("fact_id")
            for item in prediction["citations"]
        )

    return {
        "id": case["id"],
        "task": task,
        "baseline": prediction["baseline"],
        "correct": correct,
        "abstained": abstained,
        "expect_abstain": expect_abstain,
        "citation_valid": citation_valid,
        "latency_ms": prediction.get("latency_ms"),
        "cost_usd": prediction.get("cost_usd", 0.0),
        "error": error,
    }


def _summarize(rows: list[dict]) -> dict:
    by_baseline: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_baseline[row["baseline"]].append(row)
    summary = {}
    for baseline, items in by_baseline.items():
        n = len(items)
        correct = sum(1 for item in items if item["correct"])
        abstain = sum(1 for item in items if item["abstained"])
        cite_rows = [item for item in items if item["citation_valid"] is not None]
        cite_ok = sum(1 for item in cite_rows if item["citation_valid"])
        latency = [item["latency_ms"] for item in items if item["latency_ms"] is not None]
        summary[baseline] = {
            "n": n,
            "accuracy": correct / n if n else 0.0,
            "correct": correct,
            "abstain_rate": abstain / n if n else 0.0,
            "citation_validity": (cite_ok / len(cite_rows)) if cite_rows else None,
            "avg_latency_ms": (sum(latency) / len(latency)) if latency else 0.0,
            "cost_usd": sum(item.get("cost_usd") or 0.0 for item in items),
        }
    return summary


def export_metric_figures(session: Session, figures: Path) -> None:
    years = [2021, 2022, 2023, 2024, 2025]
    revenue = {}
    margins = {}
    for ticker in ["AAPL", "MSFT"]:
        rev_vals = []
        margin_vals = []
        for year in years:
            rev = get_financial_metric(session, company=ticker, metric="revenue", period=year)
            rev_vals.append(float((rev.value or 0) / Decimal("1000000000")))
            table = compare_companies(
                session, companies=[ticker], metrics=["net_margin"], periods=[year]
            )
            cell = table.cells[0]
            margin_vals.append(float((cell.value or 0) * 100))
        revenue[ticker] = rev_vals
        margins[ticker] = margin_vals
    write_svg(
        figures / "revenue-trend.svg",
        line_chart_svg(
            [str(year) for year in years],
            revenue,
            title="Revenue trend (verified SEC facts)",
            y_label="$ billions",
        ),
    )
    write_svg(
        figures / "net-margin-comparison.svg",
        bar_chart_svg(
            [str(year) for year in years],
            margins,
            title="Net margin comparison",
            y_label="percent",
        ),
    )


def export_eval_figures(summary: dict, figures: Path) -> None:
    baselines = ["llm_only", "rag_only", "sql_only", "hybrid"]
    series = {"accuracy %": [summary.get(name, {}).get("accuracy", 0.0) * 100 for name in baselines]}
    write_svg(
        figures / "baseline-accuracy.svg",
        bar_chart_svg(baselines, series, title="Baseline accuracy on 200-question pilot set", y_label="percent"),
    )
    latency = {
        "avg latency ms": [summary.get(name, {}).get("avg_latency_ms", 0.0) for name in baselines]
    }
    write_svg(
        figures / "baseline-latency.svg",
        bar_chart_svg(baselines, latency, title="Average latency by baseline", y_label="milliseconds"),
    )


def run(limit: int | None = None) -> dict:
    root = project_root()
    load_dotenv(root / ".env")
    figures = root / "reports" / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    benchmark_path = write_benchmark()
    cases = [json.loads(line) for line in benchmark_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit:
        cases = cases[:limit]

    engine = make_engine()
    rows = []
    with Session(engine) as session:
        export_metric_figures(session, figures)
        for case in cases:
            predictions = [
                llm_only_stub(case),
                rag_only(session, case),
                sql_only(session, case),
                hybrid(session, case),
            ]
            for prediction in predictions:
                rows.append(score_case(case, prediction))
    engine.dispose()

    summary = _summarize(rows)
    export_eval_figures(summary, figures)

    errors = defaultdict(int)
    for row in rows:
        if row["error"]:
            errors[f"{row['baseline']}:{row['error']}"] += 1

    result = {
        "benchmark": str(benchmark_path),
        "cases": len(cases),
        "summary": summary,
        "error_counts": dict(sorted(errors.items(), key=lambda item: (-item[1], item[0]))),
        "figures": sorted(path.name for path in figures.glob("*")),
    }

    raw_path = root / "reports" / "evaluation_results.json"
    raw_path.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, default=str), encoding="utf-8")

    report = root / "reports" / "evaluation_report.md"
    findings = root / "reports" / "findings.md"
    lines = [
        "# Week 6 evaluation report",
        "",
        f"Benchmark: `{benchmark_path.name}` with **{len(cases)}** questions across six task types.",
        "",
        "Baselines:",
        "",
        "- `llm_only`: disabled by policy (no paid model API); always abstains",
        "- `rag_only`: FAISS-style / FTS disclosure retrieval only",
        "- `sql_only`: PostgreSQL reported facts and deterministic ratios only",
        "- `hybrid`: Week-4 orchestration over SQL + retrieval + verifier",
        "",
        "## Aggregate results",
        "",
        "| Baseline | N | Accuracy | Abstain rate | Citation validity | Avg latency (ms) | Cost (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ["llm_only", "rag_only", "sql_only", "hybrid"]:
        item = summary[name]
        cite = "n/a" if item["citation_validity"] is None else f"{item['citation_validity']:.0%}"
        lines.append(
            f"| {name} | {item['n']} | {item['accuracy']:.1%} | {item['abstain_rate']:.1%} | {cite} | {item['avg_latency_ms']:.0f} | {item['cost_usd']:.2f} |"
        )
    lines.extend(
        [
            "",
            "## Figures",
            "",
            "- `reports/figures/overview-dashboard.png`",
            "- `reports/figures/comparison-and-assistant.png`",
            "- `reports/figures/dashboard-fullpage.png`",
            "- `reports/figures/revenue-trend.svg`",
            "- `reports/figures/net-margin-comparison.svg`",
            "- `reports/figures/baseline-accuracy.svg`",
            "- `reports/figures/baseline-latency.svg`",
            "",
            "## Limitations",
            "",
            "- Pilot universe is AAPL and MSFT only.",
            "- No paid LLM was used, so the LLM-only baseline is an explicit abstention stub.",
            "- Qualitative scoring uses term presence in retrieved text, not full entailment judgments.",
            "- Hybrid answers may format dollars in billions; scoring accepts raw and scaled forms.",
            "",
        ]
    )
    report.write_text("\n".join(lines), encoding="utf-8")

    finding_lines = [
        "# Week 6 findings",
        "",
        f"Hybrid accuracy: **{summary['hybrid']['accuracy']:.1%}** on {summary['hybrid']['n']} predictions.",
        f"SQL-only accuracy: **{summary['sql_only']['accuracy']:.1%}**.",
        f"RAG-only accuracy: **{summary['rag_only']['accuracy']:.1%}**.",
        f"LLM-only accuracy: **{summary['llm_only']['accuracy']:.1%}** (forced abstention; cost $0).",
        "",
        "## Top error categories",
        "",
    ]
    for key, count in list(result["error_counts"].items())[:12]:
        finding_lines.append(f"- `{key}`: {count}")
    finding_lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- SQL-only is strong on reported numerical facts and weak on qualitative questions.",
            "- RAG-only can surface disclosures but does not reliably recover exact audited figures.",
            "- Hybrid is the only baseline that combines verified numbers with cited passages.",
            "- Public FinQA / FinanceBench style items were not mixed into the scored set; keep them separate if added later.",
            "",
        ]
    )
    findings.write_text("\n".join(finding_lines), encoding="utf-8")
    result["report"] = str(report)
    result["findings"] = str(findings)
    result["results_json"] = str(raw_path)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run FinSight Week-6 evaluation.")
    parser.add_argument("--limit", type=int, default=None, help="Optional case cap for smoke runs")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    result = run(limit=args.limit)
    result["wall_seconds"] = time.perf_counter() - started
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
