"""Flujo de recepción: decisión del LLM, herramienta de clasificación y derivación humana."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Callable
from uuid import uuid4

from src.models.predict_cli import predict_message
from src.nlp.preprocessing import normalize

MAX_MESSAGE_CHARS = 2000
MAX_HISTORY_TURNS = 8
ALLOWED_ACTIONS = {'ask', 'classify', 'handoff', 'out_of_scope', 'respond'}
DEPARTMENTS = {'Atención al Cliente', 'Finanzas', 'Logística', 'Marketing', 'Soporte TI', 'Ventas'}
GREETINGS = {'hola', 'buenos dias', 'buenas tardes', 'buenas noches', 'ayuda'}


@dataclass
class AgentSession:
    """Estado de una conversación; el integrador puede serializarlo entre solicitudes."""
    id: str
    messages: list[dict]
    status: str = 'active'
    pending_prediction: dict | None = None
    priority_question_asked: bool = False
    priority_start_user_index: int | None = None
    priority_detail_question_asked: bool = False

    @classmethod
    def new(cls) -> 'AgentSession':
        return cls(id=str(uuid4()), messages=[])


class JsonlEventLogger:
    """Registra decisiones y resultados sin guardar el texto original del cliente."""
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def write(self, event: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + '\n')


class ReceptionAgent:
    def __init__(self, model, decision_model: Callable | object,
                 logger: JsonlEventLogger | None = None, ambiguity_margin: float = 0.10):
        self.model = model
        self.decision_model = decision_model
        self.logger = logger
        self.ambiguity_margin = ambiguity_margin

    def handle(self, message: str, session: AgentSession | None = None) -> dict:
        session = session or AgentSession.new()
        trace_id = str(uuid4())
        if session.status != 'active':
            raise ValueError('La conversación ya terminó; inicia una sesión nueva.')
        if not isinstance(message, str) or not message.strip():
            return self._finish(session, trace_id, 'ask', 'entrada_vacia',
                                'Escribe brevemente qué necesitas.', None)
        if len(message) > MAX_MESSAGE_CHARS:
            return self._finish(session, trace_id, 'ask', 'entrada_supera_limite',
                                f'El mensaje supera {MAX_MESSAGE_CHARS} caracteres; resúmelo, por favor.', None)

        session.messages.append({'role': 'user', 'content': message.strip()})
        session.messages = session.messages[-(MAX_HISTORY_TURNS * 2):]
        normalized = normalize(message)
        if not normalized or normalized in GREETINGS:
            decision = {'action': 'ask', 'reason': 'saludo_o_sin_detalle',
                        'message': 'Hola. Cuéntame qué problema o solicitud necesitas gestionar.'}
            return self._finish(session, trace_id, **decision, prediction=None)

        prediction = None
        tool_executed = False
        try:
            decision = self.decision_model.decide(session.messages, prediction=None)
            decision = self._validate_decision(decision)
            if (decision['action'] == 'ask'
                    and decision['reason'] == 'prioridad_entre_areas'):
                session.priority_question_asked = True
                session.priority_start_user_index = sum(
                    item['role'] == 'user' for item in session.messages)
            elif (decision['action'] == 'ask'
                  and decision['reason'] == 'detalle_problema_prioritario'):
                session.priority_detail_question_asked = True
            if decision['action'] == 'classify':
                user_messages = [item['content'] for item in session.messages
                                 if item['role'] == 'user']
                # Classify the selected issue and its follow-up details, while the API
                # still stores the full conversation on the ticket.
                focus_start = session.priority_start_user_index
                focused_messages = (user_messages[focus_start:]
                                    if focus_start is not None else user_messages)
                ticket_text = '\n'.join(focused_messages)
                tool_executed = True
                prediction = predict_message(self.model, ticket_text)
                if prediction['label'] is None:
                    decision = {'action': 'ask', 'reason': 'sin_vocabulario_reconocido',
                                'message': 'No reconocí términos suficientes. ¿Puedes describir el producto o servicio y qué ocurre?'}
                elif self._is_ambiguous(prediction):
                    if not session.priority_question_asked:
                        session.priority_question_asked = True
                        session.priority_start_user_index = len(user_messages)
                        decision = {
                            'action': 'ask',
                            'reason': 'prioridad_entre_areas',
                            'message': ('Quiero entender cuál incidente es más importante para ti. '
                                        '¿Cuál de los problemas que mencionaste quieres resolver primero? '
                                        'Describe brevemente qué ocurrió; no necesitas saber qué área debe atenderlo.'),
                        }
                    elif not session.priority_detail_question_asked:
                        session.priority_detail_question_asked = True
                        decision = {
                            'action': 'ask',
                            'reason': 'detalle_problema_prioritario',
                            'message': ('Gracias. Para dirigir bien el ticket, cuéntame un poco más '
                                        'sobre ese problema: ¿qué ocurrió exactamente y qué esperabas que pasara?'),
                        }
                    else:
                        decision = {'action': 'handoff', 'reason': 'prediccion_ambigua',
                                    'message': 'Con los detalles disponibles aún no puedo identificar una ruta clara. Dejaré el caso para revisión de una persona.'}
                else:
                    decision = self._validate_decision(
                        self.decision_model.decide(session.messages,
                                                   prediction=_decision_context(prediction)))
                    if decision['action'] == 'classify':
                        # The tool already ran. Report its real result instead of treating
                        # a redundant model choice as a technical failure.
                        decision = {'action': 'respond', 'reason': 'clasificacion_completada',
                                    'message': ''}
                    if decision['action'] == 'classify':
                        raise ValueError('El modelo solicitó repetir una herramienta; límite de una llamada alcanzado.')
                    if decision['action'] == 'respond':
                        # La API crea automáticamente el ticket cuando la clasificación es clara.
                        decision = {
                            'action': 'respond',
                            'reason': 'clasificacion_lista_para_ticket',
                            'message': f"La clasificación sugiere el área {prediction['label']}.",
                        }
        except Exception as exc:
            status_code = getattr(getattr(exc, 'response', None), 'status_code', None)
            error_type = type(exc).__name__
            if isinstance(exc, ValueError):
                # The detail is internal validation text, not the customer's message.
                error_type = f'{error_type}: {str(exc)[:180]}'
            if status_code is not None:
                response_type = ''
                response_message = ''
                try:
                    provider_error = exc.response.json().get('error', {})
                    if isinstance(provider_error, dict):
                        response_type = str(provider_error.get('type', ''))[:80]
                        response_message = ' '.join(
                            str(provider_error.get('message', '')).split())[:240]
                except (AttributeError, ValueError):
                    pass
                details = ', '.join(part for part in (response_type, response_message) if part)
                suffix = f', {details}' if details else ''
                error_type = f'{error_type} (HTTP {status_code}{suffix})'
            decision = {'action': 'handoff', 'reason': 'fallo_modelo_o_herramienta',
                        'message': 'No pude completar el flujo automático por un problema técnico. Tu solicitud requiere revisión manual.',
                        'error': error_type}
        return self._finish(session, trace_id, **decision, prediction=prediction,
                            tool_executed=tool_executed)

    def resolve_handoff(self, session: AgentSession, resolution: str,
                        corrected_area: str | None = None) -> dict:
        """Registra la aprobación, corrección o rechazo humano de una derivación."""
        if session.status != 'handoff':
            raise ValueError('La sesión no está pendiente de revisión humana.')
        if resolution not in {'approve', 'correct', 'reject'}:
            raise ValueError('resolution debe ser approve, correct o reject.')
        if resolution == 'approve' and not (session.pending_prediction or {}).get('label'):
            raise ValueError('No hay una predicción que pueda aprobarse; corrige o rechaza el caso.')
        if resolution == 'correct' and corrected_area not in DEPARTMENTS:
            raise ValueError('La corrección debe ser una de las seis áreas conocidas.')
        if resolution == 'approve':
            area = session.pending_prediction['label']
            message = f'Una persona revisó y aprobó el área sugerida: {area}.'
        elif resolution == 'correct':
            area = corrected_area
            message = f'Una persona revisó la solicitud y corrigió el área a: {area}.'
        else:
            area = None
            message = 'Una persona revisó la solicitud y rechazó la clasificación automática.'
        session.status = 'completed'
        event = {'timestamp': datetime.now(timezone.utc).isoformat(), 'trace_id': str(uuid4()),
                 'session_id': session.id, 'route': 'human_review', 'reason': resolution,
                 'decision_provider': getattr(self.decision_model, 'provider_name',
                                              type(self.decision_model).__name__),
                 'decision_model': getattr(self.decision_model, 'model', None),
                 'tools': [], 'human_resolution': resolution, 'area': area, 'error': None}
        if self.logger:
            self.logger.write(event)
        return {'session_id': session.id, 'trace_id': event['trace_id'],
                'status': session.status, 'action': 'human_review',
                'message': message, 'suggested_area': area, 'reason': resolution}

    @staticmethod
    def _validate_decision(decision: dict) -> dict:
        if not isinstance(decision, dict) or decision.get('action') not in ALLOWED_ACTIONS:
            raise ValueError('El modelo eligió una ruta no permitida.')
        clean = {'action': decision['action'],
                 'reason': str(decision.get('reason', ''))[:160],
                 'message': str(decision.get('message', ''))[:500]}
        if clean['action'] in {'ask', 'respond', 'out_of_scope', 'handoff'} and not clean['message']:
            raise ValueError('La ruta requiere un mensaje para el usuario.')
        return clean

    def _is_ambiguous(self, prediction: dict) -> bool:
        ranked = sorted(prediction['probabilities'].values(), reverse=True)
        # Heurística operativa, no umbral de confianza ni probabilidad calibrada.
        return len(ranked) > 1 and ranked[0] - ranked[1] < self.ambiguity_margin

    def _finish(self, session: AgentSession, trace_id: str, action: str,
                reason: str, message: str, prediction: dict | None,
                error: str | None = None, tool_executed: bool = False) -> dict:
        if action == 'handoff':
            session.status = 'handoff'
            session.pending_prediction = _safe_prediction(prediction)
        elif action in {'respond', 'out_of_scope'}:
            session.status = 'completed'
        if action == 'ask':
            session.messages.append({'role': 'assistant', 'content': message})
        event = {'timestamp': datetime.now(timezone.utc).isoformat(), 'trace_id': trace_id,
                 'session_id': session.id, 'route': action, 'reason': reason,
                 'input_sha256': hashlib.sha256(
                     session.messages[-1]['content'].encode('utf-8')).hexdigest()
                     if session.messages and session.messages[-1]['role'] == 'user' else None,
                 'decision_provider': getattr(self.decision_model, 'provider_name',
                                              type(self.decision_model).__name__),
                 'decision_model': getattr(self.decision_model, 'model', None),
                 'tools': [{'name': 'classify_ticket', 'executed': tool_executed,
                            'result': _safe_prediction(prediction)}],
                 'error': error}
        if self.logger:
            self.logger.write(event)
        return {'session_id': session.id, 'trace_id': trace_id, 'status': session.status,
                'action': action, 'message': message,
                'suggested_area': (prediction.get('label')
                                   if prediction and action != 'ask' else None),
                'prediction': _safe_prediction(prediction), 'reason': reason}


def _safe_prediction(prediction: dict | None) -> dict | None:
    if prediction is None:
        return None
    return {'label': prediction.get('label'), 'probabilities': prediction.get('probabilities'),
            'recognized_features': prediction.get('recognized_features'),
            'reason': prediction.get('reason')}


def _decision_context(prediction: dict) -> dict:
    """Solo comparte con el LLM la información necesaria para decidir la ruta."""
    return {'label': prediction.get('label'),
            'probabilities': prediction.get('probabilities'),
            'recognized_features': prediction.get('recognized_features'),
            'reason': prediction.get('reason')}
