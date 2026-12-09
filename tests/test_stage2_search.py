"""Staged search boundaries exercised using tiny real XGBoost fits."""
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest


def api():
    from bdt_training.training import stage2_search
    return stage2_search


def sample():
    rng = np.random.default_rng(57)
    features = rng.normal(size=(48, 6, 2)).astype(np.float32)
    labels = features[..., 0].argmax(axis=1)
    split = np.repeat([0, 1, 2], [30, 9, 9])
    origins = np.array([f'origin-{i//2}' for i in range(30)] + [f'held-{i}' for i in range(18)])
    return features, labels, split, origins


def tiny_grid(family, objective):
    m = api()
    return (m.SearchConfig(family, objective, n_estimators=3, max_depth=2, learning_rate=.1),)


def tiny_b(config):
    return (config, replace(config, reg_lambda=5.0))


def test_approved_grid_and_grouped_origin_folds():
    m = api()
    assert len(m.stage_a_grid('mass2', 'classifier')) == 27
    assert len(m.stage_b_grid(m.stage_a_grid('mass2', 'classifier')[0])) == 72
    X, y, split, origins = sample()
    folds = m.origin_folds(origins, split)
    assert set(folds[split == 0]) == {0, 1, 2}
    assert np.all(folds[split != 0] == -1)
    for origin in set(origins):
        assert len(set(folds[origins == origin])) == 1
    with pytest.raises(ValueError, match='split'):
        m.origin_folds(np.array(['same', 'same', 'x']), np.array([0, 1, 2]))


@pytest.mark.parametrize('objective', ['classifier', 'ranker'])
def test_unit_event_weight_train_only_and_roundtrip(tmp_path, objective):
    m = api()
    X, y, split, origins = sample()
    config = tiny_grid('mass2', objective)[0]
    mask = split == 0
    rows, targets, weights, groups = m.training_arrays(X, y, mask, config)
    np.testing.assert_array_equal(rows.reshape(-1, 6, 2), X[mask])
    np.testing.assert_array_equal(targets.reshape(-1, 6).sum(axis=1), 1)
    if objective == 'classifier':
        assert groups is None
        np.testing.assert_allclose(weights.reshape(-1, 6).sum(axis=1), 1)
    else:
        np.testing.assert_array_equal(groups, np.full(mask.sum(), 6))
        np.testing.assert_array_equal(weights, np.ones(mask.sum()))
    first = m.fit_model(X, y, mask, config, threads=1)
    changed, other = X.copy(), y.copy()
    changed[~mask], other[~mask] = np.nan, -99
    second = m.fit_model(changed, other, mask, config, threads=1)
    scores = m.predict_scores(first, X, config)
    np.testing.assert_array_equal(scores, m.predict_scores(second, X, config))
    m.save_bundle(first, config, tmp_path/'bundle', {'diagnostic_only': True})
    loaded, metadata = m.load_bundle(tmp_path/'bundle')
    np.testing.assert_array_equal(scores, m.predict_scores(loaded, X, config))
    metadata_path = tmp_path/'bundle/metadata.json'
    metadata['config']['max_depth'] = 4
    metadata_path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match='configuration|checksum'):
        m.load_bundle(tmp_path/'bundle')


