import json
import time

import pytest
import httpx

from api.db import connect, now
from api.routers import admin_assistant as router
from api.services import admin_assistant as service


@pytest.fixture(autouse=True)
def reset_assistant():
    router.sessions.clear()
    router.limiter.reset()


def seed():
    with connect() as conn:
        area = conn.execute("SELECT id FROM areas WHERE nombre='Logística'").fetchone()[0]
        employees = [r[0] for r in conn.execute('SELECT id FROM empleados WHERE area_id=? ORDER BY id', (area,))]
        for i in range(3):
            conn.execute('INSERT INTO tickets (codigo,cliente_nombre,mensaje,area_id,estado,creado_en,actualizado_en) '
                         "VALUES (?, 'Cliente ficticio', 'Entrega pendiente', ?, 'nuevo', ?, ?)",
                         (f'TEST-{i}', area, now(), now()))
        # Primer empleado tiene dos tickets; el reparto debe compensar la carga.
        for i in range(2):
            conn.execute('INSERT INTO tickets (codigo,cliente_nombre,mensaje,area_id,empleado_id,estado,creado_en,actualizado_en) '
                         "VALUES (?, 'Cliente ficticio', 'Caso abierto', ?, ?, 'asignado', ?, ?)",
                         (f'OPEN-{i}', area, employees[0], now(), now()))
        conn.commit()
    return area, employees


def proposal(area):
    with connect() as conn:
        return service.create_proposal(conn, area, 20)['proposal']


def resolve(client, auth, plan, action='confirm'):
    return client.post(f"/admin/assistant/proposals/{plan['id']}/resolve", headers=auth, json={'action': action})


def test_all_assistant_routes_require_admin(client):
    assert client.get('/admin/assistant/proposals').status_code == 401
    assert client.post('/admin/assistant/chat', json={'message': 'Hola'}).status_code == 401
    assert client.post('/admin/assistant/proposals/id/resolve', json={'action': 'confirm'}).status_code == 401


def test_proposal_does_not_change_tickets_and_balances_by_actual_load(client, auth):
    area, employees = seed()
    plan = proposal(area)
    assert [a['empleado_id'] for a in plan['assignments']] == [employees[1], employees[1], employees[0]]
    assert [e['abiertos'] for e in plan['projected_workload']] == [3, 2]
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE estado='nuevo' AND empleado_id IS NULL").fetchone()[0] == 3
        assert conn.execute('SELECT COUNT(*) FROM eventos_ticket').fetchone()[0] == 0
    assert client.get('/admin/assistant/proposals', headers=auth).json()[0]['id'] == plan['id']


def test_confirm_is_atomic_audited_and_idempotent(client, auth):
    area, _ = seed()
    plan = proposal(area)
    assert resolve(client, auth, plan).json()['status'] == 'applied'
    assert resolve(client, auth, plan).json()['already_applied'] is True
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE estado='asignado'").fetchone()[0] == 5
        events = conn.execute("SELECT * FROM eventos_ticket WHERE tipo='asignacion_asistente'").fetchall()
        assert len(events) == 3
        assert all(json.loads(e['detalle'])['proposal_id'] == plan['id'] and e['actor'] == 'admin' for e in events)
    assert client.get('/admin/assistant/proposals', headers=auth).json() == []


def test_cancel_cannot_later_confirm(client, auth):
    area, _ = seed()
    plan = proposal(area)
    assert resolve(client, auth, plan, 'cancel').json()['status'] == 'cancelled'
    assert resolve(client, auth, plan).status_code == 409
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE estado='nuevo'").fetchone()[0] == 3


@pytest.mark.parametrize('change', ['ticket', 'workload', 'employee', 'area', 'expired'])
def test_changed_or_expired_plan_never_applies_stale_assignments(client, auth, change):
    area, employees = seed()
    plan = proposal(area)
    with connect() as conn:
        if change == 'ticket':
            conn.execute("UPDATE tickets SET estado='cerrado' WHERE codigo='TEST-0'")
        elif change == 'workload':
            conn.execute("UPDATE tickets SET estado='resuelto' WHERE codigo='OPEN-0'")
        elif change == 'employee':
            conn.execute('UPDATE empleados SET activo=0 WHERE id=?', (employees[1],))
        elif change == 'area':
            conn.execute('UPDATE areas SET activa=0 WHERE id=?', (area,))
        else:
            conn.execute('UPDATE admin_agent_proposals SET expires_at=? WHERE id=?', (time.time() - 1, plan['id']))
        conn.commit()
    assert resolve(client, auth, plan).status_code == 409
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE codigo LIKE 'TEST-%' AND empleado_id IS NOT NULL").fetchone()[0] == 0
    assert client.get('/admin/assistant/proposals', headers=auth).json() == []


def test_batch_rolls_back_even_if_second_update_fails(client, auth, monkeypatch):
    area, _ = seed()
    plan = proposal(area)
    original = service.update_ticket
    calls = []
    def failing(conn, ticket_id, changes, **kwargs):
        calls.append(ticket_id)
        original(conn, ticket_id, changes, **kwargs)
        if len(calls) == 2:
            raise RuntimeError('Fallo simulado a mitad del lote')
    monkeypatch.setattr(service, 'update_ticket', failing)
    with pytest.raises(RuntimeError):
        resolve(client, auth, plan)
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE codigo LIKE 'TEST-%' AND empleado_id IS NOT NULL").fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM eventos_ticket').fetchone()[0] == 0
        assert conn.execute('SELECT status FROM admin_agent_proposals WHERE id=?', (plan['id'],)).fetchone()[0] == 'pending'


