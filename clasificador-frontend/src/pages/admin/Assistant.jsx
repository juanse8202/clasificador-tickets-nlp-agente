import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { notifyChange, request } from '../../api.js'
import { Icon } from '../../components/ui.jsx'

const EXAMPLES = ['Muéstrame los tickets abiertos sin asignar', '¿Cuál es la carga de trabajo de Logística?', 'Propón un reparto de los tickets nuevos de Logística']
const TOOL_NAMES = { list_areas: 'Consultar áreas', list_tickets: 'Consultar tickets', employee_workload: 'Revisar carga del equipo', propose_assignments: 'Preparar reparto' }

function Observation({ observation }) {
  const { tool, result } = observation
  return <details className="admin-assistant-observation"><summary>{TOOL_NAMES[tool] || 'Herramienta no permitida'}{result.error ? ' · sin resultado' : ' · completado'}</summary>
    {result.error && <p>{result.error}</p>}
    {result.areas && <ul>{result.areas.map(a => <li key={a.id}>{a.nombre} · {a.activa ? 'Activa' : 'Inactiva'}</li>)}</ul>}
    {result.tickets && <><p>{result.shown} de {result.total} tickets. {result.truncated && 'Lista limitada; precisa el área para consultar más.'}</p><ul>{result.tickets.map(t => <li key={t.id}><Link to={`/admin/tickets?q=${encodeURIComponent(t.codigo)}`}>{t.codigo}</Link> · {t.area || 'Sin área'} · {t.estado} · {t.empleado || 'Sin asignar'}</li>)}</ul></>}
    {result.employees && <ul>{result.employees.map(e => <li key={e.id}>{e.nombre}: {e.abiertos} abiertos{!e.activo || !e.area_activa ? ' · No disponible para el reparto' : ''}</li>)}</ul>}
    {result.proposal && <p>Propuesta preparada. Revisa sus asignaciones en el panel de propuestas.</p>}
  </details>
}

