
from __future__ import annotations

import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VectorHit:
    passage_id: int
    score: float
    rank: int


class IndexFlatIP:
   

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self._vectors: list[list[float]] = []

    def add(self, matrix: list[list[float]]) -> None:
        for row in matrix:
            if len(row) != self.dim:
                raise ValueError(f"expected dim={self.dim}, got {len(row)}")
            self._vectors.append([float(value) for value in row])

    @property
    def ntotal(self) -> int:
        return len(self._vectors)

    def search(self, queries: list[list[float]], top_k: int) -> tuple[list[list[float]], list[list[int]]]:
        query = queries[0]
        scored = [
            (sum(a * b for a, b in zip(query, vector)), index)
            for index, vector in enumerate(self._vectors)
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        limit = min(top_k, len(scored))
        scores = [scored[i][0] for i in range(limit)]
        positions = [scored[i][1] for i in range(limit)]
        while len(scores) < top_k:
            scores.append(-1.0)
            positions.append(-1)
        return [scores], [positions]


def write_index(index: IndexFlatIP, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(struct.pack("<II", index.dim, index.ntotal))
        for vector in index._vectors:
            handle.write(struct.pack(f"<{index.dim}f", *vector))


def read_index(path: Path) -> IndexFlatIP:
    with path.open("rb") as handle:
        dim, count = struct.unpack("<II", handle.read(8))
        index = IndexFlatIP(dim)
        for _ in range(count):
            values = struct.unpack(f"<{dim}f", handle.read(4 * dim))
            index.add([list(values)])
    return index


class FaissPassageIndex:
    def __init__(self, index: IndexFlatIP, ids: list[int]) -> None:
        self.index = index
        self.ids = ids

    @property
    def size(self) -> int:
        return len(self.ids)

    def search(self, vector: list[float], top_k: int) -> list[VectorHit]:
        if self.size == 0:
            return []
        scores, positions = self.index.search([list(vector)], min(top_k, self.size))
        hits: list[VectorHit] = []
        for rank, (score, position) in enumerate(zip(scores[0], positions[0]), start=1):
            if position < 0:
                continue
            hits.append(
                VectorHit(
                    passage_id=self.ids[int(position)],
                    score=float(score),
                    rank=rank,
                )
            )
        return hits

    def save(self, directory: Path, index_name: str, meta_name: str) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        write_index(self.index, directory / index_name)
        (directory / meta_name).write_text(
            json.dumps({"passage_ids": self.ids, "backend": "indexflatip-local"}, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, directory: Path, index_name: str, meta_name: str) -> "FaissPassageIndex":
        index = read_index(directory / index_name)
        meta = json.loads((directory / meta_name).read_text(encoding="utf-8"))
        return cls(index=index, ids=list(meta["passage_ids"]))

    @classmethod
    def build(cls, vectors: list[list[float]], passage_ids: list[int]) -> "FaissPassageIndex":
        if len(passage_ids) != len(vectors):
            raise ValueError("vectors and passage_ids must align")
        if not vectors:
            return cls(index=IndexFlatIP(1), ids=[])
        index = IndexFlatIP(len(vectors[0]))
        index.add(vectors)
        return cls(index=index, ids=list(passage_ids))


def l2_normalize(vectors: list[list[float]]) -> list[list[float]]:
    normalized: list[list[float]] = []
    for row in vectors:
        norm = math.sqrt(sum(value * value for value in row)) or 1e-12
        normalized.append([value / norm for value in row])
    return normalized
