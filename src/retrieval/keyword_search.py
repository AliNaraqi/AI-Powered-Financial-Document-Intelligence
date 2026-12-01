"""PostgreSQL full-text keyword search over passages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class KeywordHit:
    passage_id: int
    score: float
    rank: int


def keyword_search(
    session: Session,
    query: str,
    *,
    top_k: int = 20,
    tickers: list[str] | None = None,
    sections: list[str] | None = None,
    forms: list[str] | None = None,
    fiscal_years: list[int] | None = None,
    filed_before: date | None = None,
) -> list[KeywordHit]:
    clauses = ["p.search_vector @@ websearch_to_tsquery('english', :query)"]
    params: dict = {"query": query, "limit": top_k}
    if tickers:
        clauses.append("c.ticker = ANY(:tickers)")
        params["tickers"] = [ticker.upper() for ticker in tickers]
    if sections:
        clauses.append("p.section = ANY(:sections)")
        params["sections"] = sections
    if forms:
        clauses.append("f.form = ANY(:forms)")
        params["forms"] = forms
    if fiscal_years:
        clauses.append("f.fiscal_year = ANY(:fiscal_years)")
        params["fiscal_years"] = fiscal_years
    if filed_before is not None:
        clauses.append("f.filed_at <= :filed_before")
        params["filed_before"] = filed_before

    sql = f"""
        SELECT p.passage_id,
               ts_rank_cd(p.search_vector, websearch_to_tsquery('english', :query)) AS score
        FROM passages p
        JOIN filings f ON f.filing_id = p.filing_id
        JOIN companies c ON c.company_id = f.company_id
        WHERE {' AND '.join(clauses)}
        ORDER BY score DESC, p.passage_id ASC
        LIMIT :limit
    """
    rows = session.execute(text(sql), params).all()
    return [
        KeywordHit(passage_id=row.passage_id, score=float(row.score), rank=index)
        for index, row in enumerate(rows, start=1)
    ]
