"""Regresiones de capacidad, exclusión por sesión e identidad detrás de una red."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time

import pytest

from api.config import settings
from api.routers import agent as router
from src.agent.reception import AgentSession, ReceptionAgent


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(router, 'sessions', {})
    monkeypatch.setattr(router, 'busy_sessions', set())
    monkeypatch.setattr(router, 'limiter', router.RateLimiter())
    monkeypatch.setattr(router, '_agent', lambda: ReceptionAgent(None, object()))


def seed(status='active'):
    session = AgentSession.new()
    session.status = status
    router.sessions[session.id] = (session, time.monotonic())
    return session


def test_full_registry_keeps_existing_session_and_reviews(client, auth, monkeypatch):
    monkeypatch.setattr(router, 'MAX_SESSIONS', 2)
    first = seed()
    review = seed('handoff')
    response = client.post('/agent/chat', json={'message': 'hola', 'session_id': first.id})
    assert response.status_code == 200
    assert response.json()['session_id'] == first.id
    assert client.get('/agent/reviews', headers=auth).json()['total'] == 1
    assert review.id in router.sessions
    assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 429
    assert len(router.sessions) == 2


def test_new_session_recycles_completed_only(client, monkeypatch):
    monkeypatch.setattr(router, 'MAX_SESSIONS', 2)
    active = seed()
    completed = seed('completed')
    response = client.post('/agent/chat', json={'message': 'hola'})
    assert response.status_code == 200
    assert active.id in router.sessions
    assert completed.id not in router.sessions
    assert len(router.sessions) == 2


def test_expiration_keeps_inflight_session():
    idle, busy = seed(), seed()
    router.busy_sessions.add(busy.id)
    router._cleanup_sessions(time.monotonic() + router.SESSION_TTL_SECONDS + 1)
    assert idle.id not in router.sessions
    assert busy.id in router.sessions


def test_concurrent_creation_reserves_capacity_and_rejects_same_session(client, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    monkeypatch.setattr(router, 'MAX_SESSIONS', 1)

    class SlowAgent:
        def handle(self, message, session):
            entered.set()
            assert release.wait(10)
            return {'session_id': session.id, 'action': 'ask'}

    monkeypatch.setattr(router, '_agent', SlowAgent)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, '/agent/chat', json={'message': 'hola'})
        try:
            assert entered.wait(10)
            sid = next(iter(router.sessions))
            assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 429
            assert client.post('/agent/chat', json={'message': 'hola', 'session_id': sid}).status_code == 409
            assert len(router.sessions) == 1
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200
    assert not router.busy_sessions


def test_finished_session_returns_conflict_instead_of_server_error(client):
    completed = seed('completed')
    assert client.post('/agent/chat', json={'message': 'hola', 'session_id': completed.id}).status_code == 409


def test_two_browsers_sharing_ip_have_separate_message_limits(client):
    for _ in range(5):
        assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 200
    assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 429
    # Una cookie nueva representa otro navegador, manteniendo exactamente la misma IP.
    client.cookies.clear()
    for _ in range(5):
        assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 200


def test_network_ceiling_cannot_be_bypassed_with_new_cookies_or_forwarded_header(client, monkeypatch):
    monkeypatch.setattr(settings, 'chat_ip_limit_per_minute', 3)
    for _ in range(3):
        client.cookies.clear()
        assert client.post('/agent/chat', json={'message': 'hola'}).status_code == 200
    client.cookies.clear()
    response = client.post('/agent/chat', json={'message': 'hola'}, headers={'X-Forwarded-For': '203.0.113.1'})
    assert response.status_code == 429


def test_browser_cookie_is_signed_and_httponly(client):
    client.get('/health')
    original = client.cookies.get('ticket_browser')
    assert '.' in original
    client.cookies.clear()
    client.cookies.set('ticket_browser', 'a' * 32 + '.invalid')
    response = client.get('/health')
    assert 'HttpOnly' in response.headers['set-cookie']
    assert response.cookies.get('ticket_browser') != 'a' * 32 + '.invalid'
