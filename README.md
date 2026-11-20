# LexSentinel EU

Plataforma agéntica de inteligencia regulatoria sobre el BOE y EUR-Lex. Responde con el articulado vigente, conserva las redacciones anteriores y no cita un artículo que no esté en el corpus.

Esto es información documental reutilizada de fuentes oficiales. No es un dictamen jurídico.

Estado: fase 0. Hay un modelo de artículo y un parser offline para una norma de cada fuente. Todavía no hay ingesta en vivo, base de datos, agente ni interfaz.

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

Los tests leen `tests/fixtures/` y no llaman a la red.

## Fuentes

El detalle de lo que devolvieron las APIs el 20 de noviembre de 2026 está en [docs/sources.md](docs/sources.md).

La legislación consolidada del BOE se reutiliza con atribución a la Agencia Estatal Boletín Oficial del Estado y bajo sus [condiciones de reutilización](https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion). El texto de EUR-Lex procede de la Oficina de Publicaciones de la Unión Europea.

## Qué queda fuera de este corte

Ingesta periódica, Postgres, búsqueda híbrida, MCP, LangGraph, evaluación y la web. El orden está en el plan de implementación del proyecto 1.
