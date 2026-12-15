import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { request } from '../../api.js'
import { Icon } from '../../components/ui.jsx'

const WELCOME = 'Hola. Cuéntame qué problema o solicitud necesitas gestionar.'

export default function Asistente() {
  const messagesContainer = useRef(null)
  const [messages, setMessages] = useState([{ role: 'assistant', content: WELCOME }])
  const [draft, setDraft] = useState('')
  const [sessionId, setSessionId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [closed, setClosed] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const container = messagesContainer.current
    if (container) container.scrollTop = container.scrollHeight
  }, [messages, busy])

  async function submit(event) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || busy || closed) return
    setDraft(''); setError(''); setBusy(true)
    setMessages((current) => [...current, { role: 'user', content: text }])
    try {
      const result = await request('/agent/chat', { method: 'POST', body: { message: text, session_id: sessionId } })
      setSessionId(result.session_id)
      setMessages((current) => [...current, { role: 'assistant', content: result.message, action: result.action, area: result.suggested_area }])
      if (result.status !== 'active') setClosed(true)
    } catch (e) {
      setError(e.message)
    } finally { setBusy(false) }
  }

  const restart = () => { setMessages([{ role: 'assistant', content: WELCOME }]); setSessionId(null); setClosed(false); setError('') }

  function handleMessageKeyDown(event) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (!event.repeat) event.currentTarget.form?.requestSubmit()
  }

  return <div className="public-shell">
    <header className="public-header"><a className="brand" href="/soporte"><span className="brand-mark">e<span>.</span></span><span><strong>enlace</strong><small>CENTRO DE AYUDA</small></span></a><Link className="assistant-back" to="/soporte">Volver al formulario</Link></header>
    <main className="assistant-main">
      <div className="public-intro"><div className="eyebrow"><span className="eyebrow-dot"/> ASISTENTE DE RECEPCIÓN</div><h1>Cuéntanos qué<br/><span>necesitas.</span></h1><p>El asistente puede pedir detalles y sugerir el área que debería revisar tu solicitud. No resuelve incidencias.</p></div>
      <section className="assistant-card" aria-label="Conversación con el asistente">
        <div ref={messagesContainer} className="assistant-messages" aria-live="polite">
          {messages.map((item, index) => <div key={`${index}-${item.role}`} className={`assistant-message ${item.role}`}>
            <span className="assistant-role">{item.role === 'user' ? 'Tú' : 'Asistente'}</span>
            <p>{item.content}</p>
            {item.area && <span className="assistant-area">Área sugerida: {item.area}</span>}
          </div>)}
          {busy && <div className="assistant-message assistant"><span className="assistant-role">Asistente</span><p>Revisando tu solicitud…</p></div>}
        </div>
        {error && <div className="alert error" role="alert">{error}</div>}
        {closed ? <div className="assistant-closed"><p>{messages.at(-1)?.action === 'handoff' ? 'La conversación quedó pendiente de revisión humana.' : 'La conversación terminó.'}</p><button className="primary-button" type="button" onClick={restart}>Iniciar otra conversación <Icon name="arrow" size={16}/></button></div>
          : <form className="assistant-form" onSubmit={submit}><label className="sr-only" htmlFor="assistant-message">Tu mensaje</label><textarea id="assistant-message" value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={handleMessageKeyDown} aria-describedby="assistant-keyboard-help" maxLength={2000} placeholder="Escribe tu solicitud…"/><small id="assistant-keyboard-help" className="muted">Enter para enviar · Shift+Enter para una nueva línea</small><div className="assistant-form-bottom"><small>{draft.length} / 2000</small><button className="primary-button" disabled={busy || !draft.trim()} type="submit">Enviar <Icon name="send" size={16}/></button></div></form>}
      </section>
      <p className="assistant-privacy">Evita incluir contraseñas, datos bancarios u otra información sensible en la conversación.</p>
    </main>
    <footer className="public-footer">enlace · Centro de ayuda · <a href="/admin">Acceso del equipo</a></footer>
  </div>
}
