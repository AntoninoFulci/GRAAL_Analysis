"""Offline diagnostic on detector signals, with species tags from pid_raw_controls.

Run as a module. Only use locally generated training artifacts under a trusted
campaign directory. Training and epoch selection use disjoint runs. Evaluation
uses the frozen winners and can never select models from test performance.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
import time

import numpy as np
from sklearn.metrics import roc_auc_score

from graal_common.io.filesystem import atomic_output_directory, sha256_file
from scripts.pid_raw_controls import FEATURES
from scripts.pid_raw_reference import overlap

SEED = 20261222
FAMILIES = ('xgboost', 'logistic_regression', 'random_forest', 'mlp', 'resnet', 'transformer')
NEURAL = FAMILIES[3:]
TABM = ('tabm', 'tabm_ple')
FORESTS = {
    'forest_deep': dict(max_depth=16, max_features='sqrt', min_samples_leaf=6),
    'forest_smooth': dict(max_depth=12, max_features=.7, min_samples_leaf=24),
}
BOOSTERS = {
    'boost_deep': dict(max_depth=6, min_child_weight=8, reg_lambda=6.),
    'boost_smooth': dict(max_depth=4, min_child_weight=20, reg_lambda=12.),
}
CHALLENGERS = (*TABM, *FORESTS, *BOOSTERS)
# Each row gives target, detector, negative tags and positive tags.
TASKS = {
    'pion_proton_c': ('P', 'central', ('three_pi',), ('three_p',)),
    'pion_proton_f': ('P', 'forward', ('three_pi',), ('three_p',)),
    'photon_neutron': ('P', 'neutral', ('pi0_gamma',), ('npi_n',)),
    'pion_baryon_c': ('D', 'central', ('three_pi',), ('three_p', 'three_d')),
    'pion_baryon_f': ('D', 'forward', ('three_pi',), ('three_p', 'three_d')),
    'proton_deuteron_c': ('D', 'central', ('three_p',), ('three_d',)),
    'proton_deuteron_f': ('D', 'forward', ('three_p',), ('three_d',)),
}
BASE = dict(central=3, forward=2, neutral=2)
ROLES = ('training', 'tuning', 'calibration', 'test')


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')


def inventory(root, roles):
    cohort = json.loads((root / 'cohort.json').read_text())
    seen, digests, items = set(), set(), []
    for row in cohort:
        run = row['run']
        if type(run) is not int or run <= 0 or run in seen or row['role'] not in ROLES:
            raise ValueError('invalid or duplicate run')
        seen.add(run)
        if row['role'] not in roles:
            continue
        path = root / 'shards' / str(run) / 'receipt.json'
        info = json.loads(path.read_text())
        if (info['run'] != run or info['period'] != row['period'] or info['sha256'] in digests
                or info['processed'] != info['entries'] or info['entries'] <= 0
                or info['target'] not in ('P', 'D')
                or info['features'] != {k: list(v) for k, v in FEATURES.items()}):
            raise ValueError(f'wrong identity, schema, repeated source or incomplete run {run}')
        digests.add(info['sha256'])
        items.append(dict(row, target=info['target'], source_sha256=info['sha256'],
                          receipt_sha256=sha256_file(path), hashes=info['hashes']))
    if {r['role'] for r in items} != set(roles):
        raise ValueError('missing roles')
    return items


@lru_cache(maxsize=4)
def population(root, role, target, detector):
    runs = []
    for item in inventory(root, (role,)):
        if item['target'] != target:
            continue
        path = root / 'shards' / str(item['run']) / f'{detector}.npz'
        if sha256_file(path) != item['hashes'][detector]:
            raise ValueError(f'changed shard {path}')
        with np.load(path, allow_pickle=False) as archive:
            rows = dict(archive)
        n = len(rows['tag'])
        if (rows['X'].shape != (n, len(FEATURES[detector])) or not np.isfinite(rows['X']).all()
                or any(len(x) != n for x in rows.values())
                or np.unique(np.column_stack((rows['entry'], rows['slot'])), axis=0).shape[0] != n):
            raise ValueError(f'bad candidate rows {path}')
        rows['run'] = np.full(n, item['run'])
        rows['period'] = np.full(n, item['period'])
        runs.append(rows)
    return {key: np.concatenate([r[key] for r in runs]) for key in runs[0]}


def feature_matrix(x, detector, names):
    indices = [FEATURES[detector].index(name) for name in names]
    return x[:, indices]


def controls(pop, task, features, limit=None):
    """Apply identical label-independent event subsampling to both feature sets."""
    _, detector, negative, positive = TASKS[task]
    rows = np.flatnonzero(np.isin(pop['tag'], negative + positive))
    event = np.column_stack((pop['run'][rows], pop['entry'][rows]))
    # A single random representative per event prevents triplets dominating fits.
    if limit is not None:
        rng = np.random.default_rng(SEED)
        perm = rng.permutation(len(rows))
        first = np.unique(event[perm], axis=0, return_index=True)[1]
        rows = rows[perm[rng.permutation(first)[:limit]]]
    y = np.isin(pop['tag'][rows], positive).astype(int)
    return feature_matrix(pop['X'][rows], detector, features), y, rows


def metrics(y, score):
    y = np.asarray(y)
    score = np.asarray(score, float)
    if (y.shape != score.shape or not np.isin(y, [0, 1]).all()
            or not np.isfinite(score).all() or np.any((score < 0) | (score > 1))):
        raise ValueError('invalid labels or scores')
    out = dict(n=len(y), positives=int(y.sum()), auc=None, brier=None, log_loss=None)
    if len(y):
        out['brier'] = float(np.mean((score - y)**2))
        assigned = np.where(y, score, 1 - score)
        if np.all(assigned > 0):
            out['log_loss'] = float(-np.mean(np.log(assigned)))
        if np.unique(y).size == 2:
            out['auc'] = float(roc_auc_score(y, score))
    return out


def estimator(family, x, y, xt, yt, pilot):
    if family in TABM:
        from scripts.pid_tabm import fit_tabm
        return fit_tabm(x, y, xt, yt, ple=family == 'tabm_ple', seed=SEED, epochs=2 if pilot else 40)
    if family in NEURAL:
        from scripts.pid_neural_models import fit_neural
        return fit_neural(family, x, y, np.ones(len(y)), xt, yt, np.ones(len(yt)),
                          dict(seed=SEED, epochs=2 if pilot else 25, patience=5, batch_size=512, width=16))
    if family in FORESTS:
        from sklearn.ensemble import RandomForestClassifier
        model = RandomForestClassifier(n_estimators=320, random_state=SEED, n_jobs=1, **FORESTS[family])
    elif family in BOOSTERS:
        from xgboost import XGBClassifier
        model = XGBClassifier(n_estimators=320, learning_rate=.035, subsample=.85,
                              tree_method='hist', n_jobs=1, random_state=SEED, **BOOSTERS[family])
    elif family == 'xgboost':
        from xgboost import XGBClassifier
        model = XGBClassifier(n_estimators=128, max_depth=3, learning_rate=.05,
                              tree_method='hist', n_jobs=1, random_state=SEED)
    elif family == 'random_forest':
        from sklearn.ensemble import RandomForestClassifier
        model = RandomForestClassifier(n_estimators=128, max_depth=10, min_samples_leaf=15,
                                       random_state=SEED, n_jobs=1)
    elif family == 'logistic_regression':
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=SEED))
    else:
        raise ValueError(f'unknown model {family}')
    return model.fit(x, y)


def train_cell(job):
    root, destination, task, family, features, pilot = job
    width = len(features)
    started = time.monotonic()
    target, detector, _, _ = TASKS[task]
    train = population(root, 'training', target, detector)
    tune = population(root, 'tuning', target, detector)
    x, y, _ = controls(train, task, features, 4096 if pilot else 32000)
    xt, yt, _ = controls(tune, task, features)
    if pilot:
        xt, yt = xt[:2048], yt[:2048]
    if np.unique(y).size != 2 or np.unique(yt).size != 2:
        raise ValueError('a requested control lacks one class')
    model = estimator(family, x, y, xt, yt, pilot)
    score = model.predict_proba(xt)[:, 1]
    result = dict(task=task, family=family, width=width, features=features,
                  n_train=len(x), n_positive=int(y.sum()), tuning=metrics(yt, score))
    if pilot:
        other = estimator(family, x, y, xt, yt, pilot)
        result['repeat_max_abs'] = float(np.max(np.abs(score - other.predict_proba(xt)[:, 1])))
        if result['repeat_max_abs'] > 1.e-7:
            raise ValueError('repeat predictions disagree')
    else:
        from scripts.benchmark_pid_extended import _save_model, _load_model
        file = f'{task}-{family}-{width}' + ('.pt' if family in NEURAL else '.joblib')
        path = destination / file
        _save_model(model, family, path)
        reloaded = _load_model(family, path)
        if not np.allclose(score, reloaded.predict_proba(xt)[:, 1], atol=1e-7, rtol=0):
            raise ValueError('model changed on reload')
        result.update(file=file, sha256=sha256_file(path))
        if family in NEURAL + TABM:
            result['epoch'] = model.training_info['best_epoch']
    result['seconds'] = round(time.monotonic() - started, 3)
    print(json.dumps(result), flush=True)
    return result


def train(root, out, workers, pilot, components_only=False, challengers=False):
    population.cache_clear()
    sources = inventory(root, ROLES[:2])
    with atomic_output_directory(out, overwrite=False) as destination:
        tasks = ('pion_proton_c', 'proton_deuteron_f', 'photon_neutron') if pilot else tuple(TASKS)
        jobs = []
        for task in tasks:
            detector = TASKS[task][1]
            names = FEATURES[detector]
            variants = [names]
            if components_only and detector != 'neutral':
                # Do not supply both angle-corrected and uncorrected readouts.
                variants = [names[2:]]
            elif not pilot and not challengers and BASE[detector] != len(names):
                variants.append(names[:BASE[detector]])
            for features in variants:
                families = CHALLENGERS if challengers else reversed(FAMILIES)
                jobs.extend((root, destination, task, f, features, pilot) for f in families)
        # Longest attention fits start first, one CPU thread per process.
        jobs.sort(key=lambda job: job[3] != 'transformer')
        with ProcessPoolExecutor(max_workers=min(len(jobs), workers)) as pool:
            cells = list(pool.map(train_cell, jobs))
        winners = {}
        for task in tasks:
            eligible = [r for r in cells if r['task'] == task and r['tuning']['log_loss'] is not None]
            winners[task] = min(eligible, key=lambda r: (r['tuning']['log_loss'], r['width'], r['family']))
        dump(destination / 'training.json', dict(pilot=pilot, sources=sources, cells=cells,
             cohort_sha256=sha256_file(root / 'cohort.json'), winners=winners,
             selection='minimum finite log loss on tuning only, candidate weighted',
             status='exploratory kinematic agreement, no deployment'))


def threshold_scan(y, scores):
    """Same 90% weak agreement and 20 accepted candidates rule, per binary leg."""
    from scripts.train_pid_weak import THRESHOLDS
    selected, scans = [], []
    for label in (0, 1):
        probs = scores if label else 1 - scores
        table = []
        for threshold in THRESHOLDS:
            mask = (scores != .5) & (probs >= threshold)
            n, correct = int(mask.sum()), int((y[mask] == label).sum())
            table.append(dict(threshold=threshold, n=n, agree=correct,
                              eligible=n >= 20 and correct * 10 >= 9 * n))
        scans.append(table)
        selected.append(next((r['threshold'] for r in table if r['eligible']), None))
    return dict(thresholds=selected if None not in selected else None, scans=scans)


def classify(score, thresholds):
    """-1 is abstention. A failed gate does not silently revert to argmax."""
    decision = np.full(len(score), -1)
    if thresholds is not None:
        lo, hi = thresholds
        decision[(score < .5) & (1 - score >= lo)] = 0
        decision[(score > .5) & (score >= hi)] = 1
    return decision


def confusion(y, decision, classes):
    """Rows are reference roles; last column means no decision."""
    if np.any((decision < -1) | (decision >= classes)) or np.any((y < 0) | (y >= classes)):
        raise ValueError('invalid class')
    m = np.zeros((classes, classes + 1), dtype=np.int64)
    np.add.at(m, (y, decision), 1)
    return m.tolist()


def summary(y, score, thresholds):
    return dict(**metrics(y, score), argmax=confusion(y, classify(score, [.5, .5]), 2),
                calibrated=confusion(y, classify(score, thresholds), 2))


def compose(baryon, deuteron):
    """Outcomes 0 pion, 1 proton, 2 deuteron. Require both legs for baryons."""
    return np.where(baryon == 0, 0, np.where((baryon == 1) & (deuteron >= 0), 1 + deuteron, -1))


def predict(directory, cell, x):
    from scripts.benchmark_pid_extended import _load_model
    path = (directory / cell['file']).resolve(strict=True)
    if path.parent != directory.resolve() or sha256_file(path) != cell['sha256']:
        raise ValueError('unverified model')
    model = _load_model(cell['family'], path)
    detector = TASKS[cell['task']][1]
    return model.predict_proba(feature_matrix(x, detector, cell['features']))[:, 1].astype(float)


def evaluate(root, out, training, training_sha, calibration=None, calibration_sha=None):
    """Only trusted, hash-bound campaigns. No calibration or test fitting."""
    population.cache_clear()
    receipt = training / 'training.json'
    if sha256_file(receipt) != training_sha:
        raise ValueError('wrong training receipt')
    fit = json.loads(receipt.read_text())
    role = 'test' if calibration else 'calibration'
    sources = inventory(root, ROLES if calibration else ROLES[:3])
    if (fit['pilot'] or sha256_file(root / 'cohort.json') != fit['cohort_sha256']
            or [r for r in sources if r['role'] in ROLES[:2]] != fit['sources']):
        raise ValueError('training sources or cohort changed')
    if calibration:
        if sha256_file(calibration) != calibration_sha:
            raise ValueError('wrong calibration receipt')
        frozen = json.loads(calibration.read_text())
        if (frozen['training_sha256'] != training_sha or frozen['role'] != 'calibration'
                or frozen['sources'] != [r for r in sources if r['role'] != 'test']):
            raise ValueError('unmatched calibration')
    result = dict(role=role, sources=sources, training_sha256=training_sha, calibration_sha256=calibration_sha,
                  tasks={}, detectors={}, interpretation='weak role agreement; no inference on particle purity')
    scores, decisions = {}, {}
    for task, (target, det, neg, pos) in TASKS.items():
        cell = fit['winners'][task]
        pop = population(root, role, target, det)
        _, y, ix = controls(pop, task, cell['features'])
        score = predict(training, cell, pop['X'])
        if not np.all(np.isfinite(score) & (score >= 0) & (score <= 1)):
            raise ValueError('invalid predictions')
        res = dict(family=cell['family'], features=cell['features'], negative=neg, positive=pos)
        if not calibration:
            res.update(threshold_scan(y, score[ix]))
        else:
            res['thresholds'] = frozen['tasks'][task]['thresholds']
        thresholds = res['thresholds']
        res['aggregate'] = summary(y, score[ix], thresholds)
        res['periods'] = {}
        for period in np.unique(pop['period']):
            mask = pop['period'][ix] == period
            res['periods'][period] = summary(y[mask], score[ix][mask], thresholds)
        if calibration:
            res['runs'] = {}
            for run in np.unique(pop['run']):
                mask = pop['run'][ix] == run
                res['runs'][int(run)] = metrics(y[mask], score[ix][mask])
            # All frozen alternatives remain descriptive, including both feature sets.
            res['alternatives'] = []
            for alt in fit['cells']:
                if alt['task'] != task:
                    continue
                other = predict(training, alt, pop['X'][ix])
                res['alternatives'].append(dict(family=alt['family'], width=alt['width'], **metrics(y, other)))
        result['tasks'][task] = res
        scores[task] = classify(score, [.5, .5])
        decisions[task] = classify(score, thresholds)

    for target, detector, head, sub in (
        ('P', 'central', 'pion_proton_c', None), ('P', 'forward', 'pion_proton_f', None),
        ('P', 'neutral', 'photon_neutron', None),
        ('D', 'central', 'pion_baryon_c', 'proton_deuteron_c'),
        ('D', 'forward', 'pion_baryon_f', 'proton_deuteron_f'),
    ):
        pop = population(root, role, target, detector)
        species = ('photon', 'neutron') if detector == 'neutral' else ('pion', 'proton')
        if sub:
            species += ('deuteron',)
        tags = ('pi0_gamma', 'npi_n') if detector == 'neutral' else ('three_pi', 'three_p', 'three_d')[:len(species)]
        labels = np.full(len(pop['tag']), -1)
        for i, t in enumerate(tags):
            labels[pop['tag'] == t] = i
        arg = compose(scores[head], scores[sub]) if sub else scores[head]
        cal = compose(decisions[head], decisions[sub]) if sub else decisions[head]
        by_period = {}
        for period in np.unique(pop['period']):
            here = pop['period'] == period
            labeled = here & (labels >= 0)
            sample = here & pop['sample']
            counts = {s: [int(np.sum(pop[s] & here & (pop['tag'] == t))) for t in tags] for s in species}
            by_period[period] = dict(n_inclusive=int(sample.sum()), argmax=confusion(labels[labeled], arg[labeled], len(tags)),
                calibrated=confusion(labels[labeled], cal[labeled], len(tags)), reference_by_tag=counts,
                agreement={s: overlap(pop[s], arg == i, sample) for i, s in enumerate(species)},
                secondary_controls={t: dict(n=int(m.sum()), argmax=[int((arg[m] == i).sum()) for i in range(len(tags))],
                    calibrated=[int((cal[m] == i).sum()) for i in range(len(tags))])
                    for t in ('gg_p', 'gg_d', 'npi_pi') if np.any(m := here & (pop['tag'] == t))})
        result['detectors'][f'{target}_{detector}'] = dict(species=species, tags=tags, periods=by_period)
    with atomic_output_directory(out, overwrite=False) as dest:
        dump(dest / 'evaluation.json', result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    commands = parser.add_subparsers(dest='phase', required=True)
    for phase in ('pilot', 'train'):
        cmd = commands.add_parser(phase)
        cmd.add_argument('--workers', type=int, required=True)
        cmd.add_argument('--components-only', action='store_true')
        cmd.add_argument('--challengers', action='store_true',
                         help='compare TabM and regularized tree configurations on full signals')
    for phase in ('calibrate', 'test'):
        cmd = commands.add_parser(phase)
        cmd.add_argument('training', type=Path)
        cmd.add_argument('training_sha')
        if phase == 'test':
            cmd.add_argument('calibration', type=Path)
            cmd.add_argument('calibration_sha')
    args = vars(parser.parse_args())
    phase = args.pop('phase')
    if phase in ('pilot', 'train'):
        train(**args, pilot=phase == 'pilot')
    else:
        evaluate(**args)


if __name__ == '__main__':
    main()
