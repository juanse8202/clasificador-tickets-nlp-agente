"""Actualiza las 14 diapositivas HTML y sus notas a partir de contenido versionado.

Conserva el diseño CSS de PRESENTACION.html. El PDF se exporta desde ese mismo HTML.
Ejecutar desde la raíz: python docs/generar_presentacion.py
"""
from pathlib import Path
import html
import re

DOCS = Path(__file__).resolve().parent
target = DOCS / 'PRESENTACION.html'
original = target.read_text(encoding='utf-8')
style = re.search(r'<style>(.*?)</style>', original, re.S).group(1)
marker = '/* Notas de exposición */'
style = style.split(marker)[0].rstrip() + '\n' + '''
/* Notas de exposición */
.speaker{display:none}.notes{display:none;position:fixed;bottom:60px;left:50%;transform:translateX(-50%);width:min(920px,90vw);max-height:35vh;overflow:auto;background:#fff;color:#173047;padding:20px 25px;border:2px solid #286ca2;border-radius:12px;font-size:18px;line-height:1.5;z-index:5}.notes.open{display:block}
.slide h2{font-size:42px}.compact li{font-size:21px;margin-bottom:11px}.diagram-link{font-size:16px}.slide .eyebrow{font-size:16px;color:#566878}.slide table.tight td{padding:14px 12px;font-size:21px}.slide table.tight th{padding:12px}.rail{display:flex;align-items:stretch;gap:16px;margin:24px 0}.rail>div{flex:1;border-top:4px solid #286ca2;padding:20px 10px;background:white}.rail b{display:block;font-size:23px;margin-bottom:12px}.rail p{font-size:20px}.reaction{display:grid;grid-template-columns:1fr 55px 1fr 55px 1fr;align-items:center;gap:10px;margin-top:28px}.reaction .card{min-height:190px}.reaction .arrow{text-align:center}.loop{font-size:22px;background:#e7eff6;padding:18px;margin:22px 0}.code-small{font-size:17px}.cover h1{font-size:64px}.cover .team{font-size:20px}
@media print{.notes{display:none!important}.slide[aria-hidden="true"]{display:flex!important}}
'''
cover_art = re.search(r'<svg class="cover-art".*?</svg>', original, re.S).group(0)

