"""Ejecuta una conversación local con el agente de recepción."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.agent.llm import AnthropicDecisionModel
from src.agent.reception import AgentSession, JsonlEventLogger, ReceptionAgent
from src.models.predict_cli import MODEL, load_model


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, default=MODEL, help='Pipeline joblib del clasificador.')
    parser.add_argument('--events', type=Path, default=Path('artifacts/agent/events.jsonl'),
                        help='Archivo local JSONL de trazas (no almacena texto original).')
    args = parser.parse_args(argv)
    try:
        model = load_model(args.model)
        decision_model = AnthropicDecisionModel()
        agent = ReceptionAgent(model, decision_model, JsonlEventLogger(args.events))
    except Exception as exc:
        parser.error(str(exc))
    session = AgentSession.new()
    print('Agente de recepción. Escribe salir para terminar.')
    while session.status == 'active':
        try:
            message = input('\nTú: ').strip()
        except (EOFError, KeyboardInterrupt):
            print('\nConversación cerrada.')
            return 0
        if message.casefold() == 'salir':
            break
        try:
            result = agent.handle(message, session)
        except ValueError as exc:
            print(f'Agente: {exc}')
            continue
        print(f"Agente: {result['message']}")
        if result['suggested_area']:
            print(f"Área sugerida: {result['suggested_area']}")
        if result['action'] == 'handoff':
            print('Estado: derivado a revisión humana.')
            while session.status == 'handoff':
                resolution = input('[a]probar, [c]orregir área o [r]echazar: ').strip().casefold()
                try:
                    if resolution == 'a':
                        reviewed = agent.resolve_handoff(session, 'approve')
                    elif resolution == 'c':
                        area = input('Área corregida (nombre exacto): ').strip()
                        reviewed = agent.resolve_handoff(session, 'correct', corrected_area=area)
                    elif resolution == 'r':
                        reviewed = agent.resolve_handoff(session, 'reject')
                    else:
                        continue
                    print(f"Revisión humana: {reviewed['message']}")
                except ValueError as exc:
                    print(f'Revisión no aplicada: {exc}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
