# Arquitectura y flujo de aprendizaje

## Versión actual para la presentación

El despliegue individual usa Regresión Logística v5 y dos flujos: [recepción de clientes](AGENTE_RECEPCION.md) y [asistencia administrativa con ReAct](ASISTENTE_ADMINISTRATIVO.md). El LLM selecciona herramientas y revisa coherencia; el pipeline predice el área y la API controla la persistencia. Las propuestas administrativas requieren confirmación y una transacción verifica que los datos sigan vigentes. Los experimentos de tres modelos descritos abajo son antecedentes; v5 añade nueve correcciones humanas a la configuración híbrida v4. El [informe técnico actual](INFORME_TECNICO.md) y el [material de entrega](ENTREGA.md) reúnen las cifras y flujos vigentes.

## Cinco capas obligatorias

```text
Dataset mixto (público + propio)
  └── EDA, definición y revisión de etiquetas
       └── NLP configurable
            ├── normalización + tokenización + stop words
            ├── stemming O lematización (ambos experimentados)
            └── TF-IDF (unigramas O unigramas+bigramas, comparados)
                 └── Naive Bayes / Regresión Logística / KNN
                      └── evaluación y selección
                           └── pipeline serializado
                                └── FastAPI (carga artefacto)
                                     └── React (/soporte público + panel /admin: tickets, áreas, métricas)
```

## Regla principal
El entrenamiento guarda un **pipeline completo de transformación y clasificación**; la API carga ese objeto y llama a `predict` / `predict_proba`. Prohibido duplicar la lógica de NLP manualmente en backend. La visualización didáctica puede exponer trazas de esas mismas transformaciones.

## Organización en GitHub

Este proyecto individual se versiona como un único repositorio Git: `clasificador-tickets-nlp-agente`. Dentro de él, `clasificador-backend/` y `clasificador-frontend/` son copias de los componentes compartidos; no tienen un historial Git independiente en esta copia. Por eso, los cambios en esas carpetas se registran en el Git de la raíz y no actualizan automáticamente los repositorios originales del equipo.

Los repositorios originales compartidos de backend y frontend pertenecen a `topicos-proyecto` y conservan su propio historial en GitHub. La procedencia y los commits base de las copias están en [COMPONENTES_BASE.md](COMPONENTES_BASE.md). Los aportes por integrante y sus enlaces verificables están en [CONTRIBUCIONES.md](../CONTRIBUCIONES.md). Las capas del diagrama representan responsabilidades lógicas, no repositorios adicionales.

La consigna propone un solo repositorio; la entrega individual reúne el código NLP, la API, la interfaz y el agente en ese repositorio. [ENTREGA.md](ENTREGA.md) documenta cómo identificar las versiones coordinadas de los componentes originales.

## Estructura lógica
```text
data/raw/public/
data/raw/custom/
data/processed/
notebooks/
src/nlp/
src/models/
artifacts/
tests/
clasificador-backend/api/
clasificador-frontend/
docs/
README.md
CONTRIBUCIONES.md
```
Los datos crudos, procesados y artefactos son locales y están excluidos de Git; el código y las instrucciones de generación sí se versionan.

## Experimentos
1. Separar datos de prueba antes de ajustar cualquier transformador.
2. Probar stemming frente a lematización manteniendo constante lo demás.
3. Comparar `ngram_range=(1,1)` frente a `(1,2)`.
4. Ajustar hiperparámetros en validación cruzada del entrenamiento (sin tocar prueba): `alpha` en Naive Bayes; `C` y `class_weight` en Regresión Logística; `k` y `weights` en KNN (coseno); barrido opcional de `min_df`/`max_df` (`--tfidf-grid`). La selección usa la regla de una desviación estándar. Detalle en [ANALISIS_ERRORES.md](ANALISIS_ERRORES.md).
5. Comparar Naive Bayes, Regresión Logística y KNN por F1-macro, métricas por clase, sensibilidad agrupada y costo.
6. Evaluar una sola vez la configuración elegida en prueba; registrar errores y reproducibilidad.

## API implementada

El backend (`clasificador-backend`) carga el pipeline de `MODEL_DIR` (por defecto `artifacts/comparison_customers_v5`, Regresión Logística híbrida) y verifica su huella SHA-256 en cada solicitud; si falta o cambió, responde 503. El [recorrido del agente](AGENTE_RECEPCION.md#diagrama-del-flujo-actual) muestra las aclaraciones, prioridades y revisión humana antes de registrar tickets desde `/asistente`; el flujo de `/soporte` descrito abajo corresponde al formulario directo.

- `GET /health`, `POST /public/tickets` (públicos).
- `POST /predict`, `GET /metrics`, `GET /metrics/models`, `GET /metrics/dataset`, `GET /metrics/test` (administrador).
- `/admin/*`: dashboard, áreas, empleados, tickets y notificaciones (administrador, token HMAC).

Flujo de un ticket:

1. El cliente envía su mensaje en `/soporte` y recibe solo «Su consulta será atendida» y un código.
2. El pipeline clasifica el mensaje.
3. Si hay un área activa, se crea una notificación para el área completa con el nombre del cliente y el mensaje.
4. Si no (saludo, sin términos conocidos, área inactiva o modelo no disponible), el ticket va a revisión manual.
5. El administrador asigna el ticket a un empleado del área y gestiona sus estados.

Persistencia: SQLite con el módulo estándar. Detalle en el README del backend.

Los mensajes sin solicitud suficiente no fuerzan una clasificación. Cualquier regla de rechazo o umbral (`UMBRAL_REVISION`) es provisional, porque las probabilidades no están calibradas.

## Dependencias
Python 3.12 + scikit-learn + herramientas NLP de español (NLTK/spaCy), FastAPI y React. Las versiones están fijadas en los archivos de dependencias de cada repositorio. Los costos medidos y las limitaciones de las métricas están en [COMPARACION_MODELOS.md](COMPARACION_MODELOS.md).
