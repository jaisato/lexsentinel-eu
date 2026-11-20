"""Print parsed article records as JSON lines."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lexsentinel.domain import ArticleRecord
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lexsentinel")
    sub = parser.add_subparsers(dest="command", required=True)
    parse = sub.add_parser("parse", help="print article records as JSON lines")
    parse.add_argument("source", choices=("boe", "eurlex"))
    parse.add_argument("path", type=Path)
    parse.add_argument("--celex", default=None)
    parse.add_argument("--eli", default=None)
    args = parser.parse_args(argv)

    if not args.path.is_file():
        print(f"file not found: {args.path}", file=sys.stderr)
        return 2
    payload = args.path.read_text(encoding="utf-8")
    if args.source == "boe":
        records = parse_boe(payload)
    else:
        records = parse_eurlex(payload, celex=args.celex, eli=args.eli)
    for record in records:
        print(_row(record))
    return 0


def cli(argv: list[str] | None = None) -> None:
    raise SystemExit(main(argv))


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
