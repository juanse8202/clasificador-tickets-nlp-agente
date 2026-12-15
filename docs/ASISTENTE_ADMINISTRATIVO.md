# Asistente administrativo: ReAct con confirmación humana

El panel incorpora **Asistente del equipo** en `/admin/asistente`. Complementa al agente de recepción: consulta los tickets existentes, revisa la carga del equipo y prepara repartos. No modifica el clasificador ni reentrena modelos.

## Demostración

1. Reiniciar el backend con el comando habitual para registrar las rutas nuevas y crear la tabla de propuestas. No se borran los tickets existentes. Si Vite ya está iniciado, recargar la página.
2. Iniciar sesión como administrador y abrir **Asistente del equipo**.
3. Escribir «Muéstrame los tickets abiertos sin asignar de Logística».
4. Escribir «¿Cuál es la carga de trabajo de Logística?».
5. Escribir «Propón un reparto de los tickets nuevos de Logística».
6. Abrir las secciones de herramientas para mostrar las consultas reales. Revisar la tabla de asignaciones y la carga antes/después.
7. Pulsar **Confirmar asignaciones** o **Cancelar**. Escribir «confirma» en el chat no ejecuta cambios: la confirmación ocurre en el control dedicado.
8. Revisar **Tickets**: los casos confirmados quedan asignados. En su bitácora aparecen la asignación habitual y el evento `asignacion_asistente`, con el ID de la propuesta y la confirmación administrativa.

El ejemplo requiere tickets nuevos sin empleado en esa área. Si no existen, se informa sin crear tickets ficticios. También se pueden consultar otras áreas registradas.

## Patrón implementado

![Flujo administrativo con ReAct y confirmación humana](diagrama_asistente_administrativo.png)

El diagrama se regenera junto con recepción usando `powershell -NoProfile -ExecutionPolicy Bypass -File docs/generar_diagrama.ps1` desde la raíz.

El LLM selecciona una acción permitida, el backend ejecuta su herramienta y devuelve una observación. Con ese resultado el LLM elige el siguiente paso. Una consulta de carga puede terminar después de dos herramientas; una propuesta suele necesitar cuatro. No es una secuencia de consultas ejecutada siempre por código. El cálculo del reparto y su aplicación sí son deterministas.

```mermaid
flowchart TD
    A[Administrador autenticado] --> B[Consulta en lenguaje natural]
    B --> C[LLM elige siguiente acción]
    C -->|Consultar| D[Validar y ejecutar herramienta permitida]
    D --> E[Observar resultado real]
    E --> C
    C -->|Terminar| F[Respuesta y consultas visibles]
    D -->|Preparar reparto| G[Propuesta persistida: ningún ticket cambia]
    G --> H{Decisión del administrador}
    H -->|Cancelar| I[Descartar propuesta]
    H -->|Confirmar| J[Verificar vigencia y datos actuales]
    J -->|Datos cambiaron o expiró| K[Solicitar nueva propuesta]
    J -->|Datos vigentes| L[Asignar todo el lote y guardar auditoría]
```

Los patrones demostrables son **ReAct**, **Tool Use** y **Human in the Loop**. La interfaz muestra acciones y observaciones; no expone una cadena privada de razonamiento. Se reutiliza el adaptador HTTP de Anthropic del proyecto, sin añadir un framework agéntico.

## Herramientas y reparto

| Herramienta | Resultado |
|---|---|
| `list_areas` | Áreas e IDs reales, incluyendo si están activas. |
| `list_tickets` | Códigos, estados, áreas y empleados; hasta 50 filas, con total y aviso de límite. |
| `employee_workload` | Cantidad de tickets abiertos por empleado del área e indicador de actividad. |
| `propose_assignments` | Hasta 20 asignaciones propuestas con carga actual y proyectada. |

Antes de proponer, el agente debe haber observado las áreas, los tickets y la carga del área en el turno actual. La aplicación valida estos requisitos y los argumentos; no dependen solo del prompt.

Solo se consideran tickets en estado `nuevo`, sin empleado y sin revisión pendiente, de un área activa. Se procesan del más antiguo al más reciente; se selecciona al empleado activo de esa misma área con menos tickets abiertos, actualizando la carga proyectada después de cada asignación. Los empates se resuelven por ID de empleado. Abiertos significa `nuevo`, `revision_manual`, `asignado` o `en_progreso`.

La métrica no considera dificultad, duración estimada, habilidades ni horarios. No significa que el reparto sea óptimo en términos de esfuerzo ni que todos los empleados estén disponibles. La persona revisa la propuesta antes de confirmarla.

