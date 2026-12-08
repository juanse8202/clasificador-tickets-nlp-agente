"""Adaptador pequeño para solicitar decisiones estructuradas a Claude."""
from __future__ import annotations

import json
import os
import re

import httpx


class AnthropicDecisionModel:
    """Pide al LLM elegir una ruta; nunca le entrega acceso directo a herramientas."""
    provider_name = 'anthropic'

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 timeout: float = 20.0):
        self.api_key = api_key or os.getenv('ANTHROPIC_API_KEY')
        self.model = model or os.getenv('AGENT_MODEL', 'claude-haiku-4-5-20251001')
        self.timeout = timeout
        if not self.api_key:
            raise ValueError('Configura ANTHROPIC_API_KEY para habilitar decisiones con LLM.')

    def decide(self, messages: list[dict], prediction: dict | None = None) -> dict:
        system = (
            'If prediction is not null, classification already ran. Never choose classify again; '
            'choose respond or handoff. '
            'Eres un agente de recepción para tickets de clientes en español. Decide una sola ruta '
            'entre ask, classify, handoff, out_of_scope y respond. Usa classify solo cuando el '
            'cliente describió una solicitud concreta dentro de soporte, finanzas, ventas, marketing, '
            'atención al cliente o logística. Si describe problemas distintos que podrían pertenecer '
            'a más de un área, usa ask antes de clasificar, enumera todos los problemas en palabras '
            'del cliente (no nombres las áreas) y pregunta cuál problema debe atenderse primero; '
            'usa reason="prioridad_entre_areas". La elección de prioridad por sí sola no basta '
            'para clasificar si solo repite el título del problema: en ese caso pregunta qué ocurrió '
            'concretamente, qué producto/pedido/servicio estaba usando y qué esperaba que pasara; '
            'usa reason="detalle_problema_prioritario". Si la persona ya eligió una prioridad y '
            'dio detalles suficientes, clasifica ese problema principal y conserva los demás como contexto. Si dice que ambos '
            'son igual de urgentes, no puede elegir, o la prioridad sigue sin estar clara tras la '
            'pregunta, usa handoff. Usa ask también si faltan datos; handoff si solicita una persona '
            'o hay riesgo/urgencia; out_of_scope para temas ajenos a recibir y enrutar tickets. '
            'Nunca inventes el resultado de clasificación. '
            'Responde en español claro y breve. Haz como máximo una pregunta principal por turno. '
            'Pide primero el dato que permita entender y enrutar el problema; pregunta por cantidad, '
            'fecha u otros detalles solo si son necesarios y deja claro que son opcionales cuando '
            'el cliente podría no saberlos. Para facilitar la respuesta, puedes incluir una plantilla '
            'muy breve y opcional para copiar y completar, por ejemplo: '
            '"Esperaba recibir __ y recibí __. Ocurrió en __ pedidos (si lo sabes)." '
            'No presentes plantillas como opciones cerradas ni exijas que el cliente copie el formato. '
            'No preguntes varios datos secundarios en una lista larga. No amontones varios temas '
            'en un párrafo: si mencionas varias incidencias u opciones, pon cada una en una línea '
            'con viñeta. Si agregas un dato opcional después de la pregunta principal, sepáralo '
            'en otro párrafo con una línea en blanco; no lo pegues a la pregunta en la misma frase. '
            'Usa saltos '
            'de línea dentro de message; la interfaz los conserva. Evita encabezados, tablas y '
            'formato Markdown complejo. Devuelve únicamente JSON con action, reason y message. '
            'No solicites datos sensibles.'
        )
        payload = {'conversation': messages, 'prediction': prediction,
                   'allowed_actions': ['ask', 'classify', 'handoff', 'out_of_scope', 'respond']}
        response = httpx.post(
            'https://api.anthropic.com/v1/messages',
            headers={'x-api-key': self.api_key, 'anthropic-version': '2023-06-01',
                     'content-type': 'application/json'},
            json={'model': self.model, 'max_tokens': 300,
                  'system': system, 'messages': [{'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]},
            timeout=self.timeout,
        )
        response.raise_for_status()
        body = response.json()
        text = ''.join(part.get('text', '') for part in body.get('content', [])
                       if part.get('type') == 'text').strip()
        # Claude may wrap the requested JSON in Markdown or short prose.
        unfenced = re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$', '', text.strip(),
                          flags=re.IGNORECASE)
        start, end = unfenced.find('{'), unfenced.rfind('}')
        if start >= 0 and end > start:
            text = unfenced[start:end + 1]
        try:
            decision = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError('El LLM no devolvió una decisión JSON válida.') from exc
        if not isinstance(decision, dict):
            raise ValueError('La decisión del LLM debe ser un objeto JSON.')
        message = decision.get('message')
        if isinstance(message, str):
            # Preserve the optional follow-up as a separate paragraph even if the
            # model returns it on the same line as the main question.
            decision['message'] = re.sub(
                r'([?.!])\s+(?=(?:si lo sabes|si sabes|si conoces|'
                r'si tienes ese dato|como dato opcional)\b)',
                r'\1\n\n', message, flags=re.IGNORECASE)
        return decision
