"""Compara finalistas sin entrenar, crear tickets o consultar el conjunto test.

python -m src.models.diagnose_agent_models
--live añade decisiones reales del LLM y requiere ANTHROPIC_API_KEY en el entorno.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from sklearn.metrics import classification_report, f1_score

from src.agent.llm import AnthropicDecisionModel
from src.agent.reception import AgentSession, ReceptionAgent
from src.models.predict_cli import load_model, predict_message
from src.models.train import LABELS, ROOT, digest


def score(model, rows: list[dict], margin: float = 0.10) -> dict:
    results = []
    for row in rows:
        prediction = predict_message(model, row['text'])
        ranked = sorted(prediction['probabilities'].values(), reverse=True)
        gap = ranked[0] - ranked[1] if len(ranked) > 1 else None
        results.append({**row, 'predicted': prediction['label'],
                        'correct': prediction['label'] == row['department'],
                        'top_two_margin': gap,
                        'passes_existing_margin': gap is not None and gap >= margin,
                        'probabilities': prediction['probabilities'],
                        'recognized_features': int(prediction['recognized_features'])})
    expected = [row['department'] for row in rows]
    predicted = [row['predicted'] or '__sin_vocabulario__' for row in results]
    passing = [row for row in results if row['passes_existing_margin']]
    return {'records': len(rows), 'correct': sum(row['correct'] for row in results),
            'f1_macro': float(f1_score(expected, predicted, labels=LABELS,
                                      average='macro', zero_division=0)),
            'per_class': classification_report(expected, predicted, labels=LABELS,
                                                output_dict=True, zero_division=0),
            'margin_diagnostic': {'threshold': margin, 'calibrated': False,
                                  'passing': len(passing),
                                  'wrong_despite_passing': sum(not row['correct'] for row in passing)},
            'results': results}


def live_conversations(models: dict, conversations: list[dict], output: Path) -> list[dict]:
    """Cada modelo tiene su propia sesión; se detiene al responder o derivar.

    Las respuestas del LLM pueden variar entre modelos. Las predicciones directas
    del informe principal aíslan el clasificador; este recorrido prueba el agente.
    """
    results = []
    for case in conversations:
        for name, model in models.items():
            session = AgentSession.new()
            agent = ReceptionAgent(model, AnthropicDecisionModel())
            turns = []
            for text in case['turns']:
                result = agent.handle(text, session)
                turns.append({'input': text, 'result': result})
                if session.status != 'active':
                    break
            row = {'id': case['id'], 'model': name, 'expected': case['expected'],
                   'source': case['source'], 'turns': turns}
            results.append(row)
            output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            final = turns[-1]['result']
            print(f"{case['id']} | {name}: {final['action']} | "
                  f"{final['suggested_area']} | {final['reason']}", flush=True)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, default=ROOT / 'data/templates/agent_diagnostic_cases.json')
    parser.add_argument('--artifacts', type=Path, default=ROOT / 'artifacts/comparison_customers_v3')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/agent/model_diagnostic.json')
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args(argv)
    cases = json.loads(args.cases.read_text(encoding='utf-8'))
    reference = json.loads((args.artifacts / 'report.json').read_text(encoding='utf-8'))
    models, identities = {}, {}
    for name in ('naive_bayes', 'logistic_regression'):
        path = args.artifacts / 'finalists' / f'{name}.joblib'
        sha = digest(path)
        if sha != reference['finalists'][name]['model_sha256']:
            raise ValueError(f'El artefacto {name} no coincide con report.json.')
        models[name] = load_model(path)
        identities[name] = {'path': str(path), 'sha256': sha,
                            'class': type(models[name].named_steps['classifier']).__name__,
                            'tokenizer': models[name].named_steps['tfidf'].tokenizer.method}
    diagnostic = [{'text': text, 'department': area}
                  for area, texts in cases['groups'].items() for text in texts]
    simulated_path = ROOT / 'data/templates/customer_simulated_eval.csv'
    with simulated_path.open(encoding='utf-8-sig', newline='') as stream:
        simulated = list(csv.DictReader(stream))
    groups = {'existing_simulated_24': simulated, 'proposed_diagnostic_48': diagnostic}
    report = {'models': identities, 'input_sha256': {'cases': digest(args.cases),
              'existing_simulated': digest(simulated_path)},
              'limitations': ['Exploratory synthetic data; new labels need user review.',
                             'Existing 24 cases were previously inspected; neither set proves generalization.',
                             'Compares full pipelines (NB lemmatization, LR stemming), not only estimators.',
                             'A wide probability margin can accompany an incorrect label.',
                             'No training, default-model change, test-split access or ticket creation.'],
              'evaluations': {}, 'conversations_direct': []}
    for group, rows in groups.items():
        report['evaluations'][group] = {}
        for name, model in models.items():
            metrics = score(model, rows)
            report['evaluations'][group][name] = metrics
            print(f"{group} | {name}: {metrics['correct']}/{metrics['records']}, "
                  f"F1 macro {metrics['f1_macro']:.4f}, "
                  f"errores con margen >= 0.10: {metrics['margin_diagnostic']['wrong_despite_passing']}", flush=True)
    for case in cases['conversations']:
        for length in range(1, len(case['turns']) + 1):
            text = '\n'.join(case['turns'][:length])
            row = {'id': case['id'], 'prefix_turns': length, 'input': text,
                   'expected': case['expected'], 'predictions': {}}
            for name, model in models.items():
                prediction = predict_message(model, text)
                row['predictions'][name] = {'label': prediction['label'],
                                           'probabilities': prediction['probabilities'],
                                           'recognized_features': int(prediction['recognized_features']),
                                           'preprocessing': prediction['preprocessing']}
                print(f"{case['id']} turns={length} | {name}: {prediction['label']}", flush=True)
            report['conversations_direct'].append(row)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.live:
        live_conversations(models, cases['conversations'], args.output.with_name('model_diagnostic_live.json'))
    print(f'Informe: {args.output}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
