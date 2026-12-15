"""Revisiones duraderas; el llamador controla la transacción y su confirmación."""
from dataclasses import asdict
import json

from api.db import now
from src.agent.reception import AgentSession


def save_review(conn, session: AgentSession, reason=None):
    if session.status != 'handoff':
        return False
    cursor = conn.execute(
        'INSERT INTO agent_reviews (session_id,session_json,reason,created_at) VALUES (?,?,?,?) '
        'ON CONFLICT(session_id) DO NOTHING',
        (session.id, json.dumps(asdict(session), ensure_ascii=False), reason, now()))
    return cursor.rowcount == 1


def restore_session(record):
    data = json.loads(record['session_json'])
    return AgentSession(**{key: value for key, value in data.items() if key in AgentSession.__dataclass_fields__})


def review_item(record):
    session = restore_session(record)
    return {'session_id': session.id, 'messages': session.messages,
            'prediction': session.pending_prediction, 'reason': record['reason'],
            'created_at': record['created_at']}


def import_reviews(conn, items):
    """Importación repetible: nunca duplica ni reabre una revisión ya resuelta."""
    added = 0
    for item in items:
        if not isinstance(item.get('session_id'), str) or not isinstance(item.get('messages'), list):
            raise ValueError('Exportado de revisión inválido.')
        session = AgentSession(id=item['session_id'], messages=item['messages'],
                               status='handoff', pending_prediction=item.get('prediction'))
        added += save_review(conn, session, item.get('reason', 'imported_review'))
    return added
