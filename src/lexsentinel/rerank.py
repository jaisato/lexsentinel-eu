"""Lexical overlap rerank. Production search stays on the phase 1 baseline unless this wins."""

from __future__ import annotations


def overlap_score(query: str, text: str) -> int:
    terms = {term.lower() for term in query.split() if term}
    words = {word.lower().strip(".,;:") for word in text.split()}
    return len(terms & words)


def rerank(query: str, rows: list[dict[str, object]]) -> list[dict[str, object]]:
    return sorted(rows, key=lambda row: overlap_score(query, str(row.get("text", ""))), reverse=True)