SLIDES = [
('Proyecto integrador', None, '''<h1>Del mensaje al<br><span style="color:#f5ad88">área correcta</span></h1>
<p class="lead">Clasificación NLP y agentes para recibir solicitudes y gestionar el trabajo del equipo</p>
<div class="team">Entrega individual de juanse8202<br><span class="small">Regresión Logística v5 y asistente administrativo ReAct<br>15 de diciembre de 2026</span></div>''',
 'Apertura, 45 segundos: Mi proyecto recibe y organiza solicitudes de clientes. El sistema conversa, clasifica el área y registra un ticket. Cuando no puede decidir con seguridad, interviene una persona. El agente organiza la atención, sin resolver incidencias ni ejecutar pagos o reembolsos. Reconocer la procedencia de los componentes del equipo.',
 'Informe técnico actual y registro de contribuciones', True),
('01 / Problema', 'Cada solicitud necesita llegar al área que corresponde', '''
<p style="margin-bottom:18px">Los clientes describen su problema en lenguaje natural. Recepción debe identificar el área y registrar la solicitud.</p>
<div class="grid three"><div class="card"><h3>Soporte TI</h3><p>Accesos y fallos técnicos.</p></div><div class="card"><h3>Finanzas</h3><p>Cobros, pagos y facturas.</p></div><div class="card"><h3>Ventas</h3><p>Precios y cotizaciones.</p></div><div class="card"><h3>Marketing</h3><p>Cupones y promociones.</p></div><div class="card"><h3>Atención al Cliente</h3><p>Orientación y reclamos por atención.</p></div><div class="card"><h3>Logística</h3><p>Entregas y direcciones.</p></div></div>
<div class="callout"><strong>Cliente:</strong> describe su solicitud. <strong>Administrador:</strong> revisa y asigna tickets.</div>''',
 'El problema es organizar la recepción y el trabajo posterior. Usar como ejemplo un pedido que no llega y un cobro duplicado: requieren áreas diferentes. Los empleados son ficticios y no tienen cuentas individuales. Solo el administrador inicia sesión.', 'Alcance de las seis áreas y registros de demostración', False),
('02 / Datos', 'Datos y evaluaciones de la versión actual', '''
<div class="grid four"><div class="card"><span class="small muted">Entrenamiento v5</span><div class="metric">15.569</div><span class="small">15.560 originales + 9 correcciones humanas</span></div><div class="card"><span class="small muted">Validación</span><div class="metric">194</div><span class="small">Desarrollo reutilizado</span></div><div class="card"><span class="small muted">Validación adicional</span><div class="metric">448</div><span class="small">Desarrollo reutilizado</span></div><div class="card"><span class="small muted">Test reservado</span><div class="metric">707</div><span class="small">Sin evaluar para v5</span></div></div>
<div class="callout orange">Las áreas tienen distintas cantidades de ejemplos. LR pondera las clases con <code>class_weight="balanced"</code>.</div>
<p class="small" style="margin-top:22px">SID es mayormente sintético. El conjunto base incluye borradores revisados con procedencia diferenciada.</p>''',
 'F1 macro promedia por área. La ponderación durante el entrenamiento no iguala los conteos ni calibra probabilidades. Las nueve correcciones se extraen de eventos humanos auditados; no de etiquetas automáticas.', 'Informe de entrenamiento v5 y manifiesto de correcciones humanas', False),
('03 / Responsabilidades', 'El clasificador y el LLM cumplen tareas distintas', '''
<div class="grid two"><div><h3>Clasificación del texto</h3><p><strong>TF-IDF</strong> convierte palabras y fragmentos de caracteres en características numéricas.</p><p><strong>Regresión Logística v5</strong> predice una de las seis áreas y devuelve probabilidades.</p><p class="small">Stemming, unigramas y bigramas. Clases ponderadas con <code>C=30</code>.</p></div><div><h3>Conversación y operaciones</h3><p><strong>Claude</strong> interpreta el contexto, pide aclaraciones y revisa coherencia.</p><p><strong>FastAPI</strong> valida las acciones. <strong>SQLite</strong> conserva los registros.</p><p><strong>React</strong> presenta la interfaz del cliente y del administrador.</p></div></div>
<p class="small" style="margin-top:22px">Un único repositorio integra backend, frontend y NLP. La API carga el pipeline completo y verifica su huella.</p>''',
 'Explicar que frontend React y patrón ReAct son conceptos distintos. Claude no sustituye el área que predice LR. El backend no duplica el procesamiento NLP.', 'Pipeline v5, recepción y arquitectura del repositorio', False),
('04 / Evolución', 'v5 incorpora correcciones humanas auditadas', '''
<table class="tight"><thead><tr><th>Versión</th><th>Cambio</th><th>Estado</th></tr></thead><tbody><tr><td>v3</td><td>NB elegido con la regla histórica de sencillez</td><td>Referencia</td></tr><tr><td>v4</td><td>LR con palabras y caracteres</td><td>Reversión disponible</td></tr><tr class="selected"><td><strong>v5</strong></td><td><strong>Misma configuración y nueve correcciones humanas</strong></td><td><strong>Modelo activo</strong></td></tr></tbody></table>
<div class="grid two" style="margin-top:22px"><div><h3>Validación de desarrollo</h3><p>F1 macro: <strong>0,995283</strong> en 194 mensajes.</p><p class="small">Se reutilizó al verificar la promoción.</p></div><div><h3>Diagnósticos conocidos</h3><p><strong>18/24</strong> simulados y <strong>39/48</strong> exploratorios.</p><p class="small">v4 obtuvo 40/48 en el segundo conjunto.</p></div></div>''',
 'No afirmar que v5 mejora todas las consultas. La corrección del cobro mensual pertenece al entrenamiento. La validación adicional tiene F1 1,0 pero no prueba exactitud universal. v5 no tiene una nueva evaluación de test.', 'Reportes v3/v4/v5 y Mejora con feedback v5', False),
('05 / Recepción', 'El agente aclara antes de forzar una etiqueta', '''
<div class="rail"><div><b>Conversación</b><p>Conservar el contexto y pedir lo necesario.</p></div><div><b>Clasificación</b><p>Invocar el pipeline y revisar el margen.</p></div><div><b>Coherencia</b><p>Contrastar la sugerencia con la solicitud.</p></div><div><b>Resultado</b><p>Crear ticket y aviso, o revisión humana.</p></div></div>
<div class="grid two"><div><h3>Varios problemas</h3><p>Preguntar cuál atender primero. Si no puede priorizar, derivar.</p></div><div><h3>Incertidumbre numérica</h3><p>Margen menor que 0,10: hasta dos aclaraciones.</p></div></div>
<p class="small" style="margin-top:20px">Ejemplo: “tengo un problema con mi cuenta” y luego “me cobraron dos veces la mensualidad” corresponde a Finanzas.</p>''',
 'Una fecha o un detalle complementa la solicitud original. Varios problemas y margen bajo tienen estados distintos. El margen es provisional y la revisión semántica también puede equivocarse. Fuera de alcance termina sin ticket.', 'Diagrama de recepción y política en ReceptionAgent', False),
('06 / Patrones', 'Herramientas y decisiones con intervención humana', '''
<table class="tight"><thead><tr><th>Patrón</th><th>Cómo funciona</th><th>Dónde aparece</th></tr></thead><tbody><tr><td><strong>Tool Use</strong></td><td>Invocar funciones permitidas</td><td>Clasificador y consultas al sistema</td></tr><tr><td><strong>ReAct</strong></td><td>Observar un resultado antes de decidir el siguiente paso</td><td>Asistente administrativo</td></tr><tr><td><strong>Human in the Loop</strong></td><td>Reservar decisiones a una persona</td><td>Revisiones y confirmación del reparto</td></tr></tbody></table>
<div class="callout">El backend valida los argumentos y controla la escritura en la base de datos.</div>''',
 'Tool Use: el agente pide una función y la aplicación la ejecuta tras validar. ReAct: decide, usa una herramienta, observa y vuelve a decidir. Human in the Loop: una persona revisa una ruta dudosa o confirma un reparto. React es la biblioteca de interfaz y ReAct es el patrón del agente. La aplicación no expone una cadena privada de razonamiento.', 'Agentes de recepción y administración, herramientas y pruebas de control humano', False),
('07 / Mejora administrativa', 'ReAct decide después de observar resultados', '''
<p>“¿Cuál es la carga de Ventas?” consulta datos del sistema. “Propón un reparto de Logística” requiere más pasos.</p>
<div class="reaction"><div class="card"><h3>Decidir</h3><p>El LLM elige una herramienta permitida.</p></div><span class="arrow">→</span><div class="card"><h3>Actuar</h3><p>La API valida los argumentos y consulta.</p></div><span class="arrow">→</span><div class="card"><h3>Observar</h3><p>El resultado vuelve al LLM.</p></div></div>
<div class="loop">Con la observación, el modelo decide si consulta otra herramienta, responde o prepara una propuesta.</div>
<p class="small">La interfaz muestra las herramientas y sus resultados. Máximo seis herramientas por turno.</p>''',
 'Aquí está el nuevo patrón. La API no ejecuta siempre una cadena fija: después de cada observación hay otra decisión. El cálculo del reparto sí es determinista. La interfaz muestra acciones y resultados, no una cadena privada de razonamiento.', 'Bucle administrativo, sus herramientas y pruebas del asistente', False),
('08 / Reparto', 'El reparto considera los tickets abiertos del equipo', '''
<div class="grid two"><div><h3>Condiciones del reparto</h3><ul class="compact"><li>Hasta 20 tickets nuevos sin asignar.</li><li>Excluir los que requieren revisión.</li><li>Empleados activos de la misma área.</li><li>Atender los tickets más antiguos primero.</li></ul></div><div><h3>Ejemplo ilustrativo</h3><table class="tight"><thead><tr><th>Empleado</th><th>Actual</th><th>Después</th></tr></thead><tbody><tr><td>Empleado A</td><td>2</td><td>5</td></tr><tr><td>Empleado B</td><td>5</td><td>5</td></tr></tbody></table><p class="small" style="margin-top:12px">Con tres nuevos tickets, el reparto compensa la carga de A.</p></div></div>
<div class="callout orange">La cantidad no mide dificultad, habilidades ni horarios. El administrador revisa la propuesta antes de aplicarla.</div>''',
 'El ejemplo es ilustrativo, no una medición real. La carga se actualiza después de cada asignación propuesta y el desempate es por ID. Andrés y Sofía son empleados ficticios precargados de Ventas; no son usuarios de acceso.', 'Algoritmo determinista create_proposal y empleados de demostración', False),
('09 / Control humano', 'La aplicación conserva y valida la decisión humana', '''
<div class="rail"><div><b>Proponer</b><p>Guardar el reparto pendiente en SQLite.</p></div><div><b>Revisar</b><p>La persona confirma o cancela. Vence en 15 minutos.</p></div><div><b>Verificar</b><p>Comprobar otra vez tickets, área y cargas.</p></div><div><b>Aplicar</b><p>Asignar y auditar todo el lote en una transacción.</p></div></div>
<div class="grid two"><div><h3>Si cambian los datos</h3><p>Rechazar la propuesta desactualizada y solicitar otra.</p></div><div><h3>Si falla una asignación</h3><p>Revertir el lote. Un reintento exitoso conserva una sola operación.</p></div></div>
<p class="small" style="margin-top:22px">SQLite también conserva las revisiones de recepción tras reiniciar. Resolver una revisión guarda la decisión y su ticket juntos.</p>''',
 'Human in the Loop aparece en ambos asistentes. Las revisiones de recepción y las propuestas administrativas persisten en SQLite. Los historiales activos del chat siguen en memoria. El LLM no dispone de una herramienta para confirmar ni acceso SQL. La transacción evita tickets duplicados al resolver una revisión y revierte cambios si falla una operación.', 'Persistencia de revisiones y pruebas de confirmación, conflictos y rollback', False),
('10 / Demostración', 'Mostrar el recorrido del cliente al administrador', '''
<div class="grid two"><div><h3>Cliente y revisión</h3><ol class="compact"><li>Enviar “mi pedido no llega”.</li><li>Mostrar el ticket y su aviso en Logística.</li><li>Abrir una revisión pendiente y explicar cómo corregir el área.</li></ol></div><div><h3>Administrador en el panel</h3><ol class="compact"><li>Consultar la carga de Logística.</li><li>Pedir un reparto de tickets nuevos.</li><li>Mostrar la propuesta antes de confirmar.</li><li>Confirmar y abrir la bitácora del ticket.</li></ol></div></div>
<div class="callout">Usar datos ficticios. Preparar al menos un ticket nuevo sin empleado en el área de la demostración.</div>
<p class="small" style="margin-top:20px">Alternativa de revisión: “me cobraron dos veces y mi pedido no llega”, seguido de “ambos son urgentes”.</p>''',
 'Iniciar API y frontend antes de compartir pantalla. No mostrar claves ni contraseñas. Si el proveedor falla, explicar el límite y usar el diagrama sin presentar una captura histórica como ejecución nueva. Ensayar los ejemplos antes.', 'Guía de prueba integral y guion de defensa', False),
('11 / Evidencia', 'Pruebas de software y consultas con Anthropic real', '''
<div class="grid two"><div><div class="metric">170</div><h3>Pruebas de software aprobadas</h3><p>Autenticación, reparto, resolución sin duplicados, persistencia y paginación.</p><p class="small">El frontend compiló correctamente.</p></div><div><h3>500 consultas de recepción</h3><table class="tight"><tbody><tr><td>Tickets creados</td><td class="num"><strong>407</strong></td></tr><tr><td>Revisiones semánticas</td><td class="num">81</td></tr><tr><td>Fallos por concurrencia del proveedor</td><td class="num">12</td></tr></tbody></table></div></div>
<div class="callout orange">La carga repite 30 mensajes sintéticos. Las pruebas de software y estos ejemplos no acreditan exactitud universal.</div>''',
 'Las 170 pruebas comprueban reglas de software y no representan 170 predicciones correctas. Se enviaron 500 consultas reales a Anthropic repartidas en seis áreas: 84 a Soporte y Finanzas, 83 a cada una de las otras cuatro. Los 407 tickets quedaron sin asignar; las 93 revisiones se recuperaron en SQLite. Las 81 discrepancias incluyen solicitudes claras y señalan trabajo pendiente de clasificación y revisión. Coste estimado según tokens: USD 1,145573; el control conservador contó USD 1,266624. No mostrar credenciales ni la base privada en Git.', 'Suite automatizada, pruebas de carga y resumen de la ejecución real', False),
('12 / Capacidad medida', '20 consultas simultáneas sin errores técnicos', '''
<p>Recepción con Anthropic real, Haiku 4.5, en un proceso local del backend.</p>
<table class="tight"><thead><tr><th>Concurrencia</th><th class="num">Consultas medidas</th><th class="num">p95</th><th class="num">Errores técnicos</th></tr></thead><tbody><tr><td>10 simultáneas</td><td class="num">60</td><td class="num">4,53 s</td><td class="num">0</td></tr><tr class="selected"><td><strong>20 simultáneas</strong></td><td class="num"><strong>340</strong></td><td class="num"><strong>9,33 s</strong></td><td class="num"><strong>0</strong></td></tr><tr><td>40 simultáneas</td><td class="num">40</td><td class="num">6,96 s</td><td class="num">12</td></tr></tbody></table>
<p class="small" style="margin-top:14px">p95: el 95 % respondió en ese tiempo o menos. Incluye la cola interna del backend.</p>
<div class="callout orange">Anthropic rechazó solicitudes por el límite de concurrencia de la organización. 20 es el mayor nivel validado sin errores.</div>''',
 'Respuesta al ingeniero: Validé 20 usuarios enviando una consulta simultánea bajo las condiciones probadas. Fueron 340 consultas en 17 grupos, con p95 de 9,33 segundos y un máximo de 10,581 segundos. Veinte no es un máximo absoluto: no se probaron los niveles 21 a 39. Los 80 anteriores usaron un LLM simulado. El p95 de 40 incluye fallos rápidos y no muestra mejor servicio. Los límites locales por IP y navegador se omitieron solo en el proceso de carga. Las 500 consultas son el total acumulado, no 500 usuarios simultáneos. No se midieron conversaciones largas ni los dos agentes juntos.', 'Prueba real del 14 de diciembre, resumen PRUEBA_REAL_ANTHROPIC.json', False),
('Cierre / Defensa', 'La mejora incorpora gestión asistida de tickets', '''
<p class="lead">La recepción sugiere el área. El asistente administrativo consulta información y prepara repartos que una persona confirma.</p>
<div class="grid two" style="margin-top:25px"><div><h3>Qué aporta esta versión</h3><p>Conversación con el cliente, revisiones persistentes y repartos auditados que una persona confirma.</p></div><div><h3>Próximas mejoras</h3><p>Una cola para controlar llamadas al proveedor y evaluación con consultas independientes. Cuentas de empleados con permisos por rol.</p></div></div>
<p class="small" style="margin-top:25px">Componentes base del equipo con procedencia y autoría registradas. Integración individual y mejoras de agentes en el historial del repositorio.</p>
<div class="callout">Preguntas: ¿quién predice?, ¿dónde aparece ReAct?, ¿qué confirma la persona?, ¿qué ocurre si cambian los datos?</div>''',
 'Cierre, 30 segundos: El aporte es integrar clasificación, conversación y gestión de tickets con validaciones y control humano. La aplicación registra las decisiones y ayuda a distribuir el trabajo. La cola de llamadas es una mejora propuesta y todavía no está implementada. Reconocer los aportes originales de Alvaro, AlexTiclla y juanse8202. Codex asistió en implementación y revisión; explicar el código sigue siendo responsabilidad del expositor.', 'Contribuciones, procedencia de componentes y commits del repositorio', False),
]

