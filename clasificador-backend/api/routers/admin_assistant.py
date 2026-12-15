"""Chat ReAct administrativo autenticado; las escrituras requieren confirmación aparte."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import sqlite3
import threading
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from api.auth import require_admin
from api.db import get_db
from api.routers.public import RateLimiter
from api.schemas import AgentChatInput
from api.services.admin_assistant import AdminTools, resolve_proposal
from src.agent.admin import AdminDecisionModel

router = APIRouter(prefix='/admin/assistant', dependencies=[Depends(require_admin)])
limiter = RateLimiter()
registry_lock = threading.Lock()
MAX_TOOL_CALLS = 6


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
        return AdminDecisionModel(timeout=15)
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
    if not limiter.allow(request.client.host if request.client else 'admin', 10):
        raise HTTPException(429, 'Demasiados mensajes. Espera un minuto para continuar.')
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
    except Exception:
        conn.rollback()
        failed = True
        message = ('No pude completar la consulta. No se aplicó ninguna asignación. '
                   'Puedes revisar los datos consultados e intentarlo de nuevo.')
    finally:
        session.messages.append({'role': 'assistant', 'content': message})
        session.touched = time.monotonic()
        session.lock.release()
    return {'session_id': session_id, 'message': message, 'observations': observations,
            'proposal': proposal, 'error': failed}
