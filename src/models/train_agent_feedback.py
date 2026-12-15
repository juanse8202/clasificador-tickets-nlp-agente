"""Aprende de correcciones humanas explícitas sin convertir predicciones en etiquetas.

Lee SQLite en modo solo lectura, conserva v4 y no evalúa test. Los textos y los
datos combinados quedan en carpetas locales ignoradas por Git.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3

import joblib
import numpy as np
from sklearn.base import clone

from src.data.build_splits import COLUMNS, grams
from src.data.dataset_stats import build as dataset_stats
from src.models.compare import evaluation, make_folds, measure_cost
from src.models.retrain_agent import REGRESSIONS
from src.models.train import ROOT, LABELS, digest, load_data
from src.nlp.preprocessing import normalize


def reviewed_corrections(connection):
    """Solo correcciones auditadas de tickets de agente, con el área confirmada vigente."""
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        "SELECT t.id,t.mensaje,a.etiqueta_modelo,e.detalle FROM tickets t "
        "JOIN areas a ON a.id=t.area_id JOIN eventos_ticket e ON e.ticket_id=t.id "
        "WHERE t.corregido=1 AND t.cliente_nombre='Cliente del asistente' "
        "AND e.tipo='reasignacion_area' AND e.actor='admin' ORDER BY e.id DESC").fetchall()
    results, seen = [], set()
    for row in rows:
        detail = json.loads(row['detalle'])
        if (row['etiqueta_modelo'] not in LABELS
                or detail.get('hacia') != row['etiqueta_modelo']
                or detail.get('correccion_modelo') is not True):
            continue
        key = normalize(row['mensaje'])
        if key in seen:
            continue
        seen.add(key)
        results.append({'text': row['mensaje'], 'department': row['etiqueta_modelo'],
                        'source': 'propio_humano', 'intent': f'agent_feedback_{row["id"]}',
                        'language': 'es', 'original_split': 'reviewed_agent_feedback'})
    return results


def exclude_evaluation_overlaps(rows, reserved):
    references = [grams(text) for text in reserved]
    accepted, skipped = [], 0
    for row in rows:
        current = grams(row['text'])
        if any(len(current & other) / max(1, len(current | other)) >= .85 for other in references):
            skipped += 1
        else:
            accepted.append(row)
    return accepted, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=ROOT / 'clasificador-backend/data/tickets.db')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'artifacts/comparison_customers_v5')
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data/processed/model_customers_feedback')
    args = parser.parse_args(argv)
    if args.output_dir.exists() or args.data_dir.exists():
        raise SystemExit('Usa directorios nuevos; no se sobrescriben modelos ni datos.')
    with sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        feedback = reviewed_corrections(conn)
    base_data = ROOT / 'data/processed/model_customers'
    sets = {name: load_data(base_data / f'{name}.csv') for name in ('validation', 'validation_real')}
    reserved = [text for texts, _ in sets.values() for text in texts]
    simulated, simulated_y = load_data(ROOT / 'data/templates/customer_simulated_eval.csv')
    feedback, skipped = exclude_evaluation_overlaps(feedback, [*reserved, *simulated])
    if not feedback:
        raise SystemExit('No hay correcciones humanas utilizables; no se reentrenó.')
    with (base_data / 'train.csv').open(encoding='utf-8-sig', newline='') as stream:
        base_rows = list(csv.DictReader(stream))
    seen = {normalize(row['text']) for row in base_rows}
    feedback = [row for row in feedback if normalize(row['text']) not in seen]
    if not feedback:
        raise SystemExit('Las correcciones ya están en entrenamiento; no se reentrenó.')
    rows = [*base_rows, *feedback]
    texts, labels = [r['text'] for r in rows], [r['department'] for r in rows]
    base_dir = ROOT / 'artifacts/comparison_customers_v4'
    original = joblib.load(base_dir / 'pipeline.joblib')
    model = clone(original).fit(texts, labels)
    old = json.loads((base_dir / 'report.json').read_text(encoding='utf-8'))
    evaluations = {n: evaluation(y, model.predict(x)) for n, (x, y) in sets.items()}
    if any(evaluations[n]['f1_macro'] < old['finalists']['logistic_regression'][n]['f1_macro'] for n in sets):
        raise SystemExit('La validación se deteriora; no se promueve el candidato.')
    if model.predict([text for text, _ in REGRESSIONS]).tolist() != [label for _, label in REGRESSIONS]:
        raise SystemExit('El candidato rompe regresiones existentes; no se promueve.')
    args.data_dir.mkdir(parents=True)
    args.output_dir.mkdir(parents=True)
    with (args.data_dir / 'train.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    for name in sets:
        shutil.copyfile(base_data / f'{name}.csv', args.data_dir / f'{name}.csv')
    # Se conserva test sin consultar sus textos ni predecirlos.
    shutil.copyfile(base_data / 'test.csv', args.data_dir / 'test.csv')
    evidence = {'accepted': len(feedback), 'excluded_for_evaluation_overlap': skipped,
                'base_train_sha256': digest(base_data / 'train.csv'),
                'combined_train_sha256': digest(args.data_dir / 'train.csv'),
                'records': [{'input_sha256': hashlib.sha256(row['text'].encode('utf-8')).hexdigest(),
                             'area': row['department']} for row in feedback],
                'note': 'Etiquetas de correcciones humanas auditadas. Sus textos no se publican en el informe.'}
    (args.output_dir / 'feedback_manifest.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    cv_scores, oof = [], np.empty(len(labels), dtype=object)
    tx, yy = np.asarray(texts, dtype=object), np.asarray(labels)
    for i, (a, b) in enumerate(make_folds(tx, yy, 3), 1):
        fold = clone(original).fit(tx[a].tolist(), yy[a])
        prediction = fold.predict(tx[b].tolist())
        oof[b] = prediction
        cv_scores.append(evaluation(yy[b], prediction)['f1_macro'])
        print(f'CV {i}/3: {cv_scores[-1]:.4f}', flush=True)
    cv = {'f1_macro_mean': float(np.mean(cv_scores)), 'f1_macro_std': float(np.std(cv_scores)),
          'fold_f1_macro': cv_scores, 'out_of_fold': evaluation(labels, oof)}
    finals = args.output_dir / 'finalists'
    finals.mkdir()
    for name in ('naive_bayes', 'knn'):
        shutil.copyfile(base_dir / 'finalists' / f'{name}.joblib', finals / f'{name}.joblib')
    joblib.dump(model, args.output_dir / 'pipeline.joblib')
    joblib.dump(model, finals / 'logistic_regression.joblib')
    report = deepcopy(old)
    selected = {**report['selected'], **{k: cv[k] for k in ('f1_macro_mean', 'f1_macro_std', 'fold_f1_macro')}}
    report.update({'selection': 'Misma configuración v4; reentrenamiento con correcciones humanas auditadas. '
                   'Promoción condicionada a conservar las validaciones y regresiones existentes.',
                   'selected': selected, 'best_by_mean': selected,
                   'selection_source': 'human_feedback',
                   'model_sha256': digest(args.output_dir / 'pipeline.joblib'),
                   'validation': evaluations['validation'],
                   'threshold': cv['f1_macro_mean'] - cv['f1_macro_std'],
                   'feedback': evidence,
                   'historical_report_sha256': digest(base_dir / 'report.json'),
                   'pairwise_comparisons': [p for p in old['pairwise_comparisons']
                                            if p['a'] == 'naive_bayes' and p['b'] == 'knn'],
                   'paired_comparison': None,
                   'limitations': 'El caso corregido se incorporó al entrenamiento: su acierto es una '
                   'comprobación de aprendizaje, no evaluación independiente. Validaciones sintéticas reutilizadas; '
                   'no se evaluó test ni se garantiza generalización de todas las paráfrasis.'})
    report['counts']['train'] = len(rows)
    report['inputs_sha256']['train'] = digest(args.data_dir / 'train.csv')
    report['configurations'] = [*old['configurations'], selected]
    report['n_configurations'] = len(report['configurations'])
    report['finalists']['logistic_regression'].update({
        'best_by_mean': selected, 'cv': cv, **evaluations,
        'simulated': evaluation(simulated_y, model.predict(simulated)),
        'model_sha256': digest(finals / 'logistic_regression.joblib'),
        'cost': measure_cost(model, sets['validation'][0]),
        'vocabulary_size': len(model.named_steps['tfidf'].vocabulary_)})
    report['vocabulary_size'] = len(model.named_steps['tfidf'].vocabulary_)
    (args.output_dir / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    stats = dataset_stats(args.data_dir, args.output_dir / 'pipeline.joblib')
    stats['preprocessing']['representation'] = 'word_char'
    (args.output_dir / 'dataset_stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Preparado {args.output_dir}: {len(rows)} registros, {len(feedback)} correcciones humanas.', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
