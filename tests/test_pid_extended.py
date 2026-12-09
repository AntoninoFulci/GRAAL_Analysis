"""Synthetic-only contracts for the manifest-driven offline PID benchmark."""
import copy
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pytest

from scripts import benchmark_pid_extended as bench


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False) + '\n')
    return path


def row(run, role, entry, detector, *, slot=0):
    label = entry % 2
    values = dict(dedx=.2 + label, tof=2. + label)
    if detector == 'central':
        values['energy'] = .2 + .5 * label
    return dict(run=run, run_role=role, source_sha256=str(run).zfill(64), source_entry=entry,
                detector=detector, detector_type=13 if detector == 'central' else 6,
                detector_index=slot, weak_role='proton' if label else 'pion',
                label_status='provisional_weak_kinematic', features=values,
                feature_status={key: 'measured' for key in values})


def fixture(tmp_path):
    sources, datasets = [], []
    for index, role in enumerate(('training', 'tuning', 'calibration', 'test')):
        run = 4100 + index
        sources.append(dict(run=run, role=role, source_sha256=str(run).zfill(64), acquisition='synthetic_uv'))
        # Correlated duplicate candidates must become one training observation,
        # while evaluation retains both with reciprocal event multiplicity.
        rows = [row(run, role, entry, detector, slot=slot)
                for entry in range(80 if role == 'training' else 24)
                for detector in ('central', 'forward') for slot in (0, 1)]
        outside = row(run, role, 1000, 'central')
        outside['features']['dedx'] = 100.
        rows.append(outside)
        path = tmp_path / (role + '.jsonl')
        path.write_text(''.join(json.dumps(item) + '\n' for item in rows))
        datasets.append(dict(path=str(path), sha256=sha(path), role=role))
    domains = {detector: [dict(type_or_association=13 if detector == 'central' else 6,
                              feature_ranges={name: [0., 5.] for name in
                                              (('energy', 'dedx', 'tof') if detector == 'central' else ('dedx', 'tof'))},
                              allowed_missing_features=[[]])]
               for detector in ('central', 'forward')}
    return write_json(tmp_path / 'manifest.json', dict(
        schema=1, id='synthetic-extended', label_status='provisional_weak_kinematic',
        evaluation_seen_before=False, domains=domains, sources=sources, datasets=datasets))


def declare(tmp_path, manifest, *, families=('logistic_regression',), fractions=('1',), extra=()):
    protocol = tmp_path / 'protocol.json'
    bench.main(['declare', '--manifest', str(manifest), '--output-file', str(protocol),
                '--families', *families, '--fractions', *fractions, '--seed', '31',
                '--epochs', '2', '--pretrain-epochs', '1', '--batch-size', '32', *extra])
    return protocol


def run(protocol, output):
    bench.main(['run', '--protocol', str(protocol), '--protocol-sha256', sha(protocol),
                '--output-dir', str(output)])
    return json.loads((output / 'training.json').read_text())


def evaluate(protocol, training, role, output):
    bench.main(['evaluate', '--protocol', str(protocol), '--protocol-sha256', sha(protocol),
                '--training-dir', str(training), '--training-sha256', sha(training / 'training.json'),
                '--role', role, '--output-dir', str(output)])
    return json.loads((output / 'evaluation.json').read_text())


def guard_payloads(monkeypatch, forbidden):
    original = Path.open
    forbidden = {Path(path).resolve() for path in forbidden}

    def guarded(path, *args, **kwargs):
        assert path.resolve() not in forbidden, f'Forbidden candidate payload opened: {path}'
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded)


def test_declare_reads_no_candidate_payload_and_binds_fixed_external_domains(tmp_path, monkeypatch):
    manifest = fixture(tmp_path)
    payload = json.loads(manifest.read_text())
    guard_payloads(monkeypatch, [item['path'] for item in payload['datasets']])
    protocol = declare(tmp_path, manifest)
    declared = json.loads(protocol.read_text())
    assert declared['candidate_payloads_read'] is False
    assert declared['manifest']['sha256'] == sha(manifest)
    assert declared['manifest_data']['domains'] == payload['domains']
    assert declared['label_status'] == 'provisional_weak_kinematic'
    assert declared['evaluation_seen_before'] is False
    assert declared['evaluation_visibility_basis'] == 'manifest_declaration_not_independently_verified'


