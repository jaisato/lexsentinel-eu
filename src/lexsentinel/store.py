"""Postgres store: immutable article rows, lexical plus vector search."""

from __future__ import annotations

from datetime import date
from importlib.resources import files

import psycopg
from psycopg import Connection

from lexsentinel.domain import ArticleRecord
from lexsentinel.embed import as_pgvector, embed

_UPSERT = """
INSERT INTO article_version (
    source, instrument_id, eli, version_id, article_id, article_label,
    valid_from, valid_to, superseded, body, content_hash, official_url, embedding
) VALUES (
    %(source)s, %(instrument_id)s, %(eli)s, %(version_id)s, %(article_id)s,
    %(article_label)s, %(valid_from)s, %(valid_to)s, %(superseded)s, %(body)s,
    %(content_hash)s, %(official_url)s, %(embedding)s::vector
)
ON CONFLICT (source, instrument_id, article_id, version_id) DO UPDATE SET
    eli = EXCLUDED.eli,
    article_label = EXCLUDED.article_label,
    valid_from = EXCLUDED.valid_from,
    valid_to = EXCLUDED.valid_to,
    superseded = EXCLUDED.superseded,
    body = EXCLUDED.body,
    content_hash = EXCLUDED.content_hash,
    official_url = EXCLUDED.official_url,
    embedding = EXCLUDED.embedding
WHERE article_version.content_hash IS DISTINCT FROM EXCLUDED.content_hash
   OR article_version.valid_from IS DISTINCT FROM EXCLUDED.valid_from
   OR article_version.valid_to IS DISTINCT FROM EXCLUDED.valid_to
   OR article_version.superseded IS DISTINCT FROM EXCLUDED.superseded
"""

_IN_FORCE = """
(valid_from IS NULL OR valid_from <= %(as_of)s)
AND (valid_to IS NULL OR %(as_of)s < valid_to)
"""


def connect(database_url: str) -> Connection:
    return psycopg.connect(database_url)


def ensure_schema(conn: Connection) -> None:
    folder = files("lexsentinel").joinpath("sql")
    scripts = sorted(path for path in folder.iterdir() if path.name.endswith(".sql"))
    with conn.cursor() as cur:
        for path in scripts:
            cur.execute(path.read_text(encoding="utf-8"))
    conn.commit()


def upsert(conn: Connection, records: list[ArticleRecord]) -> int:
    changed = 0
    with conn.cursor() as cur:
        for record in records:
            cur.execute(_UPSERT, _params(record))
            changed += cur.rowcount
    conn.commit()
    return changed


def count_articles(conn: Connection) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM article_version")
        row = cur.fetchone()
    return int(row[0]) if row else 0


def search(conn: Connection, query: str, *, as_of: date, limit: int = 5) -> list[ArticleRecord]:
    if limit < 1:
        return []
    lexical = _rank_lexical(conn, query, as_of=as_of, limit=limit)
    if not lexical:
        return []
    allowed = set(lexical)
    vector = [key for key in _rank_vector(conn, query, as_of=as_of, limit=limit) if key in allowed]
    fused = rrf([lexical, vector])[:limit]
    return [_load(conn, key) for key in fused]


def rrf(rankings: list[list[tuple[str, str, str, str]]], *, k: int = 60) -> list[tuple[str, str, str, str]]:
    scores: dict[tuple[str, str, str, str], float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda key: scores[key], reverse=True)


_LEXICAL = """
    SELECT source, instrument_id, article_id, version_id
    FROM article_version
    WHERE {in_force}
      AND to_tsvector('spanish', body) @@ {match}
    ORDER BY ts_rank(to_tsvector('spanish', body), {match}) DESC
    LIMIT %(limit)s
"""
_AND_MATCH = "plainto_tsquery('spanish', %(query)s)"
_OR_MATCH = """(
    SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery
    FROM unnest(to_tsvector('spanish', %(query)s)) AS q(lexeme, positions, weights)
)"""


def _rank_lexical(
    conn: Connection, query: str, *, as_of: date, limit: int
) -> list[tuple[str, str, str, str]]:
    params = {"as_of": as_of, "query": query, "limit": limit}
    strict = _keys(conn, _LEXICAL.format(in_force=_IN_FORCE, match=_AND_MATCH), params)
    if strict:
        return strict
    return _keys(conn, _LEXICAL.format(in_force=_IN_FORCE, match=_OR_MATCH), params)


def _rank_vector(
    conn: Connection, query: str, *, as_of: date, limit: int
) -> list[tuple[str, str, str, str]]:
    sql = f"""
        SELECT source, instrument_id, article_id, version_id
        FROM article_version
        WHERE {_IN_FORCE}
        ORDER BY embedding <=> %(embedding)s::vector
        LIMIT %(limit)s
    """
    return _keys(
        conn,
        sql,
        {"as_of": as_of, "embedding": as_pgvector(embed(query)), "limit": limit},
    )


def _keys(conn: Connection, sql: str, params: dict[str, object]) -> list[tuple[str, str, str, str]]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return [(row[0], row[1], row[2], row[3]) for row in cur.fetchall()]


def _load(conn: Connection, key: tuple[str, str, str, str]) -> ArticleRecord:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT source, instrument_id, eli, version_id, article_id, article_label,
                   valid_from, valid_to, superseded, body, official_url
            FROM article_version
            WHERE source = %s AND instrument_id = %s AND article_id = %s AND version_id = %s
            """,
            key,
        )
        row = cur.fetchone()
    if row is None:
        raise KeyError(key)
    return ArticleRecord(
        source=row[0],
        instrument_id=row[1],
        eli=row[2],
        version_id=row[3],
        article_id=row[4],
        article_label=row[5],
        valid_from=row[6],
        valid_to=row[7],
        superseded=row[8],
        text=row[9],
        official_url=row[10],
    )


def _params(record: ArticleRecord) -> dict[str, object]:
    vector = embed(record.text)
    return {
        "source": record.source,
        "instrument_id": record.instrument_id,
        "eli": record.eli,
        "version_id": record.version_id,
        "article_id": record.article_id,
        "article_label": record.article_label,
        "valid_from": record.valid_from,
        "valid_to": record.valid_to,
        "superseded": record.superseded,
        "body": record.text,
        "content_hash": record.content_hash,
        "official_url": record.official_url,
        "embedding": as_pgvector(vector),
    }
