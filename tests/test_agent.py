import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lexsentinel.actions import (
    count_tickets,
    diff_normative_versions,
    propose_compliance_ticket,
    trace_celex_transposition,
)
from lexsentinel.graph import ask, open_agent, resume
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex
from lexsentinel.store import connect, ensure_schema, upsert

FIXTURES = Path(__file__).parent / "fixtures"


class Scripted:
    def __init__(self, queries: list[str], citations: list[dict[str, str]] | None = None) -> None:
        self._queries = queries
        self._citations = citations

    def queries(self, question: str) -> list[str]:
        return self._queries

    def cite(self, question: str, hits: list[dict[str, object]]) -> list[dict[str, str]]:
        if self._citations is not None:
            return self._citations
        return [
            {
                "instrument_id": str(hit["instrument_id"]),
                "article_id": str(hit["article_id"]),
                "version_id": str(hit["version_id"]),
            }
            for hit in hits
        ]


def _load(conn) -> None:
    upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
    upsert(conn, parse_eurlex((FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")))


@pytest.fixture
def ready(database_url: str) -> str:
    with connect(database_url) as conn:
        ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE compliance_ticket, human_approval, pending_review, article_version")
        conn.commit()
        _load(conn)
    return database_url


def test_high_impact_waits_for_a_human_and_then_writes_one_ticket(ready: str) -> None:
    with open_agent(ready, Scripted(["Ministerio Fiscal"])) as graph:
        thread_id = uuid.uuid4().hex
        paused = ask(graph, question="ámbito", as_of="2026-11-20", thread_id=thread_id)
        assert paused["status"] == "interrupted"
        assert paused["citations"][0]["version_id"] == "BOE-A-2021-8806"
        assert paused["citations"][0]["eli"]
        assert paused["citations"][0]["official_url"].startswith("https://")
        with connect(ready) as conn:
            assert count_tickets(conn) == 0
        resumed = resume(graph, thread_id=thread_id, approved=True)
        assert resumed["status"] == "proposed"
        assert resumed["ticket_id"]
        with connect(ready) as conn:
            assert count_tickets(conn) == 1


def test_rejection_and_invented_citation_write_no_ticket(ready: str) -> None:
    invented = [{"instrument_id": "32024R1689", "article_id": "art_999", "version_id": "missing"}]
    with open_agent(ready, Scripted(["inteligencia artificial"], invented)) as graph:
        result = ask(graph, question="objeto", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
        assert result["status"] == "rejected"
        assert result["ticket_id"] is None
    with open_agent(ready, Scripted(["Ministerio Fiscal"])) as graph:
        thread_id = uuid.uuid4().hex
        assert ask(graph, question="ámbito", as_of="2026-11-20", thread_id=thread_id)["status"] == "interrupted"
        refused = resume(graph, thread_id=thread_id, approved=False)
        assert refused["status"] == "declined"
        assert refused["ticket_id"] is None
    with connect(ready) as conn:
        assert count_tickets(conn) == 0


def test_six_searches_fail_the_trajectory(ready: str) -> None:
    with open_agent(ready, Scripted(["q"] * 6)) as graph:
        result = ask(graph, question="bucle", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
    assert result["status"] == "trajectory_error"
    assert result["steps"] == 6
    with connect(ready) as conn:
        assert count_tickets(conn) == 0


def test_low_impact_proposes_without_interrupt(ready: str) -> None:
    with open_agent(ready, Scripted(["inteligencia artificial"])) as graph:
        result = ask(graph, question="objeto", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
    assert result["status"] == "proposed"
    assert result["citations"][0]["article_id"] == "art_1"
    assert result["citations"][0]["official_url"]


def test_diff_and_celex_trace(ready: str) -> None:
    with connect(ready) as conn:
        versions = diff_normative_versions(conn, "BOE-A-2018-16673", "a2")
        assert [row["version_id"] for row in versions] == ["BOE-A-2018-16673", "BOE-A-2021-8806"]
        traced = trace_celex_transposition(conn, "32016R0679")
        assert any(row["article_id"] == "a2" for row in traced)


def test_ticket_tool_refuses_without_approval(ready: str) -> None:
    with connect(ready) as conn:
        with pytest.raises(PermissionError, match="approval"):
            propose_compliance_ticket(
                conn,
                thread_id="no-approval",
                instrument_id="BOE-A-2018-16673",
                article_id="a2",
                version_id="BOE-A-2021-8806",
                summary="no",
            )
        assert count_tickets(conn) == 0


def test_mcp_tools_read_the_store_and_refuse_a_ticket(ready: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", ready)
    from lexsentinel.mcp_server import (
        diff_normative_versions_tool,
        propose_compliance_ticket_tool,
        search_consolidated_article_tool,
        trace_celex_transposition_tool,
    )

    hits = search_consolidated_article_tool("Ministerio Fiscal", "2026-11-20")
    assert hits[0]["article_id"] == "a2"
    assert hits[0]["official_url"].startswith("https://")
    assert len(diff_normative_versions_tool("BOE-A-2018-16673", "a2")) == 2
    assert any(row["article_id"] == "a2" for row in trace_celex_transposition_tool("32016R0679"))
    with pytest.raises(PermissionError):
        propose_compliance_ticket_tool("mcp-no", "BOE-A-2018-16673", "a2", "BOE-A-2021-8806", "no")


def test_mcp_exposes_the_four_tools() -> None:
    from lexsentinel.mcp_server import server

    listed = server.list_tools()
    tools = asyncio.run(listed) if asyncio.iscoroutine(listed) else listed
    names = {tool.name for tool in tools}
    assert names == {
        "search_consolidated_article",
        "diff_normative_versions",
        "trace_celex_transposition",
        "propose_compliance_ticket",
    }


def test_api_rate_limit_and_citations(ready: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", ready)
    monkeypatch.setenv("RATE_LIMIT", "2")
    from lexsentinel.api import create_app

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
        first = client.post("/ask", json={"question": "inteligencia artificial", "as_of": "2026-11-20"})
        assert first.status_code == 200
        body = first.json()
        assert body["status"] == "proposed"
        assert body["citations"][0]["official_url"]
        assert body["citations"][0]["article_id"] == "art_1"
        assert client.get("/health").status_code == 429


def test_daily_budget_and_queue(ready: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", ready)
    monkeypatch.setenv("RATE_LIMIT", "20")
    monkeypatch.setenv("DAILY_REQUESTS", "1")
    monkeypatch.setenv("DAILY_TOKENS", "100")
    from lexsentinel.api import create_app

    with TestClient(create_app()) as client:
        paused = client.post("/ask", json={"question": "Ministerio Fiscal", "as_of": "2026-11-20"})
        assert paused.status_code == 200
        assert paused.json()["status"] == "interrupted"
        waiting = client.get("/queue").json()
        assert waiting[0]["thread_id"] == paused.json()["thread_id"]
        assert waiting[0]["citations"][0]["official_url"].startswith("https://")
        assert "Ministerio Fiscal" in waiting[0]["citations"][0]["text"]
        blocked = client.post("/ask", json={"question": "otra", "as_of": "2026-11-20"})
        assert blocked.status_code == 429
        done = client.post(
            "/resume",
            json={"thread_id": paused.json()["thread_id"], "approved": True},
        )
        assert done.status_code == 200
        assert done.json()["status"] == "proposed"
        assert client.get("/queue").json() == []


def test_http_resume_declines_and_rejects_a_bad_date(ready: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", ready)
    monkeypatch.setenv("RATE_LIMIT", "10")
    from lexsentinel.api import create_app

    with TestClient(create_app()) as client:
        paused = client.post("/ask", json={"question": "Ministerio Fiscal", "as_of": "2026-11-20"})
        assert paused.status_code == 200
        assert paused.json()["status"] == "interrupted"
        declined = client.post(
            "/resume",
            json={"thread_id": paused.json()["thread_id"], "approved": False},
        )
        assert declined.status_code == 200
        assert declined.json()["status"] == "declined"
        assert declined.json()["ticket_id"] is None
        for raw in ("20-11-2026", "20261120", "2026-W47-5", "2026-02-31"):
            bad = client.post("/ask", json={"question": "x", "as_of": raw})
            assert bad.status_code == 422, raw
        queued = client.get("/queue")
        assert queued.status_code == 200
        assert queued.json() == []
    with connect(ready) as conn:
        assert count_tickets(conn) == 0
