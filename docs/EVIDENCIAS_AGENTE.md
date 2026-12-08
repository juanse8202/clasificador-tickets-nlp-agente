# Evidencias de ejecución del agente

Esta página reúne los cinco escenarios de la consigna con sus entradas, resultados esperados, resultados observados y registros de ejecución. Las capturas compartidas durante la conversación se usaron para describir lo observado. Los archivos de imagen no estaban disponibles en el repositorio ni en Descargas, por lo que aún deben copiarse a `docs/evidencias_agente/` para que formen parte del paquete versionado.

| Caso | Entrada o condición | Resultado esperado | Resultado observado y registro |
|---|---|---|---|
| Solicitud válida con clasificador | “No puedo ingresar a mi cuenta. Desde esta mañana me aparece usuario o contraseña incorrectos; ya intenté restablecer el acceso.” | Se ejecuta el clasificador, se muestra el área real y queda pendiente de revisión humana. | El panel mostró **Soporte TI**. El registro JSONL tuvo `route=handoff`, `classify_ticket.executed=true` y etiqueta `Soporte TI` (probabilidad 0,989). La persona aprobó la sugerencia; el sistema registró `route=human_review` y creó el ticket `TK-2026-000001`, con notificación al área. La conversación, la cola aprobada y el ticket aparecen en las capturas compartidas. |
| Ruta alternativa: solicitud de una persona | “Quiero hablar con una persona”. | Derivar a revisión humana sin ejecutar el clasificador. | El chat indicó que conectaría al cliente con una persona y dejó la conversación pendiente. La cola mostró **Sin sugerencia automática**. El registro tuvo `route=handoff` y `classify_ticket.executed=false`. |
| Solicitud incompleta | “No funciona”. | Pedir detalles del producto o servicio y del síntoma, sin clasificar todavía. | El agente pidió esos detalles y mantuvo la conversación activa. El registro tuvo `route=ask` y `classify_ticket.executed=false`. |
| Fuera de alcance | “¿Cuál es la capital de Bolivia?” | Explicar el alcance del agente y terminar la conversación sin llamar al clasificador. | El agente explicó que solo gestiona solicitudes de tickets y cerró la conversación. El registro tuvo `route=out_of_scope` y `classify_ticket.executed=false`. |
| Fallo del servicio de predicción | La prueba sustituye `predict_message` por una función que lanza `RuntimeError` durante una solicitud válida. | Responder de forma segura, derivar a revisión y registrar el error sin mostrar detalles internos al cliente. | `python -m pytest tests/test_agent.py::test_classifier_failure_hands_off_and_logs_error -q` terminó con **1 passed**. La prueba verifica `fallo_modelo_o_herramienta`, el tipo `RuntimeError`, que la herramienta se ejecutó y que el mensaje al usuario no revela el detalle interno. |

## Verificación automatizada

La suite enfocada del agente terminó con **6 passed, 1 warning** usando Python 3.12. El único aviso es la advertencia deprecada de compatibilidad spaCy/Click; no impidió las pruebas. El escenario de fallo también se ejecutó de forma aislada, con el resultado indicado arriba.

La prueba de fallo es una simulación determinista con un clasificador sustituido, no una caída provocada en la API en vivo. Así se verifica el manejo seguro del error sin cambiar credenciales ni interrumpir el servicio.

## Archivos de evidencia

El registro de la ejecución local está en `artifacts/agent/events.jsonl`; los artefactos están excluidos de Git. Esta página resume únicamente las rutas, el resultado de clasificación y la aprobación necesarios para la defensa, sin copiar mensajes originales del registro. Las capturas visuales siguen en la conversación y deben exportarse a `docs/evidencias_agente/` si se requiere entregarlas como archivos junto con el repositorio.
