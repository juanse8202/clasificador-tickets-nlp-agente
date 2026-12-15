"""Chat ReAct administrativo autenticado; las escrituras requieren confirmación aparte."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import sqlite3
import threading
import time
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from api.auth import require_admin
from api.client_identity import check_chat_limit
from api.db import get_db
from api.routers.public import RateLimiter
from api.schemas import AgentChatInput
from api.services.admin_assistant import AdminTools, resolve_proposal
from src.agent.admin import AdminDecisionModel
from src.agent.llm import LLMResponseError

router = APIRouter(prefix='/admin/assistant', dependencies=[Depends(require_admin)])
limiter = RateLimiter()
registry_lock = threading.Lock()
MAX_TOOL_CALLS = 6
logger = logging.getLogger(__name__)


@dataclass
class Session:
    messages: list = field(default_factory=list)
    touched: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)


sessions: dict[str, Session] = {}


class Resolution(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['confirm', 'cancel']


def decision_model():
    try:
        return AdminDecisionModel(timeout=30)
    except ValueError as exc:
        raise HTTPException(503, 'Configura ANTHROPIC_API_KEY para habilitar el asistente administrativo.') from exc


@router.get('/proposals')
def pending_proposals(conn: sqlite3.Connection = Depends(get_db)):
    return [json.loads(r['plan_json']) for r in conn.execute(
        "SELECT plan_json FROM admin_agent_proposals WHERE status='pending' AND expires_at>? "
        'ORDER BY expires_at DESC LIMIT 20', (time.time(),))]


@router.post('/proposals/{proposal_id}/resolve')
def resolve(proposal_id: str, payload: Resolution, conn: sqlite3.Connection = Depends(get_db)):
    return resolve_proposal(conn, proposal_id, payload.action)


@router.post('/chat')
def chat(payload: AgentChatInput, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    check_chat_limit(request, limiter, 10)
    model = decision_model()
    with registry_lock:
        now = time.monotonic()
        for key in list(sessions):
            if now - sessions[key].touched > 1800 and not sessions[key].lock.locked():
                del sessions[key]
        session_id = payload.session_id or str(uuid4())
        if payload.session_id and session_id not in sessions:
            raise HTTPException(404, 'La conversación expiró. Inicia una nueva; las propuestas siguen disponibles.')
        if session_id not in sessions:
            if len(sessions) >= 100:
                raise HTTPException(429, 'Hay demasiadas conversaciones. Intenta más tarde.')
            sessions[session_id] = Session()
        session = sessions[session_id]
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Espera a que termine la consulta anterior.')
        session.touched = now
    observations = []
    proposal = None
    failed = False
    error_code = None
    tools = AdminTools(conn)
    try:
        session.messages = session.messages[-12:]
        session.messages.append({'role': 'user', 'content': payload.message})
        message = 'Se alcanzó el límite de consultas de este turno. Puedes precisar el área o continuar en otro mensaje.'
        # Una decisión nueva después de cada observación distingue este bucle de una cadena fija.
        for _ in range(MAX_TOOL_CALLS + 1):
            step = model.next_step(session.messages, observations)
            if not isinstance(step, dict):
                raise ValueError('Paso no válido')
            if step.get('action') == 'finish':
                if not isinstance(step.get('message'), str) or not step['message'].strip():
                    raise ValueError('Respuesta vacía')
                message = step['message'][:3000]
                break
            if step.get('action') != 'tool' or not isinstance(step.get('arguments'), dict):
                raise ValueError('Paso no permitido')
            if len(observations) >= MAX_TOOL_CALLS:
                break
            tool = step.get('tool')
            if not isinstance(tool, str):
                raise ValueError('Herramienta no válida')
            result = tools.run(tool, step['arguments'])
            observations.append({'tool': tool, 'arguments': step['arguments'], 'result': result})
            if result.get('proposal'):
                proposal = result['proposal']
                message = (f"Preparé una propuesta para {len(proposal['assignments'])} tickets de "
                           f"{proposal['area']}. Revisa el reparto y confirma para aplicarlo. "
                           'Todavía no se modificó ningún ticket.')
                break
    except Exception as exc:
        conn.rollback()
        failed = True
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        if isinstance(exc, httpx.TimeoutException):
            error_code = 'provider_timeout'
            message = 'Anthropic tardó demasiado en responder. Intenta nuevamente en unos segundos.'
        elif status == 429:
            error_code = 'provider_rate_limit'
            message = 'Anthropic limitó temporalmente las consultas. Espera unos segundos e inténtalo nuevamente.'
        elif status in (401, 403):
            error_code = 'provider_auth'
            message = 'No se pudo acceder a Anthropic. Revisa la configuración de la API en el backend.'
        elif isinstance(exc, httpx.HTTPError):
            error_code = 'provider_unavailable'
            message = 'No se pudo obtener una respuesta de Anthropic. Intenta nuevamente más tarde.'
        elif isinstance(exc, ValueError):
            error_code = 'invalid_model_response'
            message = 'El asistente devolvió una respuesta incompleta o inválida. Intenta nuevamente con un área específica.'
        else:
            error_code = 'internal_error'
            message = 'No pude completar la consulta. Puedes revisar los datos consultados e intentarlo de nuevo.'
        message += ' No se aplicó ninguna asignación.'
        # Registrar solo metadatos: nunca claves, mensajes, respuestas ni datos de clientes.
        reason = exc.code if isinstance(exc, LLMResponseError) else 'invalid_step' if isinstance(exc, ValueError) else None
        logger.warning('admin_assistant_failure code=%s exception=%s status=%s tools=%s reason=%s',
                       error_code, type(exc).__name__, status, len(observations), reason)
    finally:
        session.messages.append({'role': 'assistant', 'content': message})
        session.touched = time.monotonic()
        session.lock.release()
    return {'session_id': session_id, 'message': message, 'observations': observations,
            'proposal': proposal, 'error': failed, 'error_code': error_code}