def test_skip_review_closed_and_inactive_employees(client):
    area, employees = seed()
    with connect() as conn:
        conn.execute("UPDATE tickets SET requiere_revision=1 WHERE codigo='TEST-0'")
        conn.execute("UPDATE tickets SET estado='cerrado' WHERE codigo='TEST-1'")
        conn.execute('UPDATE empleados SET activo=0 WHERE id=?', (employees[1],))
        conn.commit()
    plan = proposal(area)
    assert len(plan['assignments']) == 1
    assert plan['assignments'][0]['codigo'] == 'TEST-2'
    assert plan['assignments'][0]['empleado_id'] == employees[0]


def test_tools_are_read_only_constrained_and_omit_customer_content(client):
    area, _ = seed()
    with connect() as conn:
        tools = service.AdminTools(conn)
        assert 'error' in tools.run('execute_sql', {'sql': 'DELETE FROM tickets'})
        assert 'error' in tools.run('propose_assignments', {'area_id': area})
        tools.run('list_areas', {})
        assert 'error' in tools.run('propose_assignments', {'area_id': area})
        assert 'error' in tools.run('list_tickets', {'status': "nuevo'; DELETE FROM tickets"})
        assert 'error' in tools.run('list_tickets', {'area_id': True})
        result = tools.run('list_tickets', {'area_id': area, 'limit': 1})
        assert result['total'] == 5 and result['truncated'] is True
        assert not {'mensaje', 'cliente_nombre', 'cliente_email'} & result['tickets'][0].keys()
        assert conn.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] == 5


def test_react_uses_observations_to_choose_next_tool_and_stops_for_confirmation(client, auth, monkeypatch):
    area, _ = seed()
    calls = []
    class Model:
        def next_step(self, messages, observations):
            calls.append(len(observations))
            if not observations:
                return {'action': 'tool', 'tool': 'list_areas', 'arguments': {}}
            observed_area = next(a['id'] for a in observations[0]['result']['areas'] if a['nombre'] == 'Logística')
            steps = [('list_tickets', {'area_id': observed_area, 'unassigned': True}),
                     ('employee_workload', {'area_id': observed_area}),
                     ('propose_assignments', {'area_id': observed_area})]
            name, args = steps[len(observations) - 1]
            return {'action': 'tool', 'tool': name, 'arguments': args}
    monkeypatch.setattr(router, 'decision_model', Model)
    data = client.post('/admin/assistant/chat', headers=auth, json={'message': 'Propón un reparto de Logística'}).json()
    assert calls == [0, 1, 2, 3]
    assert data['proposal']['area_id'] == area and len(data['observations']) == 4
    assert 'no se modificó' in data['message']
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE estado='nuevo'").fetchone()[0] == 3


def test_loop_is_bounded_and_provider_failure_is_safe(client, auth, monkeypatch):
    class RepeatingModel:
        def next_step(self, messages, observations):
            return {'action': 'tool', 'tool': 'list_areas', 'arguments': {}}
    monkeypatch.setattr(router, 'decision_model', RepeatingModel)
    data = client.post('/admin/assistant/chat', headers=auth, json={'message': 'Consulta'}).json()
    assert len(data['observations']) == 6 and 'límite' in data['message']
    class BrokenModel:
        def next_step(self, messages, observations):
            raise RuntimeError('No exponer detalles internos')
    monkeypatch.setattr(router, 'decision_model', BrokenModel)
    data = client.post('/admin/assistant/chat', headers=auth, json={'message': 'Consulta'}).json()
    assert data['error'] is True and 'RuntimeError' not in data['message']


def test_resolution_rejects_arbitrary_assignment_payload(client, auth):
    area, _ = seed()
    plan = proposal(area)
    response = client.post(f"/admin/assistant/proposals/{plan['id']}/resolve", headers=auth,
                           json={'action': 'confirm', 'assignments': [{'ticket_id': 999}]})
    assert response.status_code == 422


@pytest.mark.parametrize('failure,code', [
    ('timeout', 'provider_timeout'),
    (429, 'provider_rate_limit'),
    (401, 'provider_auth'),
    (503, 'provider_unavailable'),
    ('json', 'invalid_model_response'),
])
def test_failure_reports_cause_without_exposing_data_or_assigning(
        client, auth, monkeypatch, caplog, failure, code):
    seed()
    secret = 'sensitive-provider-response'
    class Model:
        def next_step(self, messages, observations):
            if not observations:
                return {'action': 'tool', 'tool': 'list_areas', 'arguments': {}}
            if failure == 'timeout':
                raise httpx.ReadTimeout(secret)
            if failure == 'json':
                raise ValueError(secret)
            response = httpx.Response(failure, request=httpx.Request('POST', 'https://example.test'),
                                      text=secret)
            response.raise_for_status()
    monkeypatch.setattr(router, 'decision_model', Model)
    result = client.post('/admin/assistant/chat', headers=auth,
                         json={'message': 'Propón un reparto de Logística'}).json()
    assert result['error'] is True and result['error_code'] == code
    assert result['proposal'] is None and len(result['observations']) == 1
    assert 'No se aplicó ninguna asignación' in result['message']
    assert secret not in json.dumps(result) and secret not in caplog.text
    assert code in caplog.text
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets WHERE codigo LIKE 'TEST-%' AND empleado_id IS NULL").fetchone()[0] == 3
        assert conn.execute('SELECT COUNT(*) FROM admin_agent_proposals').fetchone()[0] == 0
