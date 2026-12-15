# Informe técnico del sistema de tickets con agentes

## Versión y alcance

La entrega integra NLP, FastAPI, React y SQLite en el repositorio individual `juanse8202/clasificador-tickets-nlp-agente`. El clasificador activo es Regresión Logística v5. Hay dos asistentes: recepción de solicitudes de clientes y gestión administrativa con ReAct. El sistema es una simulación académica; recibe y organiza solicitudes, sin resolver la incidencia ni ejecutar pagos o reembolsos.

Las seis áreas son Soporte TI, Finanzas, Ventas, Marketing, Atención al Cliente y Logística. Solo el administrador inicia sesión. Los empleados son registros ficticios asignables, sin cuentas individuales. La procedencia de los componentes compartidos y los aportes históricos se conservan en [COMPONENTES_BASE.md](COMPONENTES_BASE.md) y [CONTRIBUCIONES.md](../CONTRIBUCIONES.md).

## Datos y separación de evaluaciones

SID aporta datos en español y su mapeo a las seis áreas. `data/sid_source.json` fija la revisión y las huellas de origen. El conjunto base incorpora borradores revisados con procedencia `borrador_ia`; no se presentan como mensajes humanos reales. v5 añade nueve correcciones humanas auditadas de tickets del asistente: seis de Soporte TI, dos de Logística y una de Finanzas.

| Conjunto | Registros | Interpretación actual |
|---|---:|---|
| Entrenamiento base | 15.560 | Corpus original para v3 y v4. |
| Entrenamiento v5 | 15.569 | Base más nueve correcciones humanas. |
| Validación | 194 | Desarrollo reutilizado para selección y promoción. |
| Validación adicional | 448 | Desarrollo reutilizado. |
| Simulado | 24 | Diagnóstico ya inspeccionado, no evaluación independiente. |
| Test reservado | 707 | Evaluado históricamente para v3; no evaluado para v4/v5. |

Las clases están desbalanceadas. F1 macro da el mismo peso a cada clase al evaluar; `class_weight="balanced"` pondera las clases durante el ajuste de LR. Esto no equivale a que las clases tengan igual cantidad de ejemplos. Los filtros de similitud reducen solapamientos conocidos, pero no detectan todas las paráfrasis. La documentación de v5 describe cómo se excluyen correcciones cercanas a las validaciones y al conjunto simulado.

## Pipeline activo

El pipeline serializado contiene normalización, tokenización española con conservación de negaciones, stemming y TF-IDF híbrido: palabras con unigramas y bigramas, más fragmentos de 3 a 5 caracteres dentro de las palabras, con peso relativo 0,5. La Regresión Logística utiliza `C=30` y `class_weight="balanced"`. El vocabulario combinado tiene 63.367 características. Los transformadores se ajustan solo sobre entrenamiento.

La API carga el pipeline completo y verifica su huella SHA-256. Las trazas del laboratorio proceden del mismo transformador usado al predecir; el backend no implementa otro preprocesamiento. Si no hay palabras o raíces reconocidas, los fragmentos de caracteres por sí solos no fuerzan una clasificación.

## Evolución y resultados

La comparación histórica v3 exploró NB, LR y KNN bajo una regla de una desviación estándar que seleccionó NB por sencillez. Sus resultados están en [COMPARACION_MODELOS.md](COMPARACION_MODELOS.md). Las pruebas del agente mostraron errores de vocabulario y contexto, por lo que se desarrolló LR híbrida v4. v5 conserva esa configuración y añade correcciones explícitas, sin usar predicciones automáticas como etiquetas.

| Medida | LR v5 | Límite de interpretación |
|---|---:|---|
| F1 macro CV de diagnóstico, 3 folds | 0,995655 ± 0,000645 | Corpus mayormente sintético. |
| F1 macro validación, 194 mensajes | 0,995283 | Validación reutilizada de desarrollo. |
| F1 macro validación adicional, 448 mensajes | 1,000000 | No demuestra exactitud universal. |
| Diagnóstico simulado | 18/24 | Igual que v4. |
| Diagnóstico exploratorio | 39/48 | v4 obtuvo 40/48; hay una regresión documentada. |
| Test de v5 | No ejecutado | No atribuir a v5 las cifras históricas de v3. |

Fuente: `artifacts/comparison_customers_v5/report.json` y los diagnósticos descritos en [MEJORA_FEEDBACK_V5.md](MEJORA_FEEDBACK_V5.md). El caso del cobro mensual incorporado al entrenamiento comprueba aprendizaje de ese ejemplo; no es una prueba independiente de generalización. Se conservan v3 y v4 para comparación y reversión.

## Agente de recepción

![Recorrido de recepción](diagrama_recorrido_agente.png)

Claude evalúa el historial, alcance, necesidad de persona, múltiples incidencias y suficiencia de la solicitud. La aplicación valida la ruta e invoca el clasificador como herramienta. Los detalles se agregan al contexto; si el cliente elige una incidencia prioritaria se clasifica esa selección, conservando la conversación completa en el ticket.

La incertidumbre numérica se separa de las incidencias múltiples. Un margen `p1 - p2 < 0,10` permite hasta dos aclaraciones; no implica que haya varias incidencias. Si el resultado supera ese margen, una revisión semántica verifica la coherencia del área sin sustituir la etiqueta de LR. Los casos claros crean ticket y notificación interna; los desacuerdos, la prioridad sin resolver, las peticiones humanas, el riesgo y los fallos pueden derivar a revisión humana. Una consulta ajena al servicio termina fuera de alcance.