@pytest.mark.parametrize('defect', ['run_role', 'source_role', 'dataset_role', 'feature_domain'])
def test_manifest_rejects_cross_role_or_undeclared_feature_schema(tmp_path, defect):
    manifest = fixture(tmp_path)
    payload = json.loads(manifest.read_text())
    if defect == 'run_role':
        payload['sources'].append(dict(payload['sources'][0], role='test', source_sha256='f' * 64))
    elif defect == 'source_role':
        payload['sources'][1]['source_sha256'] = payload['sources'][0]['source_sha256']
    elif defect == 'dataset_role':
        payload['datasets'].append(dict(payload['datasets'][0], role='test'))
    else:
        payload['domains']['forward'][0]['feature_ranges']['energy'] = [0., 1.]
    write_json(manifest, payload)
    with pytest.raises(ValueError):
        declare(tmp_path, manifest)
    assert not (tmp_path / 'protocol.json').exists()


def test_sampling_is_label_independent_event_balanced_and_nested():
    rows = [row(4100, 'training', entry, 'central', slot=slot)
            for entry in range(30) for slot in (0, 1, 2)]
    ordered = bench.event_balanced_rows(rows, 31)
    changed = [dict(item, weak_role='proton' if item['weak_role'] == 'pion' else 'pion') for item in reversed(rows)]
    assert [bench.candidate_id(item) for item in ordered] == [
        bench.candidate_id(item) for item in bench.event_balanced_rows(changed, 31)]
    assert len(ordered) == 30
    assert len({(item['run'], item['source_entry'], item['detector']) for item in ordered}) == 30
    subsets = [bench.fraction_rows(ordered, f) for f in (.1, .3, 1.)]
    assert [len(items) for items in subsets] == [3, 9, 30]
    assert subsets[0] == subsets[1][:3] and subsets[1] == subsets[2][:9]


def test_run_and_evaluate_enforce_separate_candidate_access_and_reload(tmp_path, monkeypatch):
    manifest = fixture(tmp_path)
    protocol = declare(tmp_path, manifest, fractions=('.001', '.5', '1'))
    with monkeypatch.context() as guarded:
        guard_payloads(guarded, [tmp_path / 'calibration.jsonl', tmp_path / 'test.jsonl'])
        training = run(protocol, tmp_path / 'training')
    for detector in ('central', 'forward'):
        cohorts = training['detectors'][detector]['fractions']
        assert cohorts['0.001']['status'] == 'not_estimable'
        assert cohorts['0.5']['training_candidates'] == 40
        assert cohorts['1']['training_candidates'] == 80
        assert {tuple(identity) for identity in cohorts['0.5']['training_candidate_ids']} <= {
            tuple(identity) for identity in cohorts['1']['training_candidate_ids']}
        assert cohorts['1']['training_weight'] == 80.
        assert training['detectors'][detector]['coverage']['tuning']['covered'] == 48
    with monkeypatch.context() as guarded:
        guard_payloads(guarded, [tmp_path / 'training.jsonl', tmp_path / 'tuning.jsonl', tmp_path / 'test.jsonl'])
        first = evaluate(protocol, tmp_path / 'training', 'calibration', tmp_path / 'calibration-output')
    second = evaluate(protocol, tmp_path / 'training', 'calibration', tmp_path / 'calibration-reload')
    assert first['detectors'] == second['detectors']
    assert first['role'] == 'calibration'
    assert first['detectors']['central']['coverage']['covered'] == 48
    assert first['detectors']['central']['coverage']['total'] == 49
    inventory = json.loads((tmp_path / 'calibration-output/candidate_inventory.json').read_text())
    assert sum(item['coverage_reason'] == 'outside_fixed_feature_domain' for item in inventory) == 1
    assert all('detector_type' in item and 'weak_role' in item for item in inventory)
    metric = first['detectors']['central']['fractions']['1']['logistic_regression']['metrics']
    assert metric['event_weight'] == 24.
    assert metric['candidates'] == 48
    with monkeypatch.context() as guarded:
        guard_payloads(guarded, [tmp_path / 'training.jsonl', tmp_path / 'tuning.jsonl', tmp_path / 'calibration.jsonl'])
        final = evaluate(protocol, tmp_path / 'training', 'test', tmp_path / 'test-output')
    assert 'thresholds' not in final['detectors']['central']['fractions']['1']['logistic_regression']


