# Pruebas de concurrencia del agente

Ejecutadas el 14 de diciembre de 2026 en el equipo local: Windows 11, Python 3.12.10, 16 procesadores lógicos y un proceso Uvicorn. Evidencia inicial: [PRUEBAS_CARGA.json](PRUEBAS_CARGA.json). La corrección y su verificación se describen más abajo. Script reproducible: [tests/load_agent.py](../tests/load_agent.py).

## Condiciones

Servidor HTTP temporal en loopback y puerto libre, SQLite independiente, clasificador LR v5 real y sesiones reales de la aplicación. Se simuló el LLM con 150 ms de espera por llamada: decisión y revisión en recepción; consulta de áreas y respuesta en administración. La revisión semántica simulada siempre acepta: esta prueba mide concurrencia, no calidad del LLM ni exactitud del clasificador.

No hubo llamadas a Anthropic ni cambios en la base de tickets habitual. El proceso temporal terminó al finalizar. En las ráfagas se desactivó exclusivamente el limitador por IP del servidor de prueba; las políticas originales se verificaron por separado. El servidor habitual no recibió cambios de configuración.

## Resultados de las ráfagas

| Solicitudes concurrentes | Operaciones de recepción | Recepción p95 | Operaciones administrativas | Administración p95 |
|---:|---:|---:|---:|---:|
| 1 | 20/20 | 0,389 s | 20/20 | 0,318 s |
| 5 | 20/20 | 0,432 s | 20/20 | 0,346 s |
| 10 | 20/20 | 0,524 s | 20/20 | 0,375 s |
| 20 | 40/40 | 0,756 s | 40/40 | 0,520 s |
| 40 | 80/80 | 1,676 s | 80/80 | 0,777 s |
| 80 | 80/80 | 2,057 s | 80/80 | 1,586 s |

Las 520 operaciones de estas ráfagas terminaron correctamente: cada recepción creó un ticket y cada consulta administrativa devolvió `error=false`; todas respondieron HTTP 200. p95 resume el extremo lento de los tiempos registrados. Se cronometra desde que la solicitud obtiene un cupo del generador hasta recibir la respuesta, incluyendo red local y espera del servidor; excluye la espera previa en el semáforo del generador.

Son muestras breves, con calentamiento del pipeline, una ejecución por nivel y ambos módulos probados por separado. No son una prueba de resistencia prolongada, de carga mixta, de fallos del proveedor ni de la confirmación de asignaciones. La consulta administrativa probada ejecuta `list_areas`; una consulta de carga o reparto puede necesitar más llamadas y tardar más. No se midió consumo máximo de memoria o CPU ni varios procesos.

## Historial y límites

- 40 conversaciones independientes de dos turnos, con hasta 20 en curso: 40 sesiones distintas y 40 tickets conservaron su referencia y mensaje correspondientes, sin referencias de otras conversaciones.
- Política inicial de recepción: cinco mensajes desde una IP respondieron 200 y el sexto respondió 429.
- Política inicial de administración: diez mensajes desde una IP respondieron 200 y el undécimo respondió 429.
- Se abrieron 500 sesiones de recepción secuencialmente. Al intentar continuar la más antigua, respondió 404 y quedaron 499 sesiones. **Fallo inicial reproducido y corregido:** `_cleanup_sessions()` eliminaba la más antigua cuando había exactamente 500, incluso antes de buscar una sesión existente.

En la carga inicial no se evaluaron peticiones simultáneas sobre una misma sesión; la regresión de la corrección sí comprueba ese caso. Las sesiones siguen en memoria del proceso y no sobreviven a su reinicio.

## Conclusión para la exposición

> En pruebas locales con el LLM simulado, el backend completó ráfagas de hasta 80 solicitudes concurrentes por módulo sin errores. También comprobé que 40 conversaciones conservaron sus historiales independientes. Esto no garantiza 80 usuarios con el proveedor real: falta medir su latencia, cuotas y carga sostenida. La prueba permitió detectar y corregir una eliminación prematura de sesiones.

## Corrección de sesiones y límites

La limpieza por antigüedad ya no elimina sesiones por el mero hecho de alcanzar 500. Cada nueva conversación reserva su cupo bajo bloqueo antes de procesar el mensaje. Si falta espacio, solo se recicla una conversación completada y sin petición en curso. Si todas están activas o pendientes de revisión, se responde 429 a la nueva solicitud sin borrar las existentes. Sigue vigente la expiración por 30 minutos de inactividad; una petición en curso está protegida de esa limpieza.

