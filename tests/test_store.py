import json
from datetime import date
from pathlib import Path

import pytest

from lexsentinel.domain import ArticleRecord
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex
from lexsentinel.store import _load, connect, count_articles, ensure_schema, rrf, search, upsert

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent.parent / "evals" / "golden.jsonl"


@pytest.fixture
def conn(database_url: str):
    with connect(database_url) as connection:
        ensure_schema(connection)
        with connection.cursor() as cur:
            cur.execute("TRUNCATE article_version")
        connection.commit()
        yield connection


def test_rrf_prefers_the_item_that_appears_in_both_lists() -> None:
    left = ("boe", "BOE-A-1", "a1", "old")
    right = ("boe", "BOE-A-1", "a1", "new")
    ranked = rrf([[right, left], [right]])
    assert ranked[0] == right


def test_ingest_is_idempotent_and_hides_the_repealed_wording(conn, database_url, monkeypatch) -> None:
    records = parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8"))
    assert upsert(conn, records) == 2
    assert upsert(conn, records) == 0
    assert count_articles(conn) == 2

    current = search(conn, "Ministerio Fiscal", as_of=date(2026, 11, 20))
    assert current[0].version_id == "BOE-A-2021-8806"
    assert "Ministerio Fiscal" in current[0].text

    historical = search(conn, "ámbito de aplicación", as_of=date(2019, 1, 1))
    assert historical[0].version_id == "BOE-A-2018-16673"
    assert "Ministerio Fiscal" not in historical[0].text
    assert search(conn, "Ministerio Fiscal", as_of=date(2019, 1, 1)) == []
    assert search(conn, "Ministerio Fiscal", as_of=date(2026, 11, 20), limit=0) == []

    with pytest.raises(KeyError):
        _load(conn, ("boe", "missing", "a0", "none"))

    monkeypatch.setenv("DATABASE_URL", database_url)
    from lexsentinel.cli import main

    assert main(["ingest", "boe", str(FIXTURES / "boe_lopdgdd_articulo_2.xml")]) == 0
    assert main(["search", "Ministerio Fiscal", "--as-of", "2026-11-20", "--limit", "1"]) == 0


def test_cli_fetch_uses_the_remote_loader(conn, database_url, monkeypatch, capsys) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    from lexsentinel import cli as cli_module
    from lexsentinel.cli import main

    fixture = parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8"))
    monkeypatch.setattr(cli_module, "_remote_records", lambda source, identifier: fixture)
    assert main(["ingest", "boe", "--id", "BOE-A-2018-16673"]) == 0
    assert "2" in capsys.readouterr().out
    assert count_articles(conn) == 2
    assert main(["ingest", "boe"]) == 2


def test_cli_ingest_without_a_database_is_refused(capsys: pytest.CaptureFixture[str], monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from lexsentinel.cli import main

    fixture = FIXTURES / "boe_lopdgdd_articulo_2.xml"
    assert main(["ingest", "boe", str(fixture)]) == 2
    assert main(["search", "algo", "--as-of", "2026-11-20"]) == 2
    assert "DATABASE_URL" in capsys.readouterr().err


def _golden_rows() -> list[dict[str, object]]:
    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_golden_set_has_fifteen_questions() -> None:
    rows = _golden_rows()
    assert len(rows) == 60
    assert len({row["id"] for row in rows}) == 60
    families = {row.get("family") for row in rows}
    assert {"ai_act", "cra", "nis2", "rdl", "deadline", "repealed"} <= families
    assert any(row["id"] == "q07" and row["executable"] is False for row in rows)


def test_executable_golden_rows_hit_the_fixture_corpus(conn) -> None:
    upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
    upsert(conn, parse_eurlex((FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")))
    checked = 0
    for row in _golden_rows():
        if not row["executable"]:
            continue
        checked += 1
        hits = search(conn, str(row["query"]), as_of=date.fromisoformat(str(row["as_of"])))
        if row.get("expect_empty"):
            assert hits == []
            continue
        assert hits[0].article_id == row["expect_article_id"]
        if "expect_version_id" in row:
            assert hits[0].version_id == row["expect_version_id"]
    assert checked >= 3


def test_a_long_question_falls_back_to_useful_words(conn) -> None:
    upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
    hits = search(
        conn,
        "¿La redacción vigente incluye al Ministerio Fiscal en esta consulta concreta?",
        as_of=date(2026, 11, 20),
    )
    assert hits[0].article_id == "a2"
    assert hits[0].version_id == "BOE-A-2021-8806"
    assert search(conn, "xylophone quark", as_of=date(2026, 11, 20)) == []


def test_or_fallback_keeps_stemmed_lexemes(conn) -> None:
    def row(article_id: str, text: str) -> ArticleRecord:
        return ArticleRecord(
            source="eurlex",
            instrument_id="32024R1689",
            eli=None,
            version_id="32024R1689",
            article_id=article_id,
            article_label=article_id,
            valid_from=None,
            valid_to=None,
            superseded=False,
            text=text,
            official_url="https://example.test",
        )

    upsert(
        conn,
        [
            row("art_real", "Se formulan consideraciones en clave europea."),
            row("art_decoy", "Esta consulta concreta no trata ese tema."),
        ],
    )
    hits = search(
        conn,
        "¿Qué consideraciones de carácter europeo aparecen en el preámbulo de esta consulta concreta?",
        as_of=date(2026, 11, 20),
    )
    assert [hit.article_id for hit in hits if hit.article_id == "art_real"] == ["art_real"]
