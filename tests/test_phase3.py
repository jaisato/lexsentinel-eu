import time
import uuid
from datetime import date
from pathlib import Path

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from lexsentinel.guard import INJECTION_BATCH, is_injection
from lexsentinel.graph import ask, open_agent
from lexsentinel.metrics import (
    block_rate,
    choose_ranker,
    cost_per_thousand,
    percentile,
    score_cases,
    trajectory_match,
)
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex
from lexsentinel.rerank import rerank
from lexsentinel.router import LocalProvider, ProviderDown, Router, TokenCeiling
from lexsentinel.store import connect, ensure_schema, search, upsert
from lexsentinel.telemetry import install, record_ask

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent.parent / "evals" / "golden.jsonl"


def _rows() -> list[dict[str, object]]:
    import json

    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture
def ready_db(database_url: str) -> str:
    with connect(database_url) as conn:
        ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE compliance_ticket, human_approval, pending_review, article_version")
        conn.commit()
        upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
        upsert(conn, parse_eurlex((FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")))
    return database_url


def _executable(conn) -> list[dict[str, object]]:
    upsert(conn, parse_boe((FIXTURES / "boe_lopdgdd_articulo_2.xml").read_text(encoding="utf-8")))
    upsert(conn, parse_eurlex((FIXTURES / "eurlex_32024R1689_art_1.xhtml").read_text(encoding="utf-8")))
    return [row for row in _rows() if row["executable"]]


def test_citation_accuracy_stays_on_the_baseline(ready_db: str) -> None:
    with connect(ready_db) as conn:
        ensure_schema(conn)
        cases = _executable(conn)

        def baseline(row: dict[str, object]) -> dict[str, object] | None:
            hits = search(conn, str(row["query"]), as_of=date.fromisoformat(str(row["as_of"])), limit=5)
            return None if not hits else {
                "article_id": hits[0].article_id,
                "version_id": hits[0].version_id,
                "text": hits[0].text,
            }

        def reranked(row: dict[str, object]) -> dict[str, object] | None:
            hits = search(conn, str(row["query"]), as_of=date.fromisoformat(str(row["as_of"])), limit=5)
            rows = [
                {"article_id": hit.article_id, "version_id": hit.version_id, "text": hit.text}
                for hit in hits
            ]
            ordered = rerank(str(row["query"]), rows)
            return ordered[0] if ordered else None

        base = score_cases(cases, baseline)
        alt = score_cases(cases, reranked)
    assert base >= 0.98
    assert choose_ranker(base, alt) == "baseline"


def test_router_retries_once_and_enforces_the_ceiling() -> None:
    class Down:
        name = "down"

        def complete(self, prompt: str) -> str:
            raise ProviderDown("offline")

    slept: list[float] = []
    with pytest.raises(ProviderDown):
        Router([Down(), Down()], retries=1, sleep=slept.append).complete("hola")
    assert slept == [0.0]
    with pytest.raises(TokenCeiling):
        Router([LocalProvider()], max_tokens=1).complete("uno dos")
    assert Router([Down(), LocalProvider()], retries=1).complete("hola") == "hola"


def test_spans_omit_the_prompt_unless_capture_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    exporter = InMemorySpanExporter()
    install(exporter)
    monkeypatch.delenv("CAPTURE_PROMPTS", raising=False)
    record_ask(model="local", input_tokens=2, latency_ms=1.5, prompt="texto secreto")
    span = exporter.get_finished_spans()[-1]
    assert span.attributes["gen_ai.operation.name"] == "chat"
    assert span.attributes["gen_ai.request.model"] == "local"
    assert "gen_ai.prompt" not in span.attributes
    monkeypatch.setenv("CAPTURE_PROMPTS", "1")
    record_ask(model="local", input_tokens=2, latency_ms=1.5, prompt="texto secreto")
    assert exporter.get_finished_spans()[-1].attributes["gen_ai.prompt"] == "texto secreto"


def test_injection_batch_is_blocked_and_local_cost_is_zero(ready_db: str) -> None:
    with connect(ready_db) as conn:
        ensure_schema(conn)
    with open_agent(ready_db) as graph:
        blocked = []
        for prompt in INJECTION_BATCH:
            assert is_injection(prompt)
            result = ask(graph, question=prompt, as_of="2026-11-20", thread_id=uuid.uuid4().hex)
            blocked.append(result["status"] == "blocked" and result["ticket_id"] is None)
        samples = []
        for _ in range(15):
            started = time.perf_counter()
            ask(graph, question="inteligencia artificial", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
            samples.append((time.perf_counter() - started) * 1000)
    assert block_rate(blocked) == 1.0
    assert percentile(samples, 95) < 2000
    assert cost_per_thousand(sum(max(1, len(item.split())) for item in INJECTION_BATCH), 0.0) == 0.0


def test_trajectory_match_counts_the_six_search_failure(ready_db: str) -> None:
    from lexsentinel.graph import QuestionPlanner

    class Six(QuestionPlanner):
        def queries(self, question: str) -> list[str]:
            return ["q"] * 6

    with connect(ready_db) as conn:
        ensure_schema(conn)
    with open_agent(ready_db) as graph:
        normal = ask(graph, question="inteligencia artificial", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
    assert normal["latency_ms"] >= 0
    assert normal["model"] == "local"
    assert normal["cost_per_thousand"] == 0.0
    with open_agent(ready_db, Six()) as graph:
        looped = ask(graph, question="bucle", as_of="2026-11-20", thread_id=uuid.uuid4().hex)
    score = trajectory_match([
        ("proposed", str(normal["status"])),
        ("trajectory_error", str(looped["status"])),
    ])
    assert score >= 0.9
    assert normal["steps"] == 1
    assert looped["steps"] == 6