Dos mensajes en curso para la misma sesión no se procesan simultáneamente: el segundo recibe 409. Continuar una sesión terminada también devuelve 409 en lugar de un error interno. El bloqueo por sesión se libera incluso si falla el procesamiento. No se mantiene un bloqueo global durante la llamada al LLM.

Los chats ahora usan una cookie anónima firmada `ticket_browser`, HttpOnly, SameSite=Lax y Secure cuando se accede mediante HTTPS. El frontend actual utiliza el proxy `/api` del mismo origen y el navegador conserva esta cookie automáticamente. Se permiten cinco mensajes por minuto por navegador en recepción y diez en administración. La cookie no inicia sesión ni reemplaza el token administrativo. Varias pestañas del mismo navegador comparten el límite.

Además hay un techo de 120 intentos por minuto por IP en cada módulo, configurable con `CHAT_IP_LIMIT_PER_MINUTE`. Cambiar o borrar cookies no evita ese techo. La identidad anónima ayuda a repartir el límite entre navegadores, pero no identifica personas y no constituye una cuota de usuarios. El servicio no interpreta directamente `X-Forwarded-For`: al desplegar debe configurarse Uvicorn para confiar exclusivamente en el proxy autorizado. Si el proxy concentra todas las conexiones en una IP, ese techo sigue siendo compartido; debe dimensionarse según el despliegue.

Se agregaron ocho regresiones automatizadas sobre capacidad, caducidad, concurrencia, respuestas 409 y reparto de límites. La suite completa aprobó **149 pruebas**. El clasificador, el artefacto v5 y las reglas de decisión del agente no se modificaron.

La [repetición HTTP después de corregir](PRUEBAS_CARGA_CORREGIDO.json) completó nuevamente las 520 operaciones y las 40 conversaciones con sus historiales correctos. Con 80 solicitudes concurrentes por módulo, p95 fue 1,776 s en recepción y 1,625 s en administración. Esta variación entre ejecuciones no demuestra por sí sola una mejora de rendimiento.

Con 500 sesiones activas, continuar la más antigua respondió **200** y se conservaron **500** sesiones. La nueva conversación número 501 respondió **429**, sin expulsar una existente. Las pruebas normales de límites siguieron rechazando el sexto mensaje de recepción y el undécimo administrativo para un mismo navegador. Para activar la corrección en un servidor iniciado sin `--reload`, basta con reiniciar el backend; no es necesario reiniciar el frontend ni reentrenar.

## Repetir

Desde la raíz del repositorio, con las dependencias del backend instaladas y el artefacto v5 disponible:

```powershell
.\.venv312\Scripts\python.exe tests/load_agent.py
```

El script crea la base, el registro del servidor y el informe JSON en `artifacts/agent/load-FECHA-HORA/`, sin reemplazar informes anteriores. Los controles `/__load/*` solamente existen dentro de este ejecutable de prueba y no se agregan a la aplicación normal.

## Medición con Anthropic real

