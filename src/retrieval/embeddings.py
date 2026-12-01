

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from retrieval.vector_search import l2_normalize


_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9\-]{1,}")


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN.findall(text)]


def _stable_hash(token: str, dim: int) -> int:
    # FNV-1a 32-bit, stable across processes.
    value = 2166136261
    for char in token.encode("utf-8"):
        value ^= char
        value = (value * 16777619) & 0xFFFFFFFF
    return value % dim


class LocalEmbedder:
    version = "hashing-bow-384-v1"

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.idf: dict[str, float] = {}
        self._fitted = False

    def fit(self, texts: list[str]) -> None:
        document_frequency: dict[str, int] = {}
        for text in texts:
            for token in set(tokenize(text)):
                document_frequency[token] = document_frequency.get(token, 0) + 1
        total = max(len(texts), 1)
        self.idf = {
            token: math.log((1 + total) / (1 + count)) + 1.0
            for token, count in document_frequency.items()
        }
        self._fitted = True

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not self._fitted:
            raise RuntimeError("Embedder must be fit before encode().")
        matrix: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dim
            counts: dict[str, int] = {}
            for token in tokenize(text):
                counts[token] = counts.get(token, 0) + 1
            if not counts:
                matrix.append(vector)
                continue
            max_tf = max(counts.values())
            for token, count in counts.items():
                weight = (0.5 + 0.5 * count / max_tf) * self.idf.get(token, 1.0)
                index = _stable_hash(token, self.dim)
                vector[index] += weight
            matrix.append(vector)
        return l2_normalize(matrix)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "dim": self.dim,
            "idf": self.idf,
        }
        (directory / "embedder.json").write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> "LocalEmbedder":
        payload = json.loads((directory / "embedder.json").read_text(encoding="utf-8"))
        embedder = cls(dim=payload["dim"])
        embedder.version = payload["version"]
        embedder.idf = {str(key): float(value) for key, value in payload["idf"].items()}
        embedder._fitted = True
        return embedder
