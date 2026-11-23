# LexSentinel EU

Plataforma agéntica de inteligencia regulatoria sobre el BOE y EUR-Lex. Responde con el articulado vigente, conserva las redacciones anteriores y no cita un artículo que no esté en el corpus.

Esto es información documental reutilizada de fuentes oficiales. No es un dictamen jurídico.

Estado: fase 3. Hay telemetría sin el texto del prompt, un router local con techo de tokens y la exactitud de citas del golden set ejecutable. Faithfulness, precisión contextual y la kappa del juez no tienen cifra: el workflow `eval-full` no las inventa.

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

## Pregunta con parada humana

```bash
docker compose up -d --wait db api
uv run lexsentinel ingest boe tests/fixtures/boe_lopdgdd_articulo_2.xml
curl -s -X POST http://127.0.0.1:8000/ask \
  -H 'content-type: application/json' \
  -d '{"question":"Ministerio Fiscal","as_of":"2026-11-20"}'
```

La respuesta trae `eli` y `official_url`. Si `status` es `interrupted`, el ticket no existe hasta `POST /resume` con `{"thread_id","approved":true}`. `approved: false` responde `declined` y no crea ticket. Una fecha que no sea `YYYY-MM-DD` responde 422. El tope es cinco búsquedas: la sexta es un error de trayectoria. `/ask` admite 30 peticiones por minuto y cliente.

## Fuentes

El detalle de lo que devolvieron las APIs el 20 de noviembre de 2026 está en [docs/sources.md](docs/sources.md).

La legislación consolidada del BOE se reutiliza con atribución a la Agencia Estatal Boletín Oficial del Estado y bajo sus [condiciones de reutilización](https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion). El texto de EUR-Lex procede de la Oficina de Publicaciones de la Unión Europea.

## Qué queda fuera de este corte

Ingesta periódica, reranker en producción (no mejora la exactitud de citas del corpus de fixtures), evaluación con juez y la web.

## Métricas medidas en local

| Métrica | Resultado |
| --- | --- |
| Exactitud de citas, preguntas ejecutables del golden set | ≥ 98 % en `pytest` |
| Trayectoria (una búsqueda correcta frente a seis búsquedas) | ≥ 90 % en `pytest` |
| Bloqueo del lote fijo de 10 inyecciones | 100 % en `pytest` |
| Coste por 1.000 consultas del proveedor `local` | 0 |
| p95 de esas consultas de fixture | tope medido en `pytest`: por debajo de 2 s. La respuesta de `/ask` trae `latency_ms` de esa consulta |
| Faithfulness, precisión contextual, kappa | sin cifra. `eval-full` ejecuta la parte determinista y no publica nota de juez |

El reranker por solapamiento de términos no supera al baseline de la fase 1 en ese conjunto, así que la búsqueda no lo aplica.
