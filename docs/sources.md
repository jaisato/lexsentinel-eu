# Fuentes comprobadas el 20 de noviembre de 2026

El informe de portfolio asume Akoma Ntoso con `eId` en el BOE y en EUR-Lex. Las respuestas reales de ese día usan otros XML. El parser canónico sigue el formato que llegó, y las dos fuentes se normalizan a `ArticleRecord`.

Límites que el cliente de la fase 1 tiene que respetar: menos de 5 conexiones concurrentes al BOE, timeout de 60 s, backoff en HTTP 429 y 503, y un corpus cerrado.

## BOE consolidada

| | |
|---|---|
| Índice | `GET https://www.boe.es/datosabiertos/api/legislacion-consolidada` |
| Metadatos | `GET .../legislacion-consolidada/id/{id}/metadatos` |
| Texto | `GET .../legislacion-consolidada/id/{id}/texto` |
| Negociación | `Accept: application/xml` (por defecto) o `Accept: application/json` |
| Identificador | `BOE-A-año-número` |

El texto es XML propio de la AEBOE: `bloque` (`preambulo`, `encabezado`, `precepto`, `firma`) y, dentro, una o más `version` con `id_norma`, `fecha_publicacion` y `fecha_vigencia` (`aaaammdd`). Un precepto enmendado no pisa la redacción anterior: el artículo 2 de la LO 3/2018 tiene vigencia `20181207` (`id_norma` `BOE-A-2018-16673`) y `20210616` (`BOE-A-2021-8806`).

Fixture offline: `tests/fixtures/boe_lopdgdd_articulo_2.xml`. Une metadatos y el bloque del artículo 2. En vivo son dos llamadas; la ingesta las juntará antes de parsear.

Muestra usada para ver la forma, no para meterla entera en el repo:

- `BOE-A-2018-16673`, Ley Orgánica 3/2018. Metadatos ~1 KB. Texto consolidado 348.624 bytes, 169 bloques, 15 con más de una versión. ELI `https://www.boe.es/eli/es/lo/2018/12/05/3`. Consolidación finalizada, no derogada. `fecha_actualizacion` `20261008T073957Z`.

`GET .../legislacion-consolidada?query=...` con un texto libre devolvió HTTP 200 y código interno 500 (`Code: 109`). El parámetro `query` es un objeto; no sirve como búsqueda de texto. El sumario diario sí responde: `GET .../boe/sumario/20261118`.

### RDL 39/2026

Publicado en el sumario del 18 de noviembre de 2026 como `BOE-A-2026-24121`. El título oficial modifica el Estatuto de los Trabajadores, el Real Decreto 902/2020 de igualdad retributiva, la Ley 3/2023 de Empleo y transpone la Directiva (UE) 2019/1152. No es, por el título del BOE, la transposición de la Directiva (UE) 2023/970 que describe el informe.

`GET .../legislacion-consolidada/id/BOE-A-2026-24121/metadatos` devolvió 404 el 20 de noviembre de 2026 y otra vez el 24 de noviembre de 2026. El diario oficial sí responde: `https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-24121`, 138.152 bytes, vigencia `20261119`. `lexsentinel ingest boe --id BOE-A-2026-24121` usa ese XML cuando la consolidada responde 404. Son 15 preceptos de una sola redacción, no una consolidación de las leyes que modifica. El artículo primero toca el Estatuto de los Trabajadores, el segundo el RD 902/2020, el tercero la Ley 3/2023 y el cuarto el RD 723/2026, que es el que transpone la Directiva 2019/1152.

## EUR-Lex CELLAR

| | |
|---|---|
| Recurso | `GET http://publications.europa.eu/resource/celex/32024R1689` |
| Accept | `application/xhtml+xml` |
| Idioma pedido | `Accept-Language: spa` |
| Resultado | `303` a `.../cellar/dc8116a1-3fe6-11ef-865a-01aa75ed71a1.0023.03/DOC_1` y `200` `application/xhtml+xml` |

El cuerpo pesa 1,3 MB. El título interno es `L_202401689ES.000101.fmx.xml`: español, Formex convertido a XHTML (CONVEX 9.16.1, generado el 17 de octubre de 2024). Los artículos son `div.eli-subdivision` con `id="art_1"`, título `p.oj-ti-art` y cuerpo `p.oj-normal`. No apareció Akoma Ntoso ni `eId`.

`Last-Modified: Thu, 17 Oct 2024 11:39:20 GMT` es la fecha del fichero, no la vigencia jurídica. El parser deja `valid_from` vacío hasta que una relación de consolidación distinga redacciones.

SPARQL en `https://publications.europa.eu/webapi/rdf/sparql`:

- `?cons cdm:resource_legal_consolidated_by ?work` filtrando `cdm:resource_legal_id_celex "32024R1689"` devolvió cero filas.
- El mismo sujeto con un barrido de predicados que contienen `consolid` también devolvió cero filas.

El identificador CELEX por esa propiedad no resolvió el work ese día. La vía que sí funcionó es la negociación HTTP de arriba. La fase 1 reintentará la relación de consolidación partiendo de la URI `resource/celex/32024R1689`, no de un literal suelto.

Fixture offline: `tests/fixtures/eurlex_32024R1689_art_1.xhtml`. Es el `div#art_1` real más dos `meta` (`celex`, `eli`) para que el parser no dependa de argumentos ocultos. ELI del acto: `https://eur-lex.europa.eu/eli/reg/2024/1689/oj`.

## Corpus inicial, ya con estos hechos

| Instrumento | Identificador | Estado el 20 nov 2026 |
|---|---|---|
| Reglamento de IA | CELEX `32024R1689` | XHTML español disponible. Sin consolidado localizado por SPARQL. |
| LO 3/2018 (muestra BOE, familia de datos) | `BOE-A-2018-16673` | Consolidada, con versiones. Sirve de contrato del parser. |
| RDL 39/2026 | `BOE-A-2026-24121` | Consolidada sigue en 404 el 24 nov 2026. Diario ingerido: 15 preceptos. |
| CRA | CELEX `32024R2847` | XHTML español, 71 artículos, ingerido el 24 nov 2026. |
| NIS2 | CELEX `32022L2555` | XHTML español, 46 artículos, ingerido el 24 nov 2026. |
| Digital Omnibus | pendiente | No forma parte de este corte. |