@pytest.mark.parametrize('defect', ['dataset_hash', 'duplicate', 'candidate_role', 'feature_schema'])
def test_invalid_candidate_inputs_roll_back_atomic_training(tmp_path, defect):
    manifest = fixture(tmp_path)
    path = tmp_path / 'training.jsonl'
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if defect == 'duplicate':
        rows.append(copy.deepcopy(rows[0]))
    elif defect == 'candidate_role':
        rows[0]['run_role'] = 'test'
    elif defect == 'feature_schema':
        rows[0]['features']['extra'] = 1.
    elif defect == 'dataset_hash':
        rows[0]['features']['dedx'] += .01
    path.write_text(''.join(json.dumps(item) + '\n' for item in rows))
    payload = json.loads(manifest.read_text())
    if defect != 'dataset_hash':
        payload['datasets'][0]['sha256'] = sha(path)
        write_json(manifest, payload)
    protocol = declare(tmp_path, manifest)
    with pytest.raises(ValueError):
        run(protocol, tmp_path / 'training')
    assert not (tmp_path / 'training').exists()
    assert not list(tmp_path.glob('.training.*'))


def test_altered_model_or_protocol_is_rejected_before_evaluation_publication(tmp_path):
    protocol = declare(tmp_path, fixture(tmp_path))
    training = run(protocol, tmp_path / 'training')
    model = training['detectors']['central']['fractions']['1']['models']['logistic_regression']['artifact']
    path = tmp_path / 'training' / model['path']
    path.write_bytes(path.read_bytes() + b'tampered')
    with pytest.raises(ValueError, match='SHA-256'):
        evaluate(protocol, tmp_path / 'training', 'test', tmp_path / 'bad-evaluation')
    assert not (tmp_path / 'bad-evaluation').exists()
    with pytest.raises(ValueError, match='SHA-256'):
        bench.main(['run', '--protocol', str(protocol), '--protocol-sha256', '0' * 64,
                    '--output-dir', str(tmp_path / 'bad-protocol')])


def test_rewritten_receipt_and_sidecar_cannot_replace_externally_recorded_training_identity(tmp_path, monkeypatch):
    protocol = declare(tmp_path, fixture(tmp_path))
    run(protocol, tmp_path / 'training')
    receipt_path = tmp_path / 'training/training.json'
    expected = sha(receipt_path)
    payload = json.loads(receipt_path.read_text())
    payload['detectors']['central']['feature_order'].reverse()
    write_json(receipt_path, payload)
    write_json(tmp_path / 'training/training.sha256.json', dict(sha256=sha(receipt_path)))
    guard_payloads(monkeypatch, [tmp_path / 'calibration.jsonl', tmp_path / 'test.jsonl'])
    with pytest.raises(ValueError, match='training SHA-256'):
        bench.main(['evaluate', '--protocol', str(protocol), '--protocol-sha256', sha(protocol),
                    '--training-dir', str(tmp_path / 'training'), '--training-sha256', expected,
                    '--role', 'test', '--output-dir', str(tmp_path / 'replaced')])
    assert not (tmp_path / 'replaced').exists()


def test_fraction_keys_cannot_collide(tmp_path):
    with pytest.raises(ValueError, match='unique keys'):
        declare(tmp_path, fixture(tmp_path), fractions=('.10000000000001', '.10000000000002'))
    assert not (tmp_path / 'protocol.json').exists()


def test_missing_selected_runtime_dependency_fails_declare_before_candidate_access(tmp_path, monkeypatch):
    manifest = fixture(tmp_path)
    original = bench.importlib.metadata.version

    def version(name):
        if name == 'xgboost':
            raise bench.importlib.metadata.PackageNotFoundError(name)
        return original(name)

    monkeypatch.setattr(bench.importlib.metadata, 'version', version)
    guard_payloads(monkeypatch, [tmp_path / (role + '.jsonl') for role in bench.ROLES])
    with pytest.raises(ValueError, match='requires installed dependency xgboost'):
        declare(tmp_path, manifest, families=('xgboost',))
    assert not (tmp_path / 'protocol.json').exists()


