# Material vigente para la presentación

La entrega actual se revisa en un único repositorio: [juanse8202/clasificador-tickets-nlp-agente](https://github.com/juanse8202/clasificador-tickets-nlp-agente), rama `main`. Backend y frontend son copias integradas con procedencia registrada en [COMPONENTES_BASE.md](COMPONENTES_BASE.md). Subir esta copia no actualiza automáticamente los repositorios originales del equipo.

## Material principal

| Archivo | Uso en la revisión |
|---|---|
| [Informe técnico](INFORME_TECNICO.md) | Estado actual, LR v5, agentes, resultados y límites. |
| [Presentación HTML](PRESENTACION.html) | 7 diapositivas, flechas para navegar, pantalla completa y notas con la tecla N. |
| [Presentación PDF](PRESENTACION.pdf) | Copia estática para exponer sin conexión. |
| [Guion de defensa](DEFENSA_PROYECTO.md) | Exposición de 6 a 8 minutos, demostración y respuestas. |
| [Instalación de demostración](../demo/README.md) | Datos de la presentación, contraseña administrativa e instalación en otro equipo. |
| [Prueba integral](PRUEBA_INTEGRAL.md) | Comandos y escenarios de ensayo. |
| [Pruebas de carga](PRUEBAS_CARGA.md) | Ensayos con LLM simulado y Anthropic real, 500 consultas y 20 concurrentes validadas sin errores técnicos. |
| [Flujo de recepción](diagrama_recorrido_agente.png) | Cliente, aclaración, clasificación y revisión humana. |
| [Flujo administrativo](diagrama_asistente_administrativo.png) | ReAct, propuesta, confirmación y asignación transaccional. |
| [Asistente administrativo](ASISTENTE_ADMINISTRATIVO.md) | Implementación y controles de la mejora. |
| [Aprendizaje v5](MEJORA_FEEDBACK_V5.md) | Nueve correcciones auditadas y límites de la evaluación. |

## Revisión desde otro equipo

1. Clonar este repositorio y registrar el commit revisado con `git rev-parse HEAD`.
2. Crear el entorno Python 3.12 e instalar dependencias siguiendo el README.
3. Seguir [la instalación de demostración](../demo/README.md): `python demo/preparar_demo.py` crea una base de trabajo y el `.env` local con contraseña pública `12345678`. La firma se genera por instalación. Configurar una clave propia de Anthropic para probar los chats.
4. Instalar las dependencias del frontend e iniciar API y Vite siguiendo `PRUEBA_INTEGRAL.md`.
5. Verificar que `/health` identifique `comparison_customers_v5`.
6. Ensayar recepción, revisión humana y propuesta administrativa antes de presentar. Los empleados se precargan como registros ficticios y no tienen credenciales.

Los modelos publicados permiten la inferencia sin volver a entrenar. Regenerar entrenamiento requiere los datos indicados en los scripts y documentación. La presentación HTML funciona sin red; los chats sí necesitan acceso a Anthropic. Si la API externa falla, mostrar el diagrama y las observaciones verificadas sin atribuirles una ejecución nueva.

## Comprobación antes de entregar

Para regenerar los materiales desde la raíz: `python docs/generar_presentacion.py`, `powershell -NoProfile -ExecutionPolicy Bypass -File docs/generar_diagrama.ps1` y `powershell -NoProfile -ExecutionPolicy Bypass -File docs/exportar_presentacion.ps1`. La exportación PDF usa Edge con un perfil local aislado; inspeccionar las 7 páginas antes de publicar. Las notas para exponer aparecen con N en el HTML y se omiten en el PDF.

```powershell
$env:PYTHONPATH = ".;clasificador-backend"
.\.venv312\Scripts\python.exe -m pytest tests clasificador-backend/tests -q
npm.cmd --prefix clasificador-frontend run build
git diff --check
```

Resultado verificado de la implementación: 185 pruebas aprobadas, incluidas instalación de los datos y autenticación de demostración. La compilación del frontend se verificó en la entrega anterior; esta actualización añade datos, instalador y documentación sin cambiar el frontend. Después del push, comparar `git rev-parse HEAD` y `git rev-parse origin/main` para registrar la versión publicada. No se crea ni se mueve una etiqueta de entrega sin una instrucción específica.

Por autorización del autor, se publica una instantánea en `demo/tickets_presentacion.db`: 414 tickets, 414 notificaciones, 14 empleados ficticios, seis áreas y 92 revisiones pendientes. Incluye las asignaciones y la bitácora existentes al capturarla. El instalador permite que un clon nuevo reproduzca esos datos sin volver a ejecutar las 500 consultas. El manifiesto registra sus conteos y SHA-256. La contraseña administrativa de demo `12345678` es pública; las claves de Anthropic y firma, el `.env` de trabajo y los respaldos históricos permanecen fuera de Git. Consultar la guía de demo para requisitos y límites.

## Antecedentes que no describen el despliegue actual

Los reportes v3, [COMPARACION_MODELOS.md](COMPARACION_MODELOS.md), documentos de planes y capturas antiguas conservan la evolución del proyecto. El archivo `INFORME_IMPLEMENTACION_AMPLIADO.docx` es un antecedente de implementación; para la versión actual usar el informe técnico enlazado arriba. Sus cifras o decisiones anteriores no deben presentarse como resultados nuevos de v5. Los plazos históricos de otras entregas no fijan una nueva fecha de evaluación.
