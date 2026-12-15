"""Contrato de Anthropic simulado: sin red, claves reales ni consumo de API."""
import json

import httpx
import pytest

from src.agent.llm import AnthropicDecisionModel


@pytest.mark.parametrize('invalid', [False, True])
def test_anthropic_assessment_contract(monkeypatch, invalid):
    assessment = dict(in_scope=True, wants_human=False, needs_human_review=False,
                      multiple_unprioritized_issues=False, priority_unresolved=False,
                      request_complete=True)
    if invalid:
        assessment['request_complete'] = 'true'
    decision = dict(action='classify', reason='solicitud_concreta', message='',
                    assessment=assessment)

    def post(url, **kwargs):
        assert url == 'https://api.anthropic.com/v1/messages'
        assert kwargs['json']['temperature'] == 0
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'content': [{'type': 'text', 'text': json.dumps(decision)}]})

    monkeypatch.setattr('src.agent.llm.httpx.post', post)
    model = AnthropicDecisionModel(api_key='clave-ficticia')
    if invalid:
        with pytest.raises(ValueError, match='booleanos'):
            model.decide([{'role': 'user', 'content': 'No puedo entrar a su plataforma'}])
    else:
        assert model.decide([])['assessment']['request_complete'] is True


@pytest.mark.parametrize('value', [True, False, 'true'])
def test_semantic_review_requires_boolean_and_does_not_send_probabilities(monkeypatch, value):
    def post(url, **kwargs):
        payload = json.loads(kwargs['json']['messages'][0]['content'])
        assert payload['proposed_area'] == 'Soporte TI'
        assert 'probabilities' not in payload
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'content': [{'type': 'text', 'text': json.dumps({
                'consistent': value, 'needs_clarification': False, 'reason': 'revisión'})}]})

    monkeypatch.setattr('src.agent.llm.httpx.post', post)
    model = AnthropicDecisionModel(api_key='clave-ficticia')
    if isinstance(value, str):
        with pytest.raises(ValueError, match='booleano'):
            model.review_prediction([], 'Soporte TI')
    else:
        assert model.review_prediction([], 'Soporte TI')['consistent'] is value
