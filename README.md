# LexSentinel EU

Plataforma agéntica de inteligencia regulatoria sobre el BOE y EUR-Lex. Responde con el articulado vigente, conserva las redacciones anteriores y no cita un artículo que no esté en el corpus.

Esto es información documental reutilizada de fuentes oficiales. No es un dictamen jurídico.

Estado: fase 1. El parser y la ingesta local guardan cada redacción en Postgres, y la búsqueda devuelve solo la vigente en una fecha. Todavía no hay ingesta periódica, agente ni interfaz.

## Arranque

Hace falta Docker nativo (este entorno usa el motor de Ubuntu, no Docker Desktop) y `uv`.

```bash
uv sync --extra dev
uv run pytest
```

`pytest` falla si la cobertura de `lexsentinel`, medida por ramas, baja del 90 %.

Local, dentro de la imagen de desarrollo:

```bash
docker compose run --rm --build app
```

Producción, imagen sin dependencias de test, usuario 10001 y sistema de ficheros de solo lectura:

```bash
docker compose -f compose.prod.yaml run --rm --build app
docker compose -f compose.prod.yaml run --rm \
  -v "$PWD/tests/fixtures:/fixtures:ro" \
  app parse boe /fixtures/boe_lopdgdd_articulo_2.xml
```

Los tests de parsers no llaman a la red. Los de Postgres arrancan `pgvector/pgvector:pg16` salvo que `LEXSENTINEL_TEST_DATABASE_URL` apunte a una base de usar y tirar. Dentro de Compose esa variable apunta a `lexsentinel_test`, así que la suite no vacía la base de la ingesta.

## Ingesta y búsqueda

`lexsentinel ingest` guarda cada redacción en Postgres. `lexsentinel search` devuelve solo la redacción en vigor en `--as-of`, mezclando `tsvector` en español y un embedding por hash de tokens. Ese embedding no es un modelo semántico: distingue términos, no paráfrasis.

```bash
docker compose up -d --wait db
export DATABASE_URL=postgresql://lexsentinel:lexsentinel@127.0.0.1:54329/lexsentinel
uv run lexsentinel ingest boe tests/fixtures/boe_lopdgdd_articulo_2.xml
uv run lexsentinel ingest boe --id BOE-A-2018-16673
uv run lexsentinel search "Ministerio Fiscal" --as-of 2026-11-20
```

La contraseña del compose es de demostración. En un host real se sustituye `DATABASE_URL`.

## Fuentes

El detalle de lo que devolvieron las APIs el 20 de noviembre de 2026 está en [docs/sources.md](docs/sources.md).

La legislación consolidada del BOE se reutiliza con atribución a la Agencia Estatal Boletín Oficial del Estado y bajo sus [condiciones de reutilización](https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion). El texto de EUR-Lex procede de la Oficina de Publicaciones de la Unión Europea.

## Qué queda fuera de este corte

Ingesta periódica contra el BOE y EUR-Lex en vivo, MCP, LangGraph, la parada humana, la evaluación con juez y la web. El orden está en el plan de implementación del proyecto 1.
