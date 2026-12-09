"""Synthetic offline model comparison contracts; no historical calibration payloads."""
import argparse
import copy
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest

from scripts import benchmark_pid_models as bench
from scripts import train_pid_weak as historical


def row(run, index, label, value, *, region=13, slot=0):
    return dict(run=run, run_role=historical.ROLE_MAP[run], source_sha256=str(run).zfill(64),
                source_entry=index, detector_index=slot, detector='central', detector_type=region,
                weak_role=label, label_status=historical.LABEL_STATUS,
                features=dict(energy=value, dedx=1., tof=2.),
                feature_status=dict(energy='measured', dedx='measured', tof='measured'))


def development():
    return [row(run, i, label, value, slot=slot)
            for run, count in ((1321, 30), (1324, 8))
            for i in range(count)
            for slot, (label, value) in enumerate((('pion', 0.), ('proton', 1.)))]


def test_preprocessing_uses_weighted_training_only_and_rejects_nonfinite():
    training = [row(1321, 0, 'pion', 0), row(1321, 0, 'proton', 2, slot=1),
                row(1321, 1, 'proton', 4)]
    transform = bench.fit_scaler(training, 'central')
    assert transform.mean_[0] == pytest.approx(2.5)
    assert transform.var_[0] == pytest.approx(2.75)
    with pytest.raises(ValueError, match='run role'):
        bench.fit_scaler(training + [row(1324, 0, 'pion', 1000)], 'central')
    invalid = copy.deepcopy(training)
    invalid[0]['features']['tof'] = None
    with pytest.raises(ValueError, match='finite'):
        bench.fit_scaler(invalid, 'central')


@pytest.mark.parametrize('run,role', [(1328, 'test'), (1329, 'test'), (1325, 'calibration'), (1321, 'tuning')])
def test_development_rejects_leakage_runs_or_roles(run, role):
    rows = development() + [dict(row(run, 99, 'pion', .5), run_role=role)]
    with pytest.raises(ValueError, match='run role'):
        bench.require_roles(rows, (1321, 1324))


def test_shared_coverage_never_expands_domain_for_new_families():
    data = historical.prepare_detector(development(), 'central')
    covered = bench.covered_rows([row(1325, 0, 'pion', .5), row(1325, 1, 'pion', 2),
                                  row(1325, 2, 'pion', .5, region=14)], 'central', data.regions)
    assert [item['source_entry'] for item in covered] == [0]
    assert bench.identity_digest(covered) == bench.identity_digest(copy.deepcopy(covered))
    assert bench.matrix(covered, 'central').tolist() == [[.5, 1., 2.]]


def test_metrics_keep_exact_ties_and_infinite_logloss_explicit():
    rows = [row(1324, 0, 'pion', 0), row(1324, 0, 'proton', 1, slot=1),
            row(1324, 1, 'proton', 1)]
    metric = bench.metrics(rows, [.2, .5, .8])
    assert metric['weighted_log_loss']['value'] == pytest.approx(-(.5 * math.log(.8) + .5 * math.log(.5) + math.log(.8)) / 2)
    assert metric['weighted_brier'] == pytest.approx((.5 * .04 + .5 * .25 + .04) / 2)
    assert metric['exact_score_ties'] == 1
    assert metric['decision_weight_fraction'] == pytest.approx(.75)
    assert metric['weak_agreement_on_decisions'] == 1.
    assert bench.metrics(rows, [1., .5, .8])['weighted_log_loss'] == {'status': 'infinite', 'value': None}


def test_selection_uses_tuning_loss_then_lexicographic_parameters_only():
    attempts = [dict(parameters={'C': c}, tuning={'weighted_log_loss': {'status': 'finite', 'value': loss}},
                     calibration={'would_win_if_used': c == 10})
                for c, loss in ((10, .3), (1, .2), (.1, .2))]
    assert bench.select_attempt(attempts, 'logistic_regression')['parameters'] == {'C': .1}
    attempts[0]['calibration'] = {'arbitrary': -1e99}
    assert bench.select_attempt(attempts, 'logistic_regression')['parameters'] == {'C': .1}


def test_small_grid_fits_training_only_and_scores_identical_tuning_candidates():
    data = historical.prepare_detector(development(), 'central')
    models, attempts = bench.fit_alternatives(data, 'central')
    assert set(models) == {'logistic_regression', 'random_forest'}
    assert len(attempts['logistic_regression']) == 3
    assert len(attempts['random_forest']) == 4
    expected = bench.identity_digest(data.tuning)
    assert all(attempt['tuning']['candidate_identities_sha256'] == expected
               for family in attempts.values() for attempt in family)
    original_mean = models['logistic_regression']['scaler'].mean_.copy()
    altered = historical.DetectorData(data.regions, data.training,
                                     [dict(item, weak_role='proton' if item['weak_role'] == 'pion' else 'pion')
                                      for item in data.tuning], data.counts, data.fallback, data.support)
    fitted, _ = bench.fit_alternatives(altered, 'central')
    assert np.array_equal(fitted['logistic_regression']['scaler'].mean_, original_mean)
    assert models['random_forest']['estimator'].n_jobs == 1


