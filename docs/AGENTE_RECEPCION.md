# Agente de recepción y clasificación

El [asistente administrativo ReAct](ASISTENTE_ADMINISTRATIVO.md) es una funcionalidad adicional del panel para consultar y asignar tickets existentes. Esta página documenta el agente que recibe solicitudes del cliente.

## Diagrama del flujo actual

![Recorrido del agente con Regresión Logística v5](diagrama_recorrido_agente.png)

Única versión vigente del recorrido. Se puede regenerar con `powershell -NoProfile -ExecutionPolicy Bypass -File docs/generar_diagrama.ps1` desde la raíz. La política detallada y sus límites se describen abajo.

## Caso de uso y alcance

El agente conversa con un cliente para recibir una solicitud en español y sugerir a cuál de las seis áreas existentes debe derivarse. Usa el pipeline entrenado del proyecto como herramienta `classify_ticket`. No resuelve incidencias ni ejecuta operaciones externas. Puede pedir detalles, preguntar cuál problema debe atenderse primero cuando hay varias áreas, responder fuera de alcance o derivar a una persona. Si tras las aclaraciones la clasificación está clara y el LLM responde, el backend crea automáticamente un ticket con el historial de mensajes y genera una notificación en la bandeja del área. Si persiste la ambigüedad, el cliente no puede elegir una prioridad, el LLM deriva el caso o ocurre un fallo, queda para revisión humana. Como el chat no solicita identidad ni correo, el ticket figura como «Cliente del asistente» y no incluye email.

## Patrones

- **Tool use:** el flujo decide cuándo invocar `predict_message` sobre el pipeline cargado. El LLM no ejecuta Python ni obtiene acceso arbitrario: la aplicación valida una lista cerrada de rutas y permite como máximo una clasificación por turno.
- **Human in the loop:** si una predicción sigue poco separada después de dos aclaraciones, el cliente no puede priorizar después de que se le haya preguntado, solicita una persona, hay riesgo o ocurre un fallo, el caso queda en estado `handoff`. La persona puede aprobar, corregir o rechazar esos casos antes de crear el ticket.

El LLM evalúa alcance, petición de una persona, riesgo, múltiples problemas, prioridad no resuelta y solicitud completa. La aplicación decide la ruta a partir de esos booleanos. Un síntoma o petición concreta permite intentar la clasificación sin exigir el nombre del producto: «No puedo ingresar a mi cuenta» es suficiente. «No funciona» requiere aclaración; no se considera automáticamente fuera de alcance. Las preguntas específicas del LLM se conservan cuando corresponden a la ruta de aclaración.

Si el LLM detecta varios problemas, los enumera con las palabras del cliente y pregunta cuál atender primero. Solo se acepta prioridad no resuelta como motivo de derivación si la sesión registra una pregunta previa de prioridad. La clasificación usa la respuesta sobre la prioridad y sus detalles; el ticket conserva todo el historial. Con un resultado no vacío y suficientemente separado, una revisión semántica comprueba si el área concuerda con la solicitud antes de crear el ticket. La revisión no cambia la etiqueta ni inventa otra: un desacuerdo produce `handoff`. Si el LLM inicial pide datos para una única solicitud dentro del alcance, también puede intentarse esta clasificación provisional. La concordancia permite finalizar sin una pregunta secundaria; si la revisión confirma que faltan datos, se conserva la pregunta. Una petición explícita de persona, riesgo, consulta fuera de alcance o prioridad sin resolver nunca usa ese intento provisional.

La incertidumbre numérica se trata por separado: se ordenan las probabilidades de un mismo mensaje y se calcula `p_mayor - p_segunda`. Si es menor que `0.10`, se pide una aclaración (`prediccion_poco_separada`), conservando el texto inicial. No se deduce que existan varios problemas ni se altera el estado de prioridad. Tras dos aclaraciones, si el margen sigue bajo, se deriva a revisión humana. Este margen es una heurística provisional sobre probabilidades no calibradas; superarlo no demuestra que el área sea correcta.

El backend usa por defecto v5: Regresión Logística `C=30`, `class_weight=balanced`, TF-IDF de palabras con stemming y uni/bigramas más fragmentos de 3–5 caracteres. Conserva la configuración v4 y se entrenó con 15.560 ejemplos originales más nueve correcciones humanas auditadas. El desbalance se conserva en los datos y se pondera al ajustar LR; no se dividen probabilidades por conteos. El margen de 0,10 sigue siendo provisional y la revisión semántica también puede fallar. No se promete exactitud universal. Véase [Aprendizaje con correcciones humanas v5](MEJORA_FEEDBACK_V5.md) para resultados y límites; [Mejora del agente v4](MEJORA_AGENTE_V4.md) documenta la selección original. v3 y v4 se conservan para comparación y reversión.

## Contrato para integración

