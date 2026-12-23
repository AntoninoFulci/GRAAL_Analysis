"""Frozen offline h70 comparison. Only load models from a trusted campaign directory."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
import time

import numpy as np

from graal_common.io.filesystem import atomic_output_directory, sha256_file
from scripts.benchmark_pid_raw import dump, estimator, metrics, threshold_scan
from scripts.pid_recoil_events import FEATURES, ROLES, validate
from scripts.pid_recoil_models import GROUPS, event_cut, examples, matrix, proposals, weak_roles

FAMILIES = ('tabm', 'random_forest', 'xgboost', 'logistic_regression')


def sources(root, through):
    """Bind role manifests and extraction receipts, never open later roles."""
    previous = json.loads((root / 'prior.json').read_text())
    seen, hashes = set(), set()
    meta = {name: sha256_file(root / name) for name in ('prior.json', 'protocol.md')}
    for role in ROLES[:ROLES.index(through) + 1]:
        manifest = root / 'split' / f'{role}.json'
        receipt = root / 'extraction' / f'{role}.jsonl'
        rows = json.loads(manifest.read_text())
        validate(rows, role)
        records = [json.loads(s) for s in receipt.read_text().splitlines()]
        for row, item in zip(rows, records, strict=True):
            run, digest = item['run'], item['source_sha256']
            if (any(item[k] != row[k] for k in ('run', 'period', 'role', 'target'))
                    or run in seen or digest in hashes or item['entries'] <= 0
                    or (role != 'test' and item['target'] != 'D')):
                raise ValueError(f'wrong or duplicate source {run}')
            if role == 'training':
                if previous.get(str(run)) != digest:
                    raise ValueError(f'changed development input {run}')
            elif str(run) in previous or digest in previous.values():
                raise ValueError(f'run already observed {run}')
            seen.add(run)
            hashes.add(digest)
        meta[role] = dict(manifest=sha256_file(manifest), receipt=sha256_file(receipt))
    return meta


@lru_cache(maxsize=2)
def population(root, role):
    directory = root / 'extraction'
    parts = []
    for line in (directory / f'{role}.jsonl').read_text().splitlines():
        item = json.loads(line)
        path = directory / role / f"{item['run']}.npz"
        if sha256_file(path) != item['sha256']:
            raise ValueError(f'changed archive {path}')
        with np.load(path, allow_pickle=False) as archive:
            part = dict(archive)
        n = item['count']
        if (part['X'].shape != (n, len(FEATURES)) or any(len(v) != n for v in part.values())
                or np.any(np.diff(part['entry']) <= 0) or not np.isfinite(part['X']).all()
                or np.any((part['entry'] < 0) | (part['entry'] >= item['entries']))
                or not np.array_equal(part['unknown'], ~(part['proton'] | part['pion'] | part['deuteron']))
                or np.any(part['q'] <= 0) or not np.all(np.isfinite(part['angle']))):
            raise ValueError(f'invalid event rows {path}')
        for k in ('run', 'period', 'target'):
            part[k] = np.full(n, item[k])
        parts.append(part)
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def probabilities(model, x):
    s = model.predict_proba(x)[:, 1].astype(float)
    if not np.all(np.isfinite(s) & (s >= 0) & (s <= 1)):
        raise ValueError('bad probability')
    return s


def fit_cell(job):
    from scripts.benchmark_pid_extended import _load_model, _save_model
    root, dest, task, variant, family, pilot = job
    start = time.monotonic()
    x, y, _ = examples(population(root, 'training'), task, variant, limit=4000 if pilot else 40000)
    xt, yt, _ = examples(population(root, 'tuning'), task, variant, limit=4000 if pilot else None)
    if any(len(np.unique(labels)) != 2 for labels in (y, yt)):
        raise ValueError('each binary class needs support')
    model = estimator(family, x, y, xt, yt, pilot)
    s = probabilities(model, xt)
    record = dict(task=task, variant=variant, family=family, features=GROUPS[task][variant],
                  n=len(y), positive=int(y.sum()), tuning=metrics(yt, s))
    if family == 'tabm':
        record['epoch'] = model.training_info['best_epoch']
    if pilot:
        duplicate = estimator(family, x, y, xt, yt, pilot)
        difference = float(abs(s - probabilities(duplicate, xt)).max())
        if difference > 1e-7:
            raise ValueError('pilot not reproducible')
        record['repeat_max_abs'] = difference
    else:
        path = dest / f'{task}-{variant}-{family}.joblib'
        _save_model(model, family, path)
        np.testing.assert_allclose(s, probabilities(_load_model(family, path), xt), atol=1e-7, rtol=0)
        record.update(file=path.name, sha256=sha256_file(path))
    record['seconds'] = round(time.monotonic() - start, 3)
    print(json.dumps(record), flush=True)
    return record


def train(root, phase, workers, pilot_sha=None):
    if workers < 1:
        raise ValueError('invalid workers')
    pilot = phase == 'pilot'
    population.cache_clear()
    current = sources(root, 'tuning')
    if not pilot:
        receipt = root / 'pilot' / 'training.json'
        if sha256_file(receipt) != pilot_sha:
            raise ValueError('pilot mismatch')
        before = json.loads(receipt.read_text())
        if (before['sources'] != current or not before['pilot']
                or any(c['repeat_max_abs'] > 1e-7 for c in before['cells'])):
            raise ValueError('failed or mismatched pilot')
    with atomic_output_directory(root / phase, overwrite=False) as dest:
        jobs = [(root, dest, task, variant, family, pilot)
                for family in FAMILIES for task in ('event', 'track')
                for variant, names in GROUPS[task].items()
                if not (family == 'tabm' and len(names) < 2)
                and (not pilot or variant in ('standard', 'extended'))]
        with ProcessPoolExecutor(max_workers=min(len(jobs), workers)) as pool:
            cells = list(pool.map(fit_cell, jobs))
        winners = {}
        for task in GROUPS:
            candidates = [c for c in cells if c['task'] == task and c['variant'] != 'photons'
                          and c['tuning']['log_loss'] is not None]
            winners[task] = min(candidates, key=lambda c: (c['tuning']['log_loss'],
                                len(c['features']), c['family'], c['variant']))
        dump(dest / 'training.json', dict(pilot=pilot, pilot_sha=pilot_sha, workers=workers,
                                          sources=current, cells=cells, winners=winners))


def checked_model(root, cell):
    from scripts.benchmark_pid_extended import _load_model
    folder = (root / 'fit').resolve(strict=True)
    path = (folder / cell['file']).resolve(strict=True)
    if (path.parent != folder or sha256_file(path) != cell['sha256']
            or list(GROUPS[cell['task']][cell['variant']]) != cell['features']):
        raise ValueError('unverified model or feature order')
    return _load_model(cell['family'], path)


def scored(root, cell, a, *, strict=False):
    model = checked_model(root, cell)
    task, variant = cell['task'], cell['variant']
    x, y, rows = examples(a, task, variant, strict=strict)
    return probabilities(model, x), y, rows


def evaluate(root, role, training_sha, calibration_sha=None):
    population.cache_clear()
    current = sources(root, role)
    receipt = root / 'fit/training.json'
    if sha256_file(receipt) != training_sha:
        raise ValueError('wrong training receipt')
    fit = json.loads(receipt.read_text())
    if fit['pilot'] or fit['sources'] != {k: v for k, v in current.items() if k not in ('calibration', 'test')}:
        raise ValueError('training provenance mismatch')
    result = dict(role=role, training_sha=training_sha, sources=current)
    if role == 'test':
        receipt = root / 'calibration/evaluation.json'
        if sha256_file(receipt) != calibration_sha:
            raise ValueError('wrong calibration receipt')
        frozen = json.loads(receipt.read_text())
        if (frozen['role'] != 'calibration' or frozen['training_sha'] != training_sha
                or frozen['sources'] != {k: v for k, v in current.items() if k != 'test'}):
            raise ValueError('calibration provenance mismatch')
        result.update(calibration_sha=calibration_sha, cuts=frozen['cuts'])
    a = population(root, role)
    scores = {}
    for task, cell in fit['winners'].items():
        x = matrix(a, task, cell['variant'], np.arange(len(a['run'])))
        scores[task] = probabilities(checked_model(root, cell), x)
    if role == 'calibration':
        tag = weak_roles(a)
        ix = tag >= 0
        scan = threshold_scan(tag[ix], scores['track'][ix])
        event_scores, labels, _ = scored(root, fit['winners']['event'], a)
        event_stats = metrics(labels, event_scores)
        result.update(track_scan=scan, pairing=event_stats,
                      cuts=dict(thresholds=scan['thresholds'],
                                cutoff=event_cut(tag, scores['event'], event_stats['auc'])))
    output = proposals(a, **scores, **result['cuts'])
    with atomic_output_directory(root / role, overwrite=False) as dest:
        np.savez_compressed(dest / 'scores.npz', **a, **output)
        result['scores_sha256'] = sha256_file(dest / 'scores.npz')
        dump(dest / 'evaluation.json', result)
        print(role, result['cuts'], 'tagged', int((output['tag'] >= 0).sum()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    sub = parser.add_subparsers(dest='phase', required=True)
    for name in ('pilot', 'fit'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--workers', type=int, required=True)
        if name == 'fit':
            cmd.add_argument('pilot_sha')
    for name in ('calibration', 'test'):
        cmd = sub.add_parser(name)
        cmd.add_argument('training_sha')
        if name == 'test':
            cmd.add_argument('calibration_sha')
    args = vars(parser.parse_args())
    phase = args.pop('phase')
    if phase in ('pilot', 'fit'):
        train(phase=phase, **args)
    else:
        evaluate(role=phase, **args)
