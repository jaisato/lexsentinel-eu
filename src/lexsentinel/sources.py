"""Fetch one consolidated BOE document or one CELLAR manifestation."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import httpx

from lexsentinel.domain import ArticleRecord
from lexsentinel.http import HttpClient
from lexsentinel.parse_boe import parse_boe_document
from lexsentinel.parse_eurlex import parse_eurlex

BOE_BASE = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"
GAZETTE_BASE = "https://www.boe.es/diario_boe/xml.php"
CELLAR_BASE = "http://publications.europa.eu/resource/celex"
_BOE_ID = re.compile(r"^BOE-A-\d{4}-\d+$")


def fetch_boe(client: HttpClient, boe_id: str) -> str:
    headers = {"Accept": "application/xml"}
    try:
        metadata = client.get(f"{BOE_BASE}/id/{boe_id}/metadatos", headers=headers)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 404 or not _BOE_ID.fullmatch(boe_id):
            raise
        return _fetch_gazette(client, boe_id)
    text = client.get(f"{BOE_BASE}/id/{boe_id}/texto", headers=headers)
    return join_boe(metadata.text, text.text)


def _fetch_gazette(client: HttpClient, boe_id: str) -> str:
    response = client.get(f"{GAZETTE_BASE}?id={boe_id}", headers={"Accept": "application/xml"})
    return response.text


def join_boe(metadata_xml: str, text_xml: str) -> str:
    metadata = ET.fromstring(metadata_xml)
    text = ET.fromstring(text_xml)
    _require_ok(metadata)
    _require_ok(text)
    meta = metadata.find("./data/metadatos")
    body = text.find("./data/texto")
    if meta is None or body is None:
        raise ValueError("BOE payload is missing metadatos or texto")
    root = ET.Element("response")
    data = ET.SubElement(root, "data")
    data.append(meta)
    data.append(body)
    return ET.tostring(root, encoding="unicode")


def records_from_remote(client: HttpClient, source: str, identifier: str) -> list[ArticleRecord]:
    if source == "boe":
        return parse_boe_document(fetch_boe(client, identifier))
    if source == "eurlex":
        return parse_eurlex(fetch_eurlex(client, identifier), celex=identifier)
    raise ValueError(f"unknown source: {source}")


def fetch_eurlex(client: HttpClient, celex: str) -> str:
    response = client.get(
        f"{CELLAR_BASE}/{celex}",
        headers={"Accept": "application/xhtml+xml", "Accept-Language": "spa"},
    )
    return response.text


def _require_ok(root: ET.Element) -> None:
    code = (root.findtext("./status/code") or "").strip()
    if code == "200":
        return
    detail = (root.findtext("./status/text") or code or "unknown").strip()
    raise ValueError(f"BOE error: {detail}")
