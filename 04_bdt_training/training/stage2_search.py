"""Diagnostic staged Stage-2 search, isolated from the frozen v2 contract.

Only original-training origins enter the three OOF folds. Validation chooses
between refitted family/objective finalists; selection.json is durable before
this module returns a model to any caller that might inspect test predictions.
"""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, replace
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import time

import numpy as np

from bdt_training.training.stage2_optimization import file_hash, json_hash

SEED = 20261125
FEATURE_SETS = ('mass2', 'geometry23', 'clusters')
OBJECTIVES = ('classifier', 'ranker')
POLICY = 'pooled OOF correct count; fewer trees, lower depth, fewer features, classifier first; then deterministic configuration order'


@dataclass(frozen=True)
class SearchConfig:
    feature_set: str
    objective: str
    n_estimators: int = 150
    max_depth: int = 2
    learning_rate: float = .03
    min_child_weight: float = 1.
    subsample: float = 1.
    colsample_bytree: float = 1.
    reg_lambda: float = 1.
    reg_alpha: float = 0.
    gamma: float = 0.

    def __post_init__(self):
        if self.feature_set not in FEATURE_SETS or self.objective not in OBJECTIVES:
            raise ValueError('unknown feature family or objective')
        if (type(self.n_estimators) is not int or self.n_estimators < 1
                or type(self.max_depth) is not int or self.max_depth < 1):
            raise ValueError('positive integer trees and depth required')
        values = [self.learning_rate, self.min_child_weight, self.subsample,
                  self.colsample_bytree, self.reg_lambda, self.reg_alpha, self.gamma]
        if (not np.isfinite(values).all() or not 0 < self.learning_rate <= 1
                or not 0 < self.subsample <= 1 or not 0 < self.colsample_bytree <= 1
                or min(self.min_child_weight, self.reg_lambda, self.reg_alpha, self.gamma) < 0):
            raise ValueError('invalid estimator parameter')

    def to_dict(self):
        return asdict(self)


def stage_a_grid(family, objective):
    return tuple(SearchConfig(family, objective, trees, depth, rate)
                 for depth, trees, rate in itertools.product((2, 3, 4), (150, 300, 600), (.03, .06, .10)))


def stage_b_grid(config):
    return tuple(replace(config, min_child_weight=child, subsample=row,
                         colsample_bytree=column, reg_lambda=l2, reg_alpha=l1, gamma=0.)
                 for child, row, column, l2, l1 in itertools.product(
                     (1., 5., 15.), (.8, 1.), (.8, 1.), (1., 5., 20.), (0., .5)))


def _schema(family):
    from bdt_training.training.stage2_cluster_features import feature_schema
    return feature_schema(family)


def _width(family):
    return len(_schema(family)['feature_names'])


def origin_folds(origins, split):
    """Deterministic balanced origin assignment; replicas cannot cross splits."""
    origins, split = np.asarray(origins), np.asarray(split)
    if (origins.ndim != 1 or split.shape != origins.shape or split.dtype.kind not in 'iu'
            or not np.isin(split, (0, 1, 2)).all() or origins.dtype.kind not in 'USiu'):
        raise ValueError('aligned origin identifiers and integer train/validation/test split required')
    membership = {}
    for origin, part in zip(origins.tolist(), split.tolist()):
        if origin in membership and membership[origin] != part:
            raise ValueError('origin crosses frozen split boundaries')
        membership[origin] = part
    train = [origin for origin, part in membership.items() if part == 0]
    if len(train) < 3:
        raise ValueError('three training origins required for three folds')
    train.sort(key=lambda origin: (json_hash([SEED, origin]), str(origin)))
    mapping = {origin: i % 3 for i, origin in enumerate(train)}
    return np.array([mapping[origin] if part == 0 else -1
                     for origin, part in zip(origins.tolist(), split.tolist())], dtype=np.int8)


