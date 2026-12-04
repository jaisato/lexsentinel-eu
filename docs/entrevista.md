# Tres preguntas de la entrevista

## Cómo una versión derogada no contamina la consulta vigente

Cada redacción es una fila con `valid_from` y `valid_to`. `valid_to` es el día en que empieza la siguiente, y ese día ya no cuenta para la anterior. La búsqueda filtra por la fecha pedida antes de mezclar texto y vector. El artículo 2 de la LO 3/2018 tiene la redacción de 2018 y la de 2021. En el fixture de ese artículo, «Ministerio Fiscal» el 20 de noviembre de 2026 devuelve solo `BOE-A-2021-8806`, y el 1 de enero de 2019 no devuelve filas. En la ley completa ingerida el 23 de noviembre de 2026, esa fecha sigue sin devolver el artículo 2. Sí devuelve otros preceptos de 2018 que ya nombraban al Ministerio Fiscal. La redacción de 2018 del artículo 2 no entra.

## Por qué un 95 % final no vale si el agente hizo seis llamadas de más

El plan cuenta las búsquedas antes de ejecutarlas. Más de cinco es `trajectory_error` y el grafo no llega a proponer un ticket. Acertar la cita en el sexto intento no se guarda como éxito: la trayectoria no coincide con la de una búsqueda.

## Cómo se calibró el juez frente a 30 anotaciones

El 4 de diciembre de 2026 se comparó `gemini-3.5-flash` con 29 anotaciones humanas. Coincidieron en 15. La kappa de Cohen fue −0,0518, por debajo de 0,75. q27 no tenía etiqueta. Faithfulness y precisión contextual siguen sin cifra: el sistema devuelve el artículo, no una respuesta generada, y DeepEval no está instalado. `eval-full` no publica un número. Lo que sí está medido es la exactitud de cita determinista sobre las preguntas ejecutables del golden set, la trayectoria y el bloqueo del lote de inyecciones.
