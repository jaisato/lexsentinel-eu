"""MCP tools over the article store. MCP 2 names this server MCPServer; it is the FastMCP successor."""

from __future__ import annotations

import os

from mcp.server.mcpserver import MCPServer

from lexsentinel.actions import (
    diff_normative_versions,
    propose_compliance_ticket,
    search_consolidated_article,
    trace_celex_transposition,
)
from lexsentinel.store import connect, ensure_schema

server = MCPServer("lexsentinel")


def _url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


@server.tool(name="search_consolidated_article")
def search_consolidated_article_tool(query: str, as_of: str) -> list[dict[str, object]]:
    """Search in-force consolidated articles. as_of is YYYY-MM-DD."""
    with connect(_url()) as conn:
        ensure_schema(conn)
        return search_consolidated_article(conn, query, as_of)


@server.tool(name="diff_normative_versions")
def diff_normative_versions_tool(instrument_id: str, article_id: str) -> list[dict[str, object]]:
    """Return every stored wording of one article, oldest first."""
    with connect(_url()) as conn:
        ensure_schema(conn)
        return diff_normative_versions(conn, instrument_id, article_id)


@server.tool(name="trace_celex_transposition")
def trace_celex_transposition_tool(celex: str) -> list[dict[str, object]]:
    """Find stored articles that mention a CELEX or its year/number label."""
    with connect(_url()) as conn:
        ensure_schema(conn)
        return trace_celex_transposition(conn, celex)


@server.tool(name="propose_compliance_ticket")
def propose_compliance_ticket_tool(
    thread_id: str,
    instrument_id: str,
    article_id: str,
    version_id: str,
    summary: str,
) -> int:
    """Insert one compliance ticket. The agent graph calls this only after human approval."""
    with connect(_url()) as conn:
        ensure_schema(conn)
        return propose_compliance_ticket(
            conn,
            thread_id=thread_id,
            instrument_id=instrument_id,
            article_id=article_id,
            version_id=version_id,
            summary=summary,
        )
