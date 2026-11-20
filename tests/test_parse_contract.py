"""Offline contract: one real article from each source becomes ArticleRecord rows."""

from datetime import date
from pathlib import Path

from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex

FIXTURES = Path(__file__).parent / "fixtures"


def test_boe_keeps_both_wordings_of_article_2() -> None:
    payload = (FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")
    records = parse_boe(payload)

    assert len(records) == 2
    original, amended = records
    assert original.source == "boe"
    assert original.instrument_id == "BOE-A-2018-16673"
    assert original.article_id == "a2"
    assert original.article_label == "Artículo 2"
    assert original.version_id == "BOE-A-2018-16673"
    assert original.eli == "https://www.boe.es/eli/es/lo/2018/12/05/3"
    assert original.valid_from == date(2018, 12, 7)
    assert original.valid_to == date(2021, 6, 16)
    assert original.superseded is True
    assert original.in_force_on(date(2018, 12, 7)) is True
    assert original.in_force_on(date(2021, 6, 15)) is True
    assert original.in_force_on(date(2021, 6, 16)) is False
    assert "Ministerio Fiscal" not in original.text

    assert amended.version_id == "BOE-A-2021-8806"
    assert amended.valid_from == date(2021, 6, 16)
    assert amended.valid_to is None
    assert amended.superseded is False
    assert amended.in_force_on(date(2021, 6, 16)) is True
    assert "Ministerio Fiscal" in amended.text
    assert original.content_hash != amended.content_hash
    assert parse_boe(payload)[0].content_hash == original.content_hash


def test_eurlex_xhtml_article_is_one_current_wording() -> None:
    payload = (FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")
    records = parse_eurlex(payload)

    assert len(records) == 1
    article = records[0]
    assert article.source == "eurlex"
    assert article.instrument_id == "32024R1689"
    assert article.article_id == "art_1"
    assert article.article_label.startswith("Artículo 1")
    assert "Objeto" in article.article_label
    assert "inteligencia artificial" in article.text
    assert article.eli == "https://eur-lex.europa.eu/eli/reg/2024/1689/oj"
    assert article.official_url.endswith("CELEX:32024R1689")
    assert article.superseded is False
    assert article.valid_from is None
    assert article.valid_to is None
    assert article.in_force_on(date(2026, 11, 20)) is True