def test_synthetic_protocol_to_atomic_artifacts_reproduces_original_booster(tmp_path, monkeypatch):
    import joblib
    specification = importlib.util.spec_from_file_location('historical_pid_test_helpers',
                                                          Path(__file__).with_name('test_pid_weak_training.py'))
    helpers = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(helpers)
    evidence = {key: tmp_path / relative for key, relative in bench.EVIDENCE.items()}
    for path in evidence.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    split_sha = helpers._json(evidence['split'], helpers._split())
    protocol = json.loads(helpers.PROTOCOL.read_text())
    protocol['evidence_sha256'] = {historical.SPLIT_PATH: split_sha}
    protocol_sha = helpers._json(evidence['exploratory_protocol'], protocol)
    # _dataset owns directory creation; remove the deliberately empty audit parent.
    evidence['development_audit'].parent.rmdir()
    dev_sha = helpers._dataset(evidence['development_audit'].parent, helpers._rows(), split_sha,
                               (1321, 1324), protocol, protocol_sha)
    training_dir = evidence['training_receipt'].parent
    training_dir.rmdir()
    historical.run(argparse.Namespace(mode='train', protocol=evidence['exploratory_protocol'],
                                       protocol_sha256=protocol_sha, split=evidence['split'],
                                       dataset_dir=evidence['development_audit'].parent,
                                       dataset_audit_sha256=dev_sha, output_dir=training_dir))
    original_bytes = (training_dir / 'central/model.ubj').read_bytes()
    training_sha = historical.digest(evidence['training_receipt'].read_bytes())
    calibration = [helpers._row(run, index, label, energy=energy, slot=slot)
                   for run in (1325, 1326) for index in range(10)
                   for label, energy, slot in (('pion', 0., 0), ('proton', .25, 1))]
    evidence['calibration_audit'].parent.rmdir()
    helpers._dataset(evidence['calibration_audit'].parent, calibration, split_sha,
                     (1325, 1326), protocol, protocol_sha, training_sha)
    declaration = tmp_path / 'benchmark-protocol.json'
    bench.declare(tmp_path, declaration)
    args = argparse.Namespace(protocol=declaration,
                              protocol_sha256=historical.digest(declaration.read_bytes()),
                              output_dir=tmp_path / 'benchmark')
    selections = []
    original_fit, original_reader = bench.fit_alternatives, historical._read_dataset
    def selected_before_calibration(data, detector):
        result = original_fit(data, detector)
        selections.append(detector)
        return result
    def ordered_reader(args, inputs, protocol, split, split_sha, runs):
        if runs == (1325, 1326):
            assert selections == ['central']
        return original_reader(args, inputs, protocol, split, split_sha, runs)
    monkeypatch.setattr(bench, 'fit_alternatives', selected_before_calibration)
    monkeypatch.setattr(historical, '_read_dataset', ordered_reader)
    report = bench.run(args)
    families = report['detectors']['central']['families']
    assert report['original_test_runs_read'] is False
    assert set(families) == {'frozen_xgboost', 'logistic_regression', 'random_forest'}
    assert (args.output_dir / 'central/frozen_xgboost/model.ubj').read_bytes() == original_bytes
    for phase in ('training', 'tuning'):
        assert len({record[phase]['candidate_identities_sha256'] for record in families.values()}) == 1
    assert len({record['calibration']['metrics']['candidate_identities_sha256'] for record in families.values()}) == 1
    for family in ('logistic_regression', 'random_forest'):
        artifact = args.output_dir / families[family]['artifact']['file']
        assert historical.digest(artifact.read_bytes()) == families[family]['artifact']['sha256']
        model = joblib.load(artifact)
        assert model['features'] == list(historical.FEATURES['central'])
        assert np.isfinite(bench.predict(model, calibration, 'central')).all()
        assert families[family]['native_status'] == 'offline_not_native_ready'
    assert json.loads((args.output_dir / 'benchmark.json').read_text()) == report
    # Altering only a recorded candidate identity must fail even when regions,
    # counts and the original tuning loss remain reproducible.
    for key in ('dataset_audit_sha256', 'candidates_sha256'):
        training = json.loads(evidence['training_receipt'].read_text())
        saved = dict(training)
        training[key] = '0' * 64
        helpers._json(evidence['training_receipt'], training)
        changed = json.loads(declaration.read_text())
        changed['inputs']['training_receipt']['sha256'] = historical.digest(evidence['training_receipt'].read_bytes())
        changed_path = tmp_path / f'changed-{key}.json'
        helpers._json(changed_path, changed)
        with pytest.raises(ValueError, match='development identities differ'):
            bench.run(argparse.Namespace(protocol=changed_path,
                                         protocol_sha256=historical.digest(changed_path.read_bytes()),
                                         output_dir=tmp_path / f'rejected-{key}'))
        helpers._json(evidence['training_receipt'], saved)
    # A candidate source changing after scoring must roll back the atomic output.
    real_dump = joblib.dump
    payload = evidence['development_audit'].parent / 'weak_candidates.jsonl'
    def change_input_after_scoring(*args, **kwargs):
        result = real_dump(*args, **kwargs)
        payload.write_text(payload.read_text() + '\n')
        return result
    monkeypatch.setattr(joblib, 'dump', change_input_after_scoring)
    selections.clear()
    args.output_dir = tmp_path / 'rollback'
    with pytest.raises(ValueError, match='input changed'):
        bench.run(args)
    assert not args.output_dir.exists()
    # A bad protocol hash must fail before any payload is requested or output appears.
    def forbidden(*args):
        pytest.fail('Candidate payload accessed before protocol verification')
    monkeypatch.setattr(historical, '_read_dataset', forbidden)
    args.protocol_sha256 = '0' * 64
    args.output_dir = tmp_path / 'rejected'
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        bench.run(args)
    assert not args.output_dir.exists()