Python: `ReceptionAgent(model, decision_model, logger=None).handle(message, session=None)`. El modelo de clasificación es el pipeline serializado habitual. `AgentSession` conserva historial acotado y estado; un backend puede almacenarlo entre solicitudes. La respuesta incluye `session_id`, `trace_id`, `status`, `action`, `message`, `suggested_area`, `prediction` y `reason`. Acciones: `ask`, `respond`, `out_of_scope`, `handoff`. En la integración web, `respond` con `reason=clasificacion_lista_para_ticket` crea el ticket automáticamente. Para cerrar una derivación, el revisor invoca `resolve_handoff(session, 'approve')`, `resolve_handoff(session, 'correct', corrected_area='Finanzas')` o `resolve_handoff(session, 'reject')`; la aprobación solo se acepta si existe una predicción. Errores de LLM/herramienta producen `handoff` con respuesta segura, no traceback al usuario.

El límite de entrada es 2.000 caracteres y se conservan como máximo ocho turnos recientes. Las trazas JSONL registran ruta, motivo, proveedor/modelo, hash del último mensaje, si se ejecutó la herramienta, resultado reducido, error y correlación. Por privacidad no persisten el texto original. El integrador puede decidir políticas de retención adicionales al conectar con el backend.

## Ejecución local

1. Usa el pipeline desplegado `artifacts/comparison_customers_v5/pipeline.joblib`.
2. Configura `ANTHROPIC_API_KEY` en `clasificador-backend/.env` (ese archivo está ignorado por Git). Opcionalmente, `AGENT_MODEL` selecciona el modelo Anthropic.
3. Ejecuta desde la raíz:

```powershell
.\.venv312\Scripts\python.exe -m src.agent.cli --model artifacts/comparison_customers_v5/pipeline.joblib
```

La API de Anthropic es necesaria para las decisiones agénticas. El cliente usa `httpx`, que ya está en `requirements.txt`; no se añade una dependencia. Por defecto se selecciona `claude-haiku-4-5-20251001`, configurable con `AGENT_MODEL`. Cuando se activa el LLM, el historial reciente del ticket se envía a la API de Anthropic para decidir la ruta; no incluyas datos sensibles reales en las pruebas. Los eventos se guardan por defecto en `artifacts/agent/events.jsonl`.

## Integración web local

Desde la raíz, instala dependencias una vez con `python -m pip install -r requirements.txt` y `npm ci --prefix clasificador-frontend`. Copia `clasificador-backend/.env.example` a `clasificador-backend/.env` y configura sus valores. Inicia la API desde `clasificador-backend/` y la interfaz desde la raíz con `npm --prefix clasificador-frontend run dev`. La página pública `/asistente` permite conversar y el panel `/admin/revisiones-agente` permite aprobar, corregir o rechazar los casos derivados. Las conversaciones y la cola de revisión se guardan en memoria del proceso y expiran a los 30 minutos; si se reinicia la API, las sesiones pendientes se pierden. Los eventos JSONL permanecen en `artifacts/agent/events.jsonl`.

## Matriz de casos reproducibles

| Caso | Entrada/condición | Resultado esperado | Evidencia en ejecución |
|---|---|---|---|
| Solicitud válida y clara | “No puedo ingresar a mi cuenta”; el LLM evalúa la solicitud como completa | Si la diferencia entre las dos probabilidades principales es al menos 0,10, crea y notifica el ticket automáticamente | `route=respond` con herramienta ejecutada; la API devuelve el código del ticket |
| Predicción poco separada | La diferencia entre las dos probabilidades principales es menor que 0,10 | Pide aclaración del problema y conserva su texto; no inventa múltiples incidencias | `route=ask`, `reason=prediccion_poco_separada`; después `respond` si se separa o `handoff` si persiste tras dos aclaraciones |
| Varios problemas | “No puedo entrar a su plataforma y me cobraron dos veces” | Pregunta cuál atender primero; no deriva por prioridad no resuelta antes de preguntar | `route=ask`, `reason=prioridad_entre_areas` |
| Ruta y patrón alternativos | “Quiero hablar con una persona” y LLM elige `handoff` | No se llama al clasificador; sesión queda `handoff` | `route=handoff`, herramienta no ejecutada |
| Solicitud incompleta | “No funciona” y LLM elige `ask` | Solicita producto/servicio y síntoma; sesión sigue activa | `route=ask`, herramienta no ejecutada |
| Fuera de alcance | “¿Cuál es la capital de Bolivia?” y LLM elige `out_of_scope` | Explica brevemente el alcance del agente | `route=out_of_scope`, sesión completada, herramienta no ejecutada |
| Fallo del servicio | LLM elige `classify` y el pipeline lanza una excepción | Mensaje claro de revisión manual; sin detalles internos al usuario | `route=handoff`, `reason=fallo_modelo_o_herramienta`, `error` con tipo |

Las entradas del LLM pueden cambiar una ruta; para reproducir, registrar junto a la entrega el proveedor/modelo, versión del pipeline y el evento JSONL. No registrar conversaciones privadas sin autorización. Los casos también pueden ejecutarse con un doble determinista de `decision_model` y un pipeline simulado.

Los resultados observados de los cinco escenarios, la verificación automatizada y el estado de las capturas están en [Evidencias de ejecución del agente](EVIDENCIAS_AGENTE.md).
