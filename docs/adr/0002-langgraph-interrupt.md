# ADR 0002: Parada humana con LangGraph

## Estado

Aceptada.

## Contexto

Una cadena lineal escribe el ticket en el mismo paso en que recupera el artículo. En una norma vigente que toca la política de ejemplo, eso publica una alerta sin que nadie la haya visto.

## Decisión

El grafo tiene checkpoint en Postgres. Si el impacto es alto, `interrupt` devuelve las citas y no inserta fila. `POST /resume` con `approved: false` guarda la decisión y responde `declined`. Con `approved: true` guarda la decisión y entonces inserta un ticket. Una fecha `as_of` mal formada responde 422.

## Consecuencias

Reanudar exige el mismo proceso que conserva el checkpointer, o el checkpoint ya escrito en la base. No hay SSO: el puerto de la API es local.