def _features(features, config):
    X = np.asarray(features, dtype=np.float32)
    if X.ndim != 3 or X.shape[1:] != (6, _width(config.feature_set)):
        raise ValueError('features must have declared (N,6,F) shape')
    return X


def training_arrays(features, labels, mask, config):
    X = _features(features, config)
    labels, mask = np.asarray(labels), np.asarray(mask)
    if mask.shape != (len(X),) or mask.dtype.kind != 'b' or not mask.any():
        raise ValueError('nonempty aligned boolean training mask required')
    if labels.shape != (len(X),) or labels.dtype.kind not in 'iu' or not np.isin(labels[mask], np.arange(6)).all():
        raise ValueError('training labels must be aligned integers in 0..5')
    if np.isinf(X[mask]).any() or (config.feature_set != 'clusters' and not np.isfinite(X[mask]).all()):
        raise ValueError('training features require finite controls or explicit cluster missingness')
    targets = (np.arange(6)[None, :] == labels[mask, None]).astype(np.int8).ravel()
    n = int(mask.sum())
    groups = np.full(n, 6, dtype=np.uint32) if config.objective == 'ranker' else None
    weights = np.ones(n) if groups is not None else np.full(6*n, 1/6)
    return X[mask].reshape(6*n, -1), targets, weights, groups


def estimator_settings(config, threads):
    if type(threads) is not int or threads < 1:
        raise ValueError('threads must be a positive integer')
    params = config.to_dict()
    params.pop('feature_set')
    params['objective'] = 'binary:logistic' if config.objective == 'classifier' else 'rank:pairwise'
    params.update(tree_method='hist', device='cpu', n_jobs=threads,
                  random_state=SEED, booster='gbtree', max_bin=256, base_score=.5, verbosity=0)
    return params


def fit_model(features, labels, mask, config, *, threads=1):
    from xgboost import XGBClassifier, XGBRanker
    rows, targets, weights, groups = training_arrays(features, labels, mask, config)
    cls = XGBClassifier if config.objective == 'classifier' else XGBRanker
    model = cls(**estimator_settings(config, threads))
    kwargs = {} if groups is None else {'group': groups}
    model.fit(rows, targets, sample_weight=weights, verbose=False, **kwargs)
    model.get_booster().set_attr(stage2_search_config_sha256=json_hash(config.to_dict()),
                                 stage2_search_settings=json.dumps(estimator_settings(config, threads), sort_keys=True))
    return model


def predict_scores(model, features, config):
    X = _features(features, config)
    if np.isinf(X).any() or (config.feature_set != 'clusters' and not np.isfinite(X).all()):
        raise ValueError('prediction features require finite controls or explicit cluster missingness')
    if not len(X):
        return np.empty((0, 6), dtype=np.float32)
    rows = X.reshape(-1, X.shape[-1])
    scores = (model.predict_proba(rows)[:, 1] if config.objective == 'classifier'
              else model.predict(rows)).reshape(-1, 6)
    if not np.isfinite(scores).all():
        raise ValueError('nonfinite model scores')
    return scores


def _write_json(path, value):
    """Exclusive atomic publication; crash leftovers are rejected on resume."""
    path = Path(path)
    if path.exists():
        raise ValueError(f'refusing to overwrite receipt: {path}')
    temporary = path.with_name(path.name+'.partial')
    with temporary.open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.rename(path)


def _read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise ValueError(f'malformed or missing receipt: {path}') from exc


def _array_hash(value):
    value = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(str(value.dtype).encode())
    digest.update(str(value.shape).encode())
    digest.update(value.tobytes())
    return digest.hexdigest()


def source_identity():
    from bdt_training.training import stage2_cluster_features, stage2_diagnostic, stage2_optimization
    from graal_common.physics import channels, pairing
    modules = (stage2_cluster_features, stage2_diagnostic, stage2_optimization, channels, pairing)
    paths = [Path(__file__), *(Path(module.__file__) for module in modules),
             *(Path(__file__).resolve().parents[2]/'scripts'/name for name in
               ('search_stage2_pairing.py', 'optimize_stage2_pairing.py', 'benchmark_stage2_pairing.py'))]
    return {str(path.resolve()): file_hash(path) for path in paths}


