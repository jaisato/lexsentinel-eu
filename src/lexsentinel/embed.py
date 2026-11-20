"""Offline hashing embedder.

shortcut: bag-of-tokens hash, not a semantic model. Replace when the corpus
needs meaning beyond exact terms; tsvector already covers the exact terms.
"""

from __future__ import annotations

import hashlib
import math
import re

DIM = 64
_TOKEN = re.compile(r"\w+", re.UNICODE)


def embed(text: str) -> list[float]:
    vector = [0.0] * DIM
    for token in _TOKEN.findall(text.lower()):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        bucket = digest[0] % DIM
        sign = 1.0 if digest[1] % 2 == 0 else -1.0
        vector[bucket] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def as_pgvector(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in values) + "]"
