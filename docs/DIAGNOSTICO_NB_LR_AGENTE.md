# Diagnóstico de Naive Bayes y Regresión Logística en el agente

Este documento registra el diagnóstico previo al reentrenamiento. La configuración actual y sus resultados están en [Mejora del agente v4](MEJORA_AGENTE_V4.md).

Se compararon los dos finalistas v3 existentes, sin reentrenar ni cambiar el modelo activo. Sus SHA-256 coinciden con `artifacts/comparison_customers_v3/report.json`. El pipeline NB usa lematización y el LR stemming: la comparación mide los pipelines completos. El LR disponible no está identificado como el artefacto histórico del primer parcial.

## Reproducción

Desde la raíz en PowerShell:

```powershell
.\.venv312\Scripts\python.exe -m src.models.diagnose_agent_models
```

El comando no llama al LLM, no crea tickets y no consulta `test`. Genera `artifacts/agent/model_diagnostic.json` con probabilidades, márgenes, términos reconocidos, errores y métricas por área. Los archivos de `artifacts/agent/` son locales y están ignorados por Git.

Para añadir conversaciones con el LLM real usando las variables de `.env` del backend:

```powershell
$env:PYTHONPATH = ".;clasificador-backend"
.\.venv312\Scripts\python.exe -c "from api.config import settings; from src.models.diagnose_agent_models import main; raise SystemExit(main(['--live']))"
```

Esta variante consume API y guarda `model_diagnostic_live.json`. Usa sesiones independientes por modelo, sin pasar por el endpoint que crea tickets. Las respuestas del LLM pueden variar; el diagnóstico directo mantiene exactamente los mismos textos entre clasificadores para aislar esa diferencia.

## Resultados observados

| Conjunto | NB: aciertos | NB: F1 macro | LR: aciertos | LR: F1 macro |
|---|---:|---:|---:|---:|
| 24 ejemplos simulados existentes | 16/24 | 0,6540 | 18/24 | 0,7317 |
| 48 ejemplos propuestos, 8 por área | 37/48 | 0,7831 | 36/48 | 0,7583 |

Los 48 nuevos ejemplos son borradores de IA en `data/templates/agent_diagnostic_cases.json`, con etiquetas propuestas pendientes de revisión del usuario. No son mensajes humanos, no deben incorporarse automáticamente al entrenamiento y no constituyen una evaluación independiente. Los 24 ejemplos existentes ya se habían inspeccionado anteriormente. No se deben sumar estos conjuntos para declarar un ganador definitivo. La igualdad de tamaños por área en el diagnóstico facilita comparar recall; no modifica las proporciones de entrenamiento.

Recall en los 48 ejemplos propuestos:

| Área | NB | LR |
|---|---:|---:|
| Atención al Cliente | 4/8 | 5/8 |
| Finanzas | 7/8 | 8/8 |
| Logística | 4/8 | 5/8 |
| Marketing | 8/8 | 7/8 |
| Soporte TI | 7/8 | 6/8 |
| Ventas | 7/8 | 5/8 |

## Conversaciones de las capturas

- **Pedido:** ambos pipelines clasifican «mi pedido no llega» como Soporte TI. Tras añadir «ayer me tenia que llegar», siguen sugiriendo Soporte TI. El agente real con ambos pipelines pidió detalles en el primer turno y terminó en esa área equivocada en el segundo. Es un fallo reproducido, no corregido por cambiar a LR.
- **Acceso:** ambos clasifican «no puedo ingresar a mi cuenta» como Soporte TI y el agente finaliza en esa área.
- **Pago:** ambos clasificadores directos sugieren Finanzas para el fragmento «pago incorrecto» y su concatenación con «siempre ocurre lo mismo». El agente real pide aclaración en ambos turnos. La captura no muestra todo el historial previo; con ese fragmento no se reprodujo el envío a Marketing, por lo que no se atribuye una causa definitiva a ese ticket.
- **Pago explícito rechazado:** ambos agentes terminan en Finanzas después de la aclaración prevista en el caso sintético.

Según `data/sid_intent_map.json`, `report_payment_failure`, `dispute_charge`, facturas y reembolsos corresponden a Finanzas; precios, disponibilidad y características a Ventas; incidencias de entrega a Logística. Una falla técnica de la pantalla de pago puede requerir Soporte TI. Para «pago incorrecto», una aclaración útil distingue entre un importe cobrado incorrectamente y el rechazo de un intento de pago. Preguntar por intentos de solución no sustituye esa distinción.

## Qué explica el fallo del pedido