def resource_budget(workers, threads):
    import xgboost
    if type(workers) is not int or workers < 1:
        raise ValueError('workers must be positive integer')
    estimator_settings(SearchConfig('mass2', 'classifier'), threads)
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count()
    if cpus is not None and workers*threads > cpus:
        raise ValueError('workers times threads exceeds available CPU budget')
    try:
        import psutil
        memory = dict(available_bytes=psutil.virtual_memory().available,
                      total_bytes=psutil.virtual_memory().total)
    except ImportError:
        memory = None
    gpu = dict(status='not inspected: nvidia-smi unavailable', execution='CPU only')
    executable = shutil.which('nvidia-smi')
    if executable:
        try:
            query = subprocess.run([executable, '--query-gpu=name,memory.total,memory.free,utilization.gpu',
                                    '--format=csv,noheader'], capture_output=True, text=True, timeout=5)
            gpu = dict(status='inspected' if query.returncode == 0 else 'inspection failed',
                       inventory=query.stdout.strip(), error=query.stderr.strip(), execution='CPU only')
        except (OSError, subprocess.TimeoutExpired) as exc:
            gpu = dict(status='inspection unavailable', error=str(exc), execution='CPU only')
    return dict(workers=workers, threads_per_fit=threads, aggregate_estimator_threads=workers*threads,
                available_cpus=cpus, cpu_scope='process affinity' if hasattr(os, 'sched_getaffinity') else 'host CPU count',
                memory=memory, load_average=list(os.getloadavg()), gpu=gpu, python=platform.python_version(),
                xgboost=xgboost.__version__, numpy=np.__version__, device='cpu')


def pregrid_pilot(features, labels, train, family, output, identity, *, workers, threads, configs=None):
    """Measure original-train cost/repeatability before a production grid freeze.

    This pilot checks the declared budget; it never changes grid parameters or
    selects science settings. Its exact-identity receipt is reused on resume.
    """
    budget = resource_budget(workers, threads)
    injected = configs is not None
    configs = tuple(configs) if injected else tuple(
        SearchConfig(family, objective, n_estimators=600, max_depth=4, learning_rate=.10)
        for objective in OBJECTIVES)
    if not configs:
        raise ValueError('pilot requires a representative configuration')
    train = np.asarray(train)
    bound = dict(input=identity, source=source_identity(), family=family,
                 configs=[config.to_dict() for config in configs],
                 features_sha256=_array_hash(features), labels_sha256=_array_hash(labels),
                 train_sha256=_array_hash(train),
                 budget={key: budget[key] for key in ('workers', 'threads_per_fit', 'aggregate_estimator_threads',
                                                      'python', 'xgboost', 'numpy', 'device')})
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        if {path.name for path in output.iterdir()} != {'pilot.json'}:
            raise ValueError('malformed partial pilot directory')
        receipt = _read_json(output/'pilot.json')
        if receipt.get('identity') != bound:
            raise ValueError('pilot identity differs from requested run')
        unsigned = {key: value for key, value in receipt.items() if key != 'receipt_sha256'}
        if receipt.get('receipt_sha256') != json_hash(unsigned):
            raise ValueError('pilot receipt checksum mismatch')
        return receipt
    output.mkdir(parents=True, exist_ok=True)
    fits = []
    for config in configs:
        if config.feature_set != family:
            raise ValueError('pilot configuration differs from feature family')
        started = time.monotonic()
        model = fit_model(features, labels, train, config, threads=threads)
        seconds = time.monotonic()-started
        scores = predict_scores(model, features[train], config)
        repeated = fit_model(features, labels, train, config, threads=1)
        check = predict_scores(repeated, features[train], config)
        difference = float(np.max(np.abs(scores-check)))
        if not np.allclose(scores, check, rtol=0, atol=1e-6):
            raise ValueError('pregrid pilot numerical repeatability failed')
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_bytes = int(peak if platform.system() == 'Darwin' else peak*1024)
        fits.append(dict(config=config.to_dict(), fit_seconds=seconds,
                         train_events_per_second=int(train.sum())/seconds,
                         process_peak_rss_bytes=peak_bytes, peak_scope='whole process, including loaded arrays',
                         max_abs_score_difference=difference, comparison_threads=1))
    receipt = dict(identity=bound, budget=budget, fits=fits, train_events=int(train.sum()),
                   grid_started=False, grid_tuned_from_pilot=False,
                   aggregate_memory_upper_estimate_bytes=workers*max(row['process_peak_rss_bytes'] for row in fits),
                   pilot_scope=('injected bounded library qualification configurations' if injected else
                                'maximum approved tree count/depth, full original training split, both objectives'),
                   memory_policy='conservative workers times whole-process pilot peak must fit currently available memory')
    if budget['memory'] and receipt['aggregate_memory_upper_estimate_bytes'] > budget['memory']['available_bytes']:
        raise ValueError('pilot aggregate memory estimate exceeds available allocation; reduce explicit worker budget')
    receipt['receipt_sha256'] = json_hash(receipt)
    _write_json(output/'pilot.json', receipt)
    return receipt


