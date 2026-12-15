"""API del agente público y revisión administrativa human-in-the-loop."""
from __future__ import annotations

import threading
import time
from fastapi import APIRouter, Depends, HTTPException, Request
import sqlite3

from api.auth import require_admin
from api.db import get_db
from api.model import model_or_503, model_sha256
from api.routers.public import RateLimiter
from api.schemas import AgentChatInput, AgentReviewInput
from api.services.routing import RoutingError, create_agent_ticket
from src.agent.llm import AnthropicDecisionModel
from src.agent.reception import AgentSession, JsonlEventLogger, ReceptionAgent
from src.models.train import ROOT

router = APIRouter(prefix='/agent')
sessions: dict[str, tuple[AgentSession, float]] = {}
sessions_lock = threading.RLock()
limiter = RateLimiter()
SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 500
AGENT_RATE_LIMIT_PER_MINUTE = 5


class _ReviewMetadata:
    provider_name = 'human_review'
    model = None


def _cleanup_sessions(now: float) -> None:
    expired = [key for key, (_, touched) in sessions.items()
               if now - touched > SESSION_TTL_SECONDS]
    for key in expired:
        sessions.pop(key, None)
    if len(sessions) >= MAX_SESSIONS:
        oldest = sorted(sessions, key=lambda key: sessions[key][1])
        for key in oldest[:len(sessions) - MAX_SESSIONS + 1]:
            sessions.pop(key, None)


def _agent():
    try:
        decision_model = AnthropicDecisionModel()
    except ValueError as exc:
        raise HTTPException(status_code=503,
                            detail='El asistente no está configurado. El administrador debe definir ANTHROPIC_API_KEY.') from exc
    logger = JsonlEventLogger(ROOT / 'artifacts/agent/events.jsonl')
    return ReceptionAgent(model_or_503(), decision_model, logger, model_sha256=model_sha256())


def _review_agent():
    # La persona puede resolver revisiones aunque la API LLM esté temporalmente fuera de servicio.
    return ReceptionAgent(None, _ReviewMetadata(), JsonlEventLogger(ROOT / 'artifacts/agent/events.jsonl'))


@router.post('/chat')
def chat(payload: AgentChatInput, request: Request,
         conn: sqlite3.Connection = Depends(get_db)):
    client_ip = request.client.host if request.client else 'desconocido'
    if not limiter.allow(client_ip, AGENT_RATE_LIMIT_PER_MINUTE):
        raise HTTPException(status_code=429, detail='Alcanzaste el límite de mensajes. Inténtalo de nuevo en un minuto.')
    now = time.monotonic()
    with sessions_lock:
        _cleanup_sessions(now)
        if payload.session_id:
            record = sessions.get(payload.session_id)
            if record is None:
                raise HTTPException(status_code=404, detail='La conversación expiró o no existe. Inicia otra.')
            session = record[0]
        else:
            session = AgentSession.new()
    result = _agent().handle(payload.message, session)
    if (result.get('action') == 'respond'
            and result.get('reason') == 'clasificacion_lista_para_ticket'
            and result.get('prediction') and result['prediction'].get('label')):
        customer_message = '\n'.join(m['content'] for m in session.messages
                                      if m.get('role') == 'user').strip()
        try:
            with conn:
                ticket = create_agent_ticket(conn, customer_message,
                                             result['prediction'],
                                             result['prediction']['label'],
                                             actor='agente')
        except RoutingError as exc:
            # If the suggested area is unavailable, retain the case for an administrator.
            session.status = 'handoff'
            session.pending_prediction = result['prediction']
            result.update({
                'status': 'handoff',
                'action': 'handoff',
                'reason': 'area_no_disponible',
                'message': 'No pude registrar el ticket automáticamente. Lo enviaré a revisión humana.',
            })
        else:
            result['ticket_code'] = ticket['codigo']
            result['ticket_id'] = ticket['id']
            result['message'] = (f"Tu solicitud quedó registrada con el código {ticket['codigo']} "
                                 f"y fue enviada al área {result['prediction']['label']}.")
    with sessions_lock:
        sessions[session.id] = (session, time.monotonic())
    return result


@router.get('/reviews', dependencies=[Depends(require_admin)])
def pending_reviews():
    now = time.monotonic()
    with sessions_lock:
        _cleanup_sessions(now)
        pending = []
        for session, _ in sessions.values():
            if session.status == 'handoff':
                pending.append({'session_id': session.id,
                                'messages': session.messages,
                                'prediction': session.pending_prediction})
    return {'items': pending, 'total': len(pending)}


@router.post('/reviews/{session_id}', dependencies=[Depends(require_admin)])
def resolve_review(session_id: str, payload: AgentReviewInput,
                   conn: sqlite3.Connection = Depends(get_db)):
    with sessions_lock:
        record = sessions.get(session_id)
        if record is None:
            raise HTTPException(status_code=404, detail='La revisión expiró o no existe.')
        session = record[0]
        prediction = session.pending_prediction or {}
        if session.status != 'handoff':
            raise HTTPException(status_code=409, detail='La revisión ya fue resuelta.')
        if payload.resolution == 'approve' and not prediction.get('label'):
            raise HTTPException(status_code=422, detail='No hay sugerencia automática para aprobar.')
        if payload.resolution == 'correct' and not payload.corrected_area:
            raise HTTPException(status_code=422, detail='Selecciona el área corregida.')
        ticket = None
        if payload.resolution in {'approve', 'correct'}:
            area_label = payload.corrected_area if payload.resolution == 'correct' else prediction['label']
            customer_message = '\n'.join(m['content'] for m in session.messages
                                         if m.get('role') == 'user').strip()
            try:
                with conn:
                    ticket = create_agent_ticket(conn, customer_message, prediction, area_label)
            except RoutingError as exc:
                raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
        try:
            result = _review_agent().resolve_handoff(session, payload.resolution,
                                                     corrected_area=payload.corrected_area)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        sessions.pop(session_id, None)
    if ticket:
        result['ticket_code'] = ticket['codigo']
        result['ticket_id'] = ticket['id']
        result['message'] += f" Ticket creado: {ticket['codigo']}. Lo encontrarás en Tickets y en Notificaciones del área {area_label}."
    return result