def test_unsupported_runtime_version_fails_declare_before_candidate_access(tmp_path, monkeypatch):
    manifest = fixture(tmp_path)
    original = bench.importlib.metadata.version
    monkeypatch.setattr(bench.importlib.metadata, 'version',
                        lambda name: '3.1.0' if name == 'xgboost' else original(name))
    guard_payloads(monkeypatch, [tmp_path / (role + '.jsonl') for role in bench.ROLES])
    with pytest.raises(ValueError, match='xgboost==3.2.0'):
        declare(tmp_path, manifest, families=('xgboost',))
    assert not (tmp_path / 'protocol.json').exists()


def test_arbitrary_self_consistent_checkpoint_cannot_replace_pinned_foundation(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, 'FAMILIES', bench.HISTORICAL_FAMILIES)
    manifest = fixture(tmp_path)
    checkpoint = tmp_path / 'arbitrary.ckpt'
    checkpoint.write_bytes(b'not the supported official checkpoint')
    checkpoint_sha = sha(checkpoint)
    guard_payloads(monkeypatch, [tmp_path / (role + '.jsonl') for role in bench.ROLES])
    with pytest.raises(ValueError, match='unsupported official'):
        declare(tmp_path, manifest, families=('tabicl',),
                extra=('--checkpoint', str(checkpoint), '--checkpoint-sha256', checkpoint_sha))
    assert not (tmp_path / 'protocol.json').exists()


@pytest.mark.parametrize('defect', ['missing', 'changed', 'context_limit'])
def test_foundation_checkpoint_and_context_fail_explicitly_without_truncation(tmp_path, defect, monkeypatch):
    monkeypatch.setattr(bench, 'FAMILIES', bench.HISTORICAL_FAMILIES)
    from scripts.pid_foundation import CHECKPOINT_SHA256
    manifest = fixture(tmp_path)
    if defect == 'missing':
        with pytest.raises(ValueError, match='explicit pinned checkpoint'):
            declare(tmp_path, manifest, families=('tabicl',))
        return
    if defect == 'changed':
        checkpoint = tmp_path / 'changed.ckpt'
        checkpoint.write_bytes(b'changed checkpoint bytes')
        with pytest.raises(ValueError, match='checkpoint SHA-256 mismatch'):
            declare(tmp_path, manifest, families=('tabicl',),
                    extra=('--checkpoint', str(checkpoint), '--checkpoint-sha256', CHECKPOINT_SHA256))
        return
    checkpoint = os.environ.get('GRAAL_TEST_TABICL_CHECKPOINT') or os.environ.get('PID_TABICL_CHECKPOINT')
    if not checkpoint:
        pytest.skip('parent supplies the pinned checkpoint for real context-cap rejection')
    pytest.importorskip('torch', reason='real foundation inference requires the pid-neural extra')
    pytest.importorskip('tabicl', reason='real foundation inference requires the pid-neural extra')
    protocol = declare(tmp_path, manifest, families=('tabicl',),
                       extra=('--checkpoint', checkpoint, '--checkpoint-sha256', CHECKPOINT_SHA256,
                              '--context-limit', '1'))
    with pytest.raises(ValueError, match='context_limit exceeded'):
        run(protocol, tmp_path / 'training')
    assert not (tmp_path / 'training').exists()


@pytest.mark.parametrize('empty', [False, True])
def test_empty_or_single_class_training_records_not_estimable_without_fabricated_scores(tmp_path, monkeypatch, empty):
    manifest = fixture(tmp_path)
    path = tmp_path / 'training.jsonl'
    rows = [] if empty else [dict(json.loads(line), weak_role='pion') for line in path.read_text().splitlines()]
    path.write_text(''.join(json.dumps(item) + '\n' for item in rows))
    payload = json.loads(manifest.read_text())
    payload['datasets'][0]['sha256'] = sha(path)
    write_json(manifest, payload)
    protocol = declare(tmp_path, manifest)

    def forbidden_fit(*args, **kwargs):
        raise AssertionError('unestimable fraction must never fit')

    monkeypatch.setattr(bench, '_fit', forbidden_fit)
    receipt = run(protocol, tmp_path / 'training')
    for detector in receipt['detectors'].values():
        cohort = detector['fractions']['1']
        assert cohort['status'] == 'not_estimable' and cohort['models'] == {}


