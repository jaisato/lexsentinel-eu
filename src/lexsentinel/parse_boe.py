"""Parse a joined BOE consolidated document or one gazette XML."""

from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import replace
from datetime import date

from lexsentinel.domain import ArticleRecord, normalize_text

_SKIP_P_CLASS = frozenset({"nota_pie"})
_ARTICLE = re.compile(r"^articulo\s+(\d+|[a-z]+)\b", re.IGNORECASE)
_DISPOSITION = re.compile(
    r"^disposicion\s+(adicional|transitoria|final|derogatoria)\s+(\d+|[a-z]+)\b",
    re.IGNORECASE,
)
_DISPOSITION_PREFIX = {
    "adicional": "da",
    "transitoria": "dt",
    "final": "df",
    "derogatoria": "dd",
}
_ORDINAL = {
    "primera": "1",
    "primero": "1",
    "segunda": "2",
    "segundo": "2",
    "tercera": "3",
    "tercero": "3",
    "cuarta": "4",
    "cuarto": "4",
    "quinta": "5",
    "quinto": "5",
    "sexta": "6",
    "sexto": "6",
    "septima": "7",
    "septimo": "7",
    "octava": "8",
    "octavo": "8",
    "novena": "9",
    "noveno": "9",
    "decima": "10",
    "decimo": "10",
}


def parse_boe_document(payload: str) -> list[ArticleRecord]:
    root = ET.fromstring(payload)
    if _local(root.tag) == "documento":
        return _parse_gazette(root)
    return parse_boe(payload)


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


def _parse_gazette(root: ET.Element) -> list[ArticleRecord]:
    meta = root.find("metadatos")
    texto = root.find("texto")
    if meta is None or texto is None:
        raise ValueError("BOE gazette is missing metadatos or texto")
    instrument_id = _child_text(meta, "identificador")
    if not instrument_id:
        raise ValueError("BOE gazette has no identificador")
    eli = _child_text(meta, "url_eli") or None
    official_url = eli or f"https://www.boe.es/diario_boe/txt.php?id={instrument_id}"
    valid_from = _boe_date(_child_text(meta, "fecha_vigencia")) or _boe_date(
        _child_text(meta, "fecha_publicacion")
    )
    records: list[ArticleRecord] = []
    heading = ""
    article_id = ""
    paragraphs: list[str] = []
    for child in list(texto):
        if _local(child.tag) == "p" and child.attrib.get("class") == "articulo":
            if article_id and paragraphs:
                records.append(_gazette_row(
                    instrument_id=instrument_id,
                    eli=eli,
                    official_url=official_url,
                    valid_from=valid_from,
                    article_id=article_id,
                    label=heading,
                    paragraphs=paragraphs,
                ))
            heading = normalize_text("".join(child.itertext()))
            article_id = _gazette_article_id(heading)
            paragraphs = [heading] if heading else []
            continue
        if not article_id:
            continue
        paragraphs.extend(_gazette_bits(child))
    if article_id and paragraphs:
        records.append(_gazette_row(
            instrument_id=instrument_id,
            eli=eli,
            official_url=official_url,
            valid_from=valid_from,
            article_id=article_id,
            label=heading,
            paragraphs=paragraphs,
        ))
    if not records:
        raise ValueError("BOE gazette has no articles")
    return records


def _gazette_row(
    *,
    instrument_id: str,
    eli: str | None,
    official_url: str,
    valid_from: date | None,
    article_id: str,
    label: str,
    paragraphs: list[str],
) -> ArticleRecord:
    return ArticleRecord(
        source="boe",
        instrument_id=instrument_id,
        eli=eli,
        version_id=instrument_id,
        article_id=article_id,
        article_label=label or article_id,
        valid_from=valid_from,
        valid_to=None,
        superseded=False,
        text="\n".join(paragraphs),
        official_url=official_url,
    )


def _gazette_bits(element: ET.Element) -> list[str]:
    bits: list[str] = []
    for paragraph in element.iter("p"):
        if paragraph.attrib.get("class") in _SKIP_P_CLASS:
            continue
        plain = normalize_text("".join(paragraph.itertext()))
        if plain:
            bits.append(plain)
    return bits


def _gazette_article_id(heading: str) -> str:
    folded = _fold(heading)
    article = _ARTICLE.match(folded)
    if article:
        return f"a{_number(article.group(1))}"
    disposition = _DISPOSITION.match(folded)
    if disposition:
        prefix = _DISPOSITION_PREFIX[disposition.group(1)]
        return f"{prefix}-{_number(disposition.group(2))}"
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:40]
    return slug or "precepto"


def _number(token: str) -> str:
    if token.isdigit():
        return str(int(token))
    return _ORDINAL.get(token, token)


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower())
    return "".join(character for character in decomposed if unicodedata.category(character) != "Mn")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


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
