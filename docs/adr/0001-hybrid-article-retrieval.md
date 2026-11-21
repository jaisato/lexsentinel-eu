# ADR 0001: Recuperación híbrida por artículo

## Estado

Aceptada.

## Contexto

Un troceo fijo mezcla un artículo derogado con el vigente y rompe el sentido del precepto. El BOE entrega su XML de `bloque` y `version`. EUR-Lex entrega XHTML, con o sin el namespace XHTML. Las dos fuentes caben en una fila inmutable por redacción.

## Decisión

La unidad de recuperación es la redacción de un artículo (`ArticleRecord`). La búsqueda de la fase 1 funde `tsvector` en español y un vector de hash de tokens con RRF, y solo entre filas en vigor en la fecha pedida. Si el texto no contiene las palabras, el resultado es vacío: el vecino vectorial no rellena un fallo léxico. El hash no es un modelo semántico.

Una redacción nueva es otra clave primaria. La fila anterior se cierra con `valid_to` y `superseded` cuando aparece una fecha posterior. El texto de una clave no se trata como otra norma.

`lexsentinel ingest <fuente> <fichero>` lee un documento local. `lexsentinel ingest <fuente> --id <identificador>` descarga el BOE consolidado o la manifestación CELLAR con el cliente de cuatro conexiones, timeout de 60 s y reintento ante 429 y 503.

## Consecuencias

El reranker y el modelo de embeddings semántico quedan para una fase posterior. Las preguntas del golden set que aún no tienen corpus siguen marcadas como no ejecutables.