style = re.sub(r'(attr\(data-number\)\s*"\s*/\s*)\d+',
               lambda match: match.group(1) + str(len(SLIDES)), style)
sections = []
for i, (kicker, title, body, note, source, cover) in enumerate(SLIDES, 1):
    attrs = f'class="slide{" cover" if cover else ""}{" active" if i == 1 else ""}" data-number="{i}"'
    heading = f'<h2>{html.escape(title)}</h2>' if title else ''
    credit = '' if cover else f'<p class="footnote">Fuente: {html.escape(source)}</p>'
    sections.append(f'<section {attrs} aria-label="{html.escape(title or kicker)}"><div class="kicker">{html.escape(kicker)}</div>{heading}{body}{cover_art if cover else ""}{credit}<template class="speaker">{html.escape(note)}</template></section>')

document = '''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Enlace - NLP y agentes para tickets</title><style>STYLE</style></head><body><main class="deck" aria-label="Diapositivas del proyecto">SECTIONS</main>
<aside class="notes" id="notes" aria-label="Notas para exponer"></aside>
<nav class="controls" aria-label="Navegación de diapositivas"><button id="previous">Anterior</button><span id="position" aria-live="polite">1 / 12</span><button id="next">Siguiente</button><button id="toggle-notes">Notas (N)</button><button id="fullscreen">Pantalla completa</button><button id="print">Imprimir / PDF</button></nav>
<script>
const slides=Array.from(document.querySelectorAll('.slide'));let current=0;
function fit(){document.documentElement.style.setProperty('--scale',Math.max(.1,Math.min((innerWidth-32)/1280,(innerHeight-88)/720)))}
function show(index){current=Math.max(0,Math.min(slides.length-1,index));slides.forEach((s,i)=>{s.classList.toggle('active',i===current);s.setAttribute('aria-hidden',String(i!==current))});document.getElementById('position').textContent=`${current+1} / ${slides.length}`;document.getElementById('notes').textContent=slides[current].querySelector('.speaker').content.textContent;history.replaceState(null,'',`#${current+1}`)}
function notes(){document.getElementById('notes').classList.toggle('open')}
document.getElementById('previous').onclick=()=>show(current-1);document.getElementById('next').onclick=()=>show(current+1);document.getElementById('toggle-notes').onclick=notes;
document.getElementById('fullscreen').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{}};document.getElementById('print').onclick=()=>window.print();
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key)){e.preventDefault();show(current+1)}else if(['ArrowLeft','PageUp'].includes(e.key)){e.preventDefault();show(current-1)}else if(e.key==='Home'){e.preventDefault();show(0)}else if(e.key==='End'){e.preventDefault();show(slides.length-1)}else if(e.key.toLowerCase()==='n')notes()});addEventListener('resize',fit);fit();const initial=Number(location.hash.slice(1));show(Number.isInteger(initial)&&initial>0?initial-1:0);
</script></body></html>'''
target.write_text(document.replace('STYLE', style).replace('SECTIONS', '\n'.join(sections)).replace('1 / 12', f'1 / {len(SLIDES)}'), encoding='utf-8')
print(f'Preparadas {len(SLIDES)} diapositivas con notas: {target}')