def _config_key(config):
    return (config.n_estimators, config.max_depth, _width(config.feature_set),
            OBJECTIVES.index(config.objective), json_hash(config.to_dict()))


def _select(rows, count='oof_correct'):
    return min(rows, key=lambda row: (-row[count], *_config_key(SearchConfig(**row['config']))))


def save_bundle(model, config, directory, provenance):
    """New diagnostic-only bundle; never accepted as a frozen v2 model."""
    booster = model.get_booster()
    stored = booster.attr('stage2_search_settings')
    settings = json.loads(stored) if stored else {}
    threads = settings.get('n_jobs', 1)
    if (settings != estimator_settings(config, threads)
            or booster.attr('stage2_search_config_sha256') != json_hash(config.to_dict())
            or booster.num_features() != _width(config.feature_set)
            or booster.num_boosted_rounds() != config.n_estimators):
        raise ValueError('fitted model differs from declared configuration')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    booster.set_attr(stage2_search_config_sha256=json_hash(config.to_dict()))
    model.save_model(directory/'model.json')
    schema = _schema(config.feature_set)
    metadata = dict(bundle_schema_version=1, kind='stage2_cluster_search_diagnostic', diagnostic_only=True,
                    config=config.to_dict(), estimator_settings=settings, feature_schema=schema,
                    feature_schema_sha256=json_hash(schema), model_sha256=file_hash(directory/'model.json'),
                    provenance=provenance)
    metadata['metadata_sha256'] = json_hash(metadata)
    _write_json(directory/'metadata.json', metadata)
    return metadata


def load_bundle(directory):
    from xgboost import XGBClassifier, XGBRanker
    directory = Path(directory)
    metadata = _read_json(directory/'metadata.json')
    try:
        checksum = metadata['metadata_sha256']
        unsigned = {key: value for key, value in metadata.items() if key != 'metadata_sha256'}
        config = SearchConfig(**metadata['config'])
        if checksum != json_hash(unsigned):
            raise ValueError('metadata checksum mismatch')
        if (metadata['bundle_schema_version'] != 1 or metadata['kind'] != 'stage2_cluster_search_diagnostic'
                or metadata['diagnostic_only'] is not True or metadata['feature_schema'] != _schema(config.feature_set)
                or metadata['feature_schema_sha256'] != json_hash(_schema(config.feature_set))
                or metadata['model_sha256'] != file_hash(directory/'model.json')):
            raise ValueError('bundle schema or model hash mismatch')
        model = (XGBClassifier if config.objective == 'classifier' else XGBRanker)()
        model.load_model(directory/'model.json')
        model.set_params(n_jobs=1)
        booster = model.get_booster()
        actual = json.loads(booster.save_config())['learner']['objective']['name']
        expected = 'binary:logistic' if config.objective == 'classifier' else 'rank:pairwise'
        if (actual != expected or booster.num_features() != _width(config.feature_set)
                or booster.num_boosted_rounds() != config.n_estimators
                or booster.attr('stage2_search_config_sha256') != json_hash(config.to_dict())):
            raise ValueError('model configuration differs from metadata')
    except (KeyError, TypeError, OSError) as exc:
        raise ValueError('malformed bundle configuration') from exc
    return model, metadata


