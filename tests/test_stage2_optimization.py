"""Bounded Stage-2 optimization: physics invariance and leakage boundaries."""
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np
import pytest


def api():
    from bdt_training.training import stage2_optimization
    return stage2_optimization


def runner():
    path = Path(__file__).resolve().parents[1] / 'scripts/optimize_stage2_pairing.py'
    spec = importlib.util.spec_from_file_location('stage2_optimize', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def vectors():
    p = np.array([[[.2, .1, .3], [-.1, .2, .4], [.1, -.1, .2], [-.2, -.3, .1]]])
    return np.concatenate((p, np.linalg.norm(p, axis=-1)[..., None]), axis=-1), np.array([[.1, -.2, .3, 1.1]]), np.array([1.4])


def test_feature_schemas_permutations_and_beam_rotations():
    from graal_common.physics.channels import ETA_PI0_HYP
    from graal_common.physics.pairing import pairings
    from bdt_training.training.stage2_diagnostic import candidate_features
    m = api()
    photons, proton, beam = vectors()
    base = candidate_features(photons, proton, beam)
    for name, size in [('mass2', 2), ('full18', 18), ('geometry23', 23)]:
        reference = m.build_features(photons, proton, beam, name)
        assert reference.shape == (1, 6, size)
        np.testing.assert_array_equal(reference[..., :min(size, 18)], base[..., :min(size, 18)])
        rotated, rp = photons.copy(), proton.copy()
        rotated[..., 0], rotated[..., 1] = -photons[..., 1], photons[..., 0]
        rp[..., 0], rp[..., 1] = -proton[..., 1], proton[..., 0]
        np.testing.assert_allclose(m.build_features(rotated, rp, beam, name), reference)
        assignments = pairings(ETA_PI0_HYP)
        for order in itertools.permutations(range(4)):
            actual = m.build_features(photons[:, order], proton, beam, name)
            for i, candidate in enumerate(assignments):
                heavy = {order[j] for j in candidate.heavy}
                j = next(j for j, old in enumerate(assignments) if set(old.heavy) == heavy)
                np.testing.assert_allclose(actual[:, i], reference[:, j], rtol=1e-6, atol=1e-6)


def sample():
    rng = np.random.default_rng(17)
    X = rng.normal(size=(70, 6, 2)).astype(np.float32)
    labels = X[..., 0].argmax(axis=1)
    split = np.repeat([0, 1, 2], [40, 15, 15])
    return X, labels, split


@pytest.mark.parametrize('objective', ['classifier', 'ranker'])
def test_training_excludes_unqualified_and_held_out_and_roundtrip(tmp_path, objective):
    m = api()
    config = next(c for c in m.GRID if c.feature_set == 'mass2' and c.objective == objective)
    X, labels, split = sample()
    qualified = np.ones(len(X), bool)
    qualified[:3] = False
    first = m.fit_model(X, labels, split, config, qualified=qualified, nthread=1)
    excluded = (split != 0) | ~qualified
    changed, other = X.copy(), labels.copy()
    changed[excluded] = 10000
    other[excluded] = (other[excluded] + 2) % 6
    second = m.fit_model(changed, other, split, config, qualified=qualified, nthread=2)
    expected = m.predict_scores(first, X, config)
    np.testing.assert_allclose(expected, m.predict_scores(second, X, config), rtol=0, atol=1e-6)
    assert np.mean(expected[:40].argmax(axis=1) == labels[:40]) > .85
    m.save_bundle(first, config, tmp_path / 'bundle', {'profile': 'uv'})
    loaded, metadata = m.load_bundle(tmp_path / 'bundle')
    assert metadata['provenance']['profile'] == 'uv'
    np.testing.assert_array_equal(m.predict_scores(loaded, X, config), expected)
    assert m.predict_scores(loaded, X[:0], config).shape == (0, 6)
    (tmp_path / 'bundle/model.json').write_text('{}')
    with pytest.raises(ValueError, match='hash'):
        m.load_bundle(tmp_path / 'bundle')


def test_training_groups_are_contiguous_equal_event_weights():
    m = api()
    X, labels, split = sample()
    for objective in ('classifier', 'ranker'):
        config = next(c for c in m.GRID if c.feature_set == 'mass2' and c.objective == objective)
        rows, targets, weights, groups = m.training_arrays(X, labels, split, config)
        np.testing.assert_array_equal(rows.reshape(-1, 6, 2), X[:40])
        np.testing.assert_array_equal(targets.reshape(-1, 6).sum(axis=1), 1)
        np.testing.assert_array_equal(targets.reshape(-1, 6).argmax(axis=1), labels[:40])
        if objective == 'ranker':
            np.testing.assert_array_equal(groups, np.full(40, 6))
            np.testing.assert_array_equal(weights, np.ones(40))
        else:
            assert groups is None
            np.testing.assert_allclose(weights.reshape(-1, 6).sum(axis=1), 1)


def test_fixed_grid_and_deterministic_validation_selection():
    m = api()
    assert len(m.GRID) == len(set(m.GRID)) == 24
    rows = [dict(config=c.to_dict(), validation_correct=50) for c in reversed(m.GRID)]
    chosen = m.select_validation(rows)
    assert chosen['config'] == m.ModelConfig('mass2', 'classifier', 160, 2).to_dict()
    rows[0]['validation_correct'] = 51
    assert m.select_validation(rows) == rows[0]


def test_retained_validation_rejects_duplicate_origins_and_bad_splits():
    m = runner()
    origins = np.array(['a', 'b', 'c'])
    split = np.array([0, 1, 2])
    m.validate_retained_split(origins, split)
    for o, s in [(np.array(['a', 'a', 'c']), split), (origins, np.array([0, 1, 3])), (origins, split.astype(float))]:
        with pytest.raises(ValueError):
            m.validate_retained_split(o, s)


def test_select_before_test_prediction_receipt(tmp_path, monkeypatch):
    m, r = api(), runner()
    X, labels, split = sample()
    qualified = np.ones(len(X), bool)
    config = next(c for c in m.GRID if c.feature_set == 'mass2')
    # Exercise orchestration on one real fit, with the frozen grid narrowed only by this test.
    monkeypatch.setattr(r, 'GRID', (config,))
    real_predict = r.predict_scores
    def validation_only(model, features, config):
        assert len(features) == int(((split == 1) & qualified).sum())
        return real_predict(model, features, config)
    monkeypatch.setattr(r, 'predict_scores', validation_only)
    chosen, model, rows = r.fit_validation_grid({'mass2': X}, labels, split, qualified, tmp_path, 1)
    assert (tmp_path / 'validation.json').exists()
    assert (tmp_path / 'selection.json').exists()
    assert chosen == config
    assert rows[0]['validation_n'] == 15
    # No held-out features or labels can affect selection.
    changed = X.copy()
    changed[split == 2] = 1e7
    other = labels.copy()
    other[split == 2] = (other[split == 2] + 1) % 6
    other_dir = tmp_path / 'other'
    other_dir.mkdir()
    chosen2, model2, rows2 = r.fit_validation_grid({'mass2': changed}, other, split, qualified, other_dir, 1)
    assert chosen2 == chosen
    assert rows2[0]['validation_correct'] == rows[0]['validation_correct']
    np.testing.assert_array_equal(m.predict_scores(model, X, config), m.predict_scores(model2, X, config))


def test_selection_rejects_invalid_qualified_validation_labels(tmp_path, monkeypatch):
    m, r = api(), runner()
    X, labels, split = sample()
    labels[split == 1] = -1
    monkeypatch.setattr(r, 'GRID', (m.GRID[0],))
    with pytest.raises(ValueError, match='validation labels'):
        r.fit_validation_grid({'mass2': X}, labels, split, np.ones(len(X), bool), tmp_path, 1)


def test_unqualified_missing_labels_are_allowed():
    m = api()
    X, labels, split = sample()
    qualified = np.ones(len(X), bool)
    qualified[[0, 41, 56]] = False
    labels[~qualified] = -1
    rows, _, _, _ = m.training_arrays(X, labels, split, m.GRID[0], qualified=qualified)
    assert len(rows) == 39 * 6


def test_bundle_rejects_objective_and_config_metadata_mismatch(tmp_path):
    m = api()
    X, labels, split = sample()
    config = m.GRID[0]
    model = m.fit_model(X, labels, split, config)
    directory = tmp_path / 'bundle'
    m.save_bundle(model, config, directory, {})
    path = directory / 'metadata.json'
    original = json.loads(path.read_text())
    for field, value in [('objective', 'ranker'), ('max_depth', 3), ('n_estimators', 320)]:
        metadata = json.loads(json.dumps(original))
        metadata['config'][field] = value
        path.write_text(json.dumps(metadata))
        with pytest.raises(ValueError, match='configuration|objective'):
            m.load_bundle(directory)


def test_save_bundle_rejects_misdeclared_fitted_depth(tmp_path):
    m = api()
    X, labels, split = sample()
    model = m.fit_model(X, labels, split, m.ModelConfig('mass2', 'classifier', 160, 2))
    with pytest.raises(ValueError, match='fitted.*configuration'):
        m.save_bundle(model, m.ModelConfig('mass2', 'classifier', 160, 3), tmp_path/'wrong', {})
    assert not (tmp_path/'wrong').exists()
