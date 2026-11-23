import json
from pathlib import Path

import pytest

from lexsentinel.cli import main
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex
from lexsentinel.store import connect, ensure_schema, upsert
from lexsentinel.verify import run_verify

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def ready(database_url: str) -> str:
    with connect(database_url) as conn:
        ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE compliance_ticket, human_approval, pending_review, article_version")
        conn.commit()
        upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
        upsert(conn, parse_eurlex((FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")))
    return database_url


def test_offline_verify_passes_the_acceptance_checks(ready: str, monkeypatch, capsys) -> None:
    report = run_verify(ready, live=False)
    assert report["ok"] is True
    assert report["ingest"]["stable"] is True
    assert report["trap"]["version_id"] == "BOE-A-2021-8806"
    assert report["trap"]["article_id"] == "a2"
    assert report["trap"]["cited_by_agent"] is True
    assert report["repealed_empty"] is True
    assert report["repealed_omits_article"] is True
    assert report["high_impact"]["before"] == "interrupted"
    assert report["high_impact"]["tickets_while_interrupted"] == report["high_impact"]["tickets_before"]
    assert report["high_impact"]["after"] == "proposed"

    monkeypatch.setenv("DATABASE_URL", ready)
    assert main(["verify"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["ok"] is True


class _FakeClient:
    def __enter__(self):
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def test_live_flag_ingests_the_two_official_ids(ready: str, monkeypatch) -> None:
    calls: list[tuple[str, str]] = []

    def fake_remote(client: object, source: str, identifier: str):
        calls.append((source, identifier))
        if source == "boe":
            return parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8"))
        return parse_eurlex(
            (FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8"),
            celex=identifier,
        )

    monkeypatch.setattr("lexsentinel.sources.records_from_remote", fake_remote)
    monkeypatch.setattr("lexsentinel.http.HttpClient", _FakeClient)
    report = run_verify(ready, live=True)
    assert calls == [("boe", "BOE-A-2018-16673"), ("eurlex", "32024R1689")]
    assert report["live"] is True
    assert report["ok"] is True


def test_live_flag_rejects_an_empty_fetch(ready: str, monkeypatch) -> None:
    monkeypatch.setattr("lexsentinel.sources.records_from_remote", lambda *_args, **_kwargs: [])
    monkeypatch.setattr("lexsentinel.http.HttpClient", _FakeClient)
    report = run_verify(ready, live=True)
    assert report["ingest"]["rows"] == 0
    assert report["ingest"]["stable"] is False
    assert report["ok"] is False


def test_verify_refuses_without_a_database(monkeypatch, capsys) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["verify"]) == 2
    assert "DATABASE_URL" in capsys.readouterr().err