def _fit_receipt(features, labels, train, assess, config, output, manifest_hash, tag, threads, keep_model=True):
    """Every reusable fit is bound to exact masks, arrays, config and sources."""
    identity = dict(manifest_sha256=manifest_hash, config=config.to_dict(), tag=tag,
                    train_sha256=_array_hash(train), assess_sha256=_array_hash(assess))
    directory = output/'fits'/json_hash(identity)
    if directory.exists():
        receipt = _read_json(directory/'receipt.json')
        unsigned = {key: value for key, value in receipt.items() if key != 'receipt_sha256'}
        if receipt.get('receipt_sha256') != json_hash(unsigned):
            raise ValueError('fit receipt checksum mismatch')
        if receipt.get('identity') != identity:
            raise ValueError('fit receipt identity mismatch')
        if set(path.name for path in directory.iterdir()) != {'model.json', 'scores.npz', 'receipt.json'}:
            raise ValueError('malformed partial fit directory')
        for name, digest in receipt['artifacts'].items():
            if file_hash(directory/name) != digest:
                raise ValueError('fit artifact checksum mismatch')
        if set(receipt['artifacts']) != {'model.json', 'scores.npz'}:
            raise ValueError('malformed fit receipt artifacts')
        from xgboost import XGBClassifier, XGBRanker
        model = (XGBClassifier if config.objective == 'classifier' else XGBRanker)()
        model.load_model(directory/'model.json')
        model.set_params(n_jobs=threads)
        with np.load(directory/'scores.npz', allow_pickle=False) as saved:
            scores = saved['scores']
        if scores.shape != (int(assess.sum()), 6) or not np.isfinite(scores).all():
            raise ValueError('malformed fit scores')
        if model.get_booster().attr('stage2_search_config_sha256') != json_hash(config.to_dict()):
            raise ValueError('fit model configuration mismatch')
        return model if keep_model else None, scores, receipt
    directory.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    model = fit_model(features, labels, train, config, threads=threads)
    scores = predict_scores(model, features[assess], config)
    model.get_booster().set_attr(stage2_search_config_sha256=json_hash(config.to_dict()))
    model.save_model(directory/'model.json')
    np.savez_compressed(directory/'scores.npz', scores=scores)
    receipt = dict(identity=identity, elapsed_seconds=time.monotonic()-start,
                   train_events=int(train.sum()), assess_events=int(assess.sum()),
                   artifacts={name: file_hash(directory/name) for name in ('model.json', 'scores.npz')})
    receipt['receipt_sha256'] = json_hash(receipt)
    _write_json(directory/'receipt.json', receipt)
    return model if keep_model else None, scores, receipt


