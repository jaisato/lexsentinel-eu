# ADR 0004: Spans gen_ai sin el texto del prompt

## Estado

Aceptada.

## Contexto

Un span de proveedor suele guardar el prompt y la respuesta. En una consulta sobre normativa y una política interna, ese texto no debe salir del proceso.

## Decisión

Cada pregunta abre un span `gen_ai.ask` con operación, modelo, tokens estimados y latencia. El prompt solo se copia al atributo `gen_ai.prompt` si `CAPTURE_PROMPTS=1`. El router local no tiene precio: el coste por mil consultas de ese proveedor es 0. Si el reranker léxico no mejora la exactitud de citas del baseline, la búsqueda no lo usa.

## Consecuencias

Faithfulness, precisión contextual y la kappa del juez no se publican hasta el workflow manual `eval-full`, y ese workflow no inventa la cifra si falta el secreto.