## Persistencia y controles

- Todas las rutas requieren el token administrativo existente. El sistema académico sigue teniendo un único rol administrador.
- El LLM no dispone de SQL, código ejecutable ni una herramienta para confirmar asignaciones. La API de resolución acepta únicamente el ID de una propuesta ya guardada y `confirm` o `cancel`; no acepta asignaciones enviadas por el navegador.
- Las propuestas se guardan en SQLite y vencen a los 15 minutos. Las pendientes se recuperan al recargar la pantalla y sobreviven al reinicio de la API. El historial conversacional permanece en memoria, expira por inactividad a los 30 minutos y se pierde al reiniciar. Hay un máximo de 100 conversaciones por proceso.
- Antes de confirmar se verifica la selección de tickets, su última actualización, el área y los empleados activos y sus cargas. Una propuesta desactualizada deja de aparecer como pendiente y requiere un nuevo cálculo.
- `BEGIN IMMEDIATE` protege la comprobación y aplicación. El lote y su auditoría se confirman juntos; un fallo revierte todo. Repetir una confirmación exitosa no duplica eventos ni asignaciones.
- Hay un máximo de seis herramientas por turno y siete decisiones del LLM, con tiempo de espera de 30 segundos por petición. El chat limita diez mensajes por minuto por navegador y tiene un techo adicional por IP; puede tardar más que recepción al necesitar varias llamadas. Estos límites no eliminan los tickets almacenados.
- Las respuestas del LLM pueden contener errores o necesitar reformulación. Las tablas y observaciones permiten contrastarlas. Las propuestas no se aplican automáticamente.

## Datos enviados al proveedor

Usa `ANTHROPIC_API_KEY` y `AGENT_MODEL` ya configurados. Los mensajes administrativos, nombres de áreas y empleados, códigos, estados, fechas y cargas consultadas se envían a Anthropic durante el bucle. Las herramientas excluyen mensajes originales de tickets, nombres de clientes y correos. Los resultados del turno no se escriben en archivos de trazas; las propuestas y los eventos de asignación sí persisten localmente. Usar información ficticia para la demostración académica.

## Archivos y rutas

- `src/agent/admin.py`: decisiones del LLM.
- `clasificador-backend/api/routers/admin_assistant.py`: bucle ReAct, sesiones y API autenticada.
- `clasificador-backend/api/services/admin_assistant.py`: consultas, reparto y confirmación transaccional.
- `clasificador-frontend/src/pages/admin/Assistant.jsx`: chat, observaciones y propuestas.
- `POST /admin/assistant/chat`, `GET /admin/assistant/proposals`, `POST /admin/assistant/proposals/{id}/resolve`.

## Validación realizada

En la implementación inicial se aprobaron 141 pruebas automatizadas (15 nuevas), se compiló el frontend y se probaron tres consultas con el LLM real en una base temporal: consulta de tickets, consulta de carga y propuesta seguida de confirmación de cuatro asignaciones. En Edge se comprobó también el envío con Enter, la propuesta de cinco tickets ficticios y su confirmación; los cinco aparecieron asignados en la bandeja. Estas comprobaciones son antecedentes y no validan cambios posteriores del protocolo.

### Respuestas estructuradas del administrador

El intercambio administrativo utiliza `output_config.format` con un esquema JSON para restringir los nombres y tipos de campos de la decisión, conforme a la [documentación de Anthropic](https://platform.claude.com/docs/en/build-with-claude/structured-outputs). Ya no depende únicamente de pedir JSON en el prompt. El backend sigue comprobando la acción, los argumentos, las consultas previas y la confirmación humana. Las cotas numéricas y los requisitos del negocio se validan localmente.

Se rechazan respuestas truncadas o rechazadas por el proveedor, aunque contengan un fragmento JSON válido. Los registros de diagnóstico distinguen `invalid_json`, `truncated_response`, `refused_response` y pasos inválidos; no guardan mensajes ni respuestas privadas. Los errores HTTP, de autenticación y de espera se informan por separado.

Las pruebas locales simulan el protocolo HTTP y recorren consulta y propuesta sin asignar tickets. El cambio de formato no modifica el entrenamiento ni las reglas del clasificador. La comprobación de este cambio con Anthropic real sigue pendiente; no se ejecutó una nueva prueba de pago ni se enviaron datos locales durante este diagnóstico.

```powershell
$env:PYTHONPATH = ".;clasificador-backend"
.\.venv312\Scripts\python.exe -m pytest tests clasificador-backend/tests -q
npm.cmd --prefix clasificador-frontend run build
```