def select_model(features, labels, split, origins, qualified, output, identity, *,
                 feature_sets=FEATURE_SETS, objectives=OBJECTIVES, workers=1, threads=1,
                 stage_a_factory=stage_a_grid, stage_b_factory=stage_b_grid, baseline_choices=None):
    """Fit/search original train only and persist final validation selection.

    Injectable grids support bounded library tests. CLI always uses approved grids.
    All completed fit artifacts are verified even on a completed-run resume.
    """
    labels, split, qualified = np.asarray(labels), np.asarray(split), np.asarray(qualified)
    folds = origin_folds(origins, split)
    if (labels.shape != split.shape or labels.dtype.kind not in 'iu'
            or qualified.shape != split.shape or qualified.dtype.kind != 'b'):
        raise ValueError('aligned integer labels and boolean qualification required')
    selection_mask = qualified & (split != 2)
    if not np.isin(labels[selection_mask], np.arange(6)).all():
        raise ValueError('qualified train/validation labels must be 0..5')
    validation = (split == 1) & qualified
    if not validation.any() or any(not ((folds == i) & qualified).any() for i in range(3)):
        raise ValueError('qualified validation and three nonempty folds required')
    budget = resource_budget(workers, threads)
    if baseline_choices is not None:
        baseline_choices = np.asarray(baseline_choices)
        if (baseline_choices.shape != split.shape or baseline_choices.dtype.kind not in 'iu'
                or not np.isin(baseline_choices[selection_mask], np.arange(6)).all()):
            raise ValueError('baseline candidate choices must be aligned integers in 0..5')
    grids = {(family, objective): tuple(stage_a_factory(family, objective))
             for family in feature_sets for objective in objectives}
    if not grids or any(not grid for grid in grids.values()):
        raise ValueError('nonempty search families, objectives and grids required')
    for family in feature_sets:
        _features(features[family], SearchConfig(family, 'classifier'))
        if len(features[family]) != len(labels):
            raise ValueError('feature/event alignment mismatch')
    # Freeze every possible B grid, including test-injected factories, before fitting.
    grid_identity = [{'family': family, 'objective': objective,
                      'A': [c.to_dict() for c in grid],
                      'B_by_A': {json_hash(c.to_dict()): [b.to_dict() for b in stage_b_factory(c)] for c in grid}}
                     for (family, objective), grid in grids.items()]
    manifest = dict(schema=1, kind='stage2_staged_search', identity=identity,
                    seed=SEED, folds_sha256=_array_hash(folds), origin_sha256=_array_hash(origins),
                    arrays={name: _array_hash(value) for name, value in
                            dict(labels=labels, split=split, qualified=qualified, **features).items()},
                    baseline_choices_sha256=_array_hash(baseline_choices) if baseline_choices is not None else None,
                    feature_schemas={name: _schema(name) for name in feature_sets},
                    grid=grid_identity, sources=source_identity(), selection_policy=POLICY,
                    fixed_settings=estimator_settings(SearchConfig('mass2', 'classifier'), threads),
                    budget={key: budget[key] for key in ('workers', 'threads_per_fit', 'aggregate_estimator_threads',
                                                       'python', 'xgboost', 'numpy', 'device')},
                    weights='classifier: six candidate weights 1/6; ranker: unit per six-row query',
                    test_previously_examined=True, diagnostic_only=True)
    manifest_hash = json_hash(manifest)
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        if _read_json(output/'manifest.json') != manifest:
            raise ValueError('resume manifest identity differs; use a new output directory')
        allowed = {'manifest.json', 'resources.json', 'folds.npz', 'fits', 'validation.json',
                   'selection.json', 'search.json', 'selected-model', 'pretest-checks.json', 'predictions.npz', 'metrics.json', 'completion.json'}
        if any(path.name not in allowed for path in output.iterdir()):
            raise ValueError('malformed partial output directory')
        if not (output/'folds.npz').is_file() or not (output/'resources.json').is_file():
            raise ValueError('malformed partial manifest directory')
        with np.load(output/'folds.npz', allow_pickle=False) as saved:
            if not np.array_equal(saved['fold'], folds):
                raise ValueError('fold identity differs')
    else:
        output.mkdir(parents=True, exist_ok=True)
        _write_json(output/'manifest.json', manifest)
        _write_json(output/'resources.json', budget)
        np.savez_compressed(output/'folds.npz', fold=folds)
    (output/'fits').mkdir(exist_ok=True)
    # Check orphaned fit directories before a resume can hide them behind a new grid path.
    for fit in (output/'fits').iterdir():
        if not fit.is_dir() or not (fit/'receipt.json').is_file():
            raise ValueError('malformed partial fit directory; preserve and inspect before retrying')
    table, searches = [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for (family, objective), grid_a in grids.items():
            X = np.asarray(features[family], dtype=np.float32)
            results = {}

            def evaluate(grid, stage):
                configs = tuple(dict.fromkeys(grid))
                jobs = []
                for config in configs:
                    if (config.feature_set, config.objective) != (family, objective):
                        raise ValueError('grid configuration differs from family/objective')
                    if config in results:
                        continue
                    for fold in range(3):
                        train = (split == 0) & qualified & (folds != fold)
                        assess = (folds == fold) & qualified
                        jobs.append((config, fold, train, assess))
                per_config = {}
                pending = {}
                iterator = iter(jobs)

                def submit_one():
                    task = next(iterator, None)
                    if task is None:
                        return False
                    config, fold, train, assess = task
                    future = pool.submit(_fit_receipt, X, labels, train, assess, config, output,
                                         manifest_hash, f'oof-{fold}', threads, False)
                    pending[future] = (config, fold, assess)
                    return True

                for _ in range(workers):
                    submit_one()
                while pending:
                    done, _ = wait(pending, return_when=FIRST_COMPLETED)
                    for future in done:
                        config, fold, assess = pending.pop(future)
                        _, scores, receipt = future.result()
                        correct = int((scores.argmax(axis=1) == labels[assess]).sum())
                        fold_row = dict(fold=fold, correct=correct, n=int(assess.sum()), fit_seconds=receipt['elapsed_seconds'])
                        if baseline_choices is not None:
                            fold_row['chi2_correct'] = int((baseline_choices[assess] == labels[assess]).sum())
                        per_config.setdefault(config, []).append(fold_row)
                        submit_one()
                for config in configs:
                    if config not in per_config:
                        continue
                    rows = per_config[config]
                    rows.sort(key=lambda row: row['fold'])
                    results[config] = dict(config=config.to_dict(), stage=stage,
                                           oof_correct=sum(row['correct'] for row in rows),
                                           oof_n=sum(row['n'] for row in rows), folds=rows)
                return [results[config] for config in configs]

            best_a = _select(evaluate(grid_a, 'A'))
            grid_b = tuple(stage_b_factory(SearchConfig(**best_a['config'])))
            if not grid_b:
                raise ValueError('stage B grid cannot be empty')
            evaluate(grid_b, 'B')
            searches.extend(results.values())
            best = _select(list(results.values()))
            config = SearchConfig(**best['config'])
            model, scores, _ = _fit_receipt(X, labels, (split == 0) & qualified, validation,
                                            config, output, manifest_hash, 'final-train', threads)
            table.append(dict(**best, validation_correct=int((scores.argmax(axis=1) == labels[validation]).sum()),
                              validation_n=int(validation.sum()), stage_a_selected=best_a['config']))
    selected = _select(table, 'validation_correct')
    config = SearchConfig(**selected['config'])
    if source_identity() != manifest['sources']:
        raise ValueError('search source identity changed during fitting')
    # Also bind complete OOF tables in persistent output, not only the winners.
    selection = dict(selected=selected, finalists=table, policy=POLICY, manifest_sha256=manifest_hash,
                     test_predictions_started=False, retrained_on_validation=False)
    for name, value in (('search.json', searches), ('validation.json', table), ('selection.json', selection)):
        if (output/name).exists():
            if _read_json(output/name) != value:
                raise ValueError('selection receipt identity differs')
        else:
            _write_json(output/name, value)
    # Reload the selected refit receipt; no fitting on validation and no test scores.
    model, _, _ = _fit_receipt(np.asarray(features[config.feature_set]), labels,
                              (split == 0) & qualified, validation, config, output,
                              manifest_hash, 'final-train', threads)
    return config, model, selection
