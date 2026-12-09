#!/usr/bin/env python3
"""Manifest-bound, synthetic-validated offline PID learning curves.

Declaration reads metadata only. Training opens training/tuning shards only;
the separate evaluator opens only its requested calibration or test shards.
All labels remain provisional weak-kinematic roles, never physical species truth.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import resource
import sys
import tempfile
import time
import warnings

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory
from scripts import benchmark_pid_models as historical
from scripts import train_pid_weak as old

HISTORICAL_FAMILIES = ('xgboost', 'logistic_regression', 'random_forest', 'mlp', 'resnet',
            'transformer', 'tjepa', 'tabicl')
# Retired families remain supported for historical model loading and evaluation only.
FAMILIES = tuple(family for family in HISTORICAL_FAMILIES if family not in ('tjepa', 'tabicl'))
NEURAL = frozenset(('mlp', 'resnet', 'transformer', 'tjepa'))
ROLES = ('training', 'tuning', 'calibration', 'test')
VISIBILITY_BASIS = 'manifest_declaration_not_independently_verified'
RULES = dict(
    training='One covered finite candidate per raw event and detector, chosen by label-independent seeded SHA-256; unit weights.',
    fractions='Nested prefixes of seeded event ordering, floor(fraction * eligible events); no class stratification or resampling.',
    domain='Fixed declared external prior, identical across fractions and families; no domain estimation from evaluation.',
    selection='Configuration and neural best epoch selected using covered tuning candidates and original event weights only.',
    evaluation='All covered candidates with original reciprocal event multiplicity weights; no tuning, fitting or test threshold selection.',
    interpretation='Provisional weak-kinematic labels; descriptive offline comparison, not independent species purity or deployment.',
    deployment='offline_not_native_ready; existing native Stage 01 remains unchanged.',
)


def require(condition, message):
    old.require(condition, message)


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _hash_file(path):
    from hashlib import sha256
    digest = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_manifest(manifest, base, *, required_roles=ROLES):
    """Validate role assignments without opening any candidate shard."""
    require(isinstance(manifest, dict) and manifest.get('schema') == 1
            and isinstance(manifest.get('id'), str) and bool(manifest['id'])
            and manifest.get('label_status') == old.LABEL_STATUS
            and type(manifest.get('evaluation_seen_before')) is bool,
            'invalid extended PID manifest or provisional label declaration')
    domains = manifest.get('domains')
    require(isinstance(domains, dict) and domains.keys() == old.FEATURES.keys(),
            'domains require central and forward detectors')
    for detector, regions in domains.items():
        require(isinstance(regions, list), 'invalid detector domains')
        seen = set()
        for region in regions:
            require(isinstance(region, dict) and set(region) == {
                'type_or_association', 'feature_ranges', 'allowed_missing_features'}, 'invalid domain region schema')
            code = region['type_or_association']
            require(type(code) is int and code in old.REGIONS[detector] and code not in seen,
                    'invalid or duplicate detector domain region')
            seen.add(code)
            bounds, missing = region['feature_ranges'], region['allowed_missing_features']
            require(isinstance(bounds, dict) and bounds.keys() == set(old.FEATURES[detector]),
                    'incompatible declared domain feature schema')
            for value in bounds.values():
                require(value is None or (isinstance(value, list) and len(value) == 2
                        and all(_finite(v) for v in value) and value[0] <= value[1]), 'invalid domain bounds')
            require(isinstance(missing, list) and bool(missing)
                    and all(isinstance(pattern, list) and all(isinstance(name, str) for name in pattern)
                            and len(set(pattern)) == len(pattern)
                            and set(pattern) <= set(old.FEATURES[detector])
                            and not set(pattern).intersection(old.REQUIRED[detector]) for pattern in missing)
                    and len({tuple(p) for p in missing}) == len(missing), 'invalid allowed missing feature patterns')
    sources, datasets = manifest.get('sources'), manifest.get('datasets')
    require(isinstance(sources, list) and bool(sources) and isinstance(datasets, list) and bool(datasets),
            'missing manifest source or dataset declarations')
    run_roles, digest_roles, source_keys = {}, {}, set()
    for source in sources:
        require(isinstance(source, dict) and set(source) == {'run', 'source_sha256', 'acquisition', 'role'}
                and type(source['run']) is int and source['run'] > 0 and _sha(source['source_sha256'])
                and isinstance(source['acquisition'], str) and bool(source['acquisition'])
                and source['role'] in ROLES, 'invalid source identity or role')
        run, digest, role = source['run'], source['source_sha256'], source['role']
        require(run_roles.setdefault(run, (role, source['acquisition'])) == (role, source['acquisition']),
                'run crosses roles or acquisitions')
        require(digest_roles.setdefault(digest, (run, role)) == (run, role), 'raw source crosses runs or roles')
        require((run, digest) not in source_keys, 'duplicate raw source declaration')
        source_keys.add((run, digest))
    normalized, paths, dataset_hash_roles = [], set(), {}
    for dataset in datasets:
        require(isinstance(dataset, dict) and set(dataset) == {'path', 'sha256', 'role'}
                and isinstance(dataset['path'], str) and bool(dataset['path'])
                and _sha(dataset['sha256']) and dataset['role'] in ROLES, 'invalid dataset declaration')
        path = Path(dataset['path'])
        path = (base / path).resolve() if not path.is_absolute() else path.resolve()
        require(str(path) not in paths, 'duplicate dataset path or cross-role shard')
        require(dataset_hash_roles.setdefault(dataset['sha256'], dataset['role']) == dataset['role'],
                'identical dataset bytes declared in multiple roles')
        paths.add(str(path))
        normalized.append(dict(dataset, path=str(path)))
    require({row['role'] for row in normalized} == set(required_roles)
            and {row['role'] for row in sources} == set(required_roles),
            f'exact disjoint roles must be declared: {list(required_roles)}')
    return {**manifest, 'datasets': normalized}


def candidate_id(row):
    """Persist the complete raw identity, independently of labels/features."""
    return [row[name] for name in ('source_sha256', 'run', 'source_entry', 'detector', 'detector_index')]


def _seeded(seed, purpose, identity):
    return old.digest(json.dumps([seed, purpose, identity], separators=(',', ':')).encode())


def event_balanced_rows(rows, seed):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(candidate_id(row)[:-1])].append(row)
    selected = [(event, min(items, key=lambda r: _seeded(seed, 'candidate', candidate_id(r))))
                for event, items in grouped.items()]
    return [row for event, row in sorted(selected, key=lambda pair: _seeded(seed, 'event', pair[0]))]


def fraction_rows(ordered, fraction):
    require(_finite(fraction) and 0 < fraction <= 1, 'invalid event fraction')
    return ordered[:math.floor(len(ordered) * fraction)]


def _read_rows(inputs, manifest, roles):
    source_map = {(r['run'], r['source_sha256']): r for r in manifest['sources']}
    rows, seen = [], set()
    for shard in manifest['datasets']:
        if shard['role'] not in roles:
            continue
        payload = inputs.read(shard['path'], shard['sha256'])
        for number, line in enumerate(payload.decode('utf-8').splitlines(), 1):
            require(bool(line.strip()), f'empty JSONL row at {shard["path"]}:{number}')
            row = json.loads(line)
            require(isinstance(row, dict) and all(name in row for name in (
                'run', 'source_sha256', 'source_entry', 'detector', 'detector_index', 'detector_type',
                'run_role', 'weak_role', 'label_status', 'features', 'feature_status')), 'incomplete candidate row')
            require(type(row['run']) is int and _sha(row['source_sha256']), 'invalid candidate raw identity')
            source = source_map.get((row['run'], row['source_sha256']))
            require(source is not None and row['run_role'] == source['role'] == shard['role']
                    and ('acquisition' not in row or row['acquisition'] == source['acquisition']),
                    'candidate run role or acquisition differs from manifest source')
            require(type(row['source_entry']) is int and row['source_entry'] >= 0
                    and type(row['detector_index']) is int and row['detector_index'] >= 0,
                    'invalid candidate entry or detector index')
            require(row['detector'] in old.FEATURES and type(row['detector_type']) is int
                    and row['weak_role'] in old.CLASSES and row['label_status'] == old.LABEL_STATUS,
                    'invalid detector or provisional weak candidate role')
            features, statuses = row['features'], row['feature_status']
            require(isinstance(features, dict) and isinstance(statuses, dict)
                    and features.keys() == statuses.keys() == set(old.FEATURES[row['detector']]),
                    'incompatible candidate feature schema')
            for name, value in features.items():
                require((statuses[name] == 'measured' and _finite(value)) or (
                    statuses[name] in {'nan', 'infinite', 'absent', 'nonfinite', 'invalid', 'invalid_shape'}
                    and value is None), 'inconsistent candidate feature value/status')
            key = tuple(candidate_id(row))
            require(key not in seen, 'duplicate candidate identity across shards')
            seen.add(key)
            rows.append({**row, 'acquisition': source['acquisition']})
    return rows


def _covered(rows, detector, domains):
    return historical.covered_rows(rows, detector, domains[detector])


def _coverage(rows, covered, detector):
    selected = [row for row in rows if row['detector'] == detector]
    covered_ids = {tuple(candidate_id(row)) for row in covered}
    cells = defaultdict(lambda: dict(total=0, covered=0, fallback=0))
    for row in selected:
        key = (row['run'], row['acquisition'], row['detector_type'], row['weak_role'])
        cell = cells[key]
        cell['total'] += 1
        cell['covered' if tuple(candidate_id(row)) in covered_ids else 'fallback'] += 1
    return dict(total=len(selected), covered=len(covered), fallback=len(selected) - len(covered),
                total_candidate_identities_sha256=historical.identity_digest(selected),
                covered_candidate_identities_sha256=historical.identity_digest(covered),
                roles=old._counts(covered), by_run_acquisition_region_weak_role=[
                    dict(run=key[0], acquisition=key[1], type_or_association=key[2], weak_role=key[3], **cell)
                    for key, cell in sorted(cells.items())])


def _matrix(rows, detector):
    # Shared finite domain: no model may silently impute/drop a covered row.
    return historical.matrix(rows, detector)


def _versions(families):
    libraries = {'numpy', 'joblib', 'scikit-learn'}
    if 'xgboost' in families:
        libraries.add('xgboost')
    if NEURAL.intersection(families) or 'tabicl' in families:
        libraries.add('torch')
    if 'tabicl' in families:
        libraries.add('tabicl')
    result = {'python': platform.python_version()}
    for library in sorted(libraries):
        try:
            result[library] = importlib.metadata.version(library)
        except importlib.metadata.PackageNotFoundError:
            raise ValueError(f'declared model family requires installed dependency {library}') from None
    required_versions = {'xgboost': old.XGB_VERSION, 'torch': '2.10.0'}
    if 'tabicl' in families:
        from scripts.pid_foundation import TABICL_VERSION
        required_versions['tabicl'] = TABICL_VERSION
    for name, expected in required_versions.items():
        if name in result:
            require(result[name].split('+', 1)[0] == expected,
                    f'declared model family requires {name}=={expected}')
    return result


def _source_paths(families):
    paths = [Path(__file__), Path(old.__file__), Path(historical.__file__),
             Path(__file__).resolve().parents[1] / '00_common/io/filesystem.py']
    if NEURAL.intersection(families):
        paths.append(Path(__file__).with_name('pid_neural_models.py'))
    if 'tabicl' in families:
        paths.append(Path(__file__).with_name('pid_foundation.py'))
    return sorted({path.resolve() for path in paths})


def _configs(families, settings):
    seed = settings['seed']
    configs = {}
    if 'xgboost' in families:
        configs['xgboost'] = [dict(max_depth=depth, rounds=rounds, eta=.05, seed=seed,
                                    subsample=1., colsample_bytree=1., reg_lambda=1.,
                                    min_child_weight=1., nthread=1, device='cpu')
                               for rounds in (64, 128) for depth in (2, 3)]
    if 'logistic_regression' in families:
        configs['logistic_regression'] = [dict(C=c, solver='lbfgs', max_iter=2000, seed=seed)
                                            for c in (.1, 1., 10.)]
    if 'random_forest' in families:
        configs['random_forest'] = [dict(max_depth=d, min_samples_leaf=leaf, n_estimators=128,
                                         max_features=1., bootstrap=True, n_jobs=1, seed=seed)
                                    for d in (3, 6) for leaf in (10, 30)]
    for family in NEURAL.intersection(families):
        configs[family] = [dict(width=width, epochs=settings['epochs'],
                                pretrain_epochs=settings['pretrain_epochs'],
                                batch_size=settings['batch_size'], seed=seed, device=settings['device'],
                                learning_rate=1e-3, weight_decay=1e-4, patience=10)
                           for width in (32, 64)]
    if 'tabicl' in families:
        configs['tabicl'] = [{name: settings[name] for name in (
            'checkpoint_path', 'checkpoint_sha256', 'context_limit', 'seed', 'device')}]
    return configs


def declare(args):
    require(set(args.families) <= set(FAMILIES), 'inactive or unknown training family')
    inputs = old.Inputs()
    manifest_path = args.manifest.resolve()
    manifest = validate_manifest(inputs.json(manifest_path), manifest_path.parent)
    require(len(set(args.families)) == len(args.families) and bool(args.families), 'duplicate or empty family declaration')
    fractions = args.fractions
    require(bool(fractions) and all(_finite(f) and 0 < f <= 1 for f in fractions)
            and fractions == sorted(set(fractions))
            and len({format(f, '.12g') for f in fractions}) == len(fractions),
            'fractions must have unique keys and be increasing numbers in (0,1]')
    require(type(args.seed) is int and 0 <= args.seed < 2**32 and args.epochs > 0
            and args.pretrain_epochs >= 0 and args.batch_size > 0 and args.context_limit > 0,
            'invalid benchmark seed or training limits')
    settings = dict(seed=args.seed, epochs=args.epochs, pretrain_epochs=args.pretrain_epochs,
                    batch_size=args.batch_size, device=args.device, context_limit=args.context_limit,
                    checkpoint_path=str(args.checkpoint.resolve()) if args.checkpoint else None,
                    checkpoint_sha256=args.checkpoint_sha256)
    checkpoint = None
    if 'tabicl' in args.families:
        from scripts.pid_foundation import CHECKPOINT_SHA256
        require(args.checkpoint is not None and _sha(args.checkpoint_sha256), 'TabICL requires an explicit pinned checkpoint')
        require(args.checkpoint_sha256 == CHECKPOINT_SHA256, 'unsupported official TabICLv2 checkpoint identity')
        require(_hash_file(args.checkpoint) == args.checkpoint_sha256, 'checkpoint SHA-256 mismatch')
        checkpoint = dict(path=settings['checkpoint_path'], sha256=args.checkpoint_sha256)
    else:
        require(args.checkpoint is None and args.checkpoint_sha256 is None,
                'checkpoint supplied without TabICL family')
    sources = {str(path): old.digest(inputs.read(path)) for path in _source_paths(args.families)}
    protocol = dict(schema=1, status='declared', id=manifest['id'], label_status=old.LABEL_STATUS,
                    evaluation_seen_before=manifest['evaluation_seen_before'], candidate_payloads_read=False,
                    evaluation_visibility_basis=VISIBILITY_BASIS,
                    manifest=dict(path=str(manifest_path), sha256=inputs.hashes[manifest_path]),
                    manifest_data=manifest, families=args.families, fractions=fractions, settings=settings,
                    configurations=_configs(args.families, settings), rules=RULES,
                    source_sha256=sources, versions=_versions(args.families), checkpoint=checkpoint)
    destination = args.output_file.absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f'.{destination.name}.', dir=destination.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(protocol, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        inputs.verify()
        if checkpoint:
            require(_hash_file(checkpoint['path']) == checkpoint['sha256'], 'checkpoint changed during declaration')
        os.link(temporary, destination)  # Exclusive atomic file publication.
    finally:
        temporary.unlink(missing_ok=True)
    return protocol


def _protocol(args, inputs):
    require(_sha(args.protocol_sha256), 'protocol requires a SHA-256 identity')
    protocol = inputs.json(args.protocol, args.protocol_sha256)
    require(protocol.get('schema') == 1 and protocol.get('status') == 'declared'
            and protocol.get('label_status') == old.LABEL_STATUS and protocol.get('candidate_payloads_read') is False
            and protocol.get('rules') == RULES and protocol.get('evaluation_visibility_basis') == VISIBILITY_BASIS,
            'incompatible extended PID protocol')
    families = protocol['families']
    require(isinstance(families, list) and bool(families) and len(set(families)) == len(families)
            and set(families) <= set(HISTORICAL_FAMILIES), 'invalid protocol families')
    require(protocol['configurations'] == _configs(families, protocol['settings']), 'protocol configurations differ')
    require(protocol['versions'] == _versions(families), 'runtime versions differ from declared benchmark')
    require(set(protocol['source_sha256']) == {str(p) for p in _source_paths(families)}, 'protocol source declarations differ')
    for path, digest in protocol['source_sha256'].items():
        inputs.read(path, digest)
    record = protocol['manifest']
    manifest = validate_manifest(inputs.json(record['path'], record['sha256']), Path(record['path']).parent)
    require(manifest == protocol['manifest_data'] and manifest['id'] == protocol['id']
            and manifest['evaluation_seen_before'] == protocol['evaluation_seen_before'], 'declared manifest differs')
    if 'tabicl' in families:
        from scripts.pid_foundation import CHECKPOINT_SHA256
        checkpoint = protocol['checkpoint']
        require(checkpoint == dict(path=protocol['settings']['checkpoint_path'],
                                   sha256=protocol['settings']['checkpoint_sha256']), 'checkpoint declaration differs')
        require(checkpoint['sha256'] == CHECKPOINT_SHA256, 'unsupported official TabICLv2 checkpoint identity')
        require(_hash_file(checkpoint['path']) == checkpoint['sha256'], 'checkpoint SHA-256 mismatch')
    return protocol, manifest


def _verify(inputs, protocol):
    inputs.verify()
    if protocol['checkpoint']:
        checkpoint = protocol['checkpoint']
        require(_hash_file(checkpoint['path']) == checkpoint['sha256'], 'checkpoint changed during execution')


def _predict(model, family, rows, detector):
    if not rows:
        return np.empty(0, dtype=float)
    values = _matrix(rows, detector)
    if family in NEURAL or family == 'tabicl':
        probabilities = np.asarray(model.predict_proba(values), dtype=float)
    elif family == 'xgboost':
        positive = np.asarray(model['estimator'].inplace_predict(values, strict_shape=True))
        require(positive.shape == (len(rows), 1), 'unexpected XGBoost output shape')
        probabilities = np.column_stack((1 - positive[:, 0], positive[:, 0]))
    else:
        if model['scaler'] is not None:
            values = model['scaler'].transform(values)
        require(list(model['estimator'].classes_) == [0, 1], 'incompatible classifier class order')
        probabilities = np.asarray(model['estimator'].predict_proba(values), dtype=float)
    require(probabilities.shape == (len(rows), 2) and np.isfinite(probabilities).all()
            and ((probabilities >= 0) & (probabilities <= 1)).all()
            and np.allclose(probabilities.sum(axis=1), 1., rtol=1e-6, atol=1e-7),
            'invalid or nonfinite model probabilities')
    return probabilities[:, 1]


def _fit(family, training, tuning, detector, config):
    values, tune_values = _matrix(training, detector), _matrix(tuning, detector)
    labels = np.array([old.CLASSES[row['weak_role']] for row in training], dtype=np.int64)
    tune_labels = np.array([old.CLASSES[row['weak_role']] for row in tuning], dtype=np.int64)
    weights, tune_weights = np.ones(len(training)), np.asarray(old.event_weights(tuning))
    return _fit_arrays(family, values, labels, weights, tune_values, tune_labels, tune_weights, detector, config)


def _fit_arrays(family, values, labels, weights, tune_values, tune_labels, tune_weights, detector, config):
    """Shared adapters for validated arrays, including disk-backed full-statistics inputs."""
    if family in NEURAL:
        from scripts.pid_neural_models import fit_neural
        return fit_neural(family, values, labels, weights, tune_values, tune_labels, tune_weights, config)
    if family == 'tabicl':
        from scripts.pid_foundation import fit_foundation
        return fit_foundation(values, labels, weights, config)
    if family == 'xgboost':
        xgb = old._xgboost()
        params = dict(config)
        rounds = params.pop('rounds')
        estimator = xgb.train(dict(params, objective='binary:logistic', booster='gbtree'),
                              xgb.DMatrix(values, label=labels, weight=weights,
                                          feature_names=list(old.FEATURES[detector]), nthread=1),
                              num_boost_round=rounds)
        return dict(estimator=estimator, scaler=None)
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    parameters = dict(config)
    parameters['random_state'] = parameters.pop('seed')
    scaler = StandardScaler().fit(values, sample_weight=weights) if family == 'logistic_regression' else None
    estimator = (LogisticRegression(**parameters, class_weight=None) if scaler is not None
                 else RandomForestClassifier(**parameters, class_weight=None))
    with warnings.catch_warnings():
        warnings.simplefilter('error', ConvergenceWarning)
        estimator.fit(scaler.transform(values) if scaler is not None else values, labels, sample_weight=weights)
    return dict(estimator=estimator, scaler=scaler)


def _save_model(model, family, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if family in NEURAL or family == 'tabicl':
        model.save(path)
    else:
        import joblib
        joblib.dump(model, path)


def _load_model(family, path):
    if family in NEURAL:
        from scripts.pid_neural_models import NeuralPredictor
        return NeuralPredictor.load(path)
    if family == 'tabicl':
        from scripts.pid_foundation import FoundationPredictor
        return FoundationPredictor.load(path)
    import joblib
    return joblib.load(path)


def _resource_info(started):
    return dict(wall_seconds=time.monotonic() - started,
                max_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                max_rss_unit='bytes' if sys.platform == 'darwin' else 'KiB',
                process_id=os.getpid())


def _inventory(rows, covered_ids, domains):
    def reason(row):
        if tuple(candidate_id(row)) in covered_ids:
            return 'covered'
        region = next((r for r in domains[row['detector']]
                       if r['type_or_association'] == row['detector_type']), None)
        if region is None:
            return 'undeclared_detector_region'
        if not old._valid_measurements(row):
            return 'invalid_required_measurement'
        if list(old._missing(row)) not in region['allowed_missing_features']:
            return 'undeclared_missing_feature_pattern'
        return 'outside_fixed_feature_domain'

    return [dict(candidate_id=candidate_id(row), acquisition=row['acquisition'],
                 role=row['run_role'], detector_type=row['detector_type'], weak_role=row['weak_role'],
                 covered=tuple(candidate_id(row)) in covered_ids, coverage_reason=reason(row)) for row in rows]


def run(args):
    started = time.monotonic()
    inputs = old.Inputs()
    protocol, manifest = _protocol(args, inputs)
    require(set(protocol['families']) <= set(FAMILIES), 'inactive or unknown training family')
    rows = _read_rows(inputs, manifest, {'training', 'tuning'})
    receipt = dict(schema=1, status='complete', protocol_sha256=args.protocol_sha256,
                   manifest=protocol['manifest'], label_status=old.LABEL_STATUS,
                   evaluation_seen_before=protocol['evaluation_seen_before'], rules=RULES,
                   evaluation_visibility_basis=VISIBILITY_BASIS,
                   versions=protocol['versions'], detectors={}, input_sha256={})
    covered_ids = set()
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        for detector in old.FEATURES:
            covered = _covered(rows, detector, manifest['domains'])
            covered_ids.update(tuple(candidate_id(row)) for row in covered)
            grouped = {role: [row for row in covered if row['run_role'] == role] for role in ('training', 'tuning')}
            coverage = {role: _coverage([row for row in rows if row['run_role'] == role], selected, detector)
                        for role, selected in grouped.items()}
            # Validate finite shared features before any family's preprocessing.
            for selected in grouped.values():
                if selected:
                    _matrix(selected, detector)
            balanced = event_balanced_rows(grouped['training'], protocol['settings']['seed'])
            result = dict(domains=manifest['domains'][detector], feature_order=list(old.FEATURES[detector]),
                          coverage=coverage, eligible_training_events=len(balanced),
                          correlated_training_candidates_removed=len(grouped['training']) - len(balanced), fractions={})
            receipt['detectors'][detector] = result
            for fraction in protocol['fractions']:
                training = fraction_rows(balanced, fraction)
                ids = [candidate_id(row) for row in training]
                cohort = dict(status='not_estimable', training_candidates=len(training),
                              training_candidate_ids=ids, training_candidate_ids_sha256=historical.identity_digest(training),
                              training_weight=float(len(training)), classes=old._counts(training), models={})
                key = format(fraction, '.12g')
                result['fractions'][key] = cohort
                if not training or len({row['weak_role'] for row in training}) < 2:
                    cohort['reason'] = 'training_fraction_requires_both_classes'
                    continue
                tuning = grouped['tuning']
                if not tuning or len({row['weak_role'] for row in tuning}) < 2:
                    cohort['reason'] = 'covered_tuning_requires_both_classes'
                    continue
                cohort['status'] = 'estimable'
                for family in protocol['families']:
                    attempts, best_model, best_loss, best_index = [], None, math.inf, None
                    for index, config in enumerate(protocol['configurations'][family]):
                        fit_start = time.monotonic()
                        model = _fit(family, training, tuning, detector, config)
                        scores = _predict(model, family, tuning, detector)
                        metric = historical.metrics(tuning, scores)
                        attempts.append(dict(config=config, tuning=metric, seconds=time.monotonic() - fit_start,
                                             training_info=getattr(model, 'training_info', {})))
                        loss = metric['weighted_log_loss']
                        value = loss['value'] if loss['status'] == 'finite' else math.inf
                        if value < best_loss:
                            best_loss, best_model, best_index = value, model, index
                    if best_model is None:
                        cohort['models'][family] = dict(status='not_estimable', reason='no_finite_tuning_loss', attempts=attempts)
                        continue
                    suffix = '.pt' if family in NEURAL else '.npz' if family == 'tabicl' else '.joblib'
                    relative = Path('models') / detector / key / (family + suffix)
                    _save_model(best_model, family, output / relative)
                    reloaded = _load_model(family, output / relative)
                    require(np.allclose(_predict(best_model, family, tuning, detector),
                                        _predict(reloaded, family, tuning, detector), rtol=1e-6, atol=1e-7),
                            'saved model reload prediction mismatch')
                    cohort['models'][family] = dict(status='complete', artifact=dict(path=str(relative),
                        sha256=_hash_file(output / relative)), selected=attempts[best_index], attempts=attempts,
                        training_candidate_ids_sha256=cohort['training_candidate_ids_sha256'])
        _json(output / 'candidate_inventory.json', _inventory(rows, covered_ids, manifest['domains']))
        receipt['candidate_inventory'] = dict(path='candidate_inventory.json', sha256=_hash_file(output / 'candidate_inventory.json'))
        receipt['input_sha256'] = {str(path): digest for path, digest in inputs.hashes.items()}
        receipt['resources'] = _resource_info(started)
        _json(output / 'training.json', receipt)
        _json(output / 'training.sha256.json', dict(sha256=_hash_file(output / 'training.json')))
        _verify(inputs, protocol)
    return receipt


def _diagnostics(rows, scores):
    cells = []
    for run, acquisition, code in sorted({(r['run'], r['acquisition'], r['detector_type']) for r in rows}):
        positions = [i for i, r in enumerate(rows) if (r['run'], r['acquisition'], r['detector_type']) == (run, acquisition, code)]
        cells.append(dict(run=run, acquisition=acquisition, type_or_association=code,
                          metrics=historical.metrics([rows[i] for i in positions], scores[positions])))
    return cells


def evaluate(args):
    started = time.monotonic()
    inputs = old.Inputs()
    protocol, manifest = _protocol(args, inputs)
    directory = args.training_dir.resolve()
    require(_sha(args.training_sha256), 'evaluation requires an externally supplied training SHA-256')
    identity = inputs.json(directory / 'training.sha256.json')
    require(identity.get('sha256') == args.training_sha256, 'training SHA-256 sidecar differs from supplied identity')
    training = inputs.json(directory / 'training.json', args.training_sha256)
    require(training.get('schema') == 1 and training.get('status') == 'complete'
            and training.get('protocol_sha256') == args.protocol_sha256
            and training.get('rules') == RULES and training.get('versions') == protocol['versions']
            and training.get('evaluation_visibility_basis') == VISIBILITY_BASIS
            and training.get('manifest') == protocol['manifest'], 'incompatible frozen training result')
    require(args.role in ('calibration', 'test'), 'evaluation role must be calibration or test')
    artifacts = {}
    # Verify every published model before opening the requested evaluation role.
    for detector, data in training['detectors'].items():
        for fraction, cohort in data['fractions'].items():
            for family, model in cohort['models'].items():
                if model['status'] != 'complete':
                    continue
                record = model['artifact']
                path = (directory / record['path']).resolve()
                require(path.is_relative_to(directory), 'model artifact escapes training directory')
                inputs.read(path, record['sha256'])
                artifacts[(detector, fraction, family)] = path
    inventory = training['candidate_inventory']
    inputs.read(directory / inventory['path'], inventory['sha256'])
    rows = _read_rows(inputs, manifest, {args.role})
    receipt = dict(schema=1, status='complete', role=args.role, protocol_sha256=args.protocol_sha256,
                   training_sha256=identity['sha256'], label_status=old.LABEL_STATUS,
                   evaluation_seen_before=protocol['evaluation_seen_before'],
                   evaluation_visibility_basis=VISIBILITY_BASIS, detectors={})
    covered_ids = set()
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        for detector, data in training['detectors'].items():
            covered = _covered(rows, detector, manifest['domains'])
            covered_ids.update(tuple(candidate_id(row)) for row in covered)
            if covered:
                _matrix(covered, detector)
            result = dict(coverage=_coverage(rows, covered, detector), fractions={})
            receipt['detectors'][detector] = result
            for fraction, cohort in data['fractions'].items():
                models = {}
                result['fractions'][fraction] = models
                if cohort['status'] != 'estimable':
                    continue
                for family, record in cohort['models'].items():
                    if record['status'] != 'complete':
                        models[family] = dict(status='not_estimable', reason=record['reason'])
                        continue
                    model = _load_model(family, artifacts[(detector, fraction, family)])
                    scores = _predict(model, family, covered, detector)
                    result_model = dict(status='complete', metrics=historical.metrics(covered, scores),
                                        by_run_acquisition_region=_diagnostics(covered, scores))
                    models[family] = result_model
                    if args.role == 'calibration':
                        thresholds, diagnostics = old.select_thresholds([r['weak_role'] for r in covered], scores)
                        result_model.update(thresholds=thresholds, threshold_diagnostics=diagnostics,
                                            historical_weak_role_gate_passed=thresholds is not None)
                    relative = Path('scores') / detector / fraction / (family + '.jsonl')
                    (output / relative).parent.mkdir(parents=True, exist_ok=True)
                    weights = old.event_weights(covered)
                    with (output / relative).open('w') as stream:
                        for row, score, weight in zip(covered, scores, weights):
                            stream.write(json.dumps(dict(candidate_id=candidate_id(row), acquisition=row['acquisition'],
                                weak_role=row['weak_role'], probability_proton=float(score), event_weight=weight),
                                allow_nan=False) + '\n')
                    result_model['scores'] = dict(path=str(relative), sha256=_hash_file(output / relative))
        _json(output / 'candidate_inventory.json', _inventory(rows, covered_ids, manifest['domains']))
        receipt['candidate_inventory'] = dict(path='candidate_inventory.json', sha256=_hash_file(output / 'candidate_inventory.json'))
        receipt['input_sha256'] = {str(path): digest for path, digest in inputs.hashes.items()}
        receipt['resources'] = _resource_info(started)
        _json(output / 'evaluation.json', receipt)
        _verify(inputs, protocol)  # Only bytes opened in THIS phase; never past training/tuning shards.
    return receipt


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    declaration = modes.add_parser('declare')
    declaration.add_argument('--manifest', type=Path, required=True)
    declaration.add_argument('--output-file', type=Path, required=True)
    declaration.add_argument('--families', choices=FAMILIES, nargs='+', default=list(FAMILIES))
    declaration.add_argument('--fractions', type=float, nargs='+', default=[.1, .3, 1.])
    declaration.add_argument('--seed', type=int, default=20261124)
    declaration.add_argument('--epochs', type=int, default=100)
    declaration.add_argument('--pretrain-epochs', type=int, default=50)
    declaration.add_argument('--batch-size', type=int, default=256)
    declaration.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    declaration.add_argument('--checkpoint', type=Path)
    declaration.add_argument('--checkpoint-sha256')
    declaration.add_argument('--context-limit', type=int, default=100000)
    for mode in ('run', 'evaluate'):
        sub = modes.add_parser(mode)
        sub.add_argument('--protocol', type=Path, required=True)
        sub.add_argument('--protocol-sha256', required=True)
        sub.add_argument('--output-dir', type=Path, required=True)
        if mode == 'evaluate':
            sub.add_argument('--training-dir', type=Path, required=True)
            sub.add_argument('--training-sha256', required=True,
                             help='externally recorded SHA-256 of completed training.json')
            sub.add_argument('--role', choices=('calibration', 'test'), required=True)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return {'declare': declare, 'run': run, 'evaluate': evaluate}[args.mode](args)


if __name__ == '__main__':
    main()
