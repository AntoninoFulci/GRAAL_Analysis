"""Frozen generic PID replay: adapter visits, authenticated identity and decisions."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import shutil

import numpy as np
import pytest

from scripts import pid_score_replay as replay


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def helpers(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def native(tmp_path_factory):
    ROOT = pytest.importorskip('ROOT')
    compiler = shutil.which('c++')
    if not compiler:
        pytest.skip('C++ compiler unavailable')
    work = tmp_path_factory.mktemp('native-replay')
    repo = Path(__file__).resolve().parents[1]
    source = work / 'replay.cpp'
    source.write_text(r'''
#include "PidScoreReplay.h"
#include <iostream>
using namespace graal::pid;
int main(int argc, char** argv) { try {
    std::ifstream input(argv[1]); nlohmann::json j; input >> j;
    const auto kind=j.at("detector")=="central" ? Detector::Central : Detector::Forward;
    ScoreReplayPid model(argv[2],"raw.root",std::string(64,'a'),std::string(64,'b'),argv[3],j.at("policy"),kind,1321);
    auto adapter=model.AsAdapter(); nlohmann::json result=nlohmann::json::array();
    for (const auto& row : j.at("rows")) {
        const auto f=[&](int i) { return row.at(i).is_null() ? std::numeric_limits<float>::quiet_NaN() : row.at(i).get<float>(); };
        Candidate c{kind,"raw.root",row.at(0).get<long long>(),row.at(1),row.at(2),row.at(3),f(4),f(5),f(6),f(7),f(8)};
        auto d=adapter.classify(c); ValidateDecision(d);
        result.push_back({d.proton,d.pion,int(d.fallback)});
    }
    model.Finish(); std::cout << result << std::endl; return 0;
} catch (const std::exception& e) { std::cerr << e.what() << std::endl; return 3; } }
''')
    result = subprocess.run([compiler, '-std=c++17', '-O0', '-I' + str(repo / '01_pre_analysis'),
        '-I' + str(ROOT.gROOT.GetIncludeDir()), str(source), '-o', str(work / 'replay')],
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return work / 'replay'


def policy(detector='central', thresholds=None):
    names = replay.old.FEATURES[detector]
    return dict(name='ml', model=dict(name='synthetic', version='1', sha256='c' * 64),
        runtime=dict(name=replay.RUNTIME, version='1', config={}),
        features=[dict(name=n, unit=replay.UNITS[n], transform='identity', missingness='finite_required') for n in names],
        decision=dict(thresholds=thresholds or dict(proton=.8, pion=.8), fallback='data_period', rule='exclusive_thresholds_else_data_period'),
        domain=dict(regions=[dict(type_or_association=13 if detector == 'central' else 6,
            feature_ranges={n: [0., 5.] for n in names}, allowed_missing_features=[[]])]),
        controls=dict(id='synthetic'), splits=dict(id='synthetic'), input_identity=dict(id='synthetic'))


def spool(path, rows, scores, statuses):
    data = b''.join(replay.RECORD.pack(*row, score, status) for row, score, status in zip(rows, scores, statuses))
    digest = hashlib.sha256(data).hexdigest()
    path.write_bytes(replay.HEADER.pack(replay.MAGIC, 1, replay.RECORD.size, len(rows),
        bytes.fromhex('a' * 64), bytes.fromhex('b' * 64), bytes.fromhex(digest)) + data)
    return digest


def invoke_native(native, work, rows, scores, statuses, *, detector='central', thresholds=None, change=None):
    work.mkdir(parents=True, exist_ok=True)
    path = work / 'scores.bin'; data_hash = spool(path, rows, scores, statuses)
    candidates = [list(row) for row in rows]
    if change:
        change(path, candidates)
    control = work / 'input.json'
    control.write_text(json.dumps(dict(detector=detector, policy=policy(detector, thresholds),
        rows=[[None if isinstance(v, float) and np.isnan(v) else v for v in row] for row in candidates]), allow_nan=False))
    return subprocess.run([str(native), str(control), str(path), data_hash], capture_output=True, text=True, timeout=30)


def test_native_python_decision_parity_and_nan_identity(native, tmp_path):
    rows = [(0, 1321, i, 13, .2, 2., 3., 45., 20.) for i in range(6)]
    rows[4] = (*rows[4][:6], float('nan'), *rows[4][7:])
    rows[5] = (*rows[5][:3], 14, *rows[5][4:])
    scores = [.8, .2, .5, .6, float('nan'), float('nan')]
    statuses = [0, 0, 0, 0, 3, 1]
    result = invoke_native(native, tmp_path, rows, scores, statuses)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [[True, False, 0], [False, True, 0],
        [False, False, 2], [False, False, 2], [False, False, 3], [False, False, 1]]


@pytest.mark.parametrize('defect', ['signal', 'slot', 'entry', 'run', 'region', 'reorder', 'missing', 'unconsumed',
                                   'altered', 'truncated', 'extra', 'source_hash', 'deployment_hash', 'disposition'])
def test_native_rejects_identity_stream_and_disposition_defects(native, tmp_path, defect):
    rows = [(0, 1321, i, 13, .2, 2., 3., 45., 20.) for i in range(2)]
    scores, statuses = [.9, .1], [0, 0]
    if defect == 'disposition':
        statuses[0] = 1; scores[0] = float('nan')
    def change(path, candidates):
        if defect in ('signal', 'slot', 'entry', 'run', 'region'):
            candidates[0][{'signal': 8, 'slot': 2, 'entry': 0, 'run': 1, 'region': 3}[defect]] += 1
        elif defect == 'reorder':
            candidates.reverse()
        elif defect == 'missing':
            candidates.append(candidates[-1])
        elif defect == 'unconsumed':
            candidates.pop()
        elif defect in ('altered', 'truncated', 'extra', 'source_hash', 'deployment_hash'):
            data = bytearray(path.read_bytes())
            if defect == 'altered': data[-2] ^= 1
            if defect == 'truncated': data.pop()
            if defect == 'extra': data += b'x'
            if defect == 'source_hash': data[24] ^= 1
            if defect == 'deployment_hash': data[56] ^= 1
            path.write_bytes(data)
    result = invoke_native(native, tmp_path, rows, scores, statuses, change=change)
    assert result.returncode == 3
    assert 'PID score replay:' in result.stderr


def frozen(tmp_path, source, *, central='ml', forward='ml', operating='primary', failed=False):
    h = helpers('test_pid_full_evaluation')
    c = h.campaign(tmp_path / 'training')
    dec, _ = h.declaration(c); cache, _ = h.heldout(c, dec)
    part, result = h.evaluated(c, dec, cache)
    if failed:
        for cell in result['cells'].values():
            cell.update(thresholds=None, primary_eligible=False, calibration_status='failed')
        h.write(part, result)
    cal, _ = h.aggregate(c, dec, [part])
    cohort = tmp_path / 'inference.json'
    h.write(cohort, dict(schema=1, inputs=[dict(acquisition='1998_uv', run=1321,
        sha256=sha(source), path=str(source.resolve()))]))
    path = tmp_path / 'deployment.json'
    value = replay.main(['declare', '--evaluation-declaration', str(dec), '--evaluation-declaration-sha256', sha(dec),
        '--calibration', str(cal), '--calibration-sha256', sha(cal), '--family', 'logistic_regression',
        '--inference-cohort', str(cohort), '--inference-cohort-sha256', sha(cohort),
        '--central-pid-policy', central, '--forward-pid-policy', forward,
        '--operating-point', operating, '--output', str(path)])
    return path, value


def valid_raw(path):
    ROOT = pytest.importorskip('ROOT')
    fixture_h70 = helpers('test_pid_boundary').fixture_h70
    original = path.with_name('original.root')
    fixture_h70(original, ending_run=1321, second_forward_mask=5)
    source = ROOT.TFile.Open(str(original))
    tree = source.Get('h70')
    target = ROOT.TFile(str(path), 'RECREATE')
    cloned = tree.CloneTree(0)
    for entry in range(tree.GetEntries()):
        tree.GetEntry(entry)
        tree.Eclusc_track[0] = .2; tree.Dedx_track[0] = 2.; tree.T_bar_track[0] = 3.
        tree.Eclusc_track[1] = .3; tree.Dedx_track[1] = 3.; tree.T_bar_track[1] = 4.
        tree.De_trf[0] = 2.; tree.Tof_trf[0] = 3.
        cloned.Fill()
    cloned.Write(); target.Close(); source.Close()
    original.unlink()


@pytest.mark.parametrize('operating,central', [('primary', 'ml'), ('uncalibrated_argmax_sensitivity', 'data_period')])
def test_actual_batch_predictions_replay_native_stage01_and_bound_receipts(tmp_path, monkeypatch, operating, central):
    import uproot
    from scripts import run_preanalysis, compare_pid
    boundary = helpers('test_pid_boundary')
    raw = tmp_path / 'raw/1998_uv/run1321.root'; raw.parent.mkdir(parents=True)
    valid_raw(raw)
    dec, deployment = frozen(tmp_path / 'controls', raw, operating=operating, central=central)
    monkeypatch.setenv('PATH', str(Path(boundary.ROOT_BIN).parent) + os.pathsep + os.environ.get('PATH', ''))
    output = tmp_path / 'h80'
    provenance = run_preanalysis.run(raw.parents[1], output, cpus=1,
        central_pid_policy=central, forward_pid_policy='ml',
        pid_replay_declaration=dec, pid_replay_declaration_sha256=sha(dec))
    baseline = run_preanalysis.run(raw.parents[1], tmp_path / 'cuts', cpus=1,
        central_pid_policy='data_period', forward_pid_policy='data_period')
    assert baseline['source_sha256'] == provenance['source_sha256']
    assert baseline['sources'] == provenance['sources']
    if central == 'data_period':
        assert baseline['central_pid_policies'] == provenance['central_pid_policies']
    assert provenance['counts'][0]['written'] == 2
    assert provenance['counts'][0]['skipped_no_tagger'] == 1
    row = provenance['counts'][0]
    if central == 'ml':
        assert row['pid_replay_receipts']['central']['payload']['records'] == 6
    assert row['pid_replay_receipts']['forward']['payload']['records'] == 4
    active = ['central', 'forward'] if central == 'ml' else ['forward']
    assert sum(r['fallback_invalid_signal'] for r in row['pid_candidate_counts']) == (2 if central == 'ml' else 0)
    assert sum(r['fallback_unsupported_domain'] for r in row['pid_candidate_counts']) == 2 * len(active)
    assert sum(r['ml_proton'] + r['ml_pion'] + r['fallback_ambiguous_score'] for r in row['pid_candidate_counts']) == 2 * len(active)
    with uproot.open(output / 'pre_analisi_1998_uv.root') as source:
        saved = json.loads(source['preanalysis_provenance'].member('fTitle'))
    policies = dict(central=saved['central_pid_policy'], forward=saved['forward_pid_policy'])
    point = compare_pid._pid_operating_point(policies)
    assert point['operating_point_kind'] == operating
    assert point['calibration_gate_passed'] == dict.fromkeys(active, True)
    compare_pid._pid_replay_provenance(saved, policies, {raw: sha(raw)})
    saved['counts'][0]['pid_replay_receipts']['forward']['payload']['records'] += 1
    with pytest.raises(ValueError, match='altered replay receipt'):
        compare_pid._pid_replay_provenance(saved, policies, {raw: sha(raw)})


def test_model_mutation_during_batch_scoring_fails_closed(tmp_path, monkeypatch):
    from sklearn.linear_model import LogisticRegression
    raw = tmp_path / 'run1321.root'; valid_raw(raw)
    artifact = tmp_path / 'model.joblib'
    estimator = LogisticRegression().fit(np.array([[0., 0.], [1., 1.], [2., 2.], [3., 3.]]), [0, 0, 1, 1])
    replay.extended._save_model(dict(estimator=estimator, scaler=None), 'logistic_regression', artifact)
    deployment = dict(family='logistic_regression', detectors=dict(forward=dict(policy=policy('forward'),
        training=dict(artifact=dict(path=str(artifact), sha256=sha(artifact)),
                      training_runtime=replay.extended._versions(['logistic_regression'])))))
    original = replay.full._probabilities
    def mutate(*args):
        artifact.write_bytes(artifact.read_bytes() + b'mutated during inference')
        return original(*args)
    monkeypatch.setattr(replay.full, '_probabilities', mutate)
    with pytest.raises(ValueError, match='model changed during replay scoring'):
        replay.score_source(raw, tmp_path, deployment, 'b' * 64, {'forward': policy('forward')}, sha(raw), 1321)


@pytest.mark.parametrize('family', replay.extended.FAMILIES)
def test_six_serialization_formats_preserve_batch_probabilities(tmp_path, family, native):
    if family in replay.extended.NEURAL:
        pytest.importorskip('torch')
        from scripts.pid_neural_models import fit_neural
    X = np.array([[.2, 1.], [.4, 2.], [.6, 3.], [.8, 4.]] * 8, dtype=np.float32)
    y = np.array([0, 0, 1, 1] * 8); weights = np.ones(len(y))
    if family in replay.extended.NEURAL:
        model = fit_neural(family, X, y, weights, X, y, weights,
            dict(width=8, epochs=2, batch_size=16, patience=2, device='cpu'))
    elif family == 'xgboost':
        xgb = pytest.importorskip('xgboost')
        dtrain = xgb.DMatrix(X, label=y)
        model = dict(estimator=xgb.train(dict(objective='binary:logistic', nthread=1, max_depth=2), dtrain, 2), scaler=None)
    else:
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression
        from sklearn.ensemble import RandomForestClassifier
        scaler = StandardScaler().fit(X) if family == 'logistic_regression' else None
        estimator = LogisticRegression() if scaler is not None else RandomForestClassifier(n_estimators=3, random_state=1, n_jobs=1)
        estimator.fit(scaler.transform(X) if scaler is not None else X, y)
        model = dict(estimator=estimator, scaler=scaler)
    path = tmp_path / ('model.pt' if family in replay.extended.NEURAL else 'model.joblib')
    expected = replay.full._probabilities(model, family, X)
    replay.extended._save_model(model, family, path)
    loaded = replay.extended._load_model(family, path)
    actual = np.concatenate([replay.full._probabilities(loaded, family, block) for block in np.array_split(X, 4)])
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-7)
    thresholds = {'proton': .8, 'pion': .8}
    expected_routes = [replay.route(float(score), 0, thresholds) for score in expected]
    assert [replay.route(float(score), 0, thresholds) for score in actual] == expected_routes
    rows = [(0, 1321, i, 6, float('nan'), float(x[0]), float(x[1]), 20., 40.) for i, x in enumerate(X)]
    result = invoke_native(native, tmp_path / 'native', rows, actual, [0] * len(rows),
                           detector='forward', thresholds=thresholds)
    assert result.returncode == 0, result.stderr
    decisions = dict(ml_proton=[True, False, 0], ml_pion=[False, True, 0], fallback_ambiguous_score=[False, False, 2])
    assert json.loads(result.stdout) == [decisions[route] for route in expected_routes]


@pytest.mark.parametrize('score,thresholds,route', [
    (.8, {'proton': .8, 'pion': .6}, 'ml_proton'),
    (.2, {'proton': .8, 'pion': .8}, 'ml_pion'),
    (.5, {'proton': .5, 'pion': .5}, 'fallback_ambiguous_score'),
    (.6, {'proton': .5, 'pion': .3}, 'fallback_ambiguous_score'),
    (.6, {'proton': .8, 'pion': .8}, 'fallback_ambiguous_score'),
])
def test_exclusive_threshold_edges(score, thresholds, route):
    assert replay.route(score, 0, thresholds) == route


def test_raw_visits_follow_native_slots_tagger_and_forward_exclusion(tmp_path):
    fixture_h70 = helpers('test_pid_boundary').fixture_h70
    source = tmp_path / 'raw.root'
    fixture_h70(source, second_forward_mask=5)
    rows = list(replay.candidate_blocks(source, ('central', 'forward'), batch_entries=1))
    central = [row for block in rows for row in block['central']]
    forward = [row for block in rows for row in block['forward']]
    assert [(r[0], r[1], r[2], r[3]) for r in central] == [
        (e, run, slot, kind) for e, run in [(0, 1321), (2, 4580)]
        for slot, kind in [(0, 13), (1, 14), (2, 13)]]
    assert [(r[0], r[1], r[2], r[3]) for r in forward] == [(0, 1321, 0, 6), (0, 1321, 1, 5)]
    assert central[0][6] == 0.  # Measured zero tof survives.
    assert np.isnan(central[2][6])
    assert np.isnan(forward[0][4])


@pytest.mark.parametrize('defect', ['schema', 'count_type', 'index'])
def test_raw_schema_and_unsafe_associations_fail_closed(tmp_path, defect):
    fixture_h70 = helpers('test_pid_boundary').fixture_h70
    source = tmp_path / 'raw.root'
    kwargs = {'omit': 'T_bar_track'} if defect == 'schema' else {'incompatible': 'Index_trf'} if defect == 'count_type' else {'invalid_link': True}
    fixture_h70(source, **kwargs)
    with pytest.raises(ValueError, match='raw replay|Index_trf'):
        list(replay.candidate_blocks(source, ('central', 'forward')))


def test_changed_source_fails_before_model_loading(tmp_path):
    source = tmp_path / 'raw.root'; source.write_bytes(b'changed source')
    with pytest.raises(ValueError, match='source SHA-256 differs before replay'):
        replay.score_source(source, tmp_path, {}, 'b' * 64, {}, 'a' * 64, 1321)


def test_source_run_is_checked_even_for_discarded_zero_tagger_rows(tmp_path, monkeypatch):
    import uproot
    source = tmp_path / 'discarded.root'
    with uproot.recreate(source) as file:
        file['h70'] = dict(Idrun=np.array([999], dtype=np.uint32), Ncstrip=np.array([0], dtype=np.int32))
    # Isolate all-entry identity validation from the independent full schema test.
    monkeypatch.setattr(replay, '_schema', lambda tree, detectors: ['Idrun', 'Ncstrip'])
    with pytest.raises(ValueError, match='inference cohort run differs'):
        list(replay.candidate_blocks(source, ('central',), expected_run=1321))


def test_domain_dispositions_are_explicit():
    policy = dict(domain=dict(regions=[dict(type_or_association=13,
        feature_ranges=dict(energy=[0., 1.], dedx=[0., 5.], tof=[0., 20.]),
        allowed_missing_features=[[]])]))
    row = (0, 1321, 0, 13, .1, 2., 0., 45., 20.)
    assert replay.disposition(row, 'central', policy) == 0
    assert replay.disposition((*row[:3], 12, *row[4:]), 'central', policy) == 1
    for bad in (float('nan'), float('inf')):
        assert replay.disposition((*row[:6], bad, *row[7:]), 'central', policy) == 3
    assert replay.disposition((*row[:4], 2., *row[5:]), 'central', policy) == 1


@pytest.mark.parametrize('empty_calibration', [False, True])
def test_declaration_failed_primary_secondary_and_explicit_detector_fallback(tmp_path, empty_calibration):
    h = helpers('test_pid_full_evaluation')
    campaign, declaration, heldout, evaluated, aggregate, write = (
        getattr(h, name) for name in ('campaign', 'declaration', 'heldout', 'evaluated', 'aggregate', 'write'))
    c = campaign(tmp_path)
    receipt = json.loads(c['receipt'].read_text())
    central = receipt['detectors']['central']['fractions']['1']
    central.update(status='not_estimable', reason='no_finite_tuning_loss'); central.pop('artifact')
    receipt.update(status='partial', model_coverage=dict(requested=2, complete=1, not_estimable=1))
    write(c['receipt'], receipt)
    dec, _ = declaration(c); cache, _ = heldout(c, dec)
    part, result = evaluated(c, dec, cache)
    for cell in result['cells'].values():
        cell.update(thresholds=None, primary_eligible=False, calibration_status='failed')
    if empty_calibration:
        result['cells']['logistic_regression/forward/1'].update(status='not_estimable', reason='zero_covered_candidates')
    write(part, result)
    cal, _ = aggregate(c, dec, [part])
    cohort = tmp_path / 'inference.json'
    write(cohort, dict(schema=1, inputs=[dict(acquisition='uv', run=1321, sha256='a' * 64)]))
    args = ['declare', '--evaluation-declaration', str(dec), '--evaluation-declaration-sha256', sha(dec),
        '--calibration', str(cal), '--calibration-sha256', sha(cal), '--family', 'logistic_regression',
        '--inference-cohort', str(cohort), '--inference-cohort-sha256', sha(cohort),
        '--central-pid-policy', 'data_period', '--forward-pid-policy', 'ml', '--output', str(tmp_path / 'deployment.json')]
    with pytest.raises(ValueError, match='primary calibration'):
        replay.main([*args, '--operating-point', 'primary'])
    ml_args = list(args); ml_args[ml_args.index('data_period')] = 'ml'
    with pytest.raises(ValueError, match='not estimable.*explicitly declare data_period'):
        replay.main([*ml_args, '--operating-point', 'uncalibrated_argmax_sensitivity'])
    result = replay.main([*args, '--operating-point', 'uncalibrated_argmax_sensitivity'])
    policy = result['detectors']['forward']['policy']
    assert policy['controls']['calibration_gate_passed'] is False
    assert policy['decision']['thresholds'] == {'proton': .5, 'pion': .5}
    loaded = replay.load_deployment(tmp_path / 'deployment.json', sha(tmp_path / 'deployment.json'))
    assert loaded['detector_policies'] == {'central': 'data_period', 'forward': 'ml'}
    artifact = Path(result['detectors']['forward']['training']['artifact']['path'])
    artifact.write_bytes(artifact.read_bytes() + b'changed')
    with pytest.raises(ValueError, match='SHA-256|changed'):
        replay.load_deployment(tmp_path / 'deployment.json', sha(tmp_path / 'deployment.json'))
