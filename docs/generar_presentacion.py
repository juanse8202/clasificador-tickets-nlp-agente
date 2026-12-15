"""Actualiza las 7 diapositivas HTML y sus notas a partir de contenido versionado.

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

SLIDES = [('Proyecto integrador',
  None,
  '<h1>Del mensaje al<br><span style="color:#f5ad88">área correcta</span></h1>\n'
  '<p class="lead">Clasificación NLP y agentes para recibir solicitudes y gestionar el trabajo del '
  'equipo</p>\n'
  '<div class="team">Entrega individual de juanse8202<br><span class="small">Regresión Logística v5 y '
  'asistente administrativo ReAct<br>15 de diciembre de 2026</span></div>',
  'Apertura, 45 segundos: Mi proyecto recibe y organiza solicitudes de clientes. El sistema conversa, '
  'clasifica el área y registra un ticket. Cuando no puede decidir con seguridad, interviene una persona. El '
  'agente organiza la atención, sin resolver incidencias ni ejecutar pagos o reembolsos. Reconocer la '
  'procedencia de los componentes del equipo.',
  'Informe técnico actual y registro de contribuciones',
  True),
 ('01 / Cómo funciona',
  'El clasificador predice y el LLM conversa',
  '<p class="lead">El sistema recibe solicitudes, identifica el área y registra tickets.</p>\n'
  '<div class="grid two" style="margin-top:24px"><div><h3>Clasificador</h3><p><strong>TF-IDF</strong> '
  'convierte el texto en números.</p><p><strong>Regresión Logística v5</strong> predice el área y devuelve '
  'probabilidades.</p></div><div><h3>LLM y aplicación</h3><p><strong>Claude</strong> conversa, pide detalles '
  'y utiliza herramientas.</p><p><strong>FastAPI</strong> valida; <strong>SQLite</strong> guarda; '
  '<strong>React</strong> muestra la interfaz.</p></div></div>\n'
  '<p class="small" style="margin-top:24px">Seis áreas: Soporte TI, Finanzas, Logística, Ventas, Marketing y '
  'Atención al Cliente.</p>',
  'Explicar NLP como procesamiento del lenguaje natural. TF-IDF representa el texto numéricamente; LR es el '
  'clasificador especializado. Claude conduce la conversación y revisa coherencia. Ejemplo: mi pedido no '
  'llega corresponde a Logística. El sistema organiza la atención; no ejecuta pagos ni resuelve incidencias.',
  'Informe técnico, pipeline v5 y arquitectura del repositorio',
  False),
 ('02 / Recepción del cliente',
  'El agente aclara antes de forzar una etiqueta',
  '\n'
  '<div class="rail"><div><b>Conversación</b><p>Conservar el contexto y pedir lo '
  'necesario.</p></div><div><b>Clasificación</b><p>Invocar el pipeline y revisar el '
  'margen.</p></div><div><b>Coherencia</b><p>Contrastar la sugerencia con la '
  'solicitud.</p></div><div><b>Resultado</b><p>Crear ticket y aviso, o revisión humana.</p></div></div>\n'
  '<div class="grid two"><div><h3>Varios problemas</h3><p>Preguntar cuál atender primero. Si no puede '
  'priorizar, derivar.</p></div><div><h3>Incertidumbre numérica</h3><p>Margen menor que 0,10: hasta dos '
  'aclaraciones.</p></div></div>\n'
  '<p class="small" style="margin-top:20px">Ejemplo: “tengo un problema con mi cuenta” y luego “me cobraron '
  'dos veces la mensualidad” corresponde a Finanzas.</p>',
  'Una fecha o un detalle complementa la solicitud original. Varios problemas y margen bajo tienen estados '
  'distintos. El margen es provisional y la revisión semántica también puede equivocarse. Fuera de alcance '
  'termina sin ticket.',
  'Diagrama de recepción y política en ReceptionAgent',
  False),
 ('03 / Patrones del agente',
  'Herramientas y decisiones con intervención humana',
  '\n'
  '<table class="tight"><thead><tr><th>Patrón</th><th>Cómo funciona</th><th>Dónde '
  'aparece</th></tr></thead><tbody><tr><td><strong>Tool Use</strong></td><td>Invocar funciones '
  'permitidas</td><td>Clasificador y consultas al '
  'sistema</td></tr><tr><td><strong>ReAct</strong></td><td>Observar un resultado antes de decidir el '
  'siguiente paso</td><td>Asistente administrativo</td></tr><tr><td><strong>Human in the '
  'Loop</strong></td><td>Reservar decisiones a una persona</td><td>Revisiones y confirmación del '
  'reparto</td></tr></tbody></table>\n'
  '<div class="callout">El backend valida los argumentos y controla la escritura en la base de datos.</div>',
  'Tool Use: el agente pide una función y la aplicación la ejecuta tras validar. ReAct: decide, usa una '
  'herramienta, observa y vuelve a decidir. Human in the Loop: una persona revisa una ruta dudosa o confirma '
  'un reparto. React es la biblioteca de interfaz y ReAct es el patrón del agente. La aplicación no expone '
  'una cadena privada de razonamiento.',
  'Agentes de recepción y administración, herramientas y pruebas de control humano',
  False),
 ('04 / Asistente administrativo',
  'ReAct consulta datos y prepara un reparto',
  '<p>Administrador: “Propón un reparto de los tickets nuevos de Logística”.</p>\n'
  '<div class="reaction"><div class="card"><h3>Decidir</h3><p>Elegir una herramienta para consultar tickets '
  'o empleados.</p></div><span class="arrow">→</span><div class="card"><h3>Actuar</h3><p>La API valida y '
  'ejecuta la consulta.</p></div><span class="arrow">→</span><div class="card"><h3>Observar</h3><p>El '
  'resultado permite elegir el siguiente paso.</p></div></div>\n'
  '<div class="loop">El reparto propone asignaciones a empleados activos de la misma área, según sus tickets '
  'abiertos.</div>\n'
  '<p class="small">La propuesta todavía no asigna: el administrador debe confirmarla.</p>',
  'Mostrar la carga de trabajo antes de pedir el reparto. El agente puede consultar otra herramienta después '
  'de observar. El reparto se calcula con un algoritmo determinista: menor cantidad de tickets abiertos, '
  'desempate por ID, tickets más antiguos primero y hasta veinte nuevos sin asignar ni revisión. La cantidad '
  'no mide dificultad ni habilidades. React de la interfaz y ReAct del agente son distintos.',
  'Asistente administrativo, herramientas y algoritmo de reparto',
  False),
 ('05 / Control humano',
  'La aplicación conserva y valida la decisión humana',
  '\n'
  '<div class="rail"><div><b>Proponer</b><p>Guardar el reparto pendiente en '
  'SQLite.</p></div><div><b>Revisar</b><p>La persona confirma o cancela. Vence en 15 '
  'minutos.</p></div><div><b>Verificar</b><p>Comprobar otra vez tickets, área y '
  'cargas.</p></div><div><b>Aplicar</b><p>Asignar y auditar todo el lote en una '
  'transacción.</p></div></div>\n'
  '<div class="grid two"><div><h3>Si cambian los datos</h3><p>Rechazar la propuesta desactualizada y '
  'solicitar otra.</p></div><div><h3>Si falla una asignación</h3><p>Revertir el lote. Un reintento exitoso '
  'conserva una sola operación.</p></div></div>\n'
  '<p class="small" style="margin-top:22px">SQLite también conserva las revisiones de recepción tras '
  'reiniciar. Resolver una revisión guarda la decisión y su ticket juntos.</p>',
  'Human in the Loop aparece en ambos asistentes. Las revisiones de recepción y las propuestas '
  'administrativas persisten en SQLite. Los historiales activos del chat siguen en memoria. El LLM no '
  'dispone de una herramienta para confirmar ni acceso SQL. La transacción evita tickets duplicados al '
  'resolver una revisión y revierte cambios si falla una operación.',
  'Persistencia de revisiones y pruebas de confirmación, conflictos y rollback',
  False),
 ('06 / Demostración y resultados',
  'Del mensaje del cliente a la asignación del ticket',
  '<div class="grid two"><div><h3>Demostración breve</h3><ol class="compact"><li>Enviar “mi pedido no '
  'llega”.</li><li>Mostrar el ticket y aviso en Logística.</li><li>Consultar la carga del '
  'equipo.</li><li>Proponer reparto, revisar y confirmar.</li><li>Abrir la bitácora del '
  'ticket.</li></ol></div><div><h3>Evidencia y límites</h3><p><strong>170 pruebas</strong> de software '
  'aprobadas.</p><p><strong>500 consultas</strong> con Anthropic real: 407 tickets y 93 casos para '
  'revisión.</p><p><strong>20 consultas simultáneas</strong> validadas sin errores técnicos; p95 de 9,33 '
  's.</p><p class="small">Con 40 hubo 12 rechazos del proveedor. Veinte es el mayor nivel validado, no un '
  'máximo absoluto.</p></div></div>\n'
  '<div class="callout">El aporte: integrar clasificación, conversación y gestión de tickets con control '
  'humano.</div>',
  'Preparar un ticket nuevo sin empleado y una revisión pendiente. Como ejemplo de revisión: me cobraron dos '
  'veces y mi pedido no llega, seguido de ambos son urgentes. Las 500 consultas repiten treinta mensajes '
  'sintéticos: hubo 81 revisiones semánticas y doce fallos técnicos, sumando 93 casos. No representan '
  'exactitud universal. A veinte concurrentes se midieron 340 consultas en diecisiete grupos. La prueba no '
  'acredita conversaciones largas ni ambos asistentes juntos. Cerrar destacando trazabilidad y control '
  'humano; una cola para el proveedor es una mejora futura.',
  'Suite automatizada, prueba real de Anthropic y guía de demostración',
  False)]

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
