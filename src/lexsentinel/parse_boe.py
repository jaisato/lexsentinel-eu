"""Parse a joined BOE consolidated document (`bloque` / `version`)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import replace
from datetime import date

from lexsentinel.domain import ArticleRecord, normalize_text

_SKIP_P_CLASS = frozenset({"nota_pie"})


def parse_boe(payload: str) -> list[ArticleRecord]:
    root = ET.fromstring(payload)
    meta = root.find("./data/metadatos")
    if meta is None:
        raise ValueError("BOE payload has no data/metadatos")
    instrument_id = _child_text(meta, "identificador")
    if not instrument_id:
        raise ValueError("BOE payload has no identificador")
    eli = _child_text(meta, "url_eli") or None
    official_url = _child_text(meta, "url_html_consolidada") or (
        f"https://www.boe.es/buscar/act.php?id={instrument_id}"
    )
    texto = root.find("./data/texto")
    if texto is None:
        raise ValueError("BOE payload has no data/texto")

    records: list[ArticleRecord] = []
    for bloque in texto.findall("bloque"):
        if bloque.attrib.get("tipo") != "precepto":
            continue
        records.extend(
            _versions(
                bloque,
                instrument_id=instrument_id,
                eli=eli,
                official_url=official_url,
            )
        )
    return records


def _versions(
    bloque: ET.Element,
    *,
    instrument_id: str,
    eli: str | None,
    official_url: str,
) -> list[ArticleRecord]:
    article_id = bloque.attrib.get("id", "")
    label = bloque.attrib.get("titulo", article_id)
    drafts: list[ArticleRecord] = []
    for version in bloque.findall("version"):
        text = _version_text(version)
        if not text:
            continue
        drafts.append(
            ArticleRecord(
                source="boe",
                instrument_id=instrument_id,
                eli=eli,
                version_id=version.attrib.get("id_norma") or instrument_id,
                article_id=article_id,
                article_label=label,
                valid_from=_boe_date(version.attrib.get("fecha_vigencia")),
                valid_to=None,
                superseded=False,
                text=text,
                official_url=official_url,
            )
        )
    # An undated wording must not keep an earlier dated wording in force.
    next_start: dict[int, date] = {}
    dated = sorted(
        ((index, record.valid_from) for index, record in enumerate(drafts) if record.valid_from is not None),
        key=lambda item: (item[1], item[0]),
    )
    for (index, _), (_, following) in zip(dated, dated[1:]):
        next_start[index] = following
    closed: list[ArticleRecord] = []
    for index, record in enumerate(drafts):
        following = next_start.get(index)
        if following is None:
            closed.append(record)
            continue
        closed.append(replace(record, valid_to=following, superseded=True))
    return closed


def _version_text(version: ET.Element) -> str:
    paragraphs: list[str] = []
    for paragraph in version.iter("p"):
        if paragraph.attrib.get("class") in _SKIP_P_CLASS:
            continue
        plain = normalize_text("".join(paragraph.itertext()))
        if plain:
            paragraphs.append(plain)
    return "\n".join(paragraphs)


def _child_text(parent: ET.Element, tag: str) -> str:
    child = parent.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def _boe_date(raw: str | None) -> date | None:
    if not raw or len(raw) != 8 or not raw.isdigit():
        return None
    try:
        return date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None
