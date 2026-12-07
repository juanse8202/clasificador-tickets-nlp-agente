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
            'atención al cliente o logística. Usa ask si faltan datos; handoff si solicita una persona, '
            'hay riesgo/urgencia o el resultado del clasificador es ambiguo; out_of_scope para temas '
            'ajenos a recibir y enrutar tickets. Nunca inventes el resultado de clasificación. '
            'Devuelve únicamente JSON con action, reason y message. No solicites datos sensibles.'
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
        return decision
