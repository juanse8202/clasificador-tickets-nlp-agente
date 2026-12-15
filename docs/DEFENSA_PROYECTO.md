# Guion para exponer el proyecto

Versión actual: Regresión Logística v5 y asistente administrativo ReAct. Duración sugerida: 8 a 10 minutos más preguntas. Las diapositivas están en `PRESENTACION.html` y `PRESENTACION.pdf`.

## Apertura en 45 segundos

> Mi proyecto recibe solicitudes en español y ayuda a gestionar su atención. Primero, un agente conversa con el cliente y utiliza un clasificador entrenado para sugerir una de seis áreas. Si identifica una solicitud clara y la revisión de coherencia coincide, crea el ticket y notifica al área. Cuando falta información pregunta, y los casos que requieren intervención quedan para revisión humana. Como mejora, incorporé un asistente administrativo que consulta tickets y carga de trabajo. Usa ReAct para elegir herramientas a partir de sus resultados y prepara repartos que el administrador debe confirmar.

## Recorrido de las 12 diapositivas

| Diapositiva | Tiempo orientativo | Qué explicar |
|---|---:|---|
| 1. Proyecto | 30 s | Presentar el problema de recepción y gestión de tickets. |
| 2. Seis áreas | 30 s | Diferenciar al cliente del administrador y mostrar el alcance. |
| 3. Datos | 45 s | 15.560 originales y nueve correcciones auditadas. Los datos son mayormente sintéticos y las clases están desbalanceadas. |
| 4. Clasificador y LLM | 45 s | LR predice el área. Claude conversa, decide herramientas y revisa coherencia. FastAPI valida y escribe. |
| 5. Evolución | 45 s | NB v3 es histórico; v4 añadió palabras y caracteres; v5 aprendió de correcciones humanas. No prometer superioridad universal. |
| 6. Recepción | 45 s | Separar falta de detalles, varias incidencias y margen bajo. Mostrar cuándo se crea ticket y cuándo hay revisión. |
| 7. ReAct | 60 s | El modelo decide una herramienta, observa el resultado y elige el siguiente paso. La secuencia depende de la consulta. |
| 8. Reparto | 45 s | Menor cantidad de tickets abiertos, misma área, empleados activos, tickets nuevos sin revisión. Es una aproximación a la carga. |
| 9. Confirmación | 45 s | La propuesta no asigna. Confirmar verifica cambios y aplica el lote con auditoría, sin duplicarlo al reintentar. |
| 10. Demo | 2 min | Hacer los dos recorridos descritos abajo. |
| 11. Evidencia y límites | 45 s | 141 pruebas de software. Las métricas NLP son otra medida y todavía faltan evaluaciones independientes con clientes. |
| 12. Cierre | 30 s | Explicar el valor añadido y los próximos pasos. |

## Demostración recomendada

Antes de empezar, iniciar API y frontend siguiendo `PRUEBA_INTEGRAL.md`. Entrar al panel antes de compartir pantalla para no mostrar la contraseña. Usar datos ficticios y comprobar que el área elegida tiene tickets nuevos sin asignar.

1. En `/asistente`, enviar **mi pedido no llega**. Mostrar el área y el código de ticket; contrastarlo en Tickets y Notificaciones.
2. En una conversación nueva, enviar **tengo un problema con mi cuenta** y después **me cobraron dos veces la mensualidad**. Explicar que la segunda respuesta completa el contexto y corresponde a Finanzas. El LLM puede formular la aclaración de otra manera.
3. En **Asistente del equipo**, preguntar **¿Cuál es la carga de trabajo de Logística?**. Abrir las observaciones para enseñar los datos consultados.
4. Solicitar **Propón un reparto de los tickets nuevos de Logística**. Mostrar las herramientas, la tabla y la carga proyectada. Explicar que todavía no hay asignaciones.
5. Pulsar **Confirmar asignaciones**. Mostrar los tickets asignados y su bitácora. Si no hay tickets elegibles, explicar ese resultado y preparar antes otro ejemplo de entrega ficticio.

Como demostración alternativa de revisión humana: **me cobraron dos veces y mi pedido no llega** y después **las dos solicitudes son urgentes**. Revisar la cola antes de reiniciar la API, porque esa cola está en memoria. No hace falta mostrar todos los escenarios durante una exposición breve.

## Cómo explicar cada patrón

**Tool Use:** “El modelo pide una función permitida. Mi aplicación valida sus argumentos y la ejecuta. En recepción usa el clasificador; en administración consulta áreas, tickets y empleados”.

