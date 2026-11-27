from pathlib import Path

import httpx
import pytest

from lexsentinel.http import HttpClient
from lexsentinel.sources import fetch_boe, fetch_eurlex, join_boe, records_from_remote

def test_retries_429_then_returns() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, text="slow")
        return httpx.Response(200, text="ok")

    slept: list[float] = []
    with HttpClient(transport=httpx.MockTransport(handler), sleep=slept.append) as client:
        response = client.get("https://example.test/a", headers={"Accept": "application/xml"})
    assert response.text == "ok"
    assert calls["n"] == 3
    assert slept == [0.05, 0.1]


def test_gives_up_after_retryable_statuses() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    client = HttpClient(transport=httpx.MockTransport(handler), max_attempts=2, sleep=lambda _s: None)
    with pytest.raises(httpx.HTTPStatusError):
        client.get("https://example.test/a")
    client.close()


def test_join_boe_rejects_an_error_status() -> None:
    error = "<response><status><code>404</code><text>missing</text></status></response>"
    with pytest.raises(ValueError, match="missing"):
        join_boe(error, error)


def test_join_boe_requires_both_blocks() -> None:
    ok = "<response><status><code>200</code><text>ok</text></status><data></data></response>"
    with pytest.raises(ValueError, match="metadatos"):
        join_boe(ok, ok)


def test_fetch_boe_and_eurlex_against_a_fake_transport() -> None:
    metadata = """<?xml version="1.0"?>
    <response><status><code>200</code><text>ok</text></status><data>
      <metadatos><identificador>BOE-A-1</identificador></metadatos>
    </data></response>"""
    text = """<?xml version="1.0"?>
    <response><status><code>200</code><text>ok</text></status><data>
      <texto><bloque id="a1" tipo="precepto" titulo="Artículo 1">
        <version fecha_vigencia="20181207"><p>Hola</p></version>
      </bloque></texto>
    </data></response>"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadatos"):
            return httpx.Response(200, text=metadata)
        if request.url.path.endswith("/texto"):
            return httpx.Response(200, text=text)
        if "32024R1689" in request.url.path:
            return httpx.Response(200, text="<html xmlns='http://www.w3.org/1999/xhtml'><body><div class='eli-subdivision' id='art_1'><p class='oj-normal'>IA</p></div></body></html>")
        return httpx.Response(500, text="no")

    client = HttpClient(transport=httpx.MockTransport(handler), sleep=lambda _s: None)
    joined = fetch_boe(client, "BOE-A-1")
    assert "<identificador>BOE-A-1</identificador>" in joined
    assert "Hola" in joined
    page = fetch_eurlex(client, "32024R1689")
    assert "art_1" in page
    boe_rows = records_from_remote(client, "boe", "BOE-A-1")
    assert boe_rows[0].text == "Hola"
    rows = records_from_remote(client, "eurlex", "32024R1689")
    assert rows[0].article_id == "art_1"
    assert rows[0].instrument_id == "32024R1689"
    with pytest.raises(ValueError, match="unknown source"):
        records_from_remote(client, "other", "x")
    client.close()


def test_missing_consolidation_falls_back_to_the_gazette() -> None:
    gazette = (
        Path(__file__).parent / "fixtures" / "boe_rdl_39_2026_gazette.xml"
    ).read_text(encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if "legislacion-consolidada" in request.url.path:
            return httpx.Response(404, text="missing")
        if request.url.params.get("id") == "BOE-A-2026-24121":
            return httpx.Response(200, text=gazette)
        return httpx.Response(500, text="no")

    client = HttpClient(transport=httpx.MockTransport(handler), sleep=lambda _s: None)
    rows = records_from_remote(client, "boe", "BOE-A-2026-24121")
    assert rows[0].article_id == "a1"
    assert "Estatuto de los Trabajadores" in rows[0].text
    client.close()