def test_staged_oof_selection_resume_corruption_and_test_boundary(tmp_path):
    m = api()
    X, y, split, origins = sample()
    qualified = np.ones(len(y), bool)
    kwargs = dict(feature_sets=('mass2',), objectives=('classifier', 'ranker'),
                  workers=2, threads=1, stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    config, model, receipt = m.select_model({'mass2': X}, y, split, origins, qualified,
                                           tmp_path/'run', {'data': 'fixed'}, **kwargs)
    assert receipt['test_predictions_started'] is False
    assert (tmp_path/'run/selection.json').exists()
    assert len(receipt['finalists']) == 2
    first = m.predict_scores(model, X, config)
    config2, loaded, receipt2 = m.select_model({'mass2': X}, y, split, origins, qualified,
                                               tmp_path/'run', {'data': 'fixed'}, **kwargs)
    assert config2 == config
    assert receipt2 == receipt
    np.testing.assert_array_equal(first, m.predict_scores(loaded, X, config))
    changed, other = X.copy(), y.copy()
    changed[split == 2], other[split == 2] = 1e8, -100
    other_config, other_model, other_receipt = m.select_model(
        {'mass2': changed}, other, split, origins, qualified,
        tmp_path/'perturbed', {'data': 'changed'}, **kwargs)
    assert other_config == config
    assert other_receipt['selected']['validation_correct'] == receipt['selected']['validation_correct']
    np.testing.assert_array_equal(first, m.predict_scores(other_model, X, config))
    with pytest.raises(ValueError, match='identity|manifest'):
        m.select_model({'mass2': X}, y, split, origins, qualified,
                       tmp_path/'run', {'data': 'changed'}, **kwargs)
    artifact = next((tmp_path/'run/fits').glob('*/model.json'))
    artifact.write_text('{}')
    with pytest.raises(ValueError, match='checksum|hash'):
        m.select_model({'mass2': X}, y, split, origins, qualified,
                       tmp_path/'run', {'data': 'fixed'}, **kwargs)


def test_malformed_partial_directory_rejected(tmp_path):
    m = api()
    X, y, split, origins = sample()
    out = tmp_path/'partial'
    out.mkdir()
    (out/'unrelated').write_text('preserve')
    with pytest.raises(ValueError, match='manifest|directory'):
        m.select_model({'mass2': X}, y, split, origins, np.ones(len(y), bool), out, {},
                       feature_sets=('mass2',), objectives=('classifier',),
                       workers=1, threads=1, stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    assert (out/'unrelated').read_text() == 'preserve'


def test_pooled_oof_accounting_and_baseline_fold_comparison(tmp_path):
    m = api()
    X, y, split, origins = sample()
    baseline = np.zeros(len(y), dtype=np.int64)
    qualified = np.ones(len(y), bool)
    config, _, receipt = m.select_model(
        {'mass2': X}, y, split, origins, qualified, tmp_path/'run', {},
        baseline_choices=baseline, feature_sets=('mass2',), objectives=('classifier',),
        workers=1, threads=1, stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    row = receipt['selected']
    assert row['oof_n'] == 30
    assert row['oof_correct'] == sum(fold['correct'] for fold in row['folds'])
    assert sum(fold['chi2_correct'] for fold in row['folds']) == int((y[:30] == 0).sum())
    assert len(json.loads((tmp_path/'run/search.json').read_text())) == 2


def test_changed_source_refuses_resume(tmp_path, monkeypatch):
    m = api()
    X, y, split, origins = sample()
    kwargs = dict(feature_sets=('mass2',), objectives=('classifier',), workers=1, threads=1,
                  stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    m.select_model({'mass2': X}, y, split, origins, np.ones(len(y), bool), tmp_path/'run', {}, **kwargs)
    original = m.source_identity()
    monkeypatch.setattr(m, 'source_identity', lambda: dict(original, changed='source'))
    with pytest.raises(ValueError, match='identity'):
        m.select_model({'mass2': X}, y, split, origins, np.ones(len(y), bool), tmp_path/'run', {}, **kwargs)


def test_clusters_native_nan_missingness_and_infinite_rejection(tmp_path):
    m = api()
    from bdt_training.training.stage2_cluster_features import feature_schema
    X, y, split, _ = sample()
    count = len(feature_schema('clusters')['feature_names'])
    features = np.zeros((len(y), 6, count), dtype=np.float32)
    features[..., :2] = X
    features[..., -1] = np.nan
    config = tiny_grid('clusters', 'classifier')[0]
    model = m.fit_model(features, y, split == 0, config)
    assert np.isfinite(m.predict_scores(model, features, config)).all()
    features[0, 0, -1] = np.inf
    with pytest.raises(ValueError, match='finite|missingness'):
        m.fit_model(features, y, split == 0, config)


def test_pilot_freezes_bounded_numeric_and_resource_receipt_before_search(tmp_path):
    m = api()
    X, y, split, _ = sample()
    pilot = m.pregrid_pilot(X, y, split == 0, 'mass2', tmp_path/'preflight',
                           {'data': 'pilot'}, workers=1, threads=1, configs=tiny_grid('mass2', 'classifier'))
    assert pilot['grid_started'] is False
    assert pilot['train_events'] == 30
    assert pilot['fits'][0]['max_abs_score_difference'] <= 1e-6
    assert pilot['budget']['aggregate_estimator_threads'] == 1
    resumed = m.pregrid_pilot(X, y, split == 0, 'mass2', tmp_path/'preflight',
                             {'data': 'pilot'}, workers=1, threads=1, configs=tiny_grid('mass2', 'classifier'))
    assert resumed == pilot
    with pytest.raises(ValueError, match='identity'):
        m.pregrid_pilot(X, y, split == 0, 'mass2', tmp_path/'preflight',
                       {'data': 'changed'}, workers=1, threads=1, configs=tiny_grid('mass2', 'classifier'))


def test_fit_receipt_corruption_is_not_reused(tmp_path):
    m = api()
    X, y, split, origins = sample()
    kwargs = dict(feature_sets=('mass2',), objectives=('classifier',), workers=1, threads=1,
                  stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    m.select_model({'mass2': X}, y, split, origins, np.ones(len(y), bool), tmp_path/'run', {}, **kwargs)
    path = next((tmp_path/'run/fits').glob('*/receipt.json'))
    receipt = json.loads(path.read_text())
    receipt['train_events'] = 999999
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match='checksum'):
        m.select_model({'mass2': X}, y, split, origins, np.ones(len(y), bool), tmp_path/'run', {}, **kwargs)


def test_completed_runner_rejects_tampered_metrics(tmp_path, monkeypatch):
    import importlib.util
    m = api()
    source = Path(__file__).resolve().parents[1]/'scripts/search_stage2_pairing.py'
    spec = importlib.util.spec_from_file_location('search_test_runner', source)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    rng = np.random.default_rng(514)
    momentum = rng.normal(size=(48, 4, 3))*.15
    photons = np.concatenate((momentum, np.linalg.norm(momentum, axis=-1)[..., None]), axis=-1)
    _, y, split, origins = sample()
    data = dict(photons=photons, proton=np.tile([.1, .2, .3, 1.05], (48, 1)),
                beam_energy=np.full(48, 1.4), origin_id=origins, split=split, truth_candidate=y,
                stage1_pass=np.ones(48, bool), valid_match=np.ones(48, bool),
                chi2_choice=np.zeros(48, dtype=int), chi2_nominal_pass=np.zeros(48, bool),
                match_max_angle_deg=np.zeros(48), match_max_abs_log_energy=np.zeros(48), match_valid=np.ones(48, bool))
    identity = dict(frozen_stage1_hashes={'fixture': 'synthetic'}, dataset_sha256='synthetic', split_sha256='synthetic')
    def load(*args, **kwargs):
        return {name: value.copy() for name, value in data.items()}, {'label_policy': 'synthetic'}, identity.copy()
    monkeypatch.setattr(runner, 'load_inputs', load)
    select, pilot = m.select_model, m.pregrid_pilot
    def tiny_select(*args, **kwargs):
        return select(*args, **kwargs, stage_a_factory=tiny_grid, stage_b_factory=tiny_b)
    def tiny_pilot(*args, **kwargs):
        return pilot(*args, **kwargs, configs=tiny_grid('mass2', 'classifier'))
    monkeypatch.setattr(m, 'select_model', tiny_select)
    monkeypatch.setattr(m, 'pregrid_pilot', tiny_pilot)
    output = tmp_path/'uv'
    runner.run_profile('uv', tmp_path/'baseline', None, output, ('mass2',), 1, 1)
    path = output/'metrics.json'
    metrics = json.loads(path.read_text())
    metrics['empirical_eligible'] = not metrics['empirical_eligible']
    path.write_text(json.dumps(metrics))
    with pytest.raises(ValueError, match='metrics|completion|checksum'):
        runner.run_profile('uv', tmp_path/'baseline', None, output, ('mass2',), 1, 1)
