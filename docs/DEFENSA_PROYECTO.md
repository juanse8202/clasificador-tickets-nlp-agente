# Guion breve para la defensa

## Presentación en 60 segundos

> El proyecto recibe solicitudes de soporte escritas en español y recomienda un área entre seis opciones. Un pipeline NLP serializado realiza la clasificación y se reutiliza en la API. La aplicación incluye un asistente de recepción que puede pedir detalles, usar el clasificador como herramienta o derivar el caso. Una persona administradora revisa, aprueba, corrige o rechaza toda sugerencia antes de crear un ticket. El sistema no resuelve el incidente ni ejecuta acciones externas.

## Flujo que conviene mostrar

1. Cliente escribe el problema en `/asistente`.
2. El agente pide información adicional cuando el mensaje es insuficiente.
3. Si corresponde, invoca la herramienta de clasificación basada en el pipeline NLP.
4. La sesión queda pendiente en **Revisiones del agente**.
5. La persona aprueba o corrige la sugerencia; al aprobar o corregir se crea el ticket y se notifica al área.
6. El ticket aparece en **Tickets** para asignación y seguimiento.

## Conceptos clave

- **Tool use:** la aplicación decide si invoca `classify_ticket`; el LLM no ejecuta código arbitrario. Solo se aceptan rutas previstas y se limita la invocación.
- **Human in the loop:** las clasificaciones del agente requieren una decisión humana antes de crear el ticket.
- **Separación de responsabilidades:** el pipeline clasifica; FastAPI expone servicios y persiste tickets; React presenta el chat y el panel.
- **Privacidad de trazas:** los registros del agente guardan rutas, hashes y resultados reducidos, no el mensaje original. El proveedor LLM sí recibe el historial para decidir la ruta.

## Límites que se deben explicar

- El agente de recepción no resuelve el problema del cliente.
- La calidad depende de los datos y del pipeline; las probabilidades no están calibradas y el corpus incluye datos sintéticos.
- El LLM puede variar sus decisiones; para las pruebas automatizadas se usa un doble determinista.
- Las sesiones y la cola de revisión se conservan en memoria y se pierden al reiniciar la API.
- Es una simulación académica: no tiene cuentas individuales de empleados ni envía notificaciones externas.

## Preguntas probables

**¿Por qué no crear el ticket apenas predice el área?**  
Para mantener una revisión humana antes de enrutar una solicitud real y poder corregir una clasificación equivocada.

**¿Qué pasa si el mensaje está incompleto?**  
El agente puede pedir detalles y mantener la conversación abierta; no debe forzar una etiqueta con información insuficiente.

**¿Qué ocurre si falla el modelo o el LLM?**  
El agente deriva el caso de forma segura para revisión; no muestra detalles internos. La prueba automatizada simula el fallo del clasificador.

**¿Los cambios del backend se publican en el repositorio compartido?**  
No automáticamente. En esta entrega backend y frontend son copias dentro del repositorio individual; su procedencia está registrada en `COMPONENTES_BASE.md`.

**¿Cómo se comprueba la integración?**  
Con el recorrido de [PRUEBA_INTEGRAL.md](PRUEBA_INTEGRAL.md): iniciar API y frontend, enviar una solicitud, resolver la revisión y verificar ticket y notificación.
