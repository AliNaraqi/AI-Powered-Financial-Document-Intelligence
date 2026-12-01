"""Public hybrid disclosure search with provenance."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Company, Filing, Passage
from retrieval.embeddings import LocalEmbedder
from retrieval.hybrid_search import RankedId, reciprocal_rank_fusion
from retrieval.keyword_search import keyword_search
from retrieval.reranker import rerank
from retrieval.vector_search import FaissPassageIndex


@dataclass(frozen=True)
class EvidencePassage:
    passage_id: int
    ticker: str
    form: str
    accession: str
    fiscal_year: int | None
    filed_at: date | None
    section: str
    source_anchor: str
    source_url: str | None
    excerpt: str
    score: float
    rank: int

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["filed_at"] = None if self.filed_at is None else self.filed_at.isoformat()
        return payload


@dataclass(frozen=True)
class SearchResult:
    query: str
    passages: list[EvidencePassage]
    tools_used: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "passages": [item.to_dict() for item in self.passages],
            "tools_used": list(self.tools_used),
            "warnings": list(self.warnings),
        }


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


@lru_cache(maxsize=1)
def _load_assets() -> tuple[dict, LocalEmbedder, FaissPassageIndex]:
    root = project_root()
    config = yaml.safe_load((root / "configs" / "retrieval.yaml").read_text(encoding="utf-8"))
    directory = root / config["index"]["directory"]
    embedder = LocalEmbedder.load(directory)
    index = FaissPassageIndex.load(
        directory,
        config["index"]["index_name"],
        config["index"]["meta_name"],
    )
    return config, embedder, index


def _filtered_passage_ids(
    session: Session,
    *,
    tickers: list[str] | None,
    sections: list[str] | None,
    forms: list[str] | None,
    fiscal_years: list[int] | None,
    filed_before: date | None,
) -> set[int] | None:
    if not any([tickers, sections, forms, fiscal_years, filed_before]):
        return None
    query = (
        select(Passage.passage_id)
        .join(Filing, Filing.filing_id == Passage.filing_id)
        .join(Company, Company.company_id == Filing.company_id)
    )
    if tickers:
        query = query.where(Company.ticker.in_([ticker.upper() for ticker in tickers]))
    if sections:
        query = query.where(Passage.section.in_(sections))
    if forms:
        query = query.where(Filing.form.in_(forms))
    if fiscal_years:
        query = query.where(Filing.fiscal_year.in_(fiscal_years))
    if filed_before is not None:
        query = query.where(Filing.filed_at <= filed_before)
    return set(session.scalars(query))


def search_disclosures(
    session: Session,
    question: str,
    *,
    companies: list[str] | None = None,
    sections: list[str] | None = None,
    forms: list[str] | None = None,
    periods: list[int] | None = None,
    as_of: date | None = None,
    top_k: int | None = None,
) -> SearchResult:
    config, embedder, index = _load_assets()
    retrieval = config["retrieval"]
    semantic_k = retrieval["semantic_candidates"]
    keyword_k = retrieval["keyword_candidates"]
    final_k = top_k or retrieval["final_passages"]
    rrf_k = retrieval["rrf_k"]
    warnings: list[str] = []
    tools = ["faiss_vector_search", "postgres_fts", "rrf", "lexical_reranker"]

    allowed = _filtered_passage_ids(
        session,
        tickers=companies,
        sections=sections,
        forms=forms,
        fiscal_years=periods,
        filed_before=as_of,
    )
    if allowed is not None and not allowed:
        return SearchResult(
            query=question,
            passages=[],
            tools_used=tools,
            warnings=["No passages matched the requested filters."],
        )

    query_vector = embedder.encode([question])[0]
    vector_hits = index.search(query_vector, semantic_k)
    if allowed is not None:
        vector_hits = [hit for hit in vector_hits if hit.passage_id in allowed][:semantic_k]

    keyword_hits = keyword_search(
        session,
        question,
        top_k=keyword_k,
        tickers=companies,
        sections=sections,
        forms=forms,
        fiscal_years=periods,
        filed_before=as_of,
    )
    if not keyword_hits:
        warnings.append("Keyword search returned no hits; using vector ranking only.")

    fused = reciprocal_rank_fusion(
        [
            [RankedId(passage_id=hit.passage_id, rank=hit.rank) for hit in vector_hits],
            [RankedId(passage_id=hit.passage_id, rank=hit.rank) for hit in keyword_hits],
        ],
        k=rrf_k,
        limit=max(semantic_k, keyword_k),
    )
    candidate_ids = [hit.passage_id for hit in fused]
    if not candidate_ids:
        return SearchResult(query=question, passages=[], tools_used=tools, warnings=warnings)

    rows = session.execute(
        select(
            Passage.passage_id,
            Passage.chunk_text,
            Passage.section,
            Passage.source_anchor,
            Company.ticker,
            Filing.form,
            Filing.accession,
            Filing.fiscal_year,
            Filing.filed_at,
            Filing.source_url,
        )
        .join(Filing, Filing.filing_id == Passage.filing_id)
        .join(Company, Company.company_id == Filing.company_id)
        .where(Passage.passage_id.in_(candidate_ids))
    ).all()
    by_id = {row.passage_id: row for row in rows}
    texts = {passage_id: by_id[passage_id].chunk_text for passage_id in candidate_ids if passage_id in by_id}
    ranked = rerank(question, texts, candidate_ids, top_k=final_k)

    passages: list[EvidencePassage] = []
    for hit in ranked:
        row = by_id[hit.passage_id]
        excerpt = row.chunk_text[:500] + ("…" if len(row.chunk_text) > 500 else "")
        passages.append(
            EvidencePassage(
                passage_id=row.passage_id,
                ticker=row.ticker,
                form=row.form,
                accession=row.accession,
                fiscal_year=row.fiscal_year,
                filed_at=row.filed_at,
                section=row.section,
                source_anchor=row.source_anchor,
                source_url=row.source_url,
                excerpt=excerpt,
                score=hit.score,
                rank=hit.rank,
            )
        )
    return SearchResult(query=question, passages=passages, tools_used=tools, warnings=warnings)


def clear_asset_cache() -> None:
    _load_assets.cache_clear()
