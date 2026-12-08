# Agente de recepción y clasificación

## Caso de uso y alcance

El agente conversa con un cliente para recibir una solicitud en español y sugerir a cuál de las seis áreas existentes debe derivarse. Usa el pipeline entrenado del proyecto como herramienta `classify_ticket`. No resuelve incidencias ni ejecuta operaciones externas. Puede pedir detalles, preguntar cuál problema debe atenderse primero cuando hay varias áreas, responder fuera de alcance o derivar a una persona. Si tras las aclaraciones la clasificación está clara y el LLM responde, el backend crea automáticamente un ticket con el historial de mensajes y genera una notificación en la bandeja del área. Si persiste la ambigüedad, el cliente no puede elegir una prioridad, el LLM deriva el caso o ocurre un fallo, queda para revisión humana. Como el chat no solicita identidad ni correo, el ticket figura como «Cliente del asistente» y no incluye email.

## Patrones

- **Tool use:** el flujo decide cuándo invocar `predict_message` sobre el pipeline cargado. El LLM no ejecuta Python ni obtiene acceso arbitrario: la aplicación valida una lista cerrada de rutas y permite como máximo una clasificación por turno.
- **Human in the loop:** si una predicción sigue ambigua después de una pregunta de prioridad, el cliente no puede priorizar, el LLM deriva explícitamente o ocurre un fallo, el caso queda en estado `handoff`. La persona puede aprobar, corregir o rechazar esos casos antes de crear el ticket.

Si el LLM detecta problemas de varias áreas, enumera los problemas con las palabras del cliente y pregunta cuál debe atenderse primero; no le pide al cliente que elija un área. Si la respuesta solo repite el nombre del problema prioritario, pide detalles antes de clasificarlo. Después de una predicción no vacía, una segunda decisión del LLM considera la solicitud junto con el resultado de la herramienta. Si la diferencia entre las dos probabilidades principales es menor que 0,10, el agente también pregunta por prioridad; si la respuesta aún no permite distinguir la ruta, pide qué ocurrió y qué esperaba el cliente. La clasificación usa la prioridad seleccionada y sus detalles, mientras que el ticket conserva todo el historial. Si la clasificación queda clara y el LLM responde, la API crea el ticket y notifica al área. Si la ambigüedad persiste, el LLM elige `handoff` o el cliente no puede priorizar, el caso queda para revisión. Las respuestas con varios temas se muestran en líneas separadas. El margen es una heurística sobre probabilidades no calibradas, no una medida de confianza.

## Contrato para integración

Python: `ReceptionAgent(model, decision_model, logger=None).handle(message, session=None)`. El modelo de clasificación es el pipeline serializado habitual. `AgentSession` conserva historial acotado y estado; un backend puede almacenarlo entre solicitudes. La respuesta incluye `session_id`, `trace_id`, `status`, `action`, `message`, `suggested_area`, `prediction` y `reason`. Acciones: `ask`, `respond`, `out_of_scope`, `handoff`. En la integración web, `respond` con `reason=clasificacion_lista_para_ticket` crea el ticket automáticamente. Para cerrar una derivación, el revisor invoca `resolve_handoff(session, 'approve')`, `resolve_handoff(session, 'correct', corrected_area='Finanzas')` o `resolve_handoff(session, 'reject')`; la aprobación solo se acepta si existe una predicción. Errores de LLM/herramienta producen `handoff` con respuesta segura, no traceback al usuario.

El límite de entrada es 2.000 caracteres y se conservan como máximo ocho turnos recientes. Las trazas JSONL registran ruta, motivo, proveedor/modelo, hash del último mensaje, si se ejecutó la herramienta, resultado reducido, error y correlación. Por privacidad no persisten el texto original. El integrador puede decidir políticas de retención adicionales al conectar con el backend.

## Ejecución local

