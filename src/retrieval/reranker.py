"""Local reranker. Uses lexical overlap so Week 3 needs no paid model download.

Swap this for a cross-encoder later if disk allows; the search API stays the same.
"""

from __future__ import annotations

from dataclasses import dataclass

from retrieval.embeddings import tokenize


@dataclass(frozen=True)
class RerankHit:
    passage_id: int
    score: float
    rank: int


def lexical_cross_score(query: str, passage: str) -> float:
    query_tokens = tokenize(query)
    if not query_tokens:
        return 0.0
    passage_tokens = set(tokenize(passage))
    if not passage_tokens:
        return 0.0
    hits = sum(1 for token in query_tokens if token in passage_tokens)
    coverage = hits / len(query_tokens)
    unique_hits = len({token for token in query_tokens if token in passage_tokens})
    return coverage + 0.1 * unique_hits


def rerank(
    query: str,
    passages: dict[int, str],
    candidate_ids: list[int],
    *,
    top_k: int = 5,
) -> list[RerankHit]:
    scored = [
        (passage_id, lexical_cross_score(query, passages[passage_id]))
        for passage_id in candidate_ids
        if passage_id in passages
    ]
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return [
        RerankHit(passage_id=passage_id, score=score, rank=index)
        for index, (passage_id, score) in enumerate(scored[:top_k], start=1)
    ]
