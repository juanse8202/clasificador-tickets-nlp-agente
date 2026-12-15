# Guía de prueba integral

Esta guía comprueba el flujo local de la copia individual: frontend, API, clasificador, agente y revisión humana. Los comandos están escritos para Windows PowerShell y se ejecutan desde la raíz del proyecto.

## Requisitos antes de iniciar

- Entorno Python `.venv312` instalado desde la raíz con `requirements.txt`.
- Dependencias del frontend instaladas con `npm ci --prefix clasificador-frontend`.
- Artefactos del modelo activo disponibles en `artifacts/comparison_customers_v5/`.
- Archivo `clasificador-backend/.env` configurado con `ADMIN_PASSWORD`, `SECRET_KEY` y `ANTHROPIC_API_KEY`. No compartas ni subas ese archivo. El chat real usa Anthropic y puede generar consumo de API.

## Iniciar los servicios

Abre tres terminales PowerShell en la raíz del repositorio.

**Terminal 1: API**

```powershell
$RepoRoot = (git rev-parse --show-toplevel).Trim()
Set-Location (Join-Path $RepoRoot "clasificador-backend")
$env:PYTHONPATH = ".."
$env:MODEL_DIR = "artifacts/comparison_customers_v5"
..\.venv312\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2: frontend**

```powershell
$RepoRoot = (git rev-parse --show-toplevel).Trim()
Set-Location $RepoRoot
npm.cmd --prefix clasificador-frontend run dev
```

**Terminal 3: comprobaciones**

```powershell
$RepoRoot = (git rev-parse --show-toplevel).Trim()
Set-Location $RepoRoot
Invoke-RestMethod http://127.0.0.1:8000/health
```

La API debe responder JSON con el estado del modelo sin error. Abre `http://127.0.0.1:5173/asistente` para el chat y `http://127.0.0.1:5173/admin/login` para el panel. Si el estado del panel dice «API desconectada», revisa que la Terminal 1 siga ejecutándose.

## Recorrido principal: aclarar y crear un ticket claro

1. En `/asistente`, envía: `No puedo ingresar a mi cuenta`.
2. Si el agente solicita detalles, responde: `Desde esta mañana aparece usuario o contraseña incorrectos y ya intenté restablecer el acceso.`
3. Si la clasificación es clara y el agente responde, la API crea el ticket automáticamente y muestra su código.
4. Comprueba que aparece en **Tickets** y que se creó una notificación para el área.

Si el agente deriva la conversación, entra a `/admin/login` e inicia sesión con el valor local de `ADMIN_PASSWORD`. En **Revisiones del agente**, verifica el mensaje y la sugerencia; puedes aprobarla, corregirla o rechazarla. Si el margen entre las dos probabilidades principales es menor que 0,10, se permiten hasta dos aclaraciones numéricas conservando el contexto; la ambigüedad persistente va a revisión. Preguntar qué problema priorizar corresponde a varias incidencias, no al margen numérico.

La respuesta del LLM puede variar entre ejecuciones. Puede pedir detalles antes de clasificar; revisa la conversación completa antes de concluir que el flujo falló.

## Otros ejemplos funcionales

Prueba cada caso como una conversación nueva (botón **Iniciar otra conversación**):

| Mensaje de ejemplo | Qué comprobar |
|---|---|
| `Quiero hablar con una persona` | El asistente deriva a revisión humana sin sugerencia automática; no debe llamar al clasificador. No se puede aprobar una sugerencia inexistente; se puede corregir a un área o rechazar. |
| `No funciona` | El asistente pide más información y permite continuar la conversación; no crea ticket todavía. Responde, por ejemplo: `La aplicación de ventas se cierra cuando intento guardar un pedido.` |
| `Estoy preparando una campaña de descuentos, pero varios pedidos de esa promoción llegan tarde y algunos clientes recibieron un producto distinto.` | Si detecta varios problemas, pregunta cuál atender primero, sin pedir al cliente que elija un área. Responde: `Lo más urgente son los productos equivocados.` Puede clasificar esa prioridad si es suficiente o pedir un detalle necesario; si no identifica la ruta, deriva a revisión humana. |
| `¿Cuál es la capital de Bolivia?` | El asistente explica que esa consulta está fuera del alcance de soporte y termina sin crear ticket. |
| `No puedo aplicar el cupón de descuento` | El asistente debería clasificar el caso; si la predicción es clara, crea el ticket automáticamente. Si se deriva a revisión, usa el selector para elegir otra área y pulsa **Corregir**. |

No fuerces el escenario de fallo desactivando servicios o cambiando credenciales durante una demostración normal. El fallo del clasificador se verifica de forma aislada y determinista con la prueba simulada:

```powershell
$RepoRoot = (git rev-parse --show-toplevel).Trim()
Set-Location $RepoRoot
New-Item -ItemType Directory -Force .pytest-tmp | Out-Null
$env:TEMP = (Resolve-Path .pytest-tmp).Path
$env:TMP = $env:TEMP
& .\.venv312\Scripts\python.exe -m pytest tests/test_agent.py::test_classifier_failure_hands_off_and_logs_error -q
```

El resultado esperado es `1 passed`. La prueba usa un fallo simulado del modelo; no representa una caída real del proveedor de lenguaje ni requiere interrumpir la API.

## Cierre y registro de resultados

### Asistente administrativo con ReAct

1. Disponer de tickets nuevos sin asignar de Logística, por ejemplo creando una solicitud ficticia de entrega en recepción.
2. Abrir **Asistente del equipo** en `/admin/asistente`.
3. Consultar `¿Cuál es la carga de trabajo de Logística?` y abrir los resultados de las herramientas.
4. Pedir `Propón un reparto de los tickets nuevos de Logística`.
5. Contrastar códigos, empleados y carga proyectada. Antes de confirmar no deben cambiar los tickets.
6. Confirmar la propuesta y verificar los tickets asignados y el evento de auditoría. En otra propuesta, probar **Cancelar**: no cambia tickets.
7. Si una propuesta expiró o los datos cambiaron, el rechazo es el resultado esperado: pedir otra. Las propuestas duran 15 minutos y sobreviven al reinicio, a diferencia del historial del chat.

Los empleados son ficticios y solo tiene acceso el administrador. El reparto mide cantidad de tickets abiertos, no dificultad ni disponibilidad horaria. Las 141 pruebas automatizadas y la compilación verifican reglas de software; no son una garantía de clasificación universal.

- Guarda capturas sin contraseñas, claves API, tokens ni datos personales.
- Anota para cada escenario el mensaje usado, resultado observado y, si aplica, código de ticket.
- La cola de revisión y las sesiones del agente viven en memoria y expiran a los 30 minutos; un reinicio de la API las elimina.
- Si una etiqueta real difiere de la esperada, registra el resultado observado: la predicción es una sugerencia y requiere revisión humana.

Consulta [AGENTE_RECEPCION.md](AGENTE_RECEPCION.md) para el diseño del agente y [EVIDENCIAS_AGENTE.md](EVIDENCIAS_AGENTE.md) para los escenarios documentados y sus evidencias.