El TF-IDF conserva tres términos de «mi pedido no llega». NB usa `pedido`, `no`, `llegar`; LR usa `ped`, `no`, `lleg`. Comparando la puntuación de Soporte TI contra Logística, los componentes observados son:

| Componente de la diferencia de puntuaciones | NB | LR |
|---|---:|---:|
| Prior de clase / intercepto | +0,9059 | +1,5961 |
| `pedido` / `ped` | −2,9687 | −5,5300 |
| `no` | +1,2361 | +2,9742 |
| `llegar` / `lleg` | +1,0786 | +1,6974 |

Un signo positivo favorece Soporte TI y uno negativo Logística. NB suma el prior de clase y los términos TF-IDF multiplicados por diferencias de `feature_log_prob_`; LR suma el intercepto y los términos TF-IDF multiplicados por diferencias de `coef_`. Estas puntuaciones explican la decisión del modelo para este texto, no establecen una relación causal sobre los clientes. Los términos e interceptos superan el aporte de «pedido» en favor de Logística. No se ha demostrado que la frecuencia de clases sea la única causa del fallo.

El margen Soporte TI menos Logística es 0,0871 en NB y 0,3485 en LR para el primer mensaje. Tras el segundo turno sube a 0,4016 y 0,7674 respectivamente. Un resultado puede ganar separación y seguir siendo incorrecto. En los 48 casos, NB tiene 7 errores que superan el margen de 0,10 y LR tiene 9. En los 24 existentes, las cifras son 8 y 6. No se eligió un nuevo umbral con estos resultados.

## Decisión y trabajo pendiente

El repositorio eligió NB en la comparación v3 mediante una regla documentada de una desviación estándar que prioriza simplicidad, aunque LR tuviera la mayor media de F1 macro en CV. Eso no demuestra equivalencia estadística ni que NB sea superior con mensajes reales.

Esta prueba favorece LR en los 24 ejemplos existentes y en recall de Finanzas y Logística del nuevo diagnóstico, pero no en el total de los 48 ejemplos ni en el fallo exacto del pedido. No justifica prometer una mejora general al reemplazar el modelo. El predeterminado queda sin cambios.

Para mejorar de forma general: acordar fronteras entre áreas, reunir mensajes representativos revisados por personas, separar por intención y paráfrasis los datos de entrenamiento y evaluación, volver a comparar configuraciones de LR y NB y evaluar la política de revisión con métricas por área. Calibrar o ajustar el umbral requiere datos etiquetados reservados; no basta con aumentar la probabilidad máxima. Durante el diagnóstico inicial no estaban disponibles las particiones locales; después se reconstruyeron como se describe abajo. La evaluación humana congelada sigue sin estar disponible. No se reentrenó ni se declaró una nueva evaluación humana. No se añadieron reglas por palabras clave ni excepciones a las frases de las capturas.

## Recuperación desde el historial y las fuentes versionadas

Se revisó el historial completo accesible con `git rev-list --objects --all` (el repositorio no es superficial), las ramas locales y las ramas remotas visibles mediante el conector de GitHub. El único artefacto LR versionado en ese historial apareció en `f819cac`: `artifacts/comparison_customers_v3/finalists/logistic_regression.joblib`, blob Git `0a77fd3637acc3cd52955d16717ab35c5a787a85`. Sus bytes coinciden con el archivo local ya evaluado. No se encontró otro LR histórico entrenado en este repositorio. El código de entrenamiento anterior sí está conservado, por ejemplo en `2d73a42` y `c36fff6`.

Los datos crudos, procesados y varios directorios de modelos antiguos estaban excluidos por `.gitignore`; un archivo nunca subido no se recupera con `git checkout`. Sin embargo, `data/sid_source.json` fija la revisión de SID y las cinco huellas de los originales. Se descargaron y verificaron esos archivos y se reconstruyeron las particiones con el código y las plantillas versionadas:

```powershell
.\.venv312\Scripts\python.exe src/data/prepare_sid.py
.\.venv312\Scripts\python.exe src/data/build_splits.py
.\.venv312\Scripts\python.exe -m src.data.build_customer_splits
```

La última instrucción no sobrescribe un directorio de salida existente. La reconstrucción generó 15.560 filas de entrenamiento, 194 de validación, 448 de validación adicional y 707 de test en `data/processed/model_customers/`. Se verificó que los SHA-256 de `train.csv`, `validation.csv` y `validation_real.csv` coinciden exactamente con `inputs_sha256` del informe v3. El conjunto test se reconstruyó como parte de las particiones, sin evaluar predicciones ni seleccionar configuraciones con él. La evidencia local está en `artifacts/agent/git_recovery.json`. Esta recuperación habilita el entrenamiento posterior; no reemplaza ni modifica el modelo activo.
