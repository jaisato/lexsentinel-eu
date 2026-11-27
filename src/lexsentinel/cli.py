"""Print, ingest, and search article records."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from lexsentinel.domain import ArticleRecord
from lexsentinel.parse_boe import parse_boe_document
from lexsentinel.parse_eurlex import parse_eurlex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lexsentinel")
    sub = parser.add_subparsers(dest="command", required=True)

    parse = sub.add_parser("parse", help="print article records as JSON lines")
    parse.add_argument("source", choices=("boe", "eurlex"))
    parse.add_argument("path", type=Path)
    parse.add_argument("--celex", default=None)
    parse.add_argument("--eli", default=None)

    ingest = sub.add_parser("ingest", help="store article records from a local file")
    ingest.add_argument("source", choices=("boe", "eurlex"))
    ingest.add_argument("path", nargs="?", type=Path)
    ingest.add_argument("--id", default=None, help="BOE id or CELEX to fetch and store")
    ingest.add_argument("--celex", default=None)
    ingest.add_argument("--eli", default=None)

    verify = sub.add_parser("verify", help="run the offline acceptance check")
    verify.add_argument("--live", action="store_true", help="fetch BOE-A-2018-16673 and CELEX 32024R1689")

    search = sub.add_parser("search", help="search in-force article records")
    search.add_argument("query")
    search.add_argument("--as-of", required=True)
    search.add_argument("--limit", type=int, default=5)

    args = parser.parse_args(argv)
    if args.command == "verify":
        return _verify(live=args.live)
    if args.command == "search":
        return _search(args.query, as_of=_parse_day(args.as_of), limit=args.limit)
    if args.command == "ingest" and args.id:
        return _ingest(_remote_records(args.source, args.id))
    if args.path is None or not args.path.is_file():
        print(f"file not found: {args.path}", file=sys.stderr)
        return 2
    payload = args.path.read_text(encoding="utf-8")
    records = _records(args.source, payload, celex=args.celex, eli=args.eli)
    if args.command == "parse":
        for record in records:
            print(_row(record))
        return 0
    return _ingest(records)


def cli(argv: list[str] | None = None) -> None:
    raise SystemExit(main(argv))


def _records(source: str, payload: str, *, celex: str | None, eli: str | None) -> list[ArticleRecord]:
    if source == "boe":
        return parse_boe_document(payload)
    return parse_eurlex(payload, celex=celex, eli=eli)


def _parse_day(raw: str) -> date:
    year, month, day = (int(part) for part in raw.split("-"))
    return date(year, month, day)


def _database_url() -> str | None:
    return os.environ.get("DATABASE_URL")


def _remote_records(source: str, identifier: str) -> list[ArticleRecord]:
    from lexsentinel.http import HttpClient
    from lexsentinel.sources import records_from_remote

    with HttpClient() as client:
        return records_from_remote(client, source, identifier)


def _ingest(records: list[ArticleRecord]) -> int:
    url = _database_url()
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    from lexsentinel.store import connect, ensure_schema, upsert

    with connect(url) as conn:
        ensure_schema(conn)
        changed = upsert(conn, records)
    print(changed)
    return 0


def _verify(*, live: bool) -> int:
    url = _database_url()
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    from lexsentinel.verify import run_verify

    report = run_verify(url, live=live)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


def _search(query: str, *, as_of: date, limit: int) -> int:
    url = _database_url()
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    from lexsentinel.store import connect, ensure_schema, search

    with connect(url) as conn:
        ensure_schema(conn)
        hits = search(conn, query, as_of=as_of, limit=limit)
    for record in hits:
        print(_row(record))
    return 0


def _row(record: ArticleRecord) -> str:
    return json.dumps(
        {
            "source": record.source,
            "instrument_id": record.instrument_id,
            "article_id": record.article_id,
            "article_label": record.article_label,
            "eli": record.eli,
            "version_id": record.version_id,
            "text": record.text,
            "valid_from": record.valid_from.isoformat() if record.valid_from else None,
            "valid_to": record.valid_to.isoformat() if record.valid_to else None,
            "superseded": record.superseded,
            "content_hash": record.content_hash,
            "official_url": record.official_url,
        },
        ensure_ascii=False,
    )
