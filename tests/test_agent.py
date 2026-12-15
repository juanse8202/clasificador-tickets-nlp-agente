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


def test_valid_request_classifies_once_and_finishes_ready_for_ticket(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('classify', 'Clasificar.'), ('respond', 'Respuesta'))
    result = make_agent(monkeypatch, decisions, tmp_path).handle('No puedo ingresar a mi cuenta')
    assert result['action'] == 'respond'
    assert result['status'] == 'completed'
    assert result['reason'] == 'clasificacion_lista_para_ticket'
    assert result['suggested_area'] == 'Soporte TI'
    assert 'Soporte TI' in result['message']
    assert len(decisions.calls) == 1


def test_handoff_route_does_not_call_classifier(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('handoff', 'Te atenderá una persona.'))
    result = make_agent(monkeypatch, decisions, tmp_path).handle('Quiero hablar con una persona')
    assert result['action'] == 'handoff'
    assert result['status'] == 'handoff'
    assert len(decisions.calls) == 1


def test_human_can_correct_a_handed_off_classification(monkeypatch, tmp_path):
    decisions = ScriptedDecisionModel(('handoff', 'Revisión humana.'))
    agent = make_agent(monkeypatch, decisions, tmp_path)
    session = AgentSession.new()
    result = agent.handle('No puedo ingresar a mi cuenta', session)
    assert result['status'] == 'handoff'
    reviewed = agent.resolve_handoff(session, 'correct', corrected_area='Atención al Cliente')
    assert reviewed['suggested_area'] == 'Atención al Cliente'
    assert reviewed['status'] == 'completed'


def assessment(**changes):
    facts = dict(in_scope=True, wants_human=False, needs_human_review=False,
                 multiple_unprioritized_issues=False, priority_unresolved=False,
                 request_complete=True)
    facts.update(changes)
    return {'action': 'ask', 'reason': 'pregunta_innecesaria',
            'message': '¿Qué causó el bloqueo?', 'assessment': facts}