**ReAct:** “En administración, después de cada herramienta el modelo recibe la observación y decide qué hacer después. Para consultar carga suele usar dos herramientas; para preparar un reparto, cuatro. La aplicación limita las herramientas y el número de pasos”.

**Human in the Loop:** “En recepción, una persona revisa los casos que no pueden enrutarse con seguridad. En administración, toda asignación propuesta necesita confirmación humana”.

El cálculo del reparto es determinista. El LLM decide qué consultar y cuándo preparar la propuesta; no calcula libremente los empleados ni ejecuta SQL. El frontend React es la biblioteca de interfaz; **ReAct** es el patrón de decisión del agente.

## Preguntas que puede hacer el ingeniero

**¿Quién clasifica: Claude o Regresión Logística?**
Regresión Logística v5 produce el área y las probabilidades. Claude interpreta el contexto y revisa si la sugerencia es coherente. No reemplaza la etiqueta del pipeline.

**¿Por qué cambió Naive Bayes?**
NB fue la selección histórica v3 bajo una regla de sencillez. Las pruebas conversacionales revelaron problemas de vocabulario y contexto. v4 probó LR con TF-IDF de palabras y caracteres y v5 incorporó nueve correcciones auditadas, conservando las validaciones de desarrollo. El diagnóstico de 48 frases pasó de 40 aciertos en v4 a 39 en v5; corregir un caso no garantiza mejorar todos. Las versiones anteriores permiten reversión.

**¿Los ejemplos por área tienen la misma cantidad?**
No. LR usa `class_weight="balanced"` y se informa F1 macro. Esto compensa la contribución de las clases al ajuste, pero no crea datos nuevos ni garantiza probabilidades calibradas.

**¿Qué significa el margen de 0,10?**
Es la diferencia entre las dos probabilidades mayores del mismo mensaje. Si es menor, el agente permite hasta dos aclaraciones numéricas. Es una regla provisional distinta de preguntar cuál incidencia priorizar. La revisión semántica también puede fallar.

**¿Aprende cada vez que corrijo un ticket?**
La corrección queda auditada, pero el modelo en ejecución no cambia. Un proceso separado selecciona correcciones humanas utilizables, reentrena, valida y prepara otra versión. Después se debe elegir y cargar ese artefacto.

**¿Los empleados tienen cuentas?**
No. Son registros ficticios de demostración, como Andrés Mamani y Sofía Vargas. Solo inicia sesión el administrador. Las cuentas individuales con permisos por rol serían una ampliación.

**¿El reparto es óptimo?**
Equilibra cantidad de tickets abiertos y atiende primero los nuevos más antiguos. No considera dificultad, especialidad ni horarios. Por eso el administrador revisa la propuesta.

**¿Qué pasa si otro administrador modifica un ticket antes de confirmar?**
La API vuelve a verificar tickets, área y empleados con sus cargas. Si cambiaron, rechaza la propuesta y solicita otra. Si falla una actualización durante el lote, revierte las anteriores. Un reintento exitoso no duplica la operación.

**¿Qué demuestran las 141 pruebas?**
Comprueban comportamiento y reglas de software con escenarios controlados. No significan 141 predicciones correctas ni exactitud del 100 % con clientes. Además se verificaron consultas con el LLM real y la interfaz en una base temporal.

**¿Qué datos salen del equipo?**
Claude recibe el historial de recepción. En administración recibe la consulta y los metadatos observados, incluyendo nombres de empleados, códigos, estados y cargas; las herramientas excluyen textos de tickets, nombres de clientes y correos. SQLite y los artefactos permanecen locales; `.env` no se publica.

**¿Qué aporta la mejora?**
Antes el administrador consultaba pantallas y asignaba individualmente. Ahora puede consultar en lenguaje natural, contrastar los resultados y aprobar un reparto de hasta 20 tickets con validación y auditoría.

## Cierre sugerido

> La mejora extiende el proyecto desde la recepción hasta la gestión del trabajo. El clasificador propone el área, el agente consulta herramientas reales y la aplicación controla las operaciones. La persona conserva la decisión sobre las asignaciones. Los siguientes pasos serían medir resultados con consultas independientes y añadir cuentas de empleados con permisos.

Evitar afirmar que el agente resuelve incidencias, tiene exactitud universal, cuenta con empleados reales, aprende automáticamente de cada conversación o ha sido aprobado por el docente si no existe esa evidencia.
