"""Parse a CELLAR XHTML manifestation into article rows.

EUR-Lex content negotiation for a CELEX returns Formex converted to XHTML
(`eli-subdivision` / `art_N`), not Akoma Ntoso. One manifestation is one
wording: this parser does not invent a vigencia from HTTP Last-Modified.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from lexsentinel.domain import ArticleRecord, normalize_text

_BODY_CLASSES = frozenset({"oj-ti-art", "oj-sti-art", "oj-normal"})


def parse_eurlex(payload: str, *, celex: str | None = None, eli: str | None = None) -> list[ArticleRecord]:
    root = ET.fromstring(payload)
    celex = celex or _meta(root, "celex")
    if not celex:
        raise ValueError("EUR-Lex payload has no CELEX")
    eli = eli or _meta(root, "eli")
    official_url = f"https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX:{celex}"
    records: list[ArticleRecord] = []
    for division in root.iter("div"):
        classes = set((division.attrib.get("class") or "").split())
        article_id = division.attrib.get("id") or ""
        if "eli-subdivision" not in classes or not article_id.startswith("art_"):
            continue
        if "." in article_id:
            continue
        text, label = _article_text(division)
        if not text:
            continue
        records.append(
            ArticleRecord(
                source="eurlex",
                instrument_id=celex,
                eli=eli,
                version_id=celex,
                article_id=article_id,
                article_label=label or article_id,
                valid_from=None,
                valid_to=None,
                superseded=False,
                text=text,
                official_url=official_url,
            )
        )
    return records


def _article_text(division: ET.Element) -> tuple[str, str]:
    paragraphs: list[str] = []
    label_parts: list[str] = []
    for paragraph in division.iter("p"):
        kind = paragraph.attrib.get("class") or ""
        if kind not in _BODY_CLASSES:
            continue
        plain = normalize_text("".join(paragraph.itertext()))
        if not plain:
            continue
        paragraphs.append(plain)
        if kind in {"oj-ti-art", "oj-sti-art"}:
            label_parts.append(plain)
    return "\n".join(paragraphs), " — ".join(label_parts)


def _meta(root: ET.Element, name: str) -> str | None:
    for element in root.iter("meta"):
        if element.attrib.get("name") == name:
            content = element.attrib.get("content")
            if content:
                return content.strip()
    return None
