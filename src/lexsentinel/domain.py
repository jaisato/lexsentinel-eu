"""Canonical article row shared by the BOE and EUR-Lex parsers."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

_WS = re.compile(r"[ \t\r\f\v]+")


def normalize_text(value: str) -> str:
    """Collapse source whitespace without changing word boundaries."""
    text = value.replace("\xa0", " ")
    text = _WS.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def text_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ArticleRecord:
    """One immutable wording of one article.

    `valid_to` is exclusive. On day D the row is in force when the start is
    unknown or already reached, and the end is unknown or still ahead.
    A missing `valid_from` is an unknown start, so it does not close the row.
    """

    source: Literal["boe", "eurlex"]
    instrument_id: str
    eli: str | None
    version_id: str
    article_id: str
    article_label: str
    valid_from: date | None
    valid_to: date | None
    superseded: bool
    text: str
    official_url: str

    @property
    def content_hash(self) -> str:
        return text_hash(self.text)

    def in_force_on(self, day: date) -> bool:
        if self.valid_from is not None and day < self.valid_from:
            return False
        if self.valid_to is not None and day >= self.valid_to:
            return False
        return True
