# ADR 0003: Tools detrás de un contrato MCP

## Estado

Aceptada.

## Contexto

Llamar al SDK del modelo desde cada nodo ata el grafo a un proveedor y deja la escritura del ticket sin un contrato único.

## Decisión

Las cuatro operaciones viven en funciones tipadas: `search_consolidated_article`, `diff_normative_versions`, `trace_celex_transposition` y `propose_compliance_ticket`. El servidor MCP (SDK 2, `MCPServer`, el sucesor de FastMCP) las publica con esos nombres. El grafo llama a las mismas funciones. El ticket solo se inserta si la fila de aprobación está en true, así que la tool no se salta la parada humana.

## Consecuencias

El proceso MCP y el proceso HTTP no comparten memoria. Comparten la base.
