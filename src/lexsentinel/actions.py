"""Read tools and the one controlled write. The graph calls the write only after approval."""

from __future__ import annotations

import json
from datetime import date

from psycopg import Connection

from lexsentinel.domain import ArticleRecord
from lexsentinel.store import search

Citation = dict[str, str]


def as_dict(record: ArticleRecord) -> dict[str, object]:
    return {
        "source": record.source,
        "instrument_id": record.instrument_id,
        "eli": record.eli,
        "version_id": record.version_id,
        "article_id": record.article_id,
        "article_label": record.article_label,
        "valid_from": record.valid_from.isoformat() if record.valid_from else None,
        "valid_to": record.valid_to.isoformat() if record.valid_to else None,
        "text": record.text,
        "official_url": record.official_url,
    }


def search_consolidated_article(conn: Connection, query: str, as_of: str, *, limit: int = 5) -> list[dict[str, object]]:
    hits = search(conn, query, as_of=date.fromisoformat(as_of), limit=limit)
    return [as_dict(hit) for hit in hits]


def diff_normative_versions(conn: Connection, instrument_id: str, article_id: str) -> list[dict[str, object]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT version_id, valid_from, valid_to, superseded, body, official_url, eli
            FROM article_version
            WHERE instrument_id = %s AND article_id = %s
            ORDER BY valid_from NULLS LAST, version_id
            """,
            (instrument_id, article_id),
        )
        rows = cur.fetchall()
    return [
        {
            "version_id": row[0],
            "valid_from": row[1].isoformat() if row[1] else None,
            "valid_to": row[2].isoformat() if row[2] else None,
            "superseded": row[3],
            "text": row[4],
            "official_url": row[5],
            "eli": row[6],
        }
        for row in rows
    ]


def trace_celex_transposition(conn: Connection, celex: str) -> list[dict[str, object]]:
    needles = [celex]
    label = celex_label(celex)
    if label:
        needles.append(label)
    clauses = " OR ".join("body ILIKE %s" for _ in needles)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT source, instrument_id, article_id, version_id, eli, official_url, body
            FROM article_version
            WHERE {clauses}
            ORDER BY instrument_id, article_id, valid_from NULLS LAST
            """,
            [f"%{needle}%" for needle in needles],
        )
        rows = cur.fetchall()
    return [
        {
            "source": row[0],
            "instrument_id": row[1],
            "article_id": row[2],
            "version_id": row[3],
            "eli": row[4],
            "official_url": row[5],
            "text": row[6],
        }
        for row in rows
    ]


def celex_label(celex: str) -> str | None:
    if len(celex) < 7 or not celex[1:5].isdigit():
        return None
    number = celex[6:].lstrip("0")
    if not number.isdigit():
        return None
    return f"{celex[1:5]}/{number}"


def verify_citations(citations: list[Citation], hits: list[dict[str, object]]) -> tuple[list[Citation], list[Citation]]:
    known = {(str(hit["instrument_id"]), str(hit["article_id"]), str(hit["version_id"])) for hit in hits}
    accepted: list[Citation] = []
    rejected: list[Citation] = []
    for citation in citations:
        key = (citation["instrument_id"], citation["article_id"], citation["version_id"])
        (accepted if key in known else rejected).append(citation)
    return accepted, rejected


def record_approval(conn: Connection, thread_id: str, approved: bool) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO human_approval (thread_id, approved)
            VALUES (%s, %s)
            ON CONFLICT (thread_id) DO UPDATE SET approved = EXCLUDED.approved, decided_at = now()
            """,
            (thread_id, approved),
        )
    conn.commit()


def propose_compliance_ticket(
    conn: Connection,
    *,
    thread_id: str,
    instrument_id: str,
    article_id: str,
    version_id: str,
    summary: str,
) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT approved FROM human_approval WHERE thread_id = %s", (thread_id,))
        approval = cur.fetchone()
        if approval is None or approval[0] is not True:
            raise PermissionError("human approval required")
        cur.execute(
            """
            INSERT INTO compliance_ticket (thread_id, instrument_id, article_id, version_id, summary)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (thread_id) DO NOTHING
            RETURNING id
            """,
            (thread_id, instrument_id, article_id, version_id, summary),
        )
        row = cur.fetchone()
        if row is None:
            cur.execute("SELECT id FROM compliance_ticket WHERE thread_id = %s", (thread_id,))
            row = cur.fetchone()
    conn.commit()
    if row is None:
        raise RuntimeError("ticket was not stored")
    return int(row[0])


def save_pending(conn: Connection, thread_id: str, question: str, citations: list[dict[str, str]]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO pending_review (thread_id, question, citations)
            VALUES (%s, %s, %s::jsonb)
            ON CONFLICT (thread_id) DO UPDATE
            SET question = EXCLUDED.question, citations = EXCLUDED.citations, created_at = now()
            """,
            (thread_id, question, json.dumps(citations)),
        )
    conn.commit()


def list_pending(conn: Connection) -> list[dict[str, object]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT thread_id, question, citations, created_at
            FROM pending_review
            ORDER BY created_at
            """
        )
        rows = cur.fetchall()
    return [
        {
            "thread_id": row[0],
            "question": row[1],
            "citations": row[2],
            "created_at": row[3].isoformat(),
        }
        for row in rows
    ]


def clear_pending(conn: Connection, thread_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM pending_review WHERE thread_id = %s", (thread_id,))
    conn.commit()


def count_tickets(conn: Connection) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM compliance_ticket")
        row = cur.fetchone()
    return int(row[0]) if row else 0
