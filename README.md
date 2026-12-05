# LexSentinel EU

Plataforma agéntica de inteligencia regulatoria sobre el BOE y EUR-Lex. Responde con el articulado vigente, conserva las redacciones anteriores y no cita un artículo que no esté en el corpus.

Esto es información documental reutilizada de fuentes oficiales. No es un dictamen jurídico.

Estado: la web pública es [https://lexsentinel-eu.vercel.app](https://lexsentinel-eu.vercel.app) y la API es [https://lexsentinel-eu.fly.dev](https://lexsentinel-eu.fly.dev). Postgres está en Neon, región Fráncfort. El tope diario por proceso es 200 preguntas y 200.000 tokens. No hay vídeo de 90 s.

## Problema

Un chat sobre normas mezcla el texto derogado con el vigente y cita artículos que no existen. LexSentinel guarda cada redacción, responde con la vigente en una fecha y no crea un ticket de cumplimiento si la política de ejemplo está tocada y nadie ha aprobado.

## Arranque

```bash
docker compose up -d --build --wait db api web
```

La interfaz local es [http://127.0.0.1:3010](http://127.0.0.1:3010). La API local es [http://127.0.0.1:8000](http://127.0.0.1:8000). El puerto 3000 del host ya está ocupado por otro proceso. El tope diario por proceso es 200 preguntas y 200.000 tokens estimados. Las tres respuestas de entrevista están en [docs/entrevista.md](docs/entrevista.md). El C4 está en [docs/c4/c4.md](docs/c4/c4.md).

La comprobación de aceptación, sin red:

```bash
docker compose up -d --wait db
export DATABASE_URL=postgresql://lexsentinel:lexsentinel@127.0.0.1:54329/lexsentinel
uv run lexsentinel verify
```

`uv run lexsentinel verify --live` repite la ingesta de `BOE-A-2018-16673` y del CELEX `32024R1689`. `pytest` no llama a la red: excluye el mark `live`. La corrida viva del 23 de noviembre de 2026 está en [docs/evals/live-2026-11-23.md](docs/evals/live-2026-11-23.md).

## Tests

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

El detalle de las APIs está en [docs/sources.md](docs/sources.md). La ingesta del 24 de noviembre de 2026 está en [docs/evals/corpus-2026-11-24.md](docs/evals/corpus-2026-11-24.md).

La legislación consolidada del BOE se reutiliza con atribución a la Agencia Estatal Boletín Oficial del Estado y bajo sus [condiciones de reutilización](https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion). El texto de EUR-Lex procede de la Oficina de Publicaciones de la Unión Europea.

## Qué queda fuera de este corte

Ingesta periódica, el reranker en la búsqueda (no mejora la exactitud de citas del corpus de fixtures), la evaluación con juez y un vídeo de 90 s.

## Métricas medidas en local

| Métrica | Resultado |
| --- | --- |
| Exactitud de citas, preguntas ejecutables del golden set | ≥ 98 % en `pytest` |
| Trayectoria (una búsqueda correcta frente a seis búsquedas) | ≥ 90 % en `pytest` |
| Bloqueo del lote fijo de 10 inyecciones | 100 % en `pytest` |
| Coste por 1.000 consultas del proveedor `local` | 0 |
| p95 de esas consultas de fixture | tope medido en `pytest`: por debajo de 2 s. La respuesta de `/ask` trae `latency_ms` de esa consulta |
| Ingesta viva de `BOE-A-2018-16673` y `32024R1689`, repetida | 272 redacciones, segundo pase con 0 cambios. 23 de noviembre de 2026 |
| Trampa «Ministerio Fiscal» a 2026-11-20 en esa corrida | el agente cita `a2` / `BOE-A-2021-8806`. A 2019-01-01 ese artículo no sale |
| CRA, NIS2 y RDL 39/2026, ingesta repetida el 24 de noviembre de 2026 | 71, 46 y 15 redacciones. Segundo pase con 0 cambios. La consolidada del RDL sigue en 404; entra el diario |
| Esas 27 preguntas, pregunta completa, 2 de diciembre de 2026 | 12 de 27 en primer puesto. Si la frase entera no casa, se reintenta con las palabras útiles |
| Kappa de Cohen, 4 de diciembre de 2026 | −0,0518 entre 29 anotaciones humanas y `gemini-3.5-flash`. q27 quedó sin etiqueta. No llega a 0,75 |
| Faithfulness, precisión contextual | sin cifra. No hay respuesta generada que comparar con el artículo, y DeepEval no está instalado |

El reranker por solapamiento de términos no supera al baseline de la fase 1 en ese conjunto, así que la búsqueda no lo aplica.

## Licencia

[MIT](LICENSE).
