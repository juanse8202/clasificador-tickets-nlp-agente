"""API del agente público y revisión administrativa human-in-the-loop."""
from __future__ import annotations

import threading
import time
import json
from fastapi import APIRouter, Depends, HTTPException, Request, Query
import sqlite3

from api.auth import require_admin
from api.client_identity import check_chat_limit
from api.db import get_db, now
from api.services.agent_reviews import save_review, restore_session, review_item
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
busy_sessions: set[str] = set()
limiter = RateLimiter()
SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 500
AGENT_RATE_LIMIT_PER_MINUTE = 5


class _ReviewMetadata:
    provider_name = 'human_review'
    model = None


def _cleanup_sessions(now: float) -> None:
    expired = [key for key, (_, touched) in sessions.items()
               if now - touched > SESSION_TTL_SECONDS and key not in busy_sessions]
    for key in expired:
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
    check_chat_limit(request, limiter, AGENT_RATE_LIMIT_PER_MINUTE)
    now = time.monotonic()
    with sessions_lock:
        _cleanup_sessions(now)
        if payload.session_id:
            record = sessions.get(payload.session_id)
            if record is None:
                raise HTTPException(status_code=404, detail='La conversación expiró o no existe. Inicia otra.')
            session = record[0]
        else:
            # Reservar el cupo antes de liberar el bloqueo evita superar el máximo
            # con altas concurrentes. Solo se reciclan conversaciones terminadas.
            if len(sessions) >= MAX_SESSIONS:
                completed = [key for key, (item, _) in sessions.items()
                             if item.status == 'completed' and key not in busy_sessions]
                if not completed:
                    raise HTTPException(429, 'Hay demasiadas conversaciones. Intenta más tarde.')
                sessions.pop(min(completed, key=lambda key: sessions[key][1]))
            session = AgentSession.new()
            sessions[session.id] = (session, now)
        if session.id in busy_sessions:
            raise HTTPException(409, 'Espera a que termine el mensaje anterior.')
        if session.status != 'active':
            raise HTTPException(409, 'La conversación ya terminó. Inicia otra.')
        busy_sessions.add(session.id)
    try:
        return _handle_chat(payload, session, conn)
    finally:
        with sessions_lock:
            busy_sessions.discard(session.id)
            if session.id in sessions:
                sessions[session.id] = (session, time.monotonic())


def _handle_chat(payload: AgentChatInput, session: AgentSession, conn: sqlite3.Connection):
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
    if session.status == 'handoff':
        with conn:
            save_review(conn, session, result.get('reason'))
    return result


@router.get('/reviews', dependencies=[Depends(require_admin)])
def pending_reviews(page: int = Query(default=1, ge=1),
                    page_size: int = Query(default=100, ge=1, le=200),
                    conn: sqlite3.Connection = Depends(get_db)):
    with sessions_lock:
        # Conserva también revisiones creadas antes de activar la persistencia.
        with conn:
            for session, _ in sessions.values():
                save_review(conn, session)
        _cleanup_sessions(time.monotonic())
    total = conn.execute("SELECT COUNT(*) FROM agent_reviews WHERE status='pending'").fetchone()[0]
    records = conn.execute("SELECT * FROM agent_reviews WHERE status='pending' "
                           'ORDER BY created_at, session_id LIMIT ? OFFSET ?',
                           (page_size, (page - 1) * page_size))
    return {'items': [review_item(r) for r in records], 'total': total,
            'page': page, 'page_size': page_size}


@router.post('/reviews/{session_id}', dependencies=[Depends(require_admin)])
def resolve_review(session_id: str, payload: AgentReviewInput,
                   conn: sqlite3.Connection = Depends(get_db)):
    with sessions_lock:
        if session_id in busy_sessions:
            raise HTTPException(409, 'Espera a que termine el mensaje anterior.')
        cached = sessions.get(session_id)
        if cached:
            with conn:
                save_review(conn, cached[0])
        # Serializa la resolución también entre procesos: ticket y revisión
        # se confirman juntos, evitando duplicados ante dos administradores.
        try:
            conn.execute('BEGIN IMMEDIATE')
            record = conn.execute('SELECT * FROM agent_reviews WHERE session_id=?', (session_id,)).fetchone()
            if record is None:
                raise HTTPException(404, 'La revisión no existe.')
            if record['status'] != 'pending':
                raise HTTPException(409, 'La revisión ya fue resuelta.')
            session = restore_session(record)
            result = _resolve_persisted(conn, session, payload)
            conn.execute("UPDATE agent_reviews SET status='resolved',resolved_at=?,resolution=?,ticket_id=?,result_json=? "
                         'WHERE session_id=?', (now(), payload.resolution, result.get('ticket_id'),
                                                json.dumps(result, ensure_ascii=False), session_id))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        sessions.pop(session_id, None)
    return result


def _resolve_persisted(conn, session, payload):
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
            ticket = create_agent_ticket(conn, customer_message, prediction, area_label)
        except RoutingError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    try:
        result = _review_agent().resolve_handoff(session, payload.resolution,
                                                 corrected_area=payload.corrected_area)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if ticket:
        result['ticket_code'] = ticket['codigo']
        result['ticket_id'] = ticket['id']
        result['message'] += f" Ticket creado: {ticket['codigo']}. Lo encontrarás en Tickets y en Notificaciones del área {area_label}."
    return result
