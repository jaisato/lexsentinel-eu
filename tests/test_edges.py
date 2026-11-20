"""Branches the golden fixtures do not exercise."""

import json
from datetime import date
from pathlib import Path

import pytest

from lexsentinel.cli import cli, main
from lexsentinel.domain import ArticleRecord, normalize_text, text_hash
from lexsentinel.parse_boe import parse_boe
from lexsentinel.parse_eurlex import parse_eurlex

FIXTURES = Path(__file__).parent / "fixtures"


def test_normalize_text_collapses_nbsp_and_blank_lines() -> None:
    assert normalize_text(" \u00a0hola \t \n\n\n  mundo ") == "hola\nmundo"
    assert text_hash("a") == text_hash("a")


def test_in_force_boundaries() -> None:
    open_ended = ArticleRecord(
        source="eurlex",
        instrument_id="32024R1689",
        eli=None,
        version_id="32024R1689",
        article_id="art_1",
        article_label="Artículo 1",
        valid_from=None,
        valid_to=date(2026, 8, 2),
        superseded=False,
        text="texto",
        official_url="https://example.test",
    )
    assert open_ended.in_force_on(date(2026, 8, 1)) is True
    assert open_ended.in_force_on(date(2026, 8, 2)) is False

    future = ArticleRecord(
        source="boe",
        instrument_id="BOE-A-2018-16673",
        eli=None,
        version_id="v",
        article_id="a1",
        article_label="Artículo 1",
        valid_from=date(2020, 1, 1),
        valid_to=None,
        superseded=False,
        text="texto",
        official_url="https://example.test",
    )
    assert future.in_force_on(date(2019, 12, 31)) is False


def test_boe_rejects_incomplete_payloads() -> None:
    with pytest.raises(ValueError, match="metadatos"):
        parse_boe("<response></response>")
    with pytest.raises(ValueError, match="identificador"):
        parse_boe("<response><data><metadatos><identificador>  </identificador></metadatos></data></response>")
    with pytest.raises(ValueError, match="texto"):
        parse_boe(
            "<response><data><metadatos><identificador>BOE-A-1</identificador></metadatos></data></response>"
        )


def test_boe_skips_non_articles_and_fills_defaults() -> None:
    payload = """
    <response><data>
      <metadatos>
        <identificador>BOE-A-1</identificador>
        <url_eli/>
      </metadatos>
      <texto>
        <bloque tipo="preambulo" titulo="[preambulo]"><version><p>Ignorar</p></version></bloque>
        <bloque id="a9" tipo="precepto">
          <version fecha_vigencia="20190101"><p class="nota_pie">solo nota</p></version>
          <version fecha_vigencia="20181207" id_norma=""><p>Primera</p></version>
          <version fecha_vigencia="20180231"><p class="nota_pie">nota</p><p> </p><p>Fecha imposible</p></version>
          <version fecha_vigencia="2020"><p>Corta</p></version>
          <version fecha_vigencia="2018130X"><p>No numerica</p></version>
          <version fecha_vigencia=""><p>Texto vigente</p></version>
        </bloque>
      </texto>
    </data></response>
    """
    records = parse_boe(payload)
    assert [record.text for record in records] == [
        "Primera",
        "Fecha imposible",
        "Corta",
        "No numerica",
        "Texto vigente",
    ]
    assert all(record.superseded is False for record in records)
    assert records[0].article_id == "a9"
    assert records[0].article_label == "a9"
    assert records[0].version_id == "BOE-A-1"
    assert records[0].valid_from == date(2018, 12, 7)
    assert records[0].valid_to is None
    assert records[1].valid_from is None
    assert records[0].eli is None
    assert records[0].official_url == "https://www.boe.es/buscar/act.php?id=BOE-A-1"


def test_eurlex_requires_celex_and_ignores_fragments() -> None:
    bare = '<html><body><div id="art_1"><p class="oj-normal">x</p></div></body></html>'
    with pytest.raises(ValueError, match="CELEX"):
        parse_eurlex(bare)

    from_meta = """
    <html><head>
      <meta name="celex" content=" 32024R1689 "/>
      <meta name="eli" content=" https://eur-lex.europa.eu/eli/reg/2024/1689/oj "/>
      <meta name="empty" content=""/>
    </head><body>
      <div class="eli-subdivision" id="art_1">
        <p class="oj-ti-art">Artículo 1</p>
        <p class="oj-sti-art">Objeto</p>
        <p class="oj-normal">Cuerpo</p>
      </div>
    </body></html>
    """
    from_header = parse_eurlex(from_meta)
    assert from_header[0].instrument_id == "32024R1689"
    assert from_header[0].eli == "https://eur-lex.europa.eu/eli/reg/2024/1689/oj"
    assert from_header[0].article_label == "Artículo 1 — Objeto"

    payload = """
    <html><head>
      <meta name="celex" content="  "/>
      <meta name="eli" content="https://eur-lex.europa.eu/eli/reg/2024/1689/oj"/>
      <meta name="other" content="no"/>
    </head><body>
      <div><p class="oj-normal">fuera</p></div>
      <div class="eli-subdivision" id="sec_1"><p class="oj-normal">seccion</p></div>
      <div class="eli-subdivision" id="art_1.tit_1"><p class="oj-normal">fragmento</p></div>
      <div class="eli-subdivision" id="art_8"><p class="oj-normal">   </p><p class="oj-note">nota</p></div>
      <div class="eli-subdivision" id="art_9"><p class="oj-normal">Solo cuerpo.</p></div>
    </body></html>
    """
    records = parse_eurlex(payload, celex="32024R1689", eli="https://override.test/eli")
    assert len(records) == 1
    assert records[0].article_id == "art_9"
    assert records[0].article_label == "art_9"
    assert records[0].eli == "https://override.test/eli"
    assert records[0].text == "Solo cuerpo."


def test_cli_prints_json_lines_for_both_sources(capsys: pytest.CaptureFixture[str]) -> None:
    boe = FIXTURES / "boe_lopdgdd_articulo_2.xml"
    with pytest.raises(SystemExit) as boe_exit:
        cli(["parse", "boe", str(boe)])
    assert boe_exit.value.code == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[0]["superseded"] is True
    assert rows[1]["version_id"] == "BOE-A-2021-8806"

    code = main(["parse", "eurlex", str(FIXTURES / "eurlex_32024R1689_art_1.xhtml")])
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["article_id"] == "art_1"


def test_module_entrypoint_imports() -> None:
    import lexsentinel.__main__ as entry

    assert entry.cli is cli


def test_cli_rejects_a_missing_file_and_a_bad_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["parse", "boe", "no-such.xml"]) == 2
    assert "file not found" in capsys.readouterr().err
    with pytest.raises(SystemExit) as bad:
        cli(["nope"])
    assert bad.value.code == 2
