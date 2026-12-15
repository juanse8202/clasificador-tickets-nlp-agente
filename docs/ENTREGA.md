# Material vigente para la presentación

La entrega actual se revisa en un único repositorio: [juanse8202/clasificador-tickets-nlp-agente](https://github.com/juanse8202/clasificador-tickets-nlp-agente), rama `main`. Backend y frontend son copias integradas con procedencia registrada en [COMPONENTES_BASE.md](COMPONENTES_BASE.md). Subir esta copia no actualiza automáticamente los repositorios originales del equipo.

## Material principal

| Archivo | Uso en la revisión |
|---|---|
| [Informe técnico](INFORME_TECNICO.md) | Estado actual, LR v5, agentes, resultados y límites. |
| [Presentación HTML](PRESENTACION.html) | 14 diapositivas, flechas para navegar, pantalla completa y notas con la tecla N. |
| [Presentación PDF](PRESENTACION.pdf) | Copia estática para exponer sin conexión. |
| [Guion de defensa](DEFENSA_PROYECTO.md) | Exposición de 8 a 10 minutos, demostración y respuestas. |
| [Prueba integral](PRUEBA_INTEGRAL.md) | Comandos y escenarios de ensayo. |
| [Pruebas de carga](PRUEBAS_CARGA.md) | Ensayos con LLM simulado y Anthropic real, 500 consultas y 20 concurrentes validadas sin errores técnicos. |
| [Flujo de recepción](diagrama_recorrido_agente.png) | Cliente, aclaración, clasificación y revisión humana. |
| [Flujo administrativo](diagrama_asistente_administrativo.png) | ReAct, propuesta, confirmación y asignación transaccional. |
| [Asistente administrativo](ASISTENTE_ADMINISTRATIVO.md) | Implementación y controles de la mejora. |
| [Aprendizaje v5](MEJORA_FEEDBACK_V5.md) | Nueve correcciones auditadas y límites de la evaluación. |

## Revisión desde otro equipo

1. Clonar este repositorio y registrar el commit revisado con `git rev-parse HEAD`.
2. Crear el entorno Python 3.12 e instalar dependencias siguiendo el README.
3. Configurar `clasificador-backend/.env` desde `.env.example`. La contraseña administrativa y la clave de Anthropic son locales; no se comparten por Git.
4. Instalar las dependencias del frontend e iniciar API y Vite siguiendo `PRUEBA_INTEGRAL.md`.
5. Verificar que `/health` identifique `comparison_customers_v5`.
6. Ensayar recepción, revisión humana y propuesta administrativa antes de presentar. Los empleados se precargan como registros ficticios y no tienen credenciales.

Los modelos publicados permiten la inferencia sin volver a entrenar. Regenerar entrenamiento requiere los datos indicados en los scripts y documentación. La presentación HTML funciona sin red; los chats sí necesitan acceso a Anthropic. Si la API externa falla, mostrar el diagrama y las observaciones verificadas sin atribuirles una ejecución nueva.

## Comprobación antes de entregar

Para regenerar los materiales desde la raíz: `python docs/generar_presentacion.py`, `powershell -NoProfile -ExecutionPolicy Bypass -File docs/generar_diagrama.ps1` y `powershell -NoProfile -ExecutionPolicy Bypass -File docs/exportar_presentacion.ps1`. La exportación PDF usa Edge con un perfil local aislado; inspeccionar las 14 páginas antes de publicar. Las notas para exponer aparecen con N en el HTML y se omiten en el PDF.

```powershell
$env:PYTHONPATH = ".;clasificador-backend"
.\.venv312\Scripts\python.exe -m pytest tests clasificador-backend/tests -q
npm.cmd --prefix clasificador-frontend run build
git diff --check
```

Resultado verificado de la implementación: 170 pruebas aprobadas y compilación correcta. Después del push, comparar `git rev-parse HEAD` y `git rev-parse origin/main` para registrar la versión publicada. No se crea ni se mueve una etiqueta de entrega sin una instrucción específica.

La base de demostración local contiene 407 tickets nuevos y 93 revisiones recuperadas del ensayo. Esos registros, las credenciales y los respaldos quedan fuera de Git. Un clon nuevo comienza con áreas y empleados ficticios, sin esos tickets. Los resultados agregados y los scripts de prueba sí están publicados; ejecutar la carga real requiere clave propia, autorización de gasto y selección explícita de una base de demostración. Para exponer en este equipo basta usar la base ya preparada: no repetir las 500 consultas.

## Antecedentes que no describen el despliegue actual

Los reportes v3, [COMPARACION_MODELOS.md](COMPARACION_MODELOS.md), documentos de planes y capturas antiguas conservan la evolución del proyecto. El archivo `INFORME_IMPLEMENTACION_AMPLIADO.docx` es un antecedente de implementación; para la versión actual usar el informe técnico enlazado arriba. Sus cifras o decisiones anteriores no deben presentarse como resultados nuevos de v5. Los plazos históricos de otras entregas no fijan una nueva fecha de evaluación.
