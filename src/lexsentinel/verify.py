"""Offline acceptance check. --live repeats one BOE id and one CELEX."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

from lexsentinel.actions import count_tickets
from lexsentinel.graph import ask, open_agent, resume
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex
from lexsentinel.store import connect, count_articles, ensure_schema, search, upsert

TRAP_AS_OF = date(2026, 11, 20)
REPEALED_AS_OF = date(2019, 1, 1)
CURRENT_VERSION = "BOE-A-2021-8806"


def run_verify(database_url: str, *, live: bool = False) -> dict[str, object]:
    with connect(database_url) as conn:
        ensure_schema(conn)
        ingest = _ingest(conn, live=live)
        current = search(conn, "Ministerio Fiscal", as_of=TRAP_AS_OF, limit=5)
        repealed = search(conn, "Ministerio Fiscal", as_of=REPEALED_AS_OF, limit=5)
        tickets_before = count_tickets(conn)
    with open_agent(database_url) as graph:
        thread_id = f"verify-{uuid.uuid4().hex}"
        paused = ask(
            graph,
            question="Ministerio Fiscal",
            as_of=TRAP_AS_OF.isoformat(),
            thread_id=thread_id,
        )
        with connect(database_url) as conn:
            tickets_mid = count_tickets(conn)
        resumed = resume(graph, thread_id=thread_id, approved=True)
        with connect(database_url) as conn:
            tickets_after = count_tickets(conn)
    current_hit = next(
        (row for row in current if row.article_id == "a2" and row.version_id == CURRENT_VERSION),
        None,
    )
    cited = paused.get("citations") or []
    agent_cited = any(
        item.get("article_id") == "a2" and item.get("version_id") == CURRENT_VERSION for item in cited
    )
    report = {
        "live": live,
        "ingest": ingest,
        "trap": {
            "version_id": current_hit.version_id if current_hit else None,
            "article_id": current_hit.article_id if current_hit else None,
            "cited_by_agent": agent_cited,
        },
        "repealed_empty": repealed == [],
        "repealed_omits_article": not any(row.article_id == "a2" for row in repealed),
        "high_impact": {
            "before": paused["status"],
            "tickets_before": tickets_before,
            "tickets_while_interrupted": tickets_mid,
            "after": resumed["status"],
            "tickets_after": tickets_after,
        },
    }
    report["ok"] = _ok(report)
    return report


def _ingest(conn: object, *, live: bool) -> dict[str, object]:
    if live:
        from lexsentinel.http import HttpClient
        from lexsentinel.sources import records_from_remote

        with HttpClient() as client:
            boe = records_from_remote(client, "boe", "BOE-A-2018-16673")
            eurlex = records_from_remote(client, "eurlex", "32024R1689")
        records = boe + eurlex
    else:
        root = Path(__file__).resolve().parents[2]
        records = parse_boe((root / "tests/fixtures/boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8"))
        records += parse_eurlex((root / "tests/fixtures/eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8"))
    first = upsert(conn, records)
    count_after_first = count_articles(conn)
    second = upsert(conn, records)
    count_after_second = count_articles(conn)
    return {
        "rows": len(records),
        "first_changed": first,
        "second_changed": second,
        "count": count_after_second,
        "stable": count_after_first == count_after_second and second == 0 and _covers(records, live=live),
    }


def _covers(records: list[object], *, live: bool) -> bool:
    if not records:
        return False
    if not live:
        return True
    ids = {record.instrument_id for record in records}
    sources = {record.source for record in records}
    return {"boe", "eurlex"} <= sources and {"BOE-A-2018-16673", "32024R1689"} <= ids


def _ok(report: dict[str, object]) -> bool:
    trap = report["trap"]
    impact = report["high_impact"]
    ingest = report["ingest"]
    return bool(
        ingest["stable"]
        and trap["version_id"] == CURRENT_VERSION
        and trap["article_id"] == "a2"
        and trap["cited_by_agent"]
        and report["repealed_omits_article"]
        and impact["before"] == "interrupted"
        and impact["tickets_while_interrupted"] == impact["tickets_before"]
        and impact["after"] == "proposed"
        and impact["tickets_after"] == impact["tickets_before"] + 1
    )
