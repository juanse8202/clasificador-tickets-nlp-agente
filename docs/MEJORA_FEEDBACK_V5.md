# Aprendizaje con correcciones humanas v5

El backend usa `artifacts/comparison_customers_v5/`. Conserva la Regresión Logística híbrida v4 y sus hiperparámetros; se vuelve a ajustar con 15.560 registros originales y nueve correcciones humanas auditadas: seis de Soporte TI, dos de Logística y una de Finanzas. v3 y v4 permanecen disponibles.

## Causa y solución

En v4, «me cobraron dos veces la mensualidad» no tenía palabras reconocidas suficientes. Al combinarlo con «tengo un problema con mi cuenta», las características de cuenta dominaban y producían Soporte TI. La revisión semántica rechazaba esa propuesta y enviaba el caso a una persona. Corregir el ticket 44 a Finanzas guardó la decisión, pero no reentrenó el modelo.

`src/models/train_agent_feedback.py` incorpora únicamente correcciones de tickets del asistente con evento administrativo auditado, marcado como corrección del modelo y coincidente con el área vigente. No usa las predicciones automáticas como etiquetas. Lee SQLite sin modificarlo; los textos combinados quedan en `data/processed/model_customers_feedback/`, ignorado por Git. El manifiesto público contiene hashes y áreas, sin textos.

El proceso conserva los conjuntos de validación, excluye correcciones iguales o cercanas a esas validaciones y al conjunto simulado de 24 casos, y exige conservar F1 macro de validación y las comprobaciones existentes de acceso, entrega y pago. Copia test sin evaluarlo. La configuración no se vuelve a optimizar. Aprender de nuevas correcciones requiere ejecutar y verificar otro entrenamiento; no ocurre automáticamente después de cada revisión.

## Comprobaciones y límites

- Conversación real con LLM y API en una base temporal: «tengo un problema con mi cuenta» → aclaración → «me cobraron dos veces la mensualidad» termina en Finanzas. El mensaje de cobro por sí solo también termina en Finanzas.
- Dos problemas y elección de entrega: Logística. Dos problemas que siguen siendo urgentes sin prioridad: revisión humana. No se modificaron estas políticas.
- Validación F1 macro: 0,995283; validación real: 1,0. Son conjuntos reutilizados de desarrollo, no evidencia nueva de desempeño con clientes.
- Diagnóstico simulado existente: 18/24, igual que v4. Diagnóstico exploratorio de 48 frases: 39/48 frente a 40/48 en v4. «Quiero presentar una queja por el trato del personal» cambia de Atención al Cliente a Ventas en el clasificador; el agente solicita aclaración por margen insuficiente, sin crear un ticket en Ventas. Este diagnóstico no se usó para ajustar el candidato.
- El cobro mensual incorporado al entrenamiento verifica aprendizaje del caso, no generalización independiente. Otras formulaciones todavía pueden fallar; se mantienen las aclaraciones y la revisión semántica.
- 126 pruebas automatizadas aprobadas y compilación del frontend correcta.

## Ejecutar y reproducir

Para cargar esta versión, desde `clasificador-backend/`, detener la API anterior e iniciar:

```powershell
$env:MODEL_DIR = "artifacts/comparison_customers_v5"
$env:PYTHONPATH = ".."
..\.venv312\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

`GET /health` debe mostrar `comparison_customers_v5` y la huella `eba6b91360a71909f98586d38644a17f21f2bb275e845580003d4121a2dd2f56`. Recargar el frontend e iniciar otra conversación. El frontend con Vite no necesita reinicio. Las sesiones pendientes en memoria se pierden al reiniciar la API.

Desde la raíz, para generar un candidato futuro con los datos originales y la base local disponibles, usar carpetas nuevas:

```powershell
.\.venv312\Scripts\python.exe -m src.models.train_agent_feedback `
  --output-dir artifacts/comparison_customers_feedback_candidate `
  --data-dir data/processed/model_customers_feedback_candidate
```

El comando rechaza sobrescribir carpetas. `--db` permite seleccionar otra base SQLite. La selección de un nuevo candidato requiere revisar sus comprobaciones antes de cambiar `MODEL_DIR`. Para volver a v4 basta iniciar la API con `MODEL_DIR=artifacts/comparison_customers_v4`, sin borrar tickets ni artefactos.
