# Mejora del clasificador y del agente v4

Esta página documenta v4. El backend usa ahora [v5 con correcciones humanas auditadas](MEJORA_FEEDBACK_V5.md); v4 sigue disponible como referencia y reversión.

El artefacto `artifacts/comparison_customers_v4/` contiene Regresión Logística con `C=30`, `class_weight=balanced`, TF-IDF de palabras (stemming, unigramas y bigramas) y caracteres dentro de palabras (3–5 caracteres, peso relativo 0,5). `HybridTfidfVectorizer` ajusta ambas ramas únicamente en entrenamiento y normaliza su combinación. Los fragmentos de caracteres sin ninguna raíz/palabra conocida no bastan para clasificar: se solicita aclaración. El modelo v3 no se sobrescribió.

## Entrenamiento y selección

Se usaron los 15.560 registros reconstruidos, cuyas huellas coinciden con el informe v3. No se añadieron etiquetas ni frases nuevas al entrenamiento. Se entrenaron 20 candidatos: 16 LR de palabras (uni/bigramas, `min_df` 1/3/5/10, `C` 3/30) y 4 LR híbridos (`char_weight` 0,5/1,5, `C` 3/30). Todos usan ponderación de clases inversa a su frecuencia.

La puerta de regresión exige conservar acceso a cuentas, pago rechazado, pedido atrasado con aclaración y «Mi paquete todavía no llegó», que ya formaba parte de las pruebas existentes. Entre candidatos que pasan esa puerta, se elige por F1 macro en `validation_real`, luego `validation`, y en empate por menor C y peso de caracteres. Los ejemplos de regresión son datos de desarrollo conocidos: no constituyen una prueba independiente. La primera elección con peso 1,5 se descartó porque rompía la prueba existente del paquete; la seleccionada usa peso 0,5.

Después se calculó CV estratificada de tres particiones con las dos ramas TF-IDF ajustadas dentro de cada partición: F1 macro medio **0,9964 ± 0,0008**. Este CV es posterior a la elección con validación y se presenta como diagnóstico, no como estimación independiente de todo el proceso de selección. Las validaciones SID son sintéticas y ya se utilizaron para elegir el candidato.

| Conjunto | NB v3 | LR híbrida v4 |
|---|---:|---:|
| F1 macro, validación SID (194) | 0,9572 | 0,9953 |
| F1 macro, validación adicional (448) | Ver informe v3 | 1,0000 |
| Aciertos en 24 simulados existentes | 16/24 | 18/24 |
| Aciertos en 48 diagnósticos propuestos | 37/48 | 40/48 |

Los 24 simulados y los 48 diagnósticos son exploratorios y se habían inspeccionado previamente. Las etiquetas de los 48 siguen propuestas para revisión del usuario. Los resultados no demuestran una precisión de 100 % con mensajes reales. No se evaluó el conjunto `test`, no se modificaron sus etiquetas y no se dispone de una nueva evaluación humana independiente.

## Política antes de crear tickets

1. El LLM evalúa alcance, necesidad de una persona, riesgo y prioridad. La aplicación impone la precedencia de esas condiciones.
2. Para una solicitud clasificable, el pipeline produce el área y sus probabilidades. Si el margen de las dos mayores es bajo, se solicita aclaración conservando el contexto.
3. Si el margen permite continuar, una segunda llamada al LLM comprueba la coherencia del área con la solicitud. No recibe las probabilidades, no modifica la etiqueta ni crea el ticket. Un área incompatible pasa a revisión humana, incluso si su probabilidad es alta.
4. Si el primer LLM pidió un dato secundario de una sola solicitud dentro del alcance, se permite una clasificación provisional. Si el área se confirma, se finaliza; si falta entender el problema, se conserva la pregunta; si la solicitud se entiende pero el área está equivocada, se deriva.
5. Si falla la revisión, se deriva a una persona. Una discrepancia no crea un ticket ni una notificación automática. El panel de revisiones muestra el motivo y permite corregirla.

La comprobación semántica también puede equivocarse. Esta política reduce asignaciones incoherentes; no elimina la necesidad de medir errores y revisar datos. El flujo normalmente usa dos llamadas al proveedor cuando hay clasificación y revisión. El pipeline sigue siendo la fuente de la etiqueta; no se añadieron reglas por palabras clave.

## Verificación observada

Las pruebas con LLM real se ejecutaron contra el API en un proceso separado con SQLite temporal. No se crearon tickets en la base de trabajo del usuario. Los pedidos cortos y con fecha terminaron en Logística, el acceso en Soporte TI, el pago rechazado en Finanzas, y la elección de acceso tras dos problemas en Soporte TI. «No funciona» conservó la aclaración y terminó en Soporte después de concretar el acceso. La cotización de equipos, que el clasificador confundió de área, pasó a revisión humana. Una propuesta deliberada de Soporte TI para un pedido fue rechazada por la revisión semántica.

Los tickets nuevos del agente guardan el SHA-256 del modelo utilizado y el API administrativo lo expone para auditoría. `/health` muestra el directorio, clasificador, representación y huella. El panel de métricas verifica la huella del informe y explica que se seleccionó con datos de desarrollo; no muestra una evaluación `test` histórica como si correspondiera al modelo nuevo.

## Reproducción y activación

```powershell
# Genera en un directorio nuevo; no sobrescribe una salida existente.
.\.venv312\Scripts\python.exe -m src.models.retrain_agent --output-dir artifacts/experimento_nuevo

# Diagnóstico de los artefactos desplegados, sin consumo de API.
.\.venv312\Scripts\python.exe -m src.models.diagnose_agent_models --artifacts artifacts/comparison_customers_v4
```

Los candidatos intermedios se ignoran en Git. El pipeline desplegado, los tres finalistas, `report.json`, `training_trials.json` y las estadísticas agregadas se conservan en v4. La elección se documenta en el informe; NB y KNN mantienen sus artefactos y métricas históricos sobre las mismas particiones. Sus comparaciones con el nuevo LR son exploratorias.

Para cargar los cambios en el servidor ya abierto, reiniciar el backend desde `clasificador-backend/`:

```powershell
$env:MODEL_DIR = "artifacts/comparison_customers_v4"
$env:PYTHONPATH = ".."
..\.venv312\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Iniciar una conversación nueva después del reinicio. El frontend de desarrollo recibe los cambios mediante Vite; recargar la página. Para revertir el modelo, iniciar con `MODEL_DIR=artifacts/comparison_customers_v3`; no es necesario borrar ningún artefacto ni ticket.
