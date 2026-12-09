"""Synthetic parity and role-boundary checks for disk-backed PID preparation."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pytest

from scripts import benchmark_pid_extended as extended
from scripts import benchmark_pid_full as full


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False) + '\n')


def fixture(tmp_path):
    sources, datasets, all_rows = [], [], []
    for index, role in enumerate(('training', 'tuning', 'calibration', 'test')):
        run = 7100 + index
        source = str(run).zfill(64)
        sources.append(dict(run=run, source_sha256=source, acquisition='synthetic_uv', role=role))
        rows = []
        for entry in range(40 if role == 'training' else 12):
            for detector in ('central', 'forward'):
                for slot in (0, 1):
                    label = entry % 2
                    features = dict(dedx=.2 + label, tof=2. + label)
                    if detector == 'central':
                        features['energy'] = .2 + .5 * label
                    rows.append(dict(run=run, source_sha256=source, source_entry=entry,
                                     detector=detector, detector_type=13 if detector == 'central' else 6,
                                     detector_index=slot, run_role=role, weak_role='proton' if label else 'pion',
                                     label_status='provisional_weak_kinematic', features=features,
                                     feature_status={name: 'measured' for name in features}))
        path = tmp_path / (role + '.jsonl')
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        datasets.append(dict(path=str(path), sha256=sha(path), role=role))
        all_rows.extend(rows)
    domains = {detector: [dict(type_or_association=13 if detector == 'central' else 6,
                              feature_ranges={name: [0., 5.] for name in names}, allowed_missing_features=[[]])]
               for detector, names in extended.old.FEATURES.items()}
    manifest = tmp_path / 'manifest.json'
    cohort = tmp_path / 'cohort.json'
    write_json(cohort, dict(schema=1, roles=['calibration', 'test']))
    write_json(manifest, dict(schema=1, id='synthetic-full', label_status='provisional_weak_kinematic',
                             evaluation_seen_before=False,
                             sources=[row for row in sources if row['role'] in ('training', 'tuning')],
                             datasets=[row for row in datasets if row['role'] in ('training', 'tuning')],
                             deferred_evaluation_cohort=dict(path=str(cohort), sha256=sha(cohort),
                                                             roles=['calibration', 'test'], payload_read=False),
                             domains=domains))
    return manifest, all_rows


def prepare(tmp_path, manifest, extra=()):
    output = tmp_path / 'prepared'
    full.main(['prepare', '--manifest', str(manifest), '--output-dir', str(output), '--seed', '31', *extra])
    return output, json.loads((output / 'prepared.json').read_text())


def run(directory, family, output, extra=()):
    full.main(['run', '--prepared-dir', str(directory), '--prepared-sha256', sha(directory / 'prepared.json'),
               '--family', family, '--fractions', '1', '--output-dir', str(output),
               '--epochs', '1', '--pretrain-epochs', '1', '--batch-size', '32', *extra])
    return json.loads((output / 'training.json').read_text())


def forbid_payloads(monkeypatch, paths):
    forbidden = {Path(path).resolve() for path in paths}
    original = Path.open

    def guarded(path, *args, **kwargs):
        assert path.resolve() not in forbidden, f'forbidden role payload opened: {path}'
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded)


@pytest.mark.parametrize('limit', [None, 17])
def test_streamed_preparation_matches_existing_seeded_event_cohorts_and_tuning_weights(tmp_path, monkeypatch, limit):
    manifest, rows = fixture(tmp_path)
    original = Path.read_bytes
    candidate_paths = {tmp_path / (role + '.jsonl') for role in extended.ROLES}

    def no_whole_payload(path):
        assert path not in candidate_paths, 'candidate payload must be streamed, including final verification'
        return original(path)

    monkeypatch.setattr(Path, 'read_bytes', no_whole_payload)
    forbid_payloads(monkeypatch, [tmp_path / 'calibration.jsonl', tmp_path / 'test.jsonl'])
    directory, receipt = prepare(tmp_path, manifest, ('--max-training-events', str(limit)) if limit else ())
    for detector in extended.old.FEATURES:
        record = receipt['detectors'][detector]
        selected = extended.event_balanced_rows([row for row in rows if row['detector'] == detector
                                                and row['run_role'] == 'training'], 31)
        if limit:
            selected = selected[:limit]
        ids = [json.loads(line)['candidate_id'] for line in (directory / record['training']['ids']).read_text().splitlines()]
        assert ids == [extended.candidate_id(row) for row in selected]
        assert record['training']['candidate_identities_sha256'] == extended.historical.identity_digest(selected)
        X = np.load(directory / record['training']['X'], mmap_mode='r')
        assert isinstance(X, np.memmap)
        np.testing.assert_array_equal(X, extended._matrix(selected, detector))
        np.testing.assert_array_equal(np.load(directory / record['training']['weights']), np.ones(len(selected)))
        np.testing.assert_array_equal(np.load(directory / record['tuning']['weights']), np.full(24, .5))
        assert record['eligible_training_events'] == 40
        assert record['correlated_training_candidates_removed'] == 40
    assert receipt['training_tier']['max_training_events'] == limit
    assert not list(directory.glob('*.sqlite*'))


@pytest.mark.parametrize('defect', ['duplicate_shard', 'candidate_role', 'manifest_cross_role', 'hash'])
def test_sqlite_and_manifest_guards_roll_back_invalid_preparation(tmp_path, defect):
    manifest, rows = fixture(tmp_path)
    payload = json.loads(manifest.read_text())
    if defect == 'duplicate_shard':
        duplicate = tmp_path / 'duplicate.jsonl'
        duplicate.write_text(json.dumps(rows[0]) + '\n')
        payload['datasets'].append(dict(path=str(duplicate), sha256=sha(duplicate), role='training'))
    elif defect == 'manifest_cross_role':
        payload['sources'][1]['run'] = payload['sources'][0]['run']
    elif defect == 'candidate_role':
        rows = [json.loads(line) for line in (tmp_path / 'training.jsonl').read_text().splitlines()]
        rows[0]['run_role'] = 'tuning'
        path = tmp_path / 'training.jsonl'
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        payload['datasets'][0]['sha256'] = sha(path)
    else:
        with (tmp_path / 'training.jsonl').open('a') as stream:
            stream.write('\n')
    write_json(manifest, payload)
    with pytest.raises(ValueError):
        prepare(tmp_path, manifest)
    assert not (tmp_path / 'prepared').exists()
    assert not list(tmp_path.glob('.prepared.*'))


def test_array_fit_factor_preserves_old_fit_behavior(tmp_path):
    _, rows = fixture(tmp_path)
    train = extended.event_balanced_rows([r for r in rows if r['detector'] == 'central' and r['run_role'] == 'training'], 31)
    tune = [r for r in rows if r['detector'] == 'central' and r['run_role'] == 'tuning']
    config = dict(C=1., solver='lbfgs', max_iter=2000, seed=31)
    original = extended._fit('logistic_regression', train, tune, 'central', config)
    fitted = extended._fit_arrays('logistic_regression', extended._matrix(train, 'central'),
                                  np.array([extended.old.CLASSES[r['weak_role']] for r in train]), np.ones(len(train)),
                                  extended._matrix(tune, 'central'),
                                  np.array([extended.old.CLASSES[r['weak_role']] for r in tune]),
                                  np.asarray(extended.old.event_weights(tune)), 'central', config)
    np.testing.assert_array_equal(extended._predict(original, 'logistic_regression', tune, 'central'),
                                  extended._predict(fitted, 'logistic_regression', tune, 'central'))


def test_full_prepare_requires_actual_two_roles_and_rejects_evaluation_shards_before_access(tmp_path, monkeypatch):
    manifest, rows = fixture(tmp_path)
    payload = json.loads(manifest.read_text())
    payload['datasets'].append(dict(path=str(tmp_path / 'calibration.jsonl'),
                                    sha256=sha(tmp_path / 'calibration.jsonl'), role='calibration'))
    row = next(row for row in rows if row['run_role'] == 'calibration')
    payload['sources'].append(dict(run=row['run'], source_sha256=row['source_sha256'],
                                   acquisition='synthetic_uv', role='calibration'))
    write_json(manifest, payload)
    forbid_payloads(monkeypatch, [tmp_path / (role + '.jsonl') for role in extended.ROLES])
    with pytest.raises(ValueError, match='exact disjoint roles'):
        prepare(tmp_path, manifest)
    assert not (tmp_path / 'prepared').exists()


def test_independent_family_run_uses_prepared_arrays_only_and_matches_historical_metrics(tmp_path, monkeypatch):
    manifest, rows = fixture(tmp_path)
    directory, prepared = prepare(tmp_path, manifest)
    forbid_payloads(monkeypatch, [tmp_path / (role + '.jsonl') for role in extended.ROLES])
    receipt = run(directory, 'logistic_regression', tmp_path / 'fit')
    for detector in extended.old.FEATURES:
        model = receipt['detectors'][detector]['fractions']['1']
        assert model['status'] == 'complete' and model['reload_parity'] is True
        tuning = [r for r in rows if r['detector'] == detector and r['run_role'] == 'tuning']
        restored = extended._load_model('logistic_regression', tmp_path / 'fit' / model['artifact']['path'])
        expected = extended.historical.metrics(tuning, extended._predict(restored, 'logistic_regression', tuning, detector))
        assert model['selected']['tuning']['weighted_log_loss']['value'] == pytest.approx(expected['weighted_log_loss']['value'])
        assert model['selected']['tuning']['weighted_brier'] == pytest.approx(expected['weighted_brier'])
        assert model['selected']['tuning']['event_weight'] == 12.
        assert model['selected']['tuning']['candidate_identities_sha256'] == expected['candidate_identities_sha256']
    with pytest.raises(FileExistsError):
        run(directory, 'logistic_regression', tmp_path / 'fit')


def test_prepared_tampering_or_wrong_external_identity_prevents_fit(tmp_path):
    manifest, _ = fixture(tmp_path)
    directory, prepared = prepare(tmp_path, manifest)
    with pytest.raises(ValueError, match='SHA-256'):
        full.main(['run', '--prepared-dir', str(directory), '--prepared-sha256', '0' * 64,
                   '--family', 'logistic_regression', '--output-dir', str(tmp_path / 'wrong')])
    path = directory / prepared['detectors']['central']['training']['X']
    with path.open('ab') as stream:
        stream.write(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        run(directory, 'logistic_regression', tmp_path / 'tampered')
    assert not (tmp_path / 'tampered').exists()


def test_context_cap_is_admitted_before_any_family_fit():
    full.admit_context('tabicl', [100, 101], [.1, 1.], 101)
    with pytest.raises(ValueError, match='context_limit'):
        full.admit_context('tabicl', [100, 102], [.1, 1.], 101)
    full.admit_context('mlp', [1000000], [1.], 100)


def test_empty_training_is_explicit_partial_without_fitting(tmp_path, monkeypatch):
    manifest, _ = fixture(tmp_path)
    path = tmp_path / 'training.jsonl'
    path.write_text('')
    payload = json.loads(manifest.read_text())
    payload['datasets'][0]['sha256'] = sha(path)
    write_json(manifest, payload)
    directory, _ = prepare(tmp_path, manifest)

    def forbidden(*args):
        raise AssertionError('empty training must not fit')

    monkeypatch.setattr(extended, '_fit_arrays', forbidden)
    receipt = run(directory, 'logistic_regression', tmp_path / 'empty-fit')
    assert receipt['status'] == 'partial'
    assert receipt['model_coverage'] == dict(requested=2, complete=0, not_estimable=2)
    assert all(d['fractions']['1']['reason'] == 'training_fraction_requires_both_classes'
               for d in receipt['detectors'].values())


def test_prepare_final_hash_recheck_streams_and_rolls_back_changed_input(tmp_path, monkeypatch):
    manifest, _ = fixture(tmp_path)
    original = full._write_split

    def mutate_after_arrays(*args, **kwargs):
        result = original(*args, **kwargs)
        with (tmp_path / 'training.jsonl').open('a') as stream:
            stream.write('\n')
        return result

    monkeypatch.setattr(full, '_write_split', mutate_after_arrays)
    with pytest.raises(ValueError, match='input changed'):
        prepare(tmp_path, manifest)
    assert not (tmp_path / 'prepared').exists()
    assert not list(tmp_path.glob('.prepared.*'))


def test_nonfinite_prediction_rolls_back_only_its_family_output(tmp_path, monkeypatch):
    manifest, _ = fixture(tmp_path)
    directory, _ = prepare(tmp_path, manifest)
    completed = run(directory, 'logistic_regression', tmp_path / 'good-family')

    class InvalidEstimator:
        classes_ = np.array([0, 1])

        def predict_proba(self, values):
            return np.full((len(values), 2), np.nan)

    monkeypatch.setattr(extended, '_fit_arrays', lambda *args: dict(estimator=InvalidEstimator(), scaler=None))
    with pytest.raises(ValueError, match='nonfinite model probabilities'):
        run(directory, 'logistic_regression', tmp_path / 'bad-family')
    assert not (tmp_path / 'bad-family').exists()
    assert not list(tmp_path.glob('.bad-family.*'))
    assert json.loads((tmp_path / 'good-family/training.json').read_text()) == completed


def test_streamed_metrics_preserve_ties_and_infinite_unclipped_loss():
    labels = np.array([0, 1, 1])
    scores = np.array([1., .5, .8])
    weights = np.array([.5, .5, 1.])
    metric = full.array_metrics(labels, scores, weights, 'a' * 64)
    assert metric['weighted_log_loss'] == dict(status='infinite', value=None)
    assert metric['weighted_brier'] == pytest.approx((.5 + .125 + .04) / 2)
    assert metric['exact_score_ties'] == 1
    assert metric['decision_weight_fraction'] == .75


def test_real_active_family_disk_backed_roundtrip(tmp_path):
    pytest.importorskip('torch')
    manifest, _ = fixture(tmp_path)
    directory, prepared = prepare(tmp_path, manifest)
    identities = {}
    for family in extended.FAMILIES:
        result = run(directory, family, tmp_path / family)
        for detector in extended.old.FEATURES:
            model = result['detectors'][detector]['fractions']['1']
            assert model['status'] == 'complete' and model['reload_parity']
            identities.setdefault(detector, model['training_candidate_identities_sha256'])
            assert model['training_candidate_identities_sha256'] == identities[detector]


@pytest.mark.parametrize('family', ['tjepa', 'tabicl'])
def test_retired_family_is_rejected_for_full_training(family):
    arguments = ['run', '--prepared-dir', 'unused', '--prepared-sha256', '0' * 64,
                 '--output-dir', 'unused', '--family', family]
    with pytest.raises(SystemExit):
        full.build_parser().parse_args(arguments)
    args = full.build_parser().parse_args([*arguments[:-1], 'mlp'])
    args.family = family
    with pytest.raises(ValueError, match='inactive or unknown training family'):
        full.run(args)