def test_nonfinite_model_probabilities_roll_back_atomic_output(tmp_path, monkeypatch):
    protocol = declare(tmp_path, fixture(tmp_path), families=('logistic_regression',))

    class InvalidEstimator:
        classes_ = np.array([0, 1])

        def predict_proba(self, values):
            return np.full((len(values), 2), np.nan)

    monkeypatch.setattr(bench, '_fit', lambda *args: dict(estimator=InvalidEstimator(), scaler=None))
    with pytest.raises(ValueError, match='nonfinite model probabilities'):
        run(protocol, tmp_path / 'training')
    assert not (tmp_path / 'training').exists()
    assert not list(tmp_path.glob('.training.*'))


def test_input_changed_after_fitting_rolls_back_publication(tmp_path, monkeypatch):
    protocol = declare(tmp_path, fixture(tmp_path))
    save = bench._save_model

    def mutate_after_save(*args):
        save(*args)
        path = tmp_path / 'training.jsonl'
        path.write_bytes(path.read_bytes() + b'\n')

    monkeypatch.setattr(bench, '_save_model', mutate_after_save)
    with pytest.raises(ValueError, match='input changed'):
        run(protocol, tmp_path / 'training')
    assert not (tmp_path / 'training').exists()


def test_all_active_families_actual_synthetic_roundtrip(tmp_path):
    pytest.importorskip('torch', reason='real neural inference requires the pid-neural extra')
    protocol = declare(tmp_path, fixture(tmp_path), families=bench.FAMILIES)
    training = run(protocol, tmp_path / 'training')
    for detector in ('central', 'forward'):
        cohort = training['detectors'][detector]['fractions']['1']
        assert set(cohort['models']) == set(bench.FAMILIES)
        assert all(model['training_candidate_ids_sha256'] == cohort['training_candidate_ids_sha256']
                   for model in cohort['models'].values())
    first = evaluate(protocol, tmp_path / 'training', 'test', tmp_path / 'evaluation')
    again = evaluate(protocol, tmp_path / 'training', 'test', tmp_path / 'evaluation-reload')
    assert first['detectors'] == again['detectors']
    for detector in first['detectors'].values():
        models = detector['fractions']['1']
        assert set(models) == set(bench.FAMILIES)
        assert all(model['metrics']['candidates'] == 48 for model in models.values())


@pytest.mark.parametrize('family', ['tjepa', 'tabicl'])
def test_retired_family_is_not_a_new_training_choice(tmp_path, family):
    parser = bench.build_parser()
    arguments = ['declare', '--manifest', 'unused', '--output-file', 'unused']
    assert family not in parser.parse_args(arguments).families
    assert len(bench.FAMILIES) == 6
    with pytest.raises(SystemExit):
        parser.parse_args([*arguments, '--families', family])
    args = parser.parse_args(arguments)
    args.families = [family]
    with pytest.raises(ValueError, match='inactive or unknown training family'):
        bench.declare(args)


def test_historical_tjepa_protocol_remains_readable_but_cannot_train(tmp_path, monkeypatch):
    protocol = declare(tmp_path, fixture(tmp_path))
    payload = json.loads(protocol.read_text())
    payload['families'] = ['tjepa']
    payload['configurations'] = bench._configs(['tjepa'], payload['settings'])
    # Family dependency versions are orthogonal to this protocol admission test.
    monkeypatch.setattr(bench, '_versions', lambda families: payload['versions'])
    payload['source_sha256'] = {str(path): sha(path) for path in bench._source_paths(['tjepa'])}
    write_json(protocol, payload)
    args = bench.build_parser().parse_args([
        'run', '--protocol', str(protocol), '--protocol-sha256', sha(protocol),
        '--output-dir', str(tmp_path / 'training')])
    restored, _ = bench._protocol(args, bench.old.Inputs())
    assert restored['families'] == ['tjepa']
    assert 'tjepa' in bench.NEURAL
    with pytest.raises(ValueError, match='inactive or unknown training family'):
        bench.run(args)
    assert not args.output_dir.exists()