La política no garantiza detectar todo error: las probabilidades no están calibradas y el LLM también puede equivocarse. Detalle en [AGENTE_RECEPCION.md](AGENTE_RECEPCION.md).

Las revisiones pendientes se conservan en SQLite, separadas de las conversaciones activas en memoria. Sobreviven al reinicio y se consultan con paginación. La decisión humana y el ticket se guardan en una transacción; repetir o concurrir sobre una revisión ya resuelta no duplica tickets. Se recuperaron los 93 casos exportados de la prueba real. Notificaciones y Tickets también permiten recorrer todos sus registros con controles arriba y abajo. Ver [pruebas y recuperación](PRUEBAS_CARGA.md).

## Asistente administrativo ReAct

![Flujo administrativo con ReAct](diagrama_asistente_administrativo.png)

El administrador consulta tickets, carga de empleados y propuestas de asignación en `/admin/asistente`. El LLM elige una herramienta permitida, observa su resultado y decide la siguiente acción. Una consulta de carga suele utilizar dos herramientas; un reparto, cuatro. Esta selección dependiente de observaciones implementa ReAct. Tool Use proporciona las funciones y Human in the Loop reserva la confirmación a una persona.

Las herramientas son `list_areas`, `list_tickets`, `employee_workload` y `propose_assignments`. Todas las rutas están autenticadas. Los argumentos se validan con esquemas y se comprueba que el agente haya consultado el área, sus tickets y cargas antes de proponer. El LLM no dispone de SQL ni una herramienta de escritura sobre tickets.

El reparto considera hasta 20 tickets nuevos sin empleado y sin revisión, ordenados por antigüedad. Selecciona empleados activos de la misma área con menor cantidad de tickets abiertos y actualiza la carga proyectada tras cada asignación; desempata por ID. La métrica no mide esfuerzo, habilidades ni horarios.

La propuesta se guarda en SQLite y vence a los 15 minutos. El administrador confirma o cancela en el panel. Antes de confirmar, la API verifica nuevamente tickets, área, empleados y cargas. Una transacción `BEGIN IMMEDIATE` aplica el lote y la auditoría juntos; un fallo revierte el lote. Repetir una confirmación exitosa no duplica eventos. Los tickets confirmados quedan asignados y registran el evento `asignacion_asistente`.

Detalle de rutas, restricciones y demostración en [ASISTENTE_ADMINISTRATIVO.md](ASISTENTE_ADMINISTRATIVO.md).

## Persistencia y privacidad

SQLite conserva tickets, empleados, áreas, notificaciones, bitácoras, revisiones de recepción y propuestas administrativas. Las conversaciones activas están en memoria, expiran por inactividad y se pierden al reiniciar. Las revisiones pendientes persisten hasta su resolución; las propuestas administrativas sobreviven al reinicio hasta su vencimiento.

Claude recibe el historial de recepción. En administración recibe la consulta y metadatos de herramientas: nombres de empleados y áreas, códigos, estados, fechas y cargas. Estas herramientas excluyen texto de tickets, nombres y correos de clientes. Los datos originales de entrenamiento, bases de trabajo, claves de API y firma y temporales se excluyen de Git. Por autorización del autor se publica una copia de la base de demostración y la contraseña administrativa pública `12345678`; la [guía de instalación](../demo/README.md) permite reproducir esos ejemplos en una copia local sin incluir la clave de Anthropic. Los pipelines v3/v4/v5 y sus informes agregados también se publican para cargar y revisar el proyecto.

## Verificación y límites

La suite completa registró 170 pruebas aprobadas y el frontend compiló correctamente. Las pruebas cubren autenticación, restricciones de herramientas, reparto, ausencia de asignaciones antes de confirmar, datos desactualizados, cancelación, idempotencia, rollback, persistencia de revisiones y paginación. Esto verifica comportamiento de software, no exactitud del 100 % del clasificador.

En una base temporal, el LLM real realizó consultas de tickets y carga, preparó una propuesta y se verificaron cuatro asignaciones confirmadas. La revisión visual en Edge comprobó Enter, propuesta y confirmación de cinco tickets ficticios, visibles como asignados. No se modificaron tickets reales en estas pruebas.

Los límites incluyen corpus mayormente sintético, generalización incompleta, dependencia del proveedor LLM, probabilidades no calibradas, sesiones en memoria y un único rol administrador. El chat administrativo admite seis herramientas por turno; las propuestas no sustituyen la revisión de una persona.

## Reproducción y presentación

Un único clon del [repositorio individual](https://github.com/juanse8202/clasificador-tickets-nlp-agente) incluye backend y frontend. Seguir [PRUEBA_INTEGRAL.md](PRUEBA_INTEGRAL.md) para iniciar y ensayar. [ENTREGA.md](ENTREGA.md) identifica los materiales vigentes y separa los antecedentes. Las diapositivas están en [HTML](PRESENTACION.html) y [PDF](PRESENTACION.pdf); [DEFENSA_PROYECTO.md](DEFENSA_PROYECTO.md) contiene el guion y las preguntas esperadas.

## Asistencia de IA y autoría

Codex asistió en revisión, implementación, pruebas y documentación. Las cifras proceden de artefactos y ejecuciones, con sus límites declarados. El historial conserva la autoría de las contribuciones previas; integrar un componente no atribuye su código a otra persona. El expositor debe poder explicar las decisiones y modificar el sistema. No se afirma aprobación o revisión docente sin evidencia.