def test_complete_assessment_overrides_unnecessary_llm_question(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            return assessment()
    agent = make_agent(monkeypatch, DecisionModel(), tmp_path)
    for _ in range(3):
        result = agent.handle('Su plataforma dice usuario bloqueado al iniciar sesión.')
        assert result['reason'] == 'clasificacion_lista_para_ticket'
        assert result['suggested_area'] == 'Soporte TI'


def test_policy_prioritizes_human_request_over_complete_case():
    result = ReceptionAgent._validate_decision(assessment(wants_human=True))
    assert result['action'] == 'handoff'


def test_policy_asks_priority_then_accepts_complete_selected_issue(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            if len(messages) == 1:
                return assessment(multiple_unprioritized_issues=True)
            return assessment()
    agent = make_agent(monkeypatch, DecisionModel(), tmp_path)
    session = AgentSession.new()
    assert agent.handle('No puedo acceder a su plataforma y quiero comprar licencias.', session)['action'] == 'ask'
    result = agent.handle('Primero el acceso: aparece usuario bloqueado.', session)
    assert result['reason'] == 'clasificacion_lista_para_ticket'


def test_ambiguous_single_case_does_not_invent_multiple_problems(monkeypatch, tmp_path):
    monkeypatch.setattr('src.agent.reception.predict_message', lambda *args: {
        'label': 'Soporte TI', 'probabilities': {'Soporte TI': .51, 'Ventas': .49},
        'recognized_features': 3, 'reason': None})
    decisions = ScriptedDecisionModel(('classify', ''))
    result = ReceptionAgent(object(), decisions).handle('No puedo acceder a la plataforma')
    assert result['action'] == 'ask'
    assert 'varios problemas' not in result['message']


def test_policy_rejects_string_booleans():
    import pytest
    with pytest.raises(ValueError):
        ReceptionAgent._validate_decision(assessment(wants_human='false'))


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


def test_unresolved_priority_cannot_handoff_before_priority_question(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            return assessment(multiple_unprioritized_issues=True, priority_unresolved=True)

    agent = make_agent(monkeypatch, DecisionModel(), tmp_path)
    session = AgentSession.new()
    first = agent.handle('No puedo entrar y me cobraron dos veces.', session)
    assert first['action'] == 'ask'
    assert first['reason'] == 'prioridad_entre_areas'
    second = agent.handle('No puedo elegir, ambos son urgentes.', session)
    assert second['action'] == 'handoff'
    assert second['reason'] == 'prioridad_no_resuelta'


def test_incomplete_case_preserves_specific_question():
    decision = assessment(request_complete=False)
    decision['message'] = '¿En qué aplicación ocurre?'
    result = ReceptionAgent._validate_decision(decision)
    assert result['message'] == decision['message']


def test_multiple_issues_preserves_question_with_issue_list():
    decision = assessment(multiple_unprioritized_issues=True)
    decision.update(reason='prioridad_entre_areas', message=(
        '- No puedes ingresar.\n- Se duplicó el cobro.\n¿Cuál atendemos primero?'))
    result = ReceptionAgent._validate_decision(decision)
    assert result['message'] == decision['message']


def test_prediction_clarification_keeps_context_and_does_not_set_priority(monkeypatch):
    seen = []

    def classify(model, text):
        seen.append(text)
        return {'label': 'Soporte TI', 'probabilities': {'Soporte TI': .51, 'Ventas': .49},
                'recognized_features': 3, 'reason': None}

    monkeypatch.setattr('src.agent.reception.predict_message', classify)
    decisions = ScriptedDecisionModel(*[('classify', '')] * 3)
    agent = ReceptionAgent(object(), decisions)
    session = AgentSession.new()
    first = agent.handle('La aplicación se cierra al guardar.', session)
    assert first['reason'] == 'prediccion_poco_separada'
    assert not session.priority_question_asked
    assert session.priority_start_user_index is None
    second = agent.handle('Ocurre en el formulario de pedidos.', session)
    assert second['action'] == 'ask'
    assert seen[1] == 'La aplicación se cierra al guardar.\nOcurre en el formulario de pedidos.'
    third = agent.handle('El formulario queda en blanco.', session)
    assert third['action'] == 'handoff'
    assert session.prediction_clarifications == 2


def test_clear_prediction_after_clarification_completes(monkeypatch):
    calls = []

    def classify(model, text):
        calls.append(text)
        result = prediction()
        if len(calls) == 1:
            result['probabilities'] = {'Soporte TI': .51, 'Ventas': .49}
        return result

    monkeypatch.setattr('src.agent.reception.predict_message', classify)
    agent = ReceptionAgent(object(), ScriptedDecisionModel(('classify', ''), ('classify', '')))
    session = AgentSession.new()
    assert agent.handle('Mi cuenta no abre.', session)['action'] == 'ask'
    assert agent.handle('Dice usuario bloqueado.', session)['action'] == 'respond'


def test_probability_margin_is_not_correctness_or_issue_count():
    agent = ReceptionAgent(None, None)
    assert agent._is_ambiguous({'probabilities': {'Soporte TI': .48, 'Ventas': .45}})
    assert not agent._is_ambiguous({'probabilities': {'Soporte TI': .80, 'Ventas': .10}})


def test_semantic_disagreement_blocks_high_margin_prediction(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            return assessment()

        def review_prediction(self, messages, label):
            assert label == 'Soporte TI'
            assert messages[0]['content'] == 'El pedido no llegó.'
            return {'consistent': False, 'reason': 'La solicitud es de entrega.'}

    session = AgentSession.new()
    agent = make_agent(monkeypatch, DecisionModel(), tmp_path)
    result = agent.handle('El pedido no llegó.', session)
    assert result['action'] == 'handoff'
    assert result['reason'] == 'area_no_coherente_con_solicitud'
    assert result['suggested_area'] is None
    assert session.pending_prediction['label'] == 'Soporte TI'
    assert session.pending_prediction['semantic_review']['consistent'] is False


def test_valid_semantic_review_keeps_pipeline_label(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            return assessment()

        def review_prediction(self, messages, label):
            return {'consistent': True, 'reason': 'Es un problema de acceso.'}

    result = make_agent(monkeypatch, DecisionModel(), tmp_path).handle('No puedo entrar.')
    assert result['action'] == 'respond'
    assert result['suggested_area'] == 'Soporte TI'


def test_semantic_review_failure_goes_to_human(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            return assessment()

        def review_prediction(self, messages, label):
            raise TimeoutError('servicio no disponible')

    result = make_agent(monkeypatch, DecisionModel(), tmp_path).handle('No puedo entrar.')
    assert result['action'] == 'handoff'
    assert result['reason'] == 'fallo_modelo_o_herramienta'


def test_semantic_agreement_can_resolve_unnecessary_secondary_question(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            result = assessment(request_complete=False)
            result['message'] = '¿Qué error aparece al ingresar?'
            return result

        def review_prediction(self, messages, label):
            return {'consistent': True, 'reason': 'El acceso ya permite enrutar a soporte.'}

    result = make_agent(monkeypatch, DecisionModel(), tmp_path).handle('No puedo ingresar a mi cuenta')
    assert result['action'] == 'respond'
    assert result['suggested_area'] == 'Soporte TI'


def test_vague_request_keeps_question_when_review_cannot_confirm_area(monkeypatch, tmp_path):
    class DecisionModel:
        def decide(self, messages, prediction=None):
            result = assessment(request_complete=False)
            result['message'] = '¿Qué no funciona?'
            return result

        def review_prediction(self, messages, label):
            return {'consistent': False, 'needs_clarification': True,
                    'reason': 'No se identifica el objeto del problema.'}

    result = make_agent(monkeypatch, DecisionModel(), tmp_path).handle('No funciona')
    assert result['action'] == 'ask'
    assert result['message'] == '¿Qué no funciona?'
    assert result['suggested_area'] is None
