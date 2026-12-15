# Demostración para la revisión del proyecto

Esta carpeta incluye una copia autorizada de la base de demostración al **15 de diciembre de 2026**. Los conteos y la huella SHA-256 están en [manifest.json](manifest.json). Incluye 414 tickets, 414 notificaciones, seis áreas, catorce empleados ficticios y 92 revisiones pendientes. Conserva los estados y las asignaciones de ese momento: 41 tickets asignados y 373 nuevos.

**Acceso al panel:** contraseña **`12345678`**, sin nombre de usuario. Esta contraseña es pública y sirve únicamente para la demostración local. Iniciar los servidores en `127.0.0.1`.

**Los chats requieren una clave propia de Anthropic y crédito disponible.** La clave del autor no está publicada. Sin configurar esa clave se pueden consultar los registros, revisar solicitudes y gestionar tickets manualmente; las nuevas consultas de ambos agentes requieren el proveedor. Los modelos NLP ya están incluidos y no hace falta reentrenarlos.

## Instalar en otro equipo (PowerShell)

Clonar el repositorio y abrir una terminal en su raíz. Requisitos: Python 3.12, Node.js y npm.

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements.txt
.\.venv312\Scripts\python.exe demo/preparar_demo.py
npm.cmd --prefix clasificador-frontend ci
```

El script crea:

- `clasificador-backend/data/tickets_presentacion.db`: copia de trabajo con los datos publicados.
- `clasificador-backend/.env`: contraseña de demostración, ruta de la copia y una clave de firma aleatoria exclusiva de esa instalación.

No sobrescribe una base de trabajo ni un `.env` existentes. En el equipo del autor se conserva la configuración actual; no hace falta ejecutar el instalador. Para un equipo que ya tenga otra instalación, usar un clon nuevo en otra carpeta.

Editar `clasificador-backend/.env` y completar `ANTHROPIC_API_KEY` con una clave propia si se van a probar los chats. No publicar ese archivo. Las variables definidas previamente en la terminal tienen prioridad: abrir una terminal limpia para la demo.

Primera terminal, desde la raíz:

```powershell
$env:PYTHONPATH = ".;clasificador-backend"
.\.venv312\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Segunda terminal, desde la raíz:

```powershell
npm.cmd --prefix clasificador-frontend run dev -- --host 127.0.0.1
```

Abrir `http://127.0.0.1:5173/admin/login`, ingresar `12345678` y revisar Tickets, Notificaciones, Revisiones del agente y Asistente del equipo. Si Vite elige otro puerto por estar ocupado, usar la dirección que muestre la terminal.

## Conservación de los ejemplos

Las acciones del ingeniero modifican únicamente su copia de trabajo. El archivo `demo/tickets_presentacion.db` permanece como referencia inicial. Los tickets no caducan; los tokens de acceso, las conversaciones activas y las propuestas de reparto sí tienen vigencia. Una propuesta antigua puede estar aplicada, cancelada o vencida: pedir otra propuesta sobre los tickets que sigan elegibles. No es necesario repetir las 500 consultas de carga para poblar la aplicación.

La base es una instantánea, no una sincronización con el equipo del autor. Los cambios posteriores a su captura no aparecen automáticamente en GitHub. Los respaldos históricos y las claves de API o firma no forman parte de esta entrega.
