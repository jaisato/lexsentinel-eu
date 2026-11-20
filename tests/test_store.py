import json
from datetime import date
from pathlib import Path

import pytest

from lexsentinel.parse_boe import parse_boe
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


def test_cli_ingest_without_a_database_is_refused(capsys: pytest.CaptureFixture[str], monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from lexsentinel.cli import main

    fixture = FIXTURES / "boe_lopdgdd_articulo_2.xml"
    assert main(["ingest", "boe", str(fixture)]) == 2
    assert main(["search", "algo", "--as-of", "2026-11-20"]) == 2
    assert "DATABASE_URL" in capsys.readouterr().err


def test_golden_set_has_fifteen_questions() -> None:
    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 15
    assert len({row["id"] for row in rows}) == 15
    assert sum(1 for row in rows if row["executable"]) >= 2
