"""Verifica que la política conecta con tickets reales en SQLite temporal."""
from api.routers import agent as router
from src.agent.reception import ReceptionAgent


def test_followup_keeps_session_and_original_text_when_agent_is_recreated(client, monkeypatch):
    """La API crea un ReceptionAgent nuevo por petición, pero reutiliza la sesión."""
    histories = []
    classified = []

    class DecisionModel:
        def decide(self, messages, prediction=None):
            histories.append([dict(item) for item in messages])
            if sum(item['role'] == 'user' for item in messages) == 1:
                return {'action': 'ask', 'reason': 'faltan_datos', 'message': '¿Cuándo debía llegar?'}
            return {'action': 'classify', 'reason': 'solicitud_concreta', 'message': ''}

    def classify(model, text):
        classified.append(text)
        # La prueba valida transporte de contexto, no fuerza el resultado del artefacto real.
        return {'label': 'Logística', 'probabilities': {'Logística': .9, 'Soporte TI': .1},
                'recognized_features': 3, 'reason': None}

    monkeypatch.setattr(router, 'sessions', {})
    monkeypatch.setattr(router, 'limiter', router.RateLimiter())
    monkeypatch.setattr(router, '_agent', lambda: ReceptionAgent(object(), DecisionModel()))
    monkeypatch.setattr('src.agent.reception.predict_message', classify)
    first = client.post('/agent/chat', json={'message': 'No me llega mi pedido'}).json()
    assert first['action'] == 'ask'
    second = client.post('/agent/chat', json={
        'session_id': first['session_id'],
        'message': 'me tenia que llegar el 12 de diciembre'}).json()
    assert second['session_id'] == first['session_id']
    assert second['action'] == 'respond'
    expected = 'No me llega mi pedido\nme tenia que llegar el 12 de diciembre'
    assert classified == [expected]
    assert [item['content'] for item in histories[1]] == [
        'No me llega mi pedido', '¿Cuándo debía llegar?',
        'me tenia que llegar el 12 de diciembre']
    assert second['ticket_id']
    third = client.post('/agent/chat', json={'message': 'Tengo otro problema'}).json()
    assert third['session_id'] != first['session_id']
    assert histories[2] == [{'role': 'user', 'content': 'Tengo otro problema'}]


def test_rejected_area_does_not_create_ticket_or_notification(client, auth, monkeypatch):
    class Decisions:
        def decide(self, messages, prediction=None):
            return {'action': 'classify', 'message': '', 'reason': 'solicitud_concreta'}

        def review_prediction(self, messages, label):
            return {'consistent': False, 'reason': 'El área no corresponde a una entrega.'}

    monkeypatch.setattr(router, 'sessions', {})
    monkeypatch.setattr(router, 'limiter', router.RateLimiter())
    monkeypatch.setattr(router, '_agent', lambda: ReceptionAgent(object(), Decisions()))
    monkeypatch.setattr('src.agent.reception.predict_message', lambda *args: {
        'label': 'Soporte TI', 'probabilities': {'Soporte TI': .99, 'Logística': .01},
        'recognized_features': 3, 'reason': None})
    before = client.get('/admin/tickets', headers=auth).json()['total']
    response = client.post('/agent/chat', json={'message': 'Mi envío todavía no llegó.'}).json()
    assert response['action'] == 'handoff'
    assert 'ticket_code' not in response
    assert response['suggested_area'] is None
    assert client.get('/admin/tickets', headers=auth).json()['total'] == before
    reviews = client.get('/agent/reviews', headers=auth).json()
    assert reviews['total'] == 1
    assert reviews['items'][0]['prediction']['semantic_review']['consistent'] is False


def test_created_agent_ticket_records_model_fingerprint(client, auth, monkeypatch):
    from api.model import current_model

    class Decisions:
        def decide(self, messages, prediction=None):
            return {'action': 'classify', 'message': '', 'reason': 'solicitud_concreta'}

    model, sha = current_model()
    monkeypatch.setattr(router, 'sessions', {})
    monkeypatch.setattr(router, 'limiter', router.RateLimiter())
    monkeypatch.setattr(router, '_agent', lambda: ReceptionAgent(model, Decisions(), model_sha256=sha))
    response = client.post('/agent/chat', json={'message': 'No puedo ingresar a mi cuenta'}).json()
    assert response['action'] == 'respond'
    ticket = client.get(f"/admin/tickets/{response['ticket_id']}", headers=auth).json()
    assert ticket['modelo_sha256'] == sha


def test_complete_case_creates_ticket_without_second_llm_call(client, auth, monkeypatch):
    class DecisionModel:
        calls = 0

        def decide(self, messages, prediction=None):
            self.calls += 1
            return {'action': 'ask', 'message': 'Pregunta innecesaria', 'assessment': {
                'in_scope': True, 'wants_human': False, 'needs_human_review': False,
                'multiple_unprioritized_issues': False, 'priority_unresolved': False,
                'request_complete': True}}

    decisions = DecisionModel()
    monkeypatch.setattr(router, 'sessions', {})
    monkeypatch.setattr(router, 'limiter', router.RateLimiter())
    monkeypatch.setattr(router, '_agent', lambda: ReceptionAgent(object(), decisions))
    monkeypatch.setattr('src.agent.reception.predict_message', lambda *args: {
        'label': 'Soporte TI', 'probabilities': {'Soporte TI': .95, 'Ventas': .05},
        'recognized_features': 4, 'reason': None})
    response = client.post('/agent/chat', json={
        'message': 'Su plataforma muestra usuario bloqueado al iniciar sesión.'})
    assert response.status_code == 200
    result = response.json()
    assert result['action'] == 'respond'
    assert result['ticket_code'].startswith('TK-')
    assert decisions.calls == 1
    ticket = client.get(f"/admin/tickets/{result['ticket_id']}", headers=auth)
    assert ticket.status_code == 200
    assert ticket.json()['codigo'] == result['ticket_code']
    reviews = client.get('/agent/reviews', headers=auth).json()
    assert reviews['total'] == 0
