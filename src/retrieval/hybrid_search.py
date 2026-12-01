"""Reciprocal rank fusion for keyword and vector rankings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RankedId:
    passage_id: int
    rank: int


@dataclass(frozen=True)
class FusedHit:
    passage_id: int
    score: float
    rank: int


def reciprocal_rank_fusion(
    rankings: list[list[RankedId]],
    *,
    k: int = 60,
    limit: int = 20,
) -> list[FusedHit]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for item in ranking:
            scores[item.passage_id] = scores.get(item.passage_id, 0.0) + 1.0 / (k + item.rank)
    ordered = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:limit]
    return [
        FusedHit(passage_id=passage_id, score=score, rank=index)
        for index, (passage_id, score) in enumerate(ordered, start=1)
    ]
