"""Reentrena candidatos para el agente sin tocar test ni reemplazar artefactos v3.

Los ejemplos conocidos son comprobaciones de regresión, nunca entrenamiento.
La selección usa las validaciones existentes: sus métricas no son una prueba
independiente de generalización después de elegir una configuración.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.data.dataset_stats import build as dataset_stats
from src.models.compare import evaluation, make_folds, measure_cost, pretokenize, pretokenized_vectorizer
from src.models.train import ROOT, digest, load_data
from src.nlp.features import HybridTfidfVectorizer
from src.nlp.preprocessing import SpanishTokenizer

REGRESSIONS = [
    ('mi pedido no llega', 'Logística'),
    ('no llega mi pedido\nhace 3 dias tenia que llegar', 'Logística'),
    ('no puedo ingresar a mi cuenta', 'Soporte TI'),
    ('El pago de mi factura fue rechazado', 'Finanzas'),
    ('Mi paquete todavía no llegó', 'Logística'),
]


def estimator(c):
    return LogisticRegression(C=c, class_weight='balanced', max_iter=3000, random_state=42)


def config(ng, min_df, c, char_weight=None):
    return {'model': 'logistic_regression', 'method': 'stemming', 'ngrams': ng,
            'parameter_name': 'C', 'parameter_value': c, 'class_weight': 'balanced',
            'weights': None, 'min_df': min_df,
            'representation': 'word_char' if char_weight is not None else 'word',
            **({'char_weight': char_weight, 'char_range': [3, 5], 'char_min_df': 2}
               if char_weight is not None else {})}


def vectorizer_for(cfg):
    if cfg['representation'] == 'word_char':
        return HybridTfidfVectorizer(ngram_range=(1, cfg['ngrams']),
                                    char_weight=cfg['char_weight'], min_df=cfg['min_df'])
    vectorizer = pretokenized_vectorizer(cfg['ngrams'], min_df=cfg['min_df'])
    vectorizer.tokenizer = SpanishTokenizer(cfg['method'])
    return vectorizer


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data/processed/model_customers')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'artifacts/comparison_customers_v4')
    parser.add_argument('--reuse-trials', action='store_true',
                        help='Revalidar candidatos existentes con los mismos datos y reconstruir el informe.')
    args = parser.parse_args(argv)
    if args.output_dir.exists() and not args.reuse_trials:
        raise SystemExit('La salida ya existe; usa un directorio nuevo para conservar los experimentos.')
    if args.reuse_trials:
        previous = json.loads((args.output_dir / 'report.json').read_text(encoding='utf-8'))
        if any(previous['inputs_sha256'][n] != digest(args.data_dir / f'{n}.csv')
               for n in ('train', 'validation', 'validation_real')):
            raise SystemExit('Los datos cambiaron; no se pueden reutilizar estos candidatos.')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    trials = args.output_dir / 'trials'
    trials.mkdir(exist_ok=True)
    train, y = load_data(args.data_dir / 'train.csv')
    sets = {n: load_data(args.data_dir / f'{n}.csv') for n in ('validation', 'validation_real')}
    transformed = pretokenize(train, 'stemming')
    transformed_sets = {n: pretokenize(t, 'stemming') for n, (t, _) in sets.items()}
    experiments = (json.loads((args.output_dir / 'training_trials.json').read_text(encoding='utf-8'))
                   if args.reuse_trials else [])

    def record(v, x, matrices, cfg):
        clf = estimator(cfg['parameter_value']).fit(x, y)
        # Las matrices de palabras se pretokenizaron para acelerar el barrido;
        # al guardar se restaura el mismo tokenizador utilizado para generarlas.
        if cfg['representation'] == 'word':
            v.tokenizer = SpanishTokenizer('stemming')
        model = Pipeline([('tfidf', v), ('classifier', clf)])
        regressions = model.predict([text for text, _ in REGRESSIONS]).tolist()
        path = trials / f'candidate_{len(experiments):02}.joblib'
        joblib.dump(model, path)
        metrics = {n: evaluation(sets[n][1], clf.predict(a)) for n, a in matrices.items()}
        row = {'config': cfg, 'evaluations': metrics, 'path': path.name,
               'regression_predictions': regressions,
               'passes_regressions': regressions == [label for _, label in REGRESSIONS]}
        experiments.append(row)
        (args.output_dir / 'training_trials.json').write_text(
            json.dumps(experiments, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"Candidato {len(experiments)}: {cfg}; "
              f"validación adicional F1={metrics['validation_real']['f1_macro']:.4f}; "
              f"regresiones={row['passes_regressions']}", flush=True)

    for ng in (() if args.reuse_trials else (1, 2)):
        for min_df in (1, 3, 5, 10):
            v = pretokenized_vectorizer(ng, min_df=min_df)
            x = v.fit_transform(transformed)
            matrices = {n: v.transform(t) for n, t in transformed_sets.items()}
            for c in (3.0, 30.0):
                record(v, x, matrices, config(ng, min_df, c))
                v.tokenizer = str.split
    for weight in (() if args.reuse_trials else (0.5, 1.5)):
        v = HybridTfidfVectorizer(char_weight=weight)
        x = v.fit_transform(train)
        matrices = {n: v.transform(t) for n, (t, _) in sets.items()}
        for c in (3.0, 30.0):
            record(v, x, matrices, config(2, 1, c, weight))
    if args.reuse_trials:
        for row in experiments:
            trial = joblib.load(trials / row['path'])
            row['regression_predictions'] = trial.predict([text for text, _ in REGRESSIONS]).tolist()
            row['passes_regressions'] = row['regression_predictions'] == [label for _, label in REGRESSIONS]
        (args.output_dir / 'training_trials.json').write_text(
            json.dumps(experiments, ensure_ascii=False, indent=2), encoding='utf-8')
    candidates = [r for r in experiments if r['passes_regressions']]
    if not candidates:
        raise SystemExit('Ningún candidato supera las regresiones; no se generó un modelo desplegable.')
    best = max(candidates, key=lambda r: (
        r['evaluations']['validation_real']['f1_macro'], r['evaluations']['validation']['f1_macro'],
        -r['config']['parameter_value'], -r['config'].get('char_weight', 0)))
    chosen = best['config']
    model = joblib.load(trials / best['path'])
    labels = np.asarray(y)
    texts = np.asarray(train, dtype=object)
    oof = np.empty(len(y), dtype=object)
    scores = []
    for i, (a, b) in enumerate(make_folds(texts, labels, 3), 1):
        fold = Pipeline([('tfidf', vectorizer_for(chosen)),
                         ('classifier', estimator(chosen['parameter_value']))])
        fold.fit(texts[a].tolist(), labels[a])
        predicted = fold.predict(texts[b].tolist())
        oof[b] = predicted
        scores.append(evaluation(labels[b], predicted)['f1_macro'])
        print(f'CV diagnóstico del candidato elegido {i}/3: {scores[-1]:.4f}', flush=True)
    cv = {'f1_macro_mean': float(np.mean(scores)), 'f1_macro_std': float(np.std(scores)),
          'fold_f1_macro': scores, 'out_of_fold': evaluation(labels, oof),
          'note': 'CV posterior a elección con validación; no sustituye evaluación externa independiente.'}
    old_dir = ROOT / 'artifacts/comparison_customers_v3'
    old = json.loads((old_dir / 'report.json').read_text(encoding='utf-8'))
    # Puerta de promoción: no aceptar deterioro frente al modelo actual en las validaciones.
    if any(best['evaluations'][name]['f1_macro'] < old['finalists']['naive_bayes'][name]['f1_macro']
           for name in sets):
        raise SystemExit('El candidato deteriora la validación frente a NB; no se promueve.')
    finalist_dir = args.output_dir / 'finalists'
    finalist_dir.mkdir(exist_ok=True)
    for name in ('naive_bayes', 'knn'):
        shutil.copyfile(old_dir / 'finalists' / f'{name}.joblib', finalist_dir / f'{name}.joblib')
    joblib.dump(model, args.output_dir / 'pipeline.joblib')
    joblib.dump(model, finalist_dir / 'logistic_regression.joblib')
    selected = {**chosen, **{k: cv[k] for k in ('f1_macro_mean', 'f1_macro_std', 'fold_f1_macro')},
                'status': 'ok', 'errors': []}
    simulated, simulated_y = load_data(ROOT / 'data/templates/customer_simulated_eval.csv')
    report = deepcopy(old)
    report.update({'selection': 'Puerta de regresiones conocidas; mayor F1 macro en validation_real, '
                   'después validation; empate: menor C y peso de caracteres. No se usa test.',
                   'selected': selected, 'best_by_mean': selected, 'test_used': False,
                   'runner_up_other_model': old['finalists']['naive_bayes']['config'],
                   'selection_source': 'development_validation',
                   'model_sha256': digest(args.output_dir / 'pipeline.joblib'),
                   'validation': best['evaluations']['validation'],
                   'n_configurations': len(old['configurations']) + 1,
                   'configurations': [*old['configurations'], selected],
                   'grouped_sensitivity': None,
                   'variants': [], 'pairwise_comparisons': [], 'paired_comparison': None,
                   'vocabulary_size': len(model.named_steps['tfidf'].vocabulary_),
                   'threshold': cv['f1_macro_mean'] - cv['f1_macro_std'],
                   'historical_report_sha256': digest(old_dir / 'report.json'),
                   'development_trials': {'records': len(experiments), 'selection_used_validation': True,
                                          'regression_gate': REGRESSIONS},
                   'limitations': 'Validaciones SID sintéticas reutilizadas para selección; CV del candidato '
                   'posterior a selección. Las métricas no prueban exactitud con clientes reales. '
                   'No se añadieron datos al entrenamiento, no se accedió a test y no hay nueva evaluación humana.'})
    for name, f in report['finalists'].items():
        f['is_selected'] = name == 'logistic_regression'
    report['finalists']['logistic_regression'] = {
        'config': chosen, 'is_selected': True, 'best_by_mean': selected, 'cv': cv,
        **best['evaluations'], 'simulated': evaluation(simulated_y, model.predict(simulated)),
        'cost': measure_cost(model, sets['validation'][0]),
        'vocabulary_size': len(model.named_steps['tfidf'].vocabulary_),
        'model_sha256': digest(finalist_dir / 'logistic_regression.joblib')}
    # Las comparaciones de NB y KNN conservan sus métricas v3 sobre los mismos datos.
    names = ('naive_bayes', 'logistic_regression', 'knn')
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            sa, sb = (report['finalists'][n]['cv']['fold_f1_macro'] for n in (a, b))
            differences = [float(x - y) for x, y in zip(sa, sb)]
            report['pairwise_comparisons'].append({'a': a, 'b': b,
                'fold_differences_a_minus_b': differences,
                'mean_difference': float(np.mean(differences)), 'std_difference': float(np.std(differences))})
    report['inputs_sha256'] = {n: digest(args.data_dir / f'{n}.csv') for n in ('train', 'validation', 'validation_real')}
    report['inputs_sha256']['simulated'] = digest(ROOT / 'data/templates/customer_simulated_eval.csv')
    (args.output_dir / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    stats = dataset_stats(args.data_dir, args.output_dir / 'pipeline.joblib')
    stats['preprocessing']['representation'] = chosen['representation']
    (args.output_dir / 'dataset_stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Modelo preparado en {args.output_dir}: {chosen}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
