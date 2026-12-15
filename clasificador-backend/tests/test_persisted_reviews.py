from concurrent.futures import ThreadPoolExecutor

from api.db import connect
from api.routers import agent
from api.services.agent_reviews import save_review, import_reviews
from api.services.routing import create_agent_ticket
from src.agent.reception import AgentSession, ReceptionAgent


def add_review(sid='persisted-test'):
    session = AgentSession(id=sid, messages=[{'role': 'user', 'content': 'Me cobraron dos veces.'}], status='handoff')
    with connect() as conn:
        save_review(conn, session, 'requiere_revision_humana')
    return session


def test_handoff_survives_memory_reset_and_resolves_once(client, auth, monkeypatch):
    class Decision:
        def decide(self, *args, **kwargs):
            return dict(action='handoff', reason='requiere_revision_humana', message='Una persona lo revisará.')
    monkeypatch.setattr(agent, '_agent', lambda: ReceptionAgent(None, Decision()))
    response = client.post('/agent/chat', json={'message': 'Quiero hablar con una persona.'})
    assert response.status_code == 200
    sid = response.json()['session_id']
    agent.sessions.clear()
    assert client.get('/agent/reviews', headers=auth).json()['items'][0]['session_id'] == sid
    resolved = client.post('/agent/reviews/' + sid, headers=auth,
                           json={'resolution': 'correct', 'corrected_area': 'Finanzas'})
    assert resolved.status_code == 200
    assert resolved.json()['ticket_id']
    assert client.get('/agent/reviews', headers=auth).json()['total'] == 0
    assert client.post('/agent/reviews/' + sid, headers=auth,
                       json={'resolution': 'correct', 'corrected_area': 'Finanzas'}).status_code == 409
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 1
        assert conn.execute('SELECT resolution FROM agent_reviews').fetchone()[0] == 'correct'


def test_import_does_not_duplicate_or_reopen_resolved_review(client, auth):
    item = {'session_id': 'imported-case', 'messages': [{'role': 'user', 'content': 'Necesito ayuda.'}], 'prediction': None}
    with connect() as conn:
        assert import_reviews(conn, [item, item]) == 1
    assert client.post('/agent/reviews/imported-case', headers=auth, json={'resolution': 'reject'}).status_code == 200
    with connect() as conn:
        assert import_reviews(conn, [item]) == 0
    assert client.get('/agent/reviews', headers=auth).json()['total'] == 0


def test_resolution_failure_rolls_back_ticket_notifications_and_review(client, auth, monkeypatch):
    add_review()
    class FailedLog:
        def resolve_handoff(self, *args, **kwargs):
            raise ValueError('Error de registro simulado')
    monkeypatch.setattr(agent, '_review_agent', FailedLog)
    response = client.post('/agent/reviews/persisted-test', headers=auth,
                           json={'resolution': 'correct', 'corrected_area': 'Finanzas'})
    assert response.status_code == 422
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM notificaciones').fetchone()[0] == 0
        assert conn.execute('SELECT status FROM agent_reviews').fetchone()[0] == 'pending'


def test_two_resolutions_create_only_one_ticket(client, auth):
    add_review()
    def resolve(_):
        return client.post('/agent/reviews/persisted-test', headers=auth,
                            json={'resolution': 'correct', 'corrected_area': 'Finanzas'}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(resolve, range(2))) == [200, 409]
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 1


def test_reviews_paginate_all_93_without_duplicates(client, auth):
    with connect() as conn:
        for i in range(93):
            save_review(conn, AgentSession(id=f'case-{i:03d}', messages=[], status='handoff'))
    seen = set()
    for page, count in [(1, 20), (2, 20), (3, 20), (4, 20), (5, 13)]:
        data = client.get('/agent/reviews', headers=auth, params={'page': page, 'page_size': 20}).json()
        assert data['total'] == 93 and len(data['items']) == count
        ids = {r['session_id'] for r in data['items']}
        assert not seen & ids
        seen |= ids
    assert len(seen) == 93


def test_notifications_paginate_all_66_and_keep_filter_and_unread_counts(client, auth):
    with connect() as conn:
        for i in range(66):
            create_agent_ticket(conn, f'Consulta {i}', {}, 'Atención al Cliente')
        area = conn.execute("SELECT id FROM areas WHERE nombre='Atención al Cliente'").fetchone()[0]
    seen = set()
    for page, count in [(1, 20), (2, 20), (3, 20), (4, 6)]:
        data = client.get('/admin/notificaciones', headers=auth,
                          params={'area_id': area, 'page': page, 'limit': 20}).json()
        assert data['total'] == 66 and data['no_leidas_total'] == 66
        assert len(data['items']) == count
        ids = {r['id'] for r in data['items']}
        assert not seen & ids
        seen |= ids
    ticket_data = client.get('/admin/tickets', headers=auth,
                             params={'area_id': area, 'page': 4, 'page_size': 20}).json()
    assert ticket_data['total'] == 66 and len(ticket_data['items']) == 6
