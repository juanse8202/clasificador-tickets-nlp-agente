# Agente de recepción y clasificación

## Caso de uso y alcance

El agente conversa con un cliente para recibir una solicitud en español y sugerir a cuál de las seis áreas existentes debe derivarse. Usa el pipeline entrenado del proyecto como herramienta `classify_ticket`. No resuelve incidencias ni ejecuta operaciones externas. Puede pedir detalles, responder fuera de alcance o derivar a una persona. Cuando una persona administradora aprueba o corrige una derivación, el backend crea un ticket con el historial de mensajes y genera una notificación en la bandeja del área elegida. Como el chat no solicita identidad ni correo, el ticket figura como «Cliente del asistente» y no incluye email.

## Patrones

- **Tool use:** el flujo decide cuándo invocar `predict_message` sobre el pipeline cargado. El LLM no ejecuta Python ni obtiene acceso arbitrario: la aplicación valida una lista cerrada de rutas y permite como máximo una clasificación por turno.
- **Human in the loop:** toda solicitud clasificada, además de una salida ambigua, una petición explícita de una persona o un fallo del LLM/clasificador, queda en estado `handoff`. La persona revisa/aprueba o corrige el área antes de crear el ticket.

Después de una predicción no vacía, una segunda decisión del LLM considera la solicitud junto con el resultado de la herramienta. La clasificación se presenta al revisor, incluso cuando el resultado no parece ambiguo; el sistema no crea el ticket hasta que una persona lo aprueba o corrige. La regla local de ambigüedad (diferencia menor que 0,10 entre las dos probabilidades más altas) también produce una derivación explícita. Es una heurística operativa sobre probabilidades no calibradas, no una medida de confianza.

## Contrato para integración

Python: `ReceptionAgent(model, decision_model, logger=None).handle(message, session=None)`. El modelo de clasificación es el pipeline serializado habitual. `AgentSession` conserva historial acotado y estado; un backend puede almacenarlo entre solicitudes. La respuesta incluye `session_id`, `trace_id`, `status`, `action`, `message`, `suggested_area`, `prediction` y `reason`. Acciones: `ask`, `respond`, `out_of_scope`, `handoff`. Para cerrar una derivación, el revisor invoca `resolve_handoff(session, 'approve')`, `resolve_handoff(session, 'correct', corrected_area='Finanzas')` o `resolve_handoff(session, 'reject')`; la aprobación solo se acepta si existe una predicción. Errores de LLM/herramienta producen `handoff` con respuesta segura, no traceback al usuario.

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
| Solicitud válida con clasificador | “No puedo ingresar a mi cuenta”; tras pedir detalles, el cliente amplía el problema y el LLM elige `classify` | El agente puede pedir aclaración; luego ejecuta `classify_ticket`, muestra el área y deja el caso pendiente de revisión humana | Secuencia `route=ask` sin herramienta, luego `route=handoff` con herramienta ejecutada y etiqueta real en `tools.result` |
| Ruta y patrón alternativos | “Quiero hablar con una persona” y LLM elige `handoff` | No se llama al clasificador; sesión queda `handoff` | `route=handoff`, herramienta no ejecutada |
| Solicitud incompleta | “No funciona” y LLM elige `ask` | Solicita producto/servicio y síntoma; sesión sigue activa | `route=ask`, herramienta no ejecutada |
| Fuera de alcance | “¿Cuál es la capital de Bolivia?” y LLM elige `out_of_scope` | Explica brevemente el alcance del agente | `route=out_of_scope`, sesión completada, herramienta no ejecutada |
| Fallo del servicio | LLM elige `classify` y el pipeline lanza una excepción | Mensaje claro de revisión manual; sin detalles internos al usuario | `route=handoff`, `reason=fallo_modelo_o_herramienta`, `error` con tipo |

Las entradas del LLM pueden cambiar una ruta; para reproducir, registrar junto a la entrega el proveedor/modelo, versión del pipeline y el evento JSONL. No registrar conversaciones privadas sin autorización. Los casos también pueden ejecutarse con un doble determinista de `decision_model` y un pipeline simulado.

Los resultados observados de los cinco escenarios, la verificación automatizada y el estado de las capturas están en [Evidencias de ejecución del agente](EVIDENCIAS_AGENTE.md).