1. Entrena/obtén un pipeline existente, por ejemplo `artifacts/comparison_customers_v3/pipeline.joblib`.
2. Configura `ANTHROPIC_API_KEY` en `clasificador-backend/.env` (ese archivo está ignorado por Git). Opcionalmente, `AGENT_MODEL` selecciona el modelo Anthropic.
3. Ejecuta desde la raíz:

```powershell
.\.venv312\Scripts\python.exe -m src.agent.cli --model artifacts/comparison_customers_v3/pipeline.joblib
```

La API de Anthropic es necesaria para las decisiones agénticas. El cliente usa `httpx`, que ya está en `requirements.txt`; no se añade una dependencia. Por defecto se selecciona `claude-haiku-4-5-20251001`, configurable con `AGENT_MODEL`. Cuando se activa el LLM, el historial reciente del ticket se envía a la API de Anthropic para decidir la ruta; no incluyas datos sensibles reales en las pruebas. Los eventos se guardan por defecto en `artifacts/agent/events.jsonl`.

## Integración web local

Desde la raíz, instala dependencias una vez con `python -m pip install -r requirements.txt` y `npm ci --prefix clasificador-frontend`. Copia `clasificador-backend/.env.example` a `clasificador-backend/.env` y configura sus valores. Inicia la API desde `clasificador-backend/` y la interfaz desde la raíz con `npm --prefix clasificador-frontend run dev`. La página pública `/asistente` permite conversar y el panel `/admin/revisiones-agente` permite aprobar, corregir o rechazar los casos derivados. Las conversaciones y la cola de revisión se guardan en memoria del proceso y expiran a los 30 minutos; si se reinicia la API, las sesiones pendientes se pierden. Los eventos JSONL permanecen en `artifacts/agent/events.jsonl`.

## Matriz de casos reproducibles

| Caso | Entrada/condición | Resultado esperado | Evidencia en ejecución |
|---|---|---|---|
| Solicitud válida y clara | “No puedo ingresar a mi cuenta”; tras pedir detalles, el cliente amplía el problema y el LLM elige `classify` y luego `respond` | Si la diferencia entre las dos probabilidades principales es al menos 0,10, crea y notifica el ticket automáticamente | Secuencia `route=ask` si hace falta, luego `route=respond` con herramienta ejecutada; la API devuelve el código del ticket |
| Clasificación ambigua | La diferencia entre las dos probabilidades principales es menor que 0,10 | El agente pregunta cuál problema debe priorizarse sin pedir que el cliente nombre un área; si la respuesta es escueta, solicita detalles adicionales antes de clasificar | `route=ask` con el problema prioritario; tras la aclaración, `route=respond` si queda clara o `route=handoff` si sigue ambigua |
| Ruta y patrón alternativos | “Quiero hablar con una persona” y LLM elige `handoff` | No se llama al clasificador; sesión queda `handoff` | `route=handoff`, herramienta no ejecutada |
| Solicitud incompleta | “No funciona” y LLM elige `ask` | Solicita producto/servicio y síntoma; sesión sigue activa | `route=ask`, herramienta no ejecutada |
| Fuera de alcance | “¿Cuál es la capital de Bolivia?” y LLM elige `out_of_scope` | Explica brevemente el alcance del agente | `route=out_of_scope`, sesión completada, herramienta no ejecutada |
| Fallo del servicio | LLM elige `classify` y el pipeline lanza una excepción | Mensaje claro de revisión manual; sin detalles internos al usuario | `route=handoff`, `reason=fallo_modelo_o_herramienta`, `error` con tipo |

Las entradas del LLM pueden cambiar una ruta; para reproducir, registrar junto a la entrega el proveedor/modelo, versión del pipeline y el evento JSONL. No registrar conversaciones privadas sin autorización. Los casos también pueden ejecutarse con un doble determinista de `decision_model` y un pipeline simulado.

Los resultados observados de los cinco escenarios, la verificación automatizada y el estado de las capturas están en [Evidencias de ejecución del agente](EVIDENCIAS_AGENTE.md).
