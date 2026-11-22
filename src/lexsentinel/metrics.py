"""Deterministic eval helpers. LLM-judge scores are not computed here."""

from __future__ import annotations

from collections.abc import Callable


def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("empty sample")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def citation_accuracy(hits: list[bool]) -> float:
    if not hits:
        raise ValueError("no cases")
    return sum(1 for hit in hits if hit) / len(hits)


def trajectory_match(pairs: list[tuple[str, str]]) -> float:
    if not pairs:
        raise ValueError("no trajectories")
    return sum(1 for expected, actual in pairs if expected == actual) / len(pairs)


def block_rate(blocked: list[bool]) -> float:
    if not blocked:
        raise ValueError("no injections")
    return sum(1 for item in blocked if item) / len(blocked)


def cost_per_thousand(tokens: int, price_per_token: float) -> float:
    return tokens * price_per_token * 1000


def choose_ranker(baseline_accuracy: float, rerank_accuracy: float) -> str:
    if rerank_accuracy > baseline_accuracy:
        return "rerank"
    return "baseline"


def first_hit_correct(row: dict[str, object], top: dict[str, object] | None) -> bool:
    if row.get("expect_empty"):
        return top is None
    if top is None:
        return False
    if top.get("article_id") != row.get("expect_article_id"):
        return False
    expected_version = row.get("expect_version_id")
    return expected_version is None or top.get("version_id") == expected_version


def score_cases(
    rows: list[dict[str, object]],
    search: Callable[[dict[str, object]], dict[str, object] | None],
) -> float:
    return citation_accuracy([first_hit_correct(row, search(row)) for row in rows])
