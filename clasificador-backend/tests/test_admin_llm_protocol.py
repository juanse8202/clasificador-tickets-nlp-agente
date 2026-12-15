"""Pruebas del protocolo HTTP real, sin red ni gasto en Anthropic."""
import json

import httpx
import pytest

from api.db import connect, now
from api.routers import admin_assistant as router
from src.agent.admin import AdminDecisionModel
from src.agent.llm import AnthropicDecisionModel, LLMResponseError


def response(body):
    return httpx.Response(200, request=httpx.Request('POST', 'https://example.test'), json=body)


def test_admin_uses_api_schema_and_reception_keeps_existing_protocol(monkeypatch):
    sent = []
    def post(url, **kwargs):
        sent.append(kwargs['json'])
        return response({'content': [{'type': 'text', 'text': '{"action":"finish","message":"Listo"}'}],
                         'stop_reason': 'end_turn'})
    monkeypatch.setattr(httpx, 'post', post)
    assert AdminDecisionModel(api_key='test').next_step([], [])['action'] == 'finish'
    schema = sent[0]['output_config']['format']
    assert schema['type'] == 'json_schema'
    assert schema['schema']['properties']['action']['enum'] == ['tool', 'finish']
    assert schema['schema']['additionalProperties'] is False
    AnthropicDecisionModel(api_key='test')._request('test', {}, 100)
    assert 'output_config' not in sent[1]


@pytest.mark.parametrize('stop,code', [('max_tokens', 'truncated_response'), ('refusal', 'refused_response')])
def test_incomplete_decision_is_never_executed(monkeypatch, stop, code):
    monkeypatch.setattr(httpx, 'post', lambda *a, **kw: response({
        'content': [{'type': 'text', 'text': '{"action":"tool","tool":"list_areas","arguments":{}}'}],
        'stop_reason': stop}))
    with pytest.raises(LLMResponseError) as failure:
        AdminDecisionModel(api_key='test').next_step([], [])
    assert failure.value.code == code


@pytest.mark.parametrize('propose', [False, True])
def test_admin_http_protocol_completes_query_or_proposal_without_assigning(client, auth, monkeypatch, propose):
    router.sessions.clear()
    router.limiter.reset()
    with connect() as conn:
        area = conn.execute("SELECT id FROM areas WHERE nombre='Finanzas'").fetchone()[0]
        conn.execute('INSERT INTO tickets (codigo,cliente_nombre,mensaje,area_id,estado,creado_en,actualizado_en) '
                     "VALUES ('PROTOCOL-1','Cliente ficticio','Cobro duplicado',?,'nuevo',?,?)",
                     (area, now(), now()))
        conn.commit()
    calls = []
    def post(url, **kwargs):
        body = kwargs['json']
        assert 'output_config' in body
        payload = json.loads(body['messages'][0]['content'])
        observations = payload['observations_this_turn']
        calls.append(len(observations))
        if not observations:
            step = {'action': 'tool', 'tool': 'list_areas', 'arguments': {}}
        elif len(observations) == 1:
            observed = next(a['id'] for a in observations[0]['result']['areas'] if a['nombre'] == 'Finanzas')
            step = {'action': 'tool', 'tool': 'list_tickets',
                    'arguments': {'area_id': observed, 'unassigned': True, 'status': 'nuevo'}}
        elif not propose:
            assert observations[-1]['result']['total'] == 1
            step = {'action': 'finish', 'message': 'Hay un ticket nuevo sin asignar en Finanzas.'}
        elif len(observations) == 2:
            step = {'action': 'tool', 'tool': 'employee_workload', 'arguments': {'area_id': area}}
        else:
            step = {'action': 'tool', 'tool': 'propose_assignments', 'arguments': {'area_id': area}}
        return response({'content': [{'type': 'text', 'text': json.dumps(step)}], 'stop_reason': 'end_turn'})
    monkeypatch.setattr(httpx, 'post', post)
    monkeypatch.setattr(router, 'decision_model', lambda: AdminDecisionModel(api_key='test'))
    result = client.post('/admin/assistant/chat', headers=auth, json={
        'message': 'Propón un reparto de Finanzas' if propose else 'Muéstrame los tickets nuevos de Finanzas'
    }).json()
    assert result['error'] is False
    if propose:
        assert len(result['proposal']['assignments']) == 1
        assert calls == [0, 1, 2, 3]
    else:
        assert result['proposal'] is None and 'un ticket' in result['message']
        assert calls == [0, 1, 2]
    with connect() as conn:
        ticket = conn.execute("SELECT estado,empleado_id FROM tickets WHERE codigo='PROTOCOL-1'").fetchone()
        assert ticket['estado'] == 'nuevo' and ticket['empleado_id'] is None


def test_invalid_json_is_diagnosed_without_leaking_provider_text(monkeypatch):
    monkeypatch.setattr(httpx, 'post', lambda *a, **kw: response({
        'content': [{'type': 'text', 'text': 'private invalid response'}], 'stop_reason': 'end_turn'}))
    with pytest.raises(LLMResponseError) as error:
        AdminDecisionModel(api_key='test').next_step([], [])
    assert str(error.value) == 'invalid_json'
