#!/usr/bin/env python3
"""Offline, explicitly predeclared comparison of frozen XGBoost and two PID families."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform
import sys
import warnings

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory
from scripts import train_pid_weak as old

SEED = 20261123
LR_GRID = [{'C': value} for value in (.1, 1., 10.)]
RF_GRID = [dict(max_depth=depth, min_samples_leaf=leaf) for depth in (3, 6) for leaf in (10, 30)]
RULES = dict(
    families=['frozen_xgboost', 'logistic_regression', 'random_forest'],
    logistic_regression=dict(grid=LR_GRID, solver='lbfgs', max_iter=2000, class_weight=None),
    random_forest=dict(grid=RF_GRID, n_estimators=128, max_features=1., bootstrap=True,
                       n_jobs=1, random_state=SEED, class_weight=None),
    preprocessing='No imputation: reject nonfinite covered features. Logistic StandardScaler is event-weighted and fit on training only; forest uses raw features.',
    selection='Per-family tuning weighted logloss, then lexicographic C or (max_depth,min_samples_leaf); no calibration selection or retraining.',
    weights='Original event_weights; no class balancing.',
    coverage='Exact original training regions, feature order, bounds and allowed missingness for every family.',
    calibration=dict(threshold_grid=list(old.THRESHOLDS), min_accepted_roles=20,
                     min_weak_role_agreement=.9, exact_score_tie=.5, both_species_required=True,
                     counts='unweighted descriptive role counts, original select_thresholds'),
    metrics='Exact un-clipped event-weighted logloss and Brier. Infinite logloss is JSON null with status=infinite. Exact .5 ties are historical fallback; weak agreement is conditional on decisions.',
    roles={'1321': 'training', '1324': 'tuning', '1325': 'calibration', '1326': 'calibration'},
    interpretation='Previously seen provisional weak-kinematic roles; descriptive reanalysis, not independent species purity or adoption.',
    deployment='Alternative models offline_not_native_ready. Existing producer supports XGBoost only.',
)
EVIDENCE = {
    'exploratory_protocol': 'results_test/pid_end_to_end_20261119/exploratory-protocol-freeze.json',
    'split': 'config/support/pid_label_split_20261113.json',
    'training_receipt': 'results_test/pid_weak_training_20261119/fit/training.json',
    'development_audit': 'results_test/pid_weak_labels_20261119/development/audit.json',
    'calibration_audit': 'results_test/pid_weak_labels_20261119/calibration/audit.json',
}


def require_roles(rows, runs):
    old.require(all(type(row['run']) is int and row['run'] in runs
                    and row['run_role'] == old.ROLE_MAP[row['run']] for row in rows),
                'unexpected benchmark run role')


def matrix(rows, detector):
    result = old._matrix(rows, detector)
    old.require(result.shape == (len(rows), len(old.FEATURES[detector]))
                and np.isfinite(result).all(), 'covered benchmark features must all be finite; imputation is not authorized')
    return result


def identity_digest(rows):
    identities = [[row[key] for key in ('source_sha256', 'run', 'source_entry', 'detector', 'detector_index')]
                  for row in rows]
    return old.digest(json.dumps(identities, separators=(',', ':')).encode())


def covered_rows(rows, detector, regions):
    by_code = {region['type_or_association']: region for region in regions}
    return [row for row in rows if row['detector'] == detector and row['detector_type'] in by_code
            and old._covered(row, by_code[row['detector_type']])]


def metrics(rows, scores):
    scores = np.asarray(scores, dtype=np.float64)
    old.require(scores.shape == (len(rows),) and np.isfinite(scores).all()
                and ((scores >= 0) & (scores <= 1)).all(), 'invalid benchmark scores')
    labels = [old.CLASSES[row['weak_role']] for row in rows]
    weights = np.asarray(old.event_weights(rows), dtype=np.float64)
    result = dict(candidates=len(rows), roles=old._counts(rows),
                  candidate_identities_sha256=identity_digest(rows), event_weight=float(weights.sum()))
    if not rows:
        return dict(result, weighted_log_loss=dict(status='empty', value=None), weighted_brier=None,
                    exact_score_ties=0, decision_weight_fraction=None, weak_agreement_on_decisions=None)
    loss = old.weighted_log_loss(labels, scores, weights)
    decided = scores != .5
    correct = (scores > .5) == np.asarray(labels)
    decided_weight = float(weights[decided].sum())
    result.update(weighted_log_loss=dict(status='finite' if math.isfinite(loss) else 'infinite',
                                         value=loss if math.isfinite(loss) else None),
                  weighted_brier=float(np.sum(weights * (scores - labels)**2) / weights.sum()),
                  exact_score_ties=int(np.count_nonzero(~decided)),
                  decision_weight_fraction=decided_weight / float(weights.sum()),
                  weak_agreement_on_decisions=(float(weights[decided & correct].sum()) / decided_weight
                                               if decided_weight else None))
    return result


def fit_scaler(rows, detector):
    from sklearn.preprocessing import StandardScaler
    require_roles(rows, (1321,))
    return StandardScaler().fit(matrix(rows, detector), sample_weight=old.event_weights(rows))


def select_attempt(attempts, family):
    names = ('C',) if family == 'logistic_regression' else ('max_depth', 'min_samples_leaf')
    def key(attempt):
        loss = attempt['tuning']['weighted_log_loss']
        return (loss['value'] if loss['status'] == 'finite' else math.inf,
                *(attempt['parameters'][name] for name in names))
    selected = min(attempts, key=key)
    old.require(math.isfinite(key(selected)[0]), f'No finite tuning loss for {family}')
    return selected


def predict(model, rows, detector):
    if not rows:
        return np.empty(0)
    values = matrix(rows, detector)
    if model['family'] == 'frozen_xgboost':
        scores = model['estimator'].inplace_predict(values, iteration_range=(0, model['rounds']), strict_shape=True)
        old.require(scores.shape == (len(rows), 1), 'incompatible original booster score shape')
        return scores[:, 0]
    if model.get('scaler') is not None:
        values = model['scaler'].transform(values)
    old.require(list(model['estimator'].classes_) == [0, 1], 'incompatible benchmark class order')
    return model['estimator'].predict_proba(values)[:, 1]


def fit_alternatives(data, detector):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    require_roles(data.training, (1321,))
    require_roles(data.tuning, (1324,))
    values = matrix(data.training, detector)
    labels = [old.CLASSES[row['weak_role']] for row in data.training]
    weights = old.event_weights(data.training)
    scaler = fit_scaler(data.training, detector)
    models, attempts = {}, {}
    for family, grid in (('logistic_regression', LR_GRID), ('random_forest', RF_GRID)):
        tried, fitted = [], []
        for parameters in grid:
            estimator = (LogisticRegression(**parameters, solver='lbfgs', max_iter=2000,
                                            class_weight=None, random_state=SEED)
                         if family == 'logistic_regression' else
                         RandomForestClassifier(**parameters, n_estimators=128, max_features=1.,
                                                bootstrap=True, n_jobs=1, random_state=SEED, class_weight=None))
            model = dict(family=family, estimator=estimator,
                         scaler=scaler if family == 'logistic_regression' else None,
                         parameters=parameters)
            with warnings.catch_warnings():
                warnings.simplefilter('error', ConvergenceWarning)
                estimator.fit(scaler.transform(values) if model['scaler'] is not None else values,
                              labels, sample_weight=weights)
            tried.append(dict(parameters=parameters, tuning=metrics(data.tuning, predict(model, data.tuning, detector))))
            fitted.append(model)
        selected = select_attempt(tried, family)
        models[family] = fitted[next(i for i, attempt in enumerate(tried) if attempt is selected)]
        attempts[family] = tried
    return models, attempts


def declare(study_root, output_file):
    root = Path(study_root).resolve()
    records = {key: dict(path=str(root / relative), sha256=old.digest((root / relative).read_bytes()))
               for key, relative in EVIDENCE.items()}
    sources = {str(path.resolve()): old.digest(path.read_bytes())
               for path in (Path(__file__), Path(old.__file__))}
    protocol = dict(schema=1, status='predeclared_before_benchmark_calibration_access',
                    id='offline-pid-family-benchmark-20261123', rules=RULES, inputs=records,
                    source_sha256=sources, candidate_payloads_read=False)
    with Path(output_file).open('x') as stream:
        stream.write(json.dumps(protocol, indent=2, sort_keys=True, allow_nan=False) + '\n')
    return protocol


def calibration_metrics(rows, scores):
    thresholds, diagnostics = old.select_thresholds([row['weak_role'] for row in rows], scores)
    cells = []
    for run, region in sorted({(row['run'], row['detector_type']) for row in rows}):
        indices = [i for i, row in enumerate(rows) if (row['run'], row['detector_type']) == (run, region)]
        cell_rows, cell_scores = [rows[i] for i in indices], scores[indices]
        _, detail = old.select_thresholds([row['weak_role'] for row in cell_rows], cell_scores)
        cells.append(dict(run=run, type_or_association=region, metrics=metrics(cell_rows, cell_scores),
                          threshold_diagnostics=detail))
    return dict(metrics=metrics(rows, scores), thresholds=thresholds,
                historical_weak_role_gate_passed=thresholds is not None,
                threshold_diagnostics=diagnostics, by_run_region=cells)


def run(args):
    import joblib
    import sklearn
    inputs = old.Inputs()
    benchmark = inputs.json(args.protocol, args.protocol_sha256)
    old.require(benchmark['schema'] == 1 and benchmark['status'] == 'predeclared_before_benchmark_calibration_access'
                and benchmark['rules'] == RULES and benchmark['candidate_payloads_read'] is False,
                'incompatible predeclared benchmark protocol')
    old.require(set(benchmark['inputs']) == set(EVIDENCE), 'incompatible benchmark input declarations')
    required_sources = {str(Path(__file__).resolve()), str(Path(old.__file__).resolve())}
    old.require(set(benchmark['source_sha256']) == required_sources, 'benchmark source declarations differ')
    for path, expected in benchmark['source_sha256'].items():
        inputs.read(path, expected)
    evidence = benchmark['inputs']
    for record in evidence.values():
        old.require(Path(record['path']).is_absolute(), 'benchmark inputs require absolute paths')
        inputs.read(record['path'], record['sha256'])
    training_path = Path(evidence['training_receipt']['path'])
    shared = argparse.Namespace(protocol=Path(evidence['exploratory_protocol']['path']),
                                protocol_sha256=evidence['exploratory_protocol']['sha256'],
                                split=Path(evidence['split']['path']), training_dir=training_path.parent,
                                training_sha256=evidence['training_receipt']['sha256'])
    protocol, split, split_sha, _ = old._metadata(shared, inputs)
    training, booster_bytes = old._load_training(shared, inputs, split_sha)
    shared.dataset_dir = Path(evidence['development_audit']['path']).parent
    shared.dataset_audit_sha256 = evidence['development_audit']['sha256']
    development, development_sha = old._read_dataset(shared, inputs, protocol, split, split_sha, (1321, 1324))
    old.require(training['dataset_audit_sha256'] == evidence['development_audit']['sha256']
                and training['candidates_sha256'] == development_sha,
                'benchmark development identities differ from the frozen training receipt')
    require_roles(development, (1321, 1324))
    xgb = old._xgboost()
    fitted, attempts, prepared = {}, {}, {}
    for detector, model_bytes in booster_bytes.items():
        data = old.prepare_detector(development, detector)
        original = training['detectors'][detector]
        old.require(data.regions == original['regions'] and data.counts == original['counts']
                    and data.fallback == original['fallback'] and data.support == original['support'],
                    'development no longer reproduces the original domain/count/support policy')
        model = xgb.Booster()
        model.load_model(bytearray(model_bytes))
        model.set_param({'device': 'cpu', 'nthread': 1})
        rounds = original['selected']['rounds']
        old.require(model.feature_names == list(old.FEATURES[detector])
                    and model.num_boosted_rounds() == rounds, 'original booster feature/round mismatch')
        baseline = dict(family='frozen_xgboost', estimator=model, rounds=rounds, parameters=original['selected'])
        baseline_metric = metrics(data.tuning, predict(baseline, data.tuning, detector))
        loss = baseline_metric['weighted_log_loss']
        old.require(loss['status'] == 'finite' and abs(loss['value'] - original['selected']['loss']) <= 1e-12,
                    'frozen original XGBoost tuning loss does not reproduce historical anchor')
        alternatives, tried = fit_alternatives(data, detector)
        fitted[detector] = dict(frozen_xgboost=baseline, **alternatives)
        attempts[detector] = dict(frozen_xgboost=[dict(parameters=original['selected'], tuning=baseline_metric)], **tried)
        prepared[detector] = data
    old.require(bool(fitted), 'no original detector domain is available')
    # No calibration payload is opened before all family tuning selections are fixed.
    shared.dataset_dir = Path(evidence['calibration_audit']['path']).parent
    shared.dataset_audit_sha256 = evidence['calibration_audit']['sha256']
    calibration, _ = old._read_dataset(shared, inputs, protocol, split, split_sha, (1325, 1326))
    require_roles(calibration, (1325, 1326))
    report = dict(schema=1, status='offline_benchmark_complete', protocol_sha256=args.protocol_sha256,
                  study_kind='descriptive_model_family_reanalysis', label_status=old.LABEL_STATUS,
                  interpretation=RULES['interpretation'], selection_scope='tuning_only_no_calibration_selection',
                  runtime=dict(python=platform.python_version(), numpy=np.__version__,
                               sklearn=sklearn.__version__, xgboost=xgb.__version__, joblib=joblib.__version__),
                  role_map=RULES['roles'], original_test_runs_read=False, detectors={})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        for detector, models in fitted.items():
            data = prepared[detector]
            selected_cal = covered_rows(calibration, detector, data.regions)
            matrix(selected_cal, detector) if selected_cal else None
            coverage = dict(training=data.counts['training'], tuning=data.counts['tuning'],
                            calibration=old._counts(selected_cal), fallback=dict(data.fallback,
                            calibration=sum(row['detector'] == detector for row in calibration) - len(selected_cal)))
            result = dict(features=[dict(name=name, unit=old.UNITS[name]) for name in old.FEATURES[detector]],
                          frozen_regions=data.regions, coverage=coverage, original_support=data.support,
                          families={})
            for family, model in models.items():
                folder = output / detector / family
                folder.mkdir(parents=True)
                if family == 'frozen_xgboost':
                    artifact = folder / 'model.ubj'
                    artifact.write_bytes(booster_bytes[detector])
                    native = 'existing_xgboost_runtime_only_no_new_operating_point_adoption'
                else:
                    artifact = folder / 'model.joblib'
                    joblib.dump(dict(model, features=list(old.FEATURES[detector]), regions=data.regions), artifact)
                    native = 'offline_not_native_ready'
                scaler = model.get('scaler')
                preprocessing = dict(missing='reject_nonfinite_no_imputation',
                                     fitted_on='training_1321_only',
                                     scaling='event_weighted_StandardScaler' if scaler is not None else 'identity')
                if scaler is not None:
                    preprocessing.update(mean=scaler.mean_.tolist(), variance=scaler.var_.tolist(), scale=scaler.scale_.tolist())
                result['families'][family] = dict(
                    native_status=native, selected_parameters=model['parameters'],
                    attempts=attempts[detector][family], preprocessing=preprocessing,
                    training=metrics(data.training, predict(model, data.training, detector)),
                    tuning=metrics(data.tuning, predict(model, data.tuning, detector)),
                    calibration=calibration_metrics(selected_cal, predict(model, selected_cal, detector)),
                    artifact=dict(file=str(artifact.relative_to(output)), sha256=old.digest(artifact.read_bytes()),
                                  load_policy='trusted_local_only' if family != 'frozen_xgboost' else 'original_booster_bytes'))
            report['detectors'][detector] = result
        report['input_sha256'] = {str(path): expected for path, expected in inputs.hashes.items()}
        old._write_json(output / 'benchmark.json', report)
        inputs.verify()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    declaration = modes.add_parser('declare')
    declaration.add_argument('--study-root', type=Path, required=True)
    declaration.add_argument('--output-file', type=Path, required=True)
    execution = modes.add_parser('run')
    execution.add_argument('--protocol', type=Path, required=True)
    execution.add_argument('--protocol-sha256', required=True)
    execution.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = declare(args.study_root, args.output_file) if args.mode == 'declare' else run(args)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f'benchmark_pid_models: {error}\n')
    print(json.dumps(dict(status=result['status'], schema=result['schema'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