La captura de la consola mostraba USD 4,45 de saldo y USD 0,56 de gasto mensual. Son datos de facturación de ese momento, no una medición de concurrencia. Los porcentajes de uso tampoco indican cuántos usuarios soporta el sistema. Anthropic distingue solicitudes por minuto y tokens de entrada/salida por minuto; consultar [sus límites oficiales](https://platform.claude.com/docs/en/api/rate-limits) y la sección **Límites de tasa** de la cuenta.

Se agregó [tests/load_anthropic.py](../tests/load_anthropic.py). Reutiliza el servidor temporal del ensayo y selecciona los adaptadores originales cuando el proveedor es `anthropic`. No modifica `llm.py`, `reception.py`, los prompts, el modelo ni la base habitual. No hace falta reiniciar el servidor normal para usarlo.

Sin opciones, solo muestra el plan y termina, sin iniciar servidor ni llamar al proveedor:

```powershell
.\.venv312\Scripts\python.exe tests/load_anthropic.py
```

Para **ejecutar y consumir crédito real**, con la clave ya configurada en `clasificador-backend/.env`:

```powershell
.\.venv312\Scripts\python.exe tests/load_anthropic.py --execute
```

El piloto predeterminado hace tres rondas con un cliente y tres con dos clientes: nueve consultas de recepción, hasta dos llamadas al LLM por consulta, con techo global de 20 intentos al proveedor. Prueba casos claros de las seis áreas y comprueba ticket y área esperada. Una petición de aclaración cuenta como operación no completada en este escenario y detiene la progresión; no se confunde con un fallo HTTP. No es una evaluación representativa de exactitud ni de conversaciones largas.

`--max-calls` limita intentos, **no establece un presupuesto exacto en dólares**. El importe depende del modelo y sus tokens. Las solicitudes que ya están en curso terminan aunque otra falle, pero todas pasan por el contador protegido contra concurrencia. No hay reintentos automáticos en el medidor. No se incluye un calentamiento con LLM: el primer tiempo puede incluir la carga inicial del pipeline.

El informe registra tiempos por consulta, p95 por nivel, operaciones completadas, estados HTTP del backend y del proveedor, tokens y cabeceras de límites de tasa disponibles. No registra la clave ni el contenido de las respuestas del proveedor. Un error del proveedor convertido en `handoff` HTTP 200 sigue quedando identificado en las métricas. Se detiene al agotar el cupo para la siguiente ronda, ante fallo del proveedor/aplicación o si supera el objetivo p95, de diez segundos por defecto.

Ejemplo de plan ampliado; sin `--execute` no consume crédito:

```powershell
.\.venv312\Scripts\python.exe tests/load_anthropic.py --levels 1,2,5 --rounds 3 --max-calls 50
```

Para el asistente administrativo se usa `--module admin`, que consulta carga de Ventas sin confirmar asignaciones. Puede utilizar hasta siete llamadas al proveedor por consulta, por lo que el piloto reserva ese cupo antes de admitir una ronda. Debe ampliarse `--max-calls` conscientemente para completar más rondas.

Los resultados quedan en `artifacts/agent/provider-FECHA-HORA-ID/report.json`, junto al log y SQLite temporales; el subproceso termina al finalizar. Los limitadores locales se omiten solamente en este servidor para separar capacidad del proveedor y política de uso del sitio.

**Validación de la adaptación:** ocho pruebas sin red verifican el plan sin gasto, el techo concurrente, registro de 429/timeouts y rechazo de planes inválidos. La suite completa aprobó 157 pruebas. Una ejecución HTTP con `--provider mock --execute --levels 1,2 --rounds 1 --pause 0` completó las tres consultas. No se ejecutó Anthropic real durante esta adaptación.

Este piloto es una comprobación inicial. Para declarar una capacidad sostenida hacen falta más rondas durante varios minutos, escenarios de varios turnos y carga mixta, repeticiones y un presupuesto acorde. La opción `--pause` controla los segundos entre rondas. Un éxito aislado con dos clientes no demuestra que puedan mantenerse indefinidamente ni que ese sea el máximo.

## Prueba real distribuida entre áreas

Se preparó [tests/demo_load.py](../tests/demo_load.py) para 500 consultas totales repartidas en seis áreas: Soporte TI y Finanzas reciben 84 cada una; Logística, Ventas, Marketing y Atención al Cliente reciben 83 cada una. Son 30 mensajes sintéticos que se repiten; no constituyen una evaluación independiente de exactitud ni se utilizan para reentrenar.

La concurrencia objetivo crece por etapas: 1, 2, 5, 10, 20, 40 y 80 solicitudes HTTP. Cada solicitud inicia una conversación independiente. Si las cabeceras de Anthropic indican cuota insuficiente, el generador reduce el grupo o espera antes del siguiente. La espera preventiva entre grupos no entra en la latencia de las solicitudes; la cola interna del backend sí entra. El mayor grupo probado no constituye un máximo universal de usuarios ni garantiza ese nivel de forma sostenida.

Este ejecutable requiere una base local llamada `tickets_demo_*`, hace un respaldo previo en el directorio de la ejecución y conserva los tickets creados sin asignarlos. El backend del panel utiliza esa misma base de demostración; la base original de 50 tickets y su respaldo permanecen separados. El proceso temporal se cierra al terminar. Los casos de revisión humana se exportan a `pending_reviews.json`; las sesiones en memoria de ese proceso no se incorporan automáticamente a las revisiones del servidor habitual ni sobreviven a su cierre.

La instrumentación usa los adaptadores originales y contabiliza llamadas, tokens, cabeceras de cuota y costo estimado. Se fijó un máximo preventivo de USD 3,50 para Haiku 4.5 a tarifas estándar de USD 1/5 por millón de tokens de entrada/salida. Antes de admitir cada llamada reserva una cantidad conservadora usando el tamaño de entrada en bytes, un margen adicional y la salida máxima. Al terminar ajusta según `usage`; si no puede verificar consumo retiene la reserva. Este control solo cubre este proceso de prueba, no otras llamadas simultáneas de la cuenta ni impuestos o ajustes de facturación.

No hay reintentos automáticos: un error del proveedor, fallo técnico o rechazo del presupuesto detiene los siguientes grupos. Los tickets o revisiones ya producidos se conservan. Una revisión humana por discrepancia semántica se registra como tal y no se fuerza a convertirse en un ticket con la etiqueta esperada. Para evaluar capacidad técnica hay que distinguir esas decisiones válidas de los fallos del servicio.

### Resultado real del 14 de diciembre de 2026

**Se enviaron las 500 consultas a recepción con Anthropic real, Haiku 4.5. El mayor nivel probado sin errores técnicos fue de 20 solicitudes simultáneas.** Evidencia agregada: [PRUEBA_REAL_ANTHROPIC.json](PRUEBA_REAL_ANTHROPIC.json).

| Concurrencia HTTP | Consultas medidas | p95 | Errores técnicos |
|---:|---:|---:|---:|
| 1 | 7 | 4,411 s | 0 |
| 2 | 12 | 4,924 s | 0 |
| 5 | 30 | 4,161 s | 0 |
| 10 | 60 | 4,530 s | 0 |
| 11, grupo final parcial | 11 | 4,564 s | 0 |
| **20** | **340 en 17 grupos** | **9,330 s** | **0** |
| 40 | 40 | 6,964 s | 12 |

El nivel de 20 cumplió el objetivo de p95 menor de diez segundos y menos de 1 % de fallos técnicos en este ensayo. Su respuesta más lenta fue de 10,581 segundos. El p95 conjunto no garantiza que cada grupo individual o cada solicitud cumpla el objetivo.

Al subir a 40, doce respuestas del proveedor fueron HTTP 429: el mensaje registrado indica que se excedió el límite de solicitudes concurrentes de la organización, compartido entre modelos. No indica un máximo numérico exacto. El p95 de 40 no demuestra mejor rendimiento: incluye consultas que fallaron pronto. No hubo errores de SQLite registrados.

El generador se detuvo con 248 consultas enviadas. Se reanudó con las 252 restantes y un máximo de 20 concurrentes, sin reintentar las doce que fallaron ni repetir sus identificadores. No hubo nuevos fallos técnicos. El presupuesto restante se redujo para respetar el techo conjunto de USD 3,50. Las 500 consultas son el total acumulado, no 500 usuarios enviando a la vez.

La API respondió HTTP 200 a las 500 solicitudes, pero doce contenían una derivación por fallo técnico del proveedor. **HTTP 200 por sí solo no demuestra una ejecución exitosa del LLM.** Se registraron 988 intentos a Anthropic: 976 respuestas 200 y doce 429.

### Consultas por área y tickets conservados

| Área esperada | Consultas enviadas | Tickets nuevos creados |
|---|---:|---:|
| Soporte TI | 84 | 80 |
| Finanzas | 84 | 83 |
| Logística | 83 | 81 |
| Ventas | 83 | 64 |
| Marketing | 83 | 33 |
| Atención al Cliente | 83 | 66 |
| **Total** | **500** | **407** |

Los 407 tickets se verificaron en la base de demostración: todos están en estado `nuevo`, sin empleado asignado. La integridad SQLite y sus claves foráneas fueron correctas. Los 50 tickets originales siguen en la base anterior. Al actualizar el panel conectado a la demo deben aparecer estos 407 tickets, disponibles para demostrar el reparto administrativo.

Las otras 93 solicitudes terminaron en revisión: 81 por discrepancia semántica y doce por el fallo del proveedor. No se corrigió automáticamente el área ni se fabricó un ticket para completar la cantidad. No hubo etiquetas automáticas distintas de las esperadas entre los 407 tickets de estos ejemplos, pero repetir 30 mensajes no permite afirmar exactitud general.

Las derivaciones semánticas incluyen solicitudes aparentemente claras de cupones, fidelización, publicidad, cotizaciones y quejas. Requieren analizar conjuntamente la predicción y el revisor: ausencia de errores técnicos no significa clasificación perfecta. No se reentrenó ni se ajustaron esos componentes durante la medición.

Las revisiones se exportaron inicialmente desde las dos ejecuciones locales, con 51 y 42 casos. El 15 de diciembre se importaron las **93 revisiones a SQLite** con la mejora de persistencia descrita abajo. Ya pueden consultarse en Revisiones del agente al reiniciar el backend actualizado. Los 407 tickets permanecen sin cambios.

### Consumo y respuesta para la defensa

Anthropic informó 589.453 tokens de entrada y 111.224 de salida, sin caché. A las tarifas estándar utilizadas, equivalen a **USD 1,145573**. El control preventivo retuvo otros USD 0,121051 para respuestas de error sin consumo verificable, contabilizando **USD 1,266624**, inferior al tope de USD 3,50. Esto no sustituye la factura ni el saldo de la consola.

> En una prueba real con Anthropic, mi sistema atendió grupos de 20 consultas simultáneas sin errores técnicos. Medí 340 consultas en ese nivel y el 95 % respondió en aproximadamente 9,33 segundos o menos. Al probar 40 simultáneas, doce encontraron el límite de concurrencia de la organización en Anthropic. Por eso, 20 es el mayor nivel que validé sin errores, no un máximo absoluto demostrado.

No se probaron todos los niveles entre 21 y 39, ni 80 con Anthropic real. Tampoco se midieron recepción y administración juntas, conversaciones largas, usuarios remotos o carga constante durante horas. Los 80 concurrentes anteriores corresponden al LLM simulado. Los límites locales por navegador/IP se omitieron exclusivamente en el proceso de medición.

Las comprobaciones posteriores aprobaron **164 pruebas automatizadas**. Los errores 429 de la medición real se conservan como resultado del ensayo; no se confunden con esas regresiones automatizadas.

## Revisiones persistentes y navegación completa — 15 de diciembre de 2026

Las nuevas derivaciones humanas se guardan en `agent_reviews`, junto con historial, predicción, motivo y fecha. No dependen de que siga viva la sesión de chat ni caducan tras 30 minutos. Las conversaciones activas siguen en memoria; la revisión pendiente es un registro separado y durable.

Resolver una revisión guarda la decisión, fecha, resultado y ticket asociado en una única transacción SQLite. La resolución concurrente o repetida responde 409 después de la primera, sin duplicar tickets. Si falla la resolución se revierten el ticket y la notificación y la revisión sigue pendiente. No requiere consultar Anthropic.

Se importaron los 93 casos exportados de la prueba. La importación es repetible: no duplica registros ni reabre revisiones resueltas. Se hizo primero un respaldo completo en `respaldos/antes_importar_revisiones_20261215_*.db`. Para repetir desde la raíz, con `PYTHONPATH=.;clasificador-backend`, usar `python -m api.import_reviews respaldos/revisiones_demo_para_importar_20261215.json`. Los exportados y bases son archivos locales excluidos de Git.

`GET /agent/reviews` admite `page` y `page_size` y devuelve el total de pendientes. `GET /admin/notificaciones` admite `page` y conserva `limit` como tamaño de página para compatibilidad con el contador del panel. El total se calcula con los filtros; los contadores por área siguen indicando **sin leer**, no tamaño de página.

La interfaz muestra Anterior/Siguiente y el rango visible arriba y abajo en Revisiones, Notificaciones y Tickets. Cambiar de área en Notificaciones vuelve a la primera página. Con veinte registros por página, las 93 revisiones ocupan cinco páginas y las 66 notificaciones de Atención al Cliente ocupan cuatro. Tickets conserva su tamaño de quince registros, con 28 páginas para los 407 actuales.

Se verificaron mediante la API actualizada las cinco páginas de revisiones y todas las páginas de notificaciones de las seis áreas: 407 notificaciones distintas. Los 407 tickets permanecieron nuevos y sin modificaciones. **170 pruebas automatizadas aprobadas y build del frontend correcto.** No se consumió Anthropic durante esta corrección. Las cifras de la prueba real anterior corresponden a la versión ensayada antes de esta mejora; no se repitió la carga de pago.

Para ver la mejora en un backend iniciado sin `--reload`, reiniciarlo y actualizar la página del navegador. El frontend de Vite en desarrollo recoge los cambios; no es necesario reentrenar ni cambiar de base.
