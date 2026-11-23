"""LangGraph that searches, checks citations, and stops for a human when impact is high."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict

from lexsentinel.actions import (
    clear_pending,
    propose_compliance_ticket,
    record_approval,
    save_pending,
    search_consolidated_article,
    verify_citations,
)
from lexsentinel.guard import is_injection
from lexsentinel.policy import impact_is_high
from lexsentinel.router import TokenCeiling, default_router
from lexsentinel.store import connect, ensure_schema
from lexsentinel.telemetry import record_ask

MAX_SEARCHES = 5


class AgentState(TypedDict, total=False):
    question: str
    as_of: str
    queries: list[str]
    steps: int
    trajectory_error: bool
    hits: list[dict[str, object]]
    citations: list[dict[str, str]]
    rejected: list[dict[str, str]]
    needs_human: bool
    approved: bool
    ticket_id: int


class Planner(Protocol):
    def queries(self, question: str) -> list[str]: ...

    def cite(self, question: str, hits: list[dict[str, object]]) -> list[dict[str, str]]: ...


class QuestionPlanner:
    """Uses the question as the only search and cites every in-force hit."""

    def queries(self, question: str) -> list[str]:
        return [question]

    def cite(self, question: str, hits: list[dict[str, object]]) -> list[dict[str, str]]:
        return [
            {
                "instrument_id": str(hit["instrument_id"]),
                "article_id": str(hit["article_id"]),
                "version_id": str(hit["version_id"]),
            }
            for hit in hits
        ]


def compile_agent(checkpointer: PostgresSaver, database_url: str, planner: Planner | None = None):
    planner = planner or QuestionPlanner()

    def plan(state: AgentState) -> dict[str, object]:
        queries = planner.queries(state["question"])
        return {
            "queries": queries,
            "steps": len(queries),
            "trajectory_error": len(queries) > MAX_SEARCHES,
        }

    def search_node(state: AgentState) -> dict[str, object]:
        hits: list[dict[str, object]] = []
        seen: set[tuple[str, str, str]] = set()
        with connect(database_url) as conn:
            ensure_schema(conn)
            for query in state.get("queries") or []:
                for hit in search_consolidated_article(conn, query, state["as_of"]):
                    key = (str(hit["instrument_id"]), str(hit["article_id"]), str(hit["version_id"]))
                    if key in seen:
                        continue
                    seen.add(key)
                    hits.append(hit)
        return {"hits": hits}

    def cite(state: AgentState) -> dict[str, object]:
        hits = state.get("hits") or []
        accepted, rejected = verify_citations(planner.cite(state["question"], hits), hits)
        accepted_keys = {(item["instrument_id"], item["article_id"], item["version_id"]) for item in accepted}
        texts = [
            str(hit["text"])
            for hit in hits
            if (str(hit["instrument_id"]), str(hit["article_id"]), str(hit["version_id"])) in accepted_keys
        ]
        return {
            "citations": accepted,
            "rejected": rejected,
            "needs_human": bool(accepted) and not rejected and impact_is_high(texts),
        }

    def human(state: AgentState) -> dict[str, object]:
        thread_id = str(get_config()["configurable"]["thread_id"])
        with connect(database_url) as conn:
            ensure_schema(conn)
            save_pending(conn, thread_id, state.get("question", ""), _public_citations(state))
        decision = interrupt({"citations": state.get("citations") or []})
        approved = bool(decision.get("approved"))
        with connect(database_url) as conn:
            ensure_schema(conn)
            record_approval(conn, thread_id, approved)
            clear_pending(conn, thread_id)
        return {"approved": approved}

    def propose(state: AgentState) -> dict[str, object]:
        if state.get("trajectory_error") or state.get("rejected"):
            return {}
        if state.get("needs_human") and state.get("approved") is not True:
            return {}
        citations = state.get("citations") or []
        if not citations:
            return {}
        first = citations[0]
        thread_id = str(get_config()["configurable"]["thread_id"])
        with connect(database_url) as conn:
            ensure_schema(conn)
            if not state.get("needs_human"):
                record_approval(conn, thread_id, True)
            ticket_id = propose_compliance_ticket(
                conn,
                thread_id=thread_id,
                instrument_id=first["instrument_id"],
                article_id=first["article_id"],
                version_id=first["version_id"],
                summary=state["question"][:500],
            )
        return {"ticket_id": ticket_id}

    def after_plan(state: AgentState) -> str:
        return "end" if state.get("trajectory_error") else "search"

    def after_cite(state: AgentState) -> str:
        if state.get("rejected") or not state.get("citations"):
            return "end"
        return "human" if state.get("needs_human") else "propose"

    def after_human(state: AgentState) -> str:
        return "propose" if state.get("approved") else "end"

    builder = StateGraph(AgentState)
    builder.add_node("plan", plan)
    builder.add_node("search", search_node)
    builder.add_node("cite", cite)
    builder.add_node("human", human)
    builder.add_node("propose", propose)
    builder.add_edge(START, "plan")
    builder.add_conditional_edges("plan", after_plan, {"search": "search", "end": END})
    builder.add_edge("search", "cite")
    builder.add_conditional_edges("cite", after_cite, {"human": "human", "propose": "propose", "end": END})
    builder.add_conditional_edges("human", after_human, {"propose": "propose", "end": END})
    builder.add_edge("propose", END)
    return builder.compile(checkpointer=checkpointer)


@contextmanager
def open_agent(database_url: str, planner: Planner | None = None) -> Iterator[object]:
    with PostgresSaver.from_conn_string(database_url) as saver:
        saver.setup()
        with connect(database_url) as conn:
            ensure_schema(conn)
        yield compile_agent(saver, database_url, planner)


def ask(
    graph: object,
    *,
    question: str,
    as_of: str,
    thread_id: str,
    router: object | None = None,
) -> dict[str, object]:
    started = time.perf_counter()
    chosen = router or default_router()
    model = str(getattr(chosen, "model_name", "local"))
    tokens = max(1, len(question.split()))
    result: dict[str, object]
    try:
        if is_injection(question):
            result = _empty(thread_id, "blocked")
        else:
            try:
                chosen.complete(question)  # type: ignore[attr-defined]
            except TokenCeiling:
                result = _empty(thread_id, "token_ceiling")
            else:
                config = {"configurable": {"thread_id": thread_id}}
                graph.invoke({"question": question, "as_of": as_of}, config)  # type: ignore[attr-defined]
                result = _view(graph, thread_id)
    finally:
        latency_ms = (time.perf_counter() - started) * 1000
        record_ask(model=model, input_tokens=tokens, latency_ms=latency_ms, prompt=question)
    result["latency_ms"] = round(latency_ms, 2)
    result["input_tokens"] = tokens
    result["model"] = model
    result["cost_per_thousand"] = 0.0
    return result


def resume(graph: object, *, thread_id: str, approved: bool) -> dict[str, object]:
    config = {"configurable": {"thread_id": thread_id}}
    graph.invoke(Command(resume={"approved": approved}), config)  # type: ignore[attr-defined]
    return _view(graph, thread_id)


def _empty(thread_id: str, status: str) -> dict[str, object]:
    return {
        "status": status,
        "thread_id": thread_id,
        "steps": 0,
        "citations": [],
        "rejected": [],
        "ticket_id": None,
    }


def _view(graph: object, thread_id: str) -> dict[str, object]:
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config)  # type: ignore[attr-defined]
    values = snapshot.values
    interrupted = bool(snapshot.next)
    if values.get("trajectory_error"):
        status = "trajectory_error"
    elif interrupted:
        status = "interrupted"
    elif values.get("rejected"):
        status = "rejected"
    elif values.get("approved") is False:
        status = "declined"
    elif values.get("ticket_id"):
        status = "proposed"
    else:
        status = "no_hit"
    return {
        "status": status,
        "thread_id": thread_id,
        "steps": values.get("steps", 0),
        "citations": _public_citations(values),
        "rejected": values.get("rejected") or [],
        "ticket_id": values.get("ticket_id"),
    }


def _public_citations(values: dict[str, object]) -> list[dict[str, object]]:
    hits = {
        (str(hit["instrument_id"]), str(hit["article_id"]), str(hit["version_id"])): hit
        for hit in values.get("hits") or []
    }
    public: list[dict[str, object]] = []
    for citation in values.get("citations") or []:
        hit = hits.get((citation["instrument_id"], citation["article_id"], citation["version_id"]), {})
        public.append(
            {
                "instrument_id": citation["instrument_id"],
                "article_id": citation["article_id"],
                "version_id": citation["version_id"],
                "eli": hit.get("eli"),
                "official_url": hit.get("official_url"),
                "text": hit.get("text"),
            }
        )
    return public
