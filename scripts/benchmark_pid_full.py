#!/usr/bin/env python3
"""Disk-backed preparation and independent offline PID family fits.

Only training/tuning candidate payloads are opened. SQLite enforces identities
and selects the same seeded event representatives as benchmark_pid_extended.
Numeric caches are memory mapped; model adapters retain their declared internal
whole-array allocations, which require separate resource admission.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys
import time

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory
from scripts import benchmark_pid_extended as extended

old = extended.old
require = extended.require
BATCH = 65536


class StreamInputs:
    """Phase-local identities; neither scan nor final verification reads whole shards."""

    def __init__(self):
        self.hashes = {}

    def record(self, path, actual, expected=None):
        path = Path(path).resolve()
        require(expected is None or actual == expected, f'SHA-256 mismatch: {path}')
        require(self.hashes.setdefault(path, actual) == actual, f'input changed: {path}')
        return actual

    def track(self, path, expected=None):
        return self.record(path, extended._hash_file(path), expected)

    def json(self, path, expected=None):
        path = Path(path).resolve()
        with path.open('rb') as stream:
            payload = stream.read()  # Small control metadata only, never candidate JSONL.
        self.record(path, old.digest(payload), expected)
        return json.loads(payload)

    def rows(self, path, expected):
        digest = hashlib.sha256()
        with Path(path).open('rb') as stream:
            for number, line in enumerate(stream, 1):
                digest.update(line)
                require(bool(line.strip()), f'empty JSONL row: {path}:{number}')
                yield json.loads(line)
        self.record(path, digest.hexdigest(), expected)

    def verify(self):
        for path, expected in self.hashes.items():
            require(extended._hash_file(path) == expected, f'input changed: {path}')


def _log(event, **values):
    print(json.dumps(dict(event=event, **values), sort_keys=True, allow_nan=False), flush=True)


def _source_paths():
    return sorted({Path(__file__).resolve(), *extended._source_paths(extended.HISTORICAL_FAMILIES)})


def _sources(inputs):
    return {str(path): inputs.track(path) for path in _source_paths()}


def _validate_row(row, source_map, role, domains):
    require(isinstance(row, dict) and all(name in row for name in (
        'run', 'source_sha256', 'source_entry', 'detector', 'detector_index', 'detector_type',
        'run_role', 'weak_role', 'label_status', 'features', 'feature_status')), 'incomplete candidate row')
    require(type(row['run']) is int and extended._sha(row['source_sha256']), 'invalid candidate raw identity')
    source = source_map.get((row['run'], row['source_sha256']))
    require(source is not None and row['run_role'] == source['role'] == role
            and ('acquisition' not in row or row['acquisition'] == source['acquisition']),
            'candidate run role or acquisition differs from manifest')
    require(type(row['source_entry']) is int and row['source_entry'] >= 0
            and type(row['detector_index']) is int and row['detector_index'] >= 0
            and isinstance(row['detector'], str) and row['detector'] in old.FEATURES
            and type(row['detector_type']) is int and isinstance(row['weak_role'], str)
            and row['weak_role'] in old.CLASSES and row['label_status'] == old.LABEL_STATUS,
            'invalid candidate identity, detector or provisional role')
    features, statuses = row['features'], row['feature_status']
    require(isinstance(features, dict) and isinstance(statuses, dict)
            and features.keys() == statuses.keys() == set(old.FEATURES[row['detector']]),
            'incompatible candidate feature schema')
    for name, value in features.items():
        require((statuses[name] == 'measured' and extended._finite(value)) or (
            statuses[name] in ('nan', 'infinite', 'absent', 'nonfinite', 'invalid', 'invalid_shape')
            and value is None), 'inconsistent candidate feature/status')
    region = next((r for r in domains[row['detector']] if r['type_or_association'] == row['detector_type']), None)
    covered = region is not None and old._covered(row, region)
    reason = ('covered' if covered else 'undeclared_detector_region' if region is None else
              'invalid_required_measurement' if not old._valid_measurements(row) else
              'undeclared_missing_feature_pattern' if list(old._missing(row)) not in region['allowed_missing_features']
              else 'outside_fixed_feature_domain')
    values = [features[name] for name in old.FEATURES[row['detector']]]
    if covered:
        require(np.isfinite(np.asarray(values, dtype=np.float32)).all(),
                'covered benchmark features must all be finite; imputation is not authorized')
    return source, covered, reason, values


def _database(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA temp_store=FILE')
    connection.execute('PRAGMA cache_size=-32768')
    # Disposable staging index: only the atomic prepared products are published.
    connection.execute('PRAGMA journal_mode=OFF')
    connection.execute('PRAGMA synchronous=OFF')
    connection.execute('''CREATE TABLE candidates (
        ordinal INTEGER PRIMARY KEY, source_index INTEGER NOT NULL, run INTEGER NOT NULL,
        entry INTEGER NOT NULL, detector TEXT NOT NULL, slot INTEGER NOT NULL,
        region INTEGER NOT NULL, label INTEGER NOT NULL, role TEXT NOT NULL,
        acquisition TEXT NOT NULL, candidate_rank TEXT NOT NULL, event_rank TEXT NOT NULL,
        covered INTEGER NOT NULL, reason TEXT NOT NULL, x0 REAL, x1 REAL, x2 REAL,
        UNIQUE(source_index,run,entry,detector,slot))''')
    return connection


def _scan(connection, inputs, manifest, seed):
    source_map = {(r['run'], r['source_sha256']): dict(r, source_index=i)
                  for i, r in enumerate(manifest['sources'])}
    total = 0
    sql = 'INSERT INTO candidates VALUES (' + ','.join('?' for _ in range(17)) + ')'
    for shard in manifest['datasets']:
        if shard['role'] not in ('training', 'tuning'):
            continue
        _log('scan_start', path=shard['path'], role=shard['role'])
        for row in inputs.rows(shard['path'], shard['sha256']):
            source, covered, reason, values = _validate_row(row, source_map, shard['role'], manifest['domains'])
            identity = extended.candidate_id(row)
            values = values + [None] * (3 - len(values))
            try:
                connection.execute(sql, (total, source['source_index'], row['run'], row['source_entry'],
                    row['detector'], row['detector_index'], row['detector_type'], old.CLASSES[row['weak_role']],
                    row['run_role'], source['acquisition'], extended._seeded(seed, 'candidate', identity),
                    extended._seeded(seed, 'event', identity[:-1]), int(covered), reason, *values))
            except sqlite3.IntegrityError as error:
                raise ValueError('duplicate candidate identity across shards') from error
            total += 1
            if total % 10000 == 0:
                connection.commit()
                _log('scan_progress', candidates=total)
        connection.commit()
        _log('scan_complete', path=shard['path'], candidates=total)
    connection.execute('CREATE INDEX role_detector_coverage ON candidates(role,detector,covered)')
    connection.execute('''CREATE TABLE representatives AS
        SELECT ordinal,event_rank,detector FROM (
          SELECT ordinal,event_rank,detector,
            ROW_NUMBER() OVER(PARTITION BY source_index,run,entry,detector ORDER BY candidate_rank,ordinal) AS rank
          FROM candidates WHERE role='training' AND covered=1) WHERE rank=1''')
    connection.execute('CREATE INDEX representative_order ON representatives(detector,event_rank)')
    connection.commit()


def _identity(row, sources):
    return [sources[row['source_index']]['source_sha256'], row['run'], row['entry'], row['detector'], row['slot']]


def _id_digest_start():
    digest = hashlib.sha256()
    digest.update(b'[')
    return digest


def _id_digest_add(digest, identity, first):
    if not first:
        digest.update(b',')
    digest.update(json.dumps(identity, separators=(',', ':')).encode())


def _write_split(connection, output, detector, role, count, sources):
    relative = Path(detector)
    (output / relative).mkdir(exist_ok=True)
    paths = {name: relative / f'{role}_{name}.npy' for name in ('X', 'y', 'weights')}
    ids = relative / f'{role}_ids.jsonl'
    width = len(old.FEATURES[detector])
    arrays = {name: np.lib.format.open_memmap(output / path, mode='w+', dtype=dtype, shape=shape)
              for (name, path), dtype, shape in zip(paths.items(), (np.float32, np.int64, np.float64),
                                                   ((count, width), (count,), (count,)))}
    query = ('''SELECT c.*,1 AS multiplicity FROM representatives r JOIN candidates c USING(ordinal)
                WHERE r.detector=? ORDER BY r.event_rank LIMIT ?''' if role == 'training' else
             '''SELECT *,COUNT(*) OVER(PARTITION BY source_index,run,entry,detector) AS multiplicity
                FROM candidates WHERE detector=? AND role='tuning' AND covered=1 ORDER BY ordinal''')
    parameters = (detector, count) if role == 'training' else (detector,)
    digest, classes, observed = _id_digest_start(), Counter(), 0
    with (output / ids).open('w') as stream:
        for row in connection.execute(query, parameters):
            identity = _identity(row, sources)
            arrays['X'][observed] = tuple(row[f'x{i}'] for i in range(width))
            arrays['y'][observed] = row['label']
            arrays['weights'][observed] = 1. / row['multiplicity']
            _id_digest_add(digest, identity, observed == 0)
            stream.write(json.dumps(dict(candidate_id=identity, acquisition=row['acquisition'],
                detector_type=row['region'], weak_role='proton' if row['label'] else 'pion'),
                separators=(',', ':')) + '\n')
            classes['proton' if row['label'] else 'pion'] += 1
            observed += 1
    require(observed == count, 'prepared candidate count does not close')
    digest.update(b']')
    for array in arrays.values():
        array.flush()
        array._mmap.close()
    return dict(**{name: str(path) for name, path in paths.items()}, ids=str(ids), candidates=count,
                classes={name: classes[name] for name in old.CLASSES},
                candidate_identities_sha256=digest.hexdigest())


def prepare(args):
    started = time.monotonic()
    require(0 <= args.seed < 2**32 and (args.max_training_events is None or args.max_training_events > 0),
            'invalid preparation seed or explicit training tier')
    inputs = StreamInputs()
    manifest_path = args.manifest.resolve()
    manifest = extended.validate_manifest(inputs.json(manifest_path), manifest_path.parent,
                                          required_roles=('training', 'tuning'))
    source_hashes = _sources(inputs)
    receipt = dict(schema=1, status='complete', label_status=old.LABEL_STATUS,
        evaluation_seen_before=manifest['evaluation_seen_before'], evaluation_visibility_basis=extended.VISIBILITY_BASIS,
        manifest=dict(path=str(manifest_path), sha256=inputs.hashes[manifest_path]), manifest_data=manifest,
        seed=args.seed, domains=manifest['domains'], source_sha256=source_hashes, rules=extended.RULES,
        training_tier=dict(kind='all_available_events' if args.max_training_events is None else
                           'explicit_maximum_events_per_detector', max_training_events=args.max_training_events),
        preparation_runtime=dict(python=sys.version, numpy=np.__version__, sqlite=sqlite3.sqlite_version), detectors={})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        database = output / 'candidate-index.sqlite'
        connection = _database(database)
        try:
            _scan(connection, inputs, manifest, args.seed)
            for detector in old.FEATURES:
                eligible = connection.execute('SELECT COUNT(*) FROM representatives WHERE detector=?', (detector,)).fetchone()[0]
                training = min(eligible, args.max_training_events) if args.max_training_events is not None else eligible
                counts = dict(connection.execute('SELECT role,COUNT(*) FROM candidates WHERE detector=? AND covered=1 GROUP BY role',
                                                 (detector,)).fetchall())
                coverage = [dict(row) for row in connection.execute('''SELECT role,run,acquisition,region AS type_or_association,
                    label,reason,COUNT(*) AS candidates FROM candidates WHERE detector=?
                    GROUP BY role,run,acquisition,region,label,reason ORDER BY role,run,region,label,reason''', (detector,))]
                receipt['detectors'][detector] = dict(feature_order=list(old.FEATURES[detector]),
                    eligible_training_events=eligible, correlated_training_candidates_removed=counts.get('training', 0) - eligible,
                    coverage=coverage,
                    training=_write_split(connection, output, detector, 'training', training, manifest['sources']),
                    tuning=_write_split(connection, output, detector, 'tuning', counts.get('tuning', 0), manifest['sources']))
            with (output / 'candidate_inventory.jsonl').open('w') as stream:
                for row in connection.execute('SELECT * FROM candidates ORDER BY ordinal'):
                    stream.write(json.dumps(dict(candidate_id=_identity(row, manifest['sources']), role=row['role'],
                        acquisition=row['acquisition'], detector_type=row['region'],
                        weak_role='proton' if row['label'] else 'pion', covered=bool(row['covered']),
                        coverage_reason=row['reason']), separators=(',', ':')) + '\n')
        finally:
            connection.close()
        database.unlink()
        receipt['files'] = {str(path.relative_to(output)): extended._hash_file(path)
                            for path in sorted(output.rglob('*')) if path.is_file()}
        receipt['input_sha256'] = {str(path): digest for path, digest in inputs.hashes.items()}
        receipt['resources'] = extended._resource_info(started)
        extended._json(output / 'prepared.json', receipt)
        inputs.verify()
    _log('prepared', output=str(args.output_dir), resources=receipt['resources'],
         training_events={d: r['training']['candidates'] for d, r in receipt['detectors'].items()})
    return receipt


def admit_context(family, counts, fractions, context_limit):
    require(type(context_limit) is int and context_limit > 0, 'invalid context_limit')
    if family == 'tabicl':
        require(all(math.floor(count * fraction) <= context_limit for count in counts for fraction in fractions),
                'TabICL context_limit exceeded by requested cohort; prepare an explicit common tier or admit a larger context')


def _prefix_digest(path, count):
    digest, observed = _id_digest_start(), 0
    with Path(path).open() as stream:
        for line in stream:
            if observed == count:
                break
            identity = json.loads(line)['candidate_id']
            _id_digest_add(digest, identity, observed == 0)
            observed += 1
    require(observed == count, 'candidate ID prefix count disagrees with prepared arrays')
    digest.update(b']')
    return digest.hexdigest()


def _probabilities(model, family, values):
    if family in extended.NEURAL or family == 'tabicl':
        result = np.asarray(model.predict_proba(values), dtype=float)
    elif family == 'xgboost':
        scores = np.asarray(model['estimator'].inplace_predict(values, strict_shape=True))
        require(scores.shape == (len(values), 1), 'unexpected XGBoost score shape')
        result = np.column_stack((1 - scores[:, 0], scores[:, 0]))
    else:
        require(list(model['estimator'].classes_) == [0, 1], 'incompatible classifier classes')
        values = model['scaler'].transform(values) if model['scaler'] is not None else values
        result = np.asarray(model['estimator'].predict_proba(values), dtype=float)
    require(result.shape == (len(values), 2) and np.isfinite(result).all()
            and ((result >= 0) & (result <= 1)).all()
            and np.allclose(result.sum(axis=1), 1., rtol=1e-6, atol=1e-7), 'invalid or nonfinite model probabilities')
    return result[:, 1]


def array_metrics(labels, scores, weights, identities):
    """Exact un-clipped loss and historical decision conventions without row dictionaries."""
    require(labels.shape == scores.shape == weights.shape and np.isfinite(scores).all()
            and ((scores >= 0) & (scores <= 1)).all(), 'invalid metric arrays')
    require(np.isin(labels, [0, 1]).all() and np.isfinite(weights).all() and (weights > 0).all(), 'invalid targets or weights')
    total = math.fsum(map(float, weights))
    require(total > 0, 'empty or zero-weight tuning arrays')
    def terms():
        for label, score, weight in zip(labels, scores, weights):
            probability = float(score) if label else 1 - float(score)
            if probability == 0:
                yield math.inf
            else:
                yield -float(weight) * math.log(probability)
    loss = math.fsum(terms())
    loss /= total
    decided = math.fsum(float(w) for p, w in zip(scores, weights) if p != .5)
    correct = math.fsum(float(w) for y, p, w in zip(labels, scores, weights) if p != .5 and (p > .5) == bool(y))
    return dict(candidates=len(labels), roles={'pion': int(np.count_nonzero(labels == 0)),
                'proton': int(np.count_nonzero(labels == 1))}, candidate_identities_sha256=identities, event_weight=total,
                weighted_log_loss=dict(status='finite' if math.isfinite(loss) else 'infinite', value=loss if math.isfinite(loss) else None),
                weighted_brier=math.fsum(float(w) * (float(p) - int(y))**2 for y, p, w in zip(labels, scores, weights)) / total,
                exact_score_ties=int(np.count_nonzero(scores == .5)), decision_weight_fraction=decided / total,
                weak_agreement_on_decisions=correct / decided if decided else None)


def _score(model, family, values, path):
    result = np.lib.format.open_memmap(path, mode='w+', dtype=np.float64, shape=(len(values),))
    for first in range(0, len(values), BATCH):
        result[first:first + BATCH] = _probabilities(model, family, values[first:first + BATCH])
    result.flush()
    return result


def _arrays(directory, record, width):
    result = tuple(np.load(directory / record[name], mmap_mode='r', allow_pickle=False) for name in ('X', 'y', 'weights'))
    X, y, weights = result
    require(X.shape == (record['candidates'], width) and y.shape == weights.shape == (len(X),)
            and X.dtype == np.float32 and y.dtype == np.int64 and weights.dtype == np.float64,
            'incompatible prepared numeric arrays')
    return result


def run(args):
    require(args.family in extended.FAMILIES, 'inactive or unknown training family')
    started = time.monotonic()
    require(extended._sha(args.prepared_sha256), 'prepared input requires SHA-256')
    inputs = StreamInputs()
    directory = args.prepared_dir.resolve()
    prepared = inputs.json(directory / 'prepared.json', args.prepared_sha256)
    require(prepared.get('schema') == 1 and prepared.get('status') == 'complete'
            and prepared.get('label_status') == old.LABEL_STATUS and prepared.get('rules') == extended.RULES,
            'incompatible prepared PID cache')
    require(set(prepared['source_sha256']) == {str(path) for path in _source_paths()}, 'prepared source declarations differ')
    for path, digest in prepared['source_sha256'].items():
        inputs.track(path, digest)
    for relative, digest in prepared['files'].items():
        path = (directory / relative).resolve()
        require(path.is_relative_to(directory), 'prepared artifact escapes cache directory')
        inputs.track(path, digest)
    fractions = args.fractions
    require(bool(fractions) and all(extended._finite(f) and 0 < f <= 1 for f in fractions)
            and fractions == sorted(set(fractions)) and len({format(f, '.12g') for f in fractions}) == len(fractions),
            'fractions require increasing unique keys in (0,1]')
    require(args.epochs > 0 and args.pretrain_epochs >= 0 and args.batch_size > 0, 'invalid neural fit limits')
    admit_context(args.family, [r['training']['candidates'] for r in prepared['detectors'].values()], fractions, args.context_limit)
    checkpoint = None
    if args.family == 'tabicl':
        from scripts.pid_foundation import CHECKPOINT_SHA256
        require(args.checkpoint is not None and args.checkpoint_sha256 == CHECKPOINT_SHA256,
                'TabICL requires the pinned official checkpoint')
        inputs.track(args.checkpoint, CHECKPOINT_SHA256)
        checkpoint = dict(path=str(args.checkpoint.resolve()), sha256=CHECKPOINT_SHA256)
    else:
        require(args.checkpoint is None and args.checkpoint_sha256 is None, 'checkpoint supplied without TabICL')
    settings = dict(seed=prepared['seed'], epochs=args.epochs, pretrain_epochs=args.pretrain_epochs,
                    batch_size=args.batch_size, device=args.device, context_limit=args.context_limit,
                    checkpoint_path=checkpoint['path'] if checkpoint else None,
                    checkpoint_sha256=checkpoint['sha256'] if checkpoint else None)
    configs = extended._configs([args.family], settings)[args.family]
    protocol = dict(schema=1, prepared_sha256=args.prepared_sha256, family=args.family, fractions=fractions,
                    settings=settings, configurations=configs, source_sha256=prepared['source_sha256'],
                    versions=extended._versions([args.family]), prediction_batch_size=BATCH,
                    label_status=old.LABEL_STATUS, evaluation_seen_before=prepared['evaluation_seen_before'],
                    evaluation_visibility_basis=extended.VISIBILITY_BASIS, training_tier=prepared['training_tier'],
                    rules=extended.RULES, memory_policy='Disk-backed loader; original model whole-array allocations require resource admission.')
    inputs.verify()
    result = dict(schema=1, status='complete', protocol=protocol, detectors={})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        extended._json(output / 'protocol.json', protocol)
        for detector, data in prepared['detectors'].items():
            width = len(old.FEATURES[detector])
            X, y, weights = _arrays(directory, data['training'], width)
            Xt, yt, wt = _arrays(directory, data['tuning'], width)
            require(np.array_equal(weights, np.ones(len(weights))), 'common event-balanced training requires unit weights')
            cells = {}
            result['detectors'][detector] = dict(feature_order=data['feature_order'], fractions=cells)
            for fraction in fractions:
                count = math.floor(len(X) * fraction)
                key = format(fraction, '.12g')
                digest = _prefix_digest(directory / data['training']['ids'], count)
                cell = dict(status='not_estimable', training_candidates=count,
                            training_candidate_identities_sha256=digest, training_weight=float(count))
                cells[key] = cell
                if count == 0 or len(np.unique(y[:count])) < 2:
                    cell['reason'] = 'training_fraction_requires_both_classes'
                    continue
                if len(yt) == 0 or len(np.unique(yt)) < 2:
                    cell['reason'] = 'covered_tuning_requires_both_classes'
                    continue
                attempts, best_model, best_loss, best_index = [], None, math.inf, None
                _log('fit_cohort', family=args.family, detector=detector, fraction=fraction, training=count, tuning=len(yt))
                for index, config in enumerate(configs):
                    fit_start = time.monotonic()
                    model = extended._fit_arrays(args.family, X[:count], y[:count], weights[:count], Xt, yt, wt, detector, config)
                    score_path = output / '.tuning-scores.npy'
                    scores = _score(model, args.family, Xt, score_path)
                    metric = array_metrics(yt, scores, wt, data['tuning']['candidate_identities_sha256'])
                    scores._mmap.close()
                    score_path.unlink()
                    attempts.append(dict(config=config, tuning=metric, seconds=time.monotonic() - fit_start,
                                         training_info=getattr(model, 'training_info', {})))
                    loss = metric['weighted_log_loss']['value']
                    if loss is not None and loss < best_loss:
                        best_model, best_loss, best_index = model, loss, index
                    _log('fit_attempt', family=args.family, detector=detector, fraction=fraction,
                         attempt=index, tuning_loss=loss, seconds=attempts[-1]['seconds'])
                if best_model is None:
                    cell.update(reason='no_finite_tuning_loss', attempts=attempts)
                    continue
                suffix = '.pt' if args.family in extended.NEURAL else '.npz' if args.family == 'tabicl' else '.joblib'
                relative = Path('models') / detector / (key + suffix)
                extended._save_model(best_model, args.family, output / relative)
                restored = extended._load_model(args.family, output / relative)
                for first in range(0, len(Xt), BATCH):
                    batch = Xt[first:first + BATCH]
                    require(np.allclose(_probabilities(best_model, args.family, batch),
                                        _probabilities(restored, args.family, batch), rtol=1e-6, atol=1e-7),
                            'saved model reload prediction mismatch')
                cell.update(status='complete', artifact=dict(path=str(relative), sha256=extended._hash_file(output / relative)),
                            selected=attempts[best_index], attempts=attempts, reload_parity=True)
            for array in (X, y, weights, Xt, yt, wt):
                array._mmap.close()
        result['input_sha256'] = {str(path): digest for path, digest in inputs.hashes.items()}
        cells = [cell for detector in result['detectors'].values() for cell in detector['fractions'].values()]
        complete = sum(cell['status'] == 'complete' for cell in cells)
        result['model_coverage'] = dict(requested=len(cells), complete=complete, not_estimable=len(cells) - complete)
        result['status'] = 'complete' if complete == len(cells) else 'partial'
        result['resources'] = extended._resource_info(started)
        extended._json(output / 'training.json', result)
        extended._json(output / 'training.sha256.json', dict(sha256=extended._hash_file(output / 'training.json')))
        inputs.verify()
    _log('family_finished', family=args.family, status=result['status'], model_coverage=result['model_coverage'],
         output=str(args.output_dir), resources=result['resources'])
    return result


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    preparation = commands.add_parser('prepare')
    preparation.add_argument('--manifest', type=Path, required=True)
    preparation.add_argument('--output-dir', type=Path, required=True)
    preparation.add_argument('--seed', type=int, default=20261124)
    preparation.add_argument('--max-training-events', type=int,
                             help='explicit common maximum events per detector; omitted means all eligible events')
    fitting = commands.add_parser('run')
    fitting.add_argument('--prepared-dir', type=Path, required=True)
    fitting.add_argument('--prepared-sha256', required=True, help='externally recorded SHA-256 of prepared.json')
    fitting.add_argument('--family', choices=extended.FAMILIES, required=True)
    fitting.add_argument('--fractions', type=float, nargs='+', default=[.1, .3, 1.])
    fitting.add_argument('--output-dir', type=Path, required=True)
    fitting.add_argument('--checkpoint', type=Path)
    fitting.add_argument('--checkpoint-sha256')
    fitting.add_argument('--context-limit', type=int, default=100000)
    fitting.add_argument('--epochs', type=int, default=100)
    fitting.add_argument('--pretrain-epochs', type=int, default=50)
    fitting.add_argument('--batch-size', type=int, default=256)
    fitting.add_argument('--device', choices=('cpu',), default='cpu')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return {'prepare': prepare, 'run': run}[args.mode](args)


if __name__ == '__main__':
    main()
