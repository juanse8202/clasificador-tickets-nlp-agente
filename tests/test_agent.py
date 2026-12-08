"""Casos de aceptación del agente con LLM y pipeline simulados, sin red ni artefactos."""
from src.agent.reception import AgentSession, JsonlEventLogger, ReceptionAgent


class ScriptedDecisionModel:
    def __init__(self, *actions):
        self.actions = list(actions)
        self.calls = []

    def decide(self, messages, prediction=None):
        self.calls.append({'messages': messages, 'prediction': prediction})
        action, message = self.actions.pop(0)
        return {'action': action, 'reason': 'caso_de_prueba', 'message': message}


def prediction(*args):
    return {'label': 'Soporte TI', 'probabilities': {'Soporte TI': .8, 'Finanzas': .1,
            'Ventas': .04, 'Marketing': .03, 'Logística': .02, 'Atención al Cliente': .01},
            'recognized_features': 3, 'reason': None, 'preprocessing': {'normalized': 'privado'}}


def make_agent(monkeypatch, decision_model, tmp_path):
    monkeypatch.setattr('src.agent.reception.predict_message', prediction)
    return ReceptionAgent(object(), decision_model,
                          JsonlEventLogger(tmp_path / 'events.jsonl'))


def test_valid_request_calls_classifier_tool_and_hands_off_real_label_for_review(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('classify', 'Clasificar.'), ('respond', 'Respuesta'))
    result = make_agent(monkeypatch, decisions, tmp_path).handle('No puedo ingresar a mi cuenta')
    assert result['action'] == 'handoff'
    assert result['status'] == 'handoff'
    assert result['suggested_area'] == 'Soporte TI'
    assert 'Soporte TI' in result['message']
    assert decisions.calls[1]['prediction']['label'] == 'Soporte TI'
    assert 'preprocessing' not in decisions.calls[1]['prediction']


def test_handoff_route_does_not_call_classifier(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('handoff', 'Te atenderá una persona.'))
    result = make_agent(monkeypatch, decisions, tmp_path).handle('Quiero hablar con una persona')
    assert result['action'] == 'handoff'
    assert result['status'] == 'handoff'
    assert len(decisions.calls) == 1


def test_human_can_correct_a_handed_off_classification(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('classify', 'Clasificar.'), ('handoff', 'Revisión humana.'))
    agent = make_agent(monkeypatch, decisions, tmp_path)
    session = AgentSession.new()
    result = agent.handle('No puedo ingresar a mi cuenta', session)
    assert result['status'] == 'handoff'
    reviewed = agent.resolve_handoff(session, 'correct', corrected_area='Atención al Cliente')
    assert reviewed['suggested_area'] == 'Atención al Cliente'
    assert reviewed['status'] == 'completed'


def test_incomplete_request_asks_for_details(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('ask', '¿Qué producto y qué error observas?'))
    session = AgentSession.new()
    result = make_agent(monkeypatch, decisions, tmp_path).handle('No funciona', session)
    assert result['action'] == 'ask'
    assert result['status'] == 'active'
    assert len(session.messages) == 2


def test_out_of_scope_finishes_without_classifier(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('out_of_scope', 'Solo puedo ayudar con tickets.'))
    result = make_agent(monkeypatch, decisions, tmp_path).handle('¿Cuál es la capital de Bolivia?')
    assert result['action'] == 'out_of_scope'
    assert result['status'] == 'completed'
    assert len(decisions.calls) == 1


def test_classifier_failure_hands_off_and_logs_error(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('classify', 'Clasifica.'), ('respond', 'Respuesta'))
    def fail(*args):
        raise RuntimeError('detalle interno')
    monkeypatch.setattr('src.agent.reception.predict_message', fail)
    result = ReceptionAgent(object(), decisions, JsonlEventLogger(tmp_path / 'events.jsonl')) \
        .handle('No puedo ingresar a mi cuenta')
    assert result['action'] == 'handoff'
    assert 'detalle interno' not in result['message']
    event = (tmp_path / 'events.jsonl').read_text(encoding='utf-8')
    assert 'fallo_modelo_o_herramienta' in event
    assert 'RuntimeError' in event
    assert '"executed": true' in event
