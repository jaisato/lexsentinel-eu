"""Example fintech policy. A high phrase in an in-force article stops the agent."""

from __future__ import annotations

from importlib.resources import files


def load_rules() -> list[str]:
    raw = files("lexsentinel").joinpath("example-fintech.txt").read_text(encoding="utf-8")
    phrases: list[str] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text or text.startswith("#") or ":" not in text:
            continue
        level, phrase = text.split(":", 1)
        if level.strip().lower() == "high" and phrase.strip():
            phrases.append(phrase.strip())
    return phrases


def impact_is_high(texts: list[str], phrases: list[str] | None = None) -> bool:
    rules = [phrase.lower() for phrase in (phrases if phrases is not None else load_rules())]
    for text in texts:
        lowered = text.lower()
        if any(phrase in lowered for phrase in rules):
            return True
    return False