export default function Assistant() {
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [sessionId, setSessionId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [resolving, setResolving] = useState(null)
  const [proposals, setProposals] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const end = useRef(null)
  const inFlight = useRef(false)
  useEffect(() => { request('/admin/assistant/proposals').then(setProposals).catch(e => setError(e.message)) }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [messages, busy])

  async function send(event) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || inFlight.current) return
    inFlight.current = true
    setBusy(true); setError(''); setDraft('')
    setMessages(current => [...current, { role: 'user', content: message }])
    try {
      const result = await request('/admin/assistant/chat', { method: 'POST', body: { message, session_id: sessionId } })
      setSessionId(result.session_id)
      setMessages(current => [...current, { role: 'assistant', content: result.message, observations: result.observations, error: result.error }])
      if (result.proposal) setProposals(current => [result.proposal, ...current.filter(p => p.id !== result.proposal.id)])
    } catch (e) { setError(e.message) }
    finally { inFlight.current = false; setBusy(false) }
  }

  async function resolve(plan, action) {
    if (inFlight.current) return
    inFlight.current = true; setResolving(plan.id); setError(''); setNotice('')
    try {
      const result = await request(`/admin/assistant/proposals/${plan.id}/resolve`, { method: 'POST', body: { action } })
      setProposals(current => current.filter(p => p.id !== plan.id))
      setNotice(result.status === 'applied' ? `Asignación confirmada: ${result.proposal.assignments.length} tickets de ${result.proposal.area}. Puedes revisarlos en Tickets.` : 'Propuesta cancelada. No se modificaron tickets.')
      if (result.status === 'applied') notifyChange()
    } catch (e) {
      setError(e.message)
      if (e.status === 409) setProposals(await request('/admin/assistant/proposals').catch(() => []))
    } finally { inFlight.current = false; setResolving(null) }
  }

  return <>
    <div className="eyebrow">ASISTENTE · GESTIÓN DE TICKETS</div>
    <h1>Asistente del equipo</h1>
    <p className="page-description">Consulta pendientes, revisa la carga del equipo y prepara asignaciones. Tú confirmas cada reparto.</p>
    {error && <div className="alert error" role="alert">{error}</div>}
    {notice && <div className="alert success" role="status">{notice} <Link to="/admin/tickets">Ver tickets</Link></div>}
    <div className="admin-assistant-grid">
      <section className="assistant-card" aria-label="Chat administrativo">
        <div className="admin-assistant-toolbar"><h2>Consulta al asistente</h2><button type="button" className="secondary-button" disabled={busy || !!resolving} onClick={() => { setMessages([]); setSessionId(null); setError('') }}>Nueva conversación</button></div>
        {!messages.length && <><p>Puedo consultar las áreas y ayudarte a distribuir tickets nuevos. Empieza con un ejemplo:</p><div className="admin-assistant-examples">{EXAMPLES.map(example => <button className="secondary-button" type="button" key={example} onClick={() => setDraft(example)}>{example}</button>)}</div></>}
        <div className="assistant-messages admin-assistant-messages" aria-live="polite">
          {messages.map((item, i) => <div key={i} className={`assistant-message ${item.role}`}><span className="assistant-role">{item.role === 'user' ? 'Administrador' : 'Asistente'}</span><p>{item.content}</p>{item.observations?.length > 0 && <div className="admin-assistant-tools" aria-label="Herramientas y resultados">{item.observations.map((observation, j) => <Observation key={j} observation={observation}/>)}</div>}</div>)}
          {busy && <p role="status">Consultando datos del sistema…</p>}<div ref={end}/>
        </div>
        <form className="assistant-form" onSubmit={send}><label className="sr-only" htmlFor="admin-assistant-message">Consulta administrativa</label><textarea id="admin-assistant-message" value={draft} onChange={e => setDraft(e.target.value)} maxLength={2000} placeholder="Ej.: Propón un reparto de los tickets nuevos de Finanzas" disabled={busy || !!resolving} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (!e.repeat) e.currentTarget.form?.requestSubmit() } }}/><div className="assistant-form-bottom"><small>Enter para enviar · Shift+Enter para nueva línea</small><button className="primary-button" disabled={busy || !!resolving || !draft.trim()}>Enviar <Icon name="send" size={15}/></button></div></form>
      </section>
      <aside className="admin-assistant-proposals" aria-label="Propuestas pendientes">
        <h2>Propuestas por confirmar</h2><p>Reparto por cantidad de tickets abiertos; no mide dificultad ni disponibilidad horaria. Se verifica de nuevo al confirmar.</p>
        {!proposals.length && <div className="assistant-card"><p>No hay propuestas pendientes. Solicita un reparto indicando el área.</p></div>}
        {proposals.map(plan => <section className="assistant-card admin-assistant-plan" key={plan.id}>
          <h3>{plan.area} · {plan.assignments.length} tickets</h3><p>Vence: {new Date(plan.expires_at * 1000).toLocaleString()}</p>
          <div className="table-wrap"><table><thead><tr><th>Ticket</th><th>Asignar a</th></tr></thead><tbody>{plan.assignments.map(a => <tr key={a.ticket_id}><td>{a.codigo}</td><td>{a.empleado}</td></tr>)}</tbody></table></div>
          <h4>Carga actual → propuesta</h4><ul>{plan.projected_workload.map(e => <li key={e.id}>{e.nombre}: {plan.workload.find(w => w.id === e.id)?.abiertos} → {e.abiertos} abiertos</li>)}</ul>
          <p>Se muestran hasta {plan.limit} tickets nuevos, de los más antiguos a los más recientes. Los casos en revisión se conservan para atención humana.</p>
          <div className="agent-review-actions"><button className="primary-button" disabled={busy || !!resolving} onClick={() => resolve(plan, 'confirm')}>{resolving === plan.id ? 'Procesando…' : `Confirmar ${plan.assignments.length} asignaciones`}</button><button className="secondary-button" disabled={busy || !!resolving} onClick={() => resolve(plan, 'cancel')}>Cancelar</button></div>
        </section>)}
      </aside>
    </div>
  </>
}
