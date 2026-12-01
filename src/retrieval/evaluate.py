
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from sqlalchemy import select

from database.connection import make_engine
from database.models import Passage
from retrieval.search import clear_asset_cache, search_disclosures


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def evaluate(labels_path: Path | None = None) -> dict:
    root = project_root()
    load_dotenv(root / ".env")
    path = labels_path or (root / "data" / "evaluation" / "retrieval_labels.jsonl")
    labels = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    clear_asset_cache()
    engine = make_engine()
    rows = []
    hits = 0
    with Session(engine) as session:
        for label in labels:
            result = search_disclosures(
                session,
                label["question"],
                companies=label.get("companies"),
                sections=label.get("sections"),
                top_k=5,
            )
            passage_ids = [item.passage_id for item in result.passages]
            full_texts = []
            if passage_ids:
                full_texts = list(
                    session.scalars(select(Passage.chunk_text).where(Passage.passage_id.in_(passage_ids)))
                )
            joined = " ".join(text.lower() for text in full_texts)
            needed_all = [term.lower() for term in label.get("must_include_all", label.get("must_include_terms", []))]
            needed_any = [term.lower() for term in label.get("must_include_any", [])]
            matched = bool(result.passages)
            if needed_all:
                matched = matched and all(term in joined for term in needed_all)
            if needed_any:
                matched = matched and any(term in joined for term in needed_any)
            hits += int(matched)
            rows.append(
                {
                    "id": label["id"],
                    "matched": matched,
                    "top_section": result.passages[0].section if result.passages else None,
                    "top_accession": result.passages[0].accession if result.passages else None,
                    "warnings": result.warnings,
                }
            )
    engine.dispose()
    summary = {
        "cases": len(labels),
        "hits": hits,
        "hit_rate": hits / len(labels) if labels else 0.0,
        "rows": rows,
    }
    report = root / "reports" / "retrieval_week3.md"
    lines = [
        "# Week 3 retrieval report",
        "",
        f"Labeled cases: {summary['cases']}",
        f"Term-hit cases: {summary['hits']}",
        f"Hit rate: {summary['hit_rate']:.0%}",
        "",
        "This check looks for expected terms in the top retrieved excerpts. It is a development smoke test, not a full benchmark.",
        "",
        "| ID | Matched | Top section | Accession |",
        "|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {row['matched']} | {row['top_section']} | {row['top_accession']} |"
        )
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary["report"] = str(report)
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate disclosure retrieval labels.")
    parser.parse_args(argv)
    print(json.dumps(evaluate(), indent=2))


if __name__ == "__main__":
    main()
