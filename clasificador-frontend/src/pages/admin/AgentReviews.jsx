import React, { useCallback, useEffect, useState } from 'react'
import { request } from '../../api.js'
import { PageHeader } from '../../components/ui.jsx'

const AREAS = ['Atención al Cliente', 'Finanzas', 'Logística', 'Marketing', 'Soporte TI', 'Ventas']

export default function AgentReviews() {
  const [items, setItems] = useState([])
  const [corrections, setCorrections] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = useCallback(async () => {
    setError('')
    try { const data = await request('/agent/reviews'); setItems(data.items || []) }
    catch (e) { setError(e.message) }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  async function resolve(sessionId, resolution) {
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await request(`/agent/reviews/${encodeURIComponent(sessionId)}`, { method: 'POST', body: { resolution, corrected_area: resolution === 'correct' ? corrections[sessionId] : null } })
      if (result.ticket_code) setNotice(`Ticket ${result.ticket_code} creado y notificado al área ${resolution === 'correct' ? corrections[sessionId] : 'sugerida'}. Puedes encontrarlo en Tickets.`)
      await refresh()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return <section className="section agent-review-page">
    <PageHeader kicker="AGENTE · REVISIÓN HUMANA" title="Solicitudes pendientes">Revisa, corrige o rechaza las clasificaciones que el agente dejó para atención humana.</PageHeader>
    {error && <div className="alert error" role="alert">{error}</div>}
    {notice && <div className="alert success" role="status">{notice}</div>}
    {!items.length ? <div className="card agent-empty"><h3>No hay revisiones pendientes</h3><p>Cuando el agente derive un caso, aparecerá aquí.</p><button className="secondary-button" onClick={refresh} disabled={busy}>Actualizar</button></div> : <div className="agent-review-list">
      {items.map((item) => {
        const original = item.messages.filter((message) => message.role === 'user').map((message) => message.content).join('\n')
        return <article className="card agent-review-card" key={item.session_id}>
          <div className="agent-review-heading"><div><span className="overline">REVISIÓN PENDIENTE</span><h3>Solicitud del cliente</h3></div><span className="agent-area-chip">{item.prediction?.label || 'Sin sugerencia automática'}</span></div>
          <p className="agent-review-text">{original}</p>
          {item.prediction?.semantic_review?.consistent === false && <p className="alert error" role="status">El área sugerida no superó la comprobación de coherencia: {item.prediction.semantic_review.reason}</p>}
          <div className="agent-review-actions">
            {item.prediction?.label && <button className="primary-button" disabled={busy} onClick={() => resolve(item.session_id, 'approve')}>Aprobar sugerencia</button>}
            <div className="agent-correction"><label className="sr-only" htmlFor={`area-${item.session_id}`}>Área corregida</label><select id={`area-${item.session_id}`} value={corrections[item.session_id] || ''} onChange={(event) => setCorrections({ ...corrections, [item.session_id]: event.target.value })}><option value="">Selecciona área corregida</option>{AREAS.map((area) => <option key={area}>{area}</option>)}</select><button className="secondary-button" disabled={busy || !corrections[item.session_id]} onClick={() => resolve(item.session_id, 'correct')}>Corregir</button></div>
            <button className="danger-button" disabled={busy} onClick={() => resolve(item.session_id, 'reject')}>Rechazar</button>
          </div>
        </article>
      })}
    </div>}
  </section>
}
