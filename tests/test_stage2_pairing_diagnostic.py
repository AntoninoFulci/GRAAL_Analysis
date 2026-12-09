"""Scientific boundaries of the isolated candidate-wise pairing diagnostic."""
import itertools

import numpy as np
import pytest

from graal_common.physics.channels import ETA_PI0_HYP
from graal_common.physics.pairing import chi2_per_pairing, pair_masses, pairings


def module():
    from bdt_training.training import stage2_diagnostic
    return stage2_diagnostic


def vectors():
    p = np.array([[[.2, .1, .3], [-.1, .2, .4], [.1, -.1, .2], [-.2, -.3, .1]]])
    photons = np.concatenate((p, np.linalg.norm(p, axis=-1)[..., None]), axis=-1)
    return photons, np.array([[.1, -.2, .3, 1.1]]), np.array([1.4])


def test_features_covary_under_every_photon_permutation():
    api = module()
    photons, proton, beam = vectors()
    reference = api.candidate_features(photons, proton, beam)
    assignments = pairings(ETA_PI0_HYP)
    for order in itertools.permutations(range(4)):
        order = np.array(order)
        actual = api.candidate_features(photons[:, order], proton, beam)
        for i, candidate in enumerate(assignments):
            heavy = set(order[list(candidate.heavy)])
            j = next(j for j, old in enumerate(assignments) if set(old.heavy) == heavy)
            np.testing.assert_allclose(actual[:, i], reference[:, j], rtol=1e-6, atol=1e-6)


def test_mass_chi2_parity_and_rotation_invariance():
    api = module()
    photons, proton, beam = vectors()
    values = api.candidate_features(photons, proton, beam)
    assert values.shape == (1, 6, len(api.FEATURE_NAMES))
    assert np.isfinite(values).all()
    np.testing.assert_allclose(values[..., api.FEATURE_NAMES.index('chi2')],
                               chi2_per_pairing(pair_masses(photons), ETA_PI0_HYP), rtol=1e-6)
    # Candidate 0 has eta=(0,1), pi0=(2,3); candidate 1 swaps the mesons.
    pair = photons[0, 0] + photons[0, 1]
    expected = np.sqrt(pair[3] ** 2 - np.dot(pair[:3], pair[:3]))
    assert values[0, 0, api.FEATURE_NAMES.index('eta_mass')] == pytest.approx(expected)
    assert values[0, 1, api.FEATURE_NAMES.index('pi0_mass')] == pytest.approx(expected)
    rotated, rotated_proton = photons.copy(), proton.copy()
    rotated[..., 0], rotated[..., 1] = -photons[..., 1], photons[..., 0]
    rotated_proton[..., 0], rotated_proton[..., 1] = -proton[..., 1], proton[..., 0]
    np.testing.assert_allclose(api.candidate_features(rotated, rotated_proton, beam), values)


def test_labels_preserve_truth_eta_identity_and_mark_invalid_matches():
    api = module()
    matches = np.array([[0, 1, 2, 3], [2, 3, 0, 1], [0, 2, 1, 3],
                        [0, 2, 3, 1], [0, 0, 2, 3], [-1, 1, 2, 3]])
    np.testing.assert_array_equal(api.labels_from_truth_indices(matches), [0, 1, 2, 4, -1, -1])
    with pytest.raises(ValueError):
        api.labels_from_truth_indices(matches.astype(float))


def training_sample():
    api = module()
    rng = np.random.default_rng(17)
    features = rng.normal(size=(90, 6, len(api.FEATURE_NAMES))).astype(np.float32)
    labels = np.argmax(features[:, :, 0], axis=1)
    split = np.repeat([0, 1, 2], [54, 18, 18])
    return features, labels, split


def test_fit_is_deterministic_and_ignores_validation_and_test():
    api = module()
    X, labels, split = training_sample()
    first = api.fit_candidate_bdt(X, labels, split, nthread=1)
    changed = X.copy()
    changed[split != 0] = 1000
    changed_labels = labels.copy()
    changed_labels[split != 0] = (changed_labels[split != 0] + 1) % 6
    weights = np.ones(len(X))
    weights[split != 0] = 100000
    second = api.fit_candidate_bdt(changed, changed_labels, split, weights, nthread=1)
    np.testing.assert_array_equal(api.predict_candidates(first, X), api.predict_candidates(second, X))
    assert np.mean(np.argmax(api.predict_candidates(first, X[:54]), axis=1) == labels[:54]) > .85
    assert api.predict_candidates(first, X[:0]).shape == (0, 6)


def test_zero_weight_events_cannot_change_fit():
    api = module()
    X, labels, split = training_sample()
    weights = np.ones(len(X))
    weights[:10] = 0
    first = api.fit_candidate_bdt(X, labels, split, weights, nthread=1)
    changed = X.copy()
    changed[:10] = 1e5
    second = api.fit_candidate_bdt(changed, labels, split, weights, nthread=1)
    np.testing.assert_array_equal(api.predict_candidates(first, X), api.predict_candidates(second, X))


@pytest.mark.parametrize('bad', ['feature_nan', 'shape', 'label', 'float_split', 'split', 'weight', 'no_train', 'threads'])
def test_fit_rejects_invalid_contract(bad):
    api = module()
    X, labels, split = training_sample()
    w, threads = np.ones(len(X)), 1
    if bad == 'feature_nan': X[0, 0, 0] = np.nan
    if bad == 'shape': X = X[:, :5]
    if bad == 'label': labels[0] = -1
    if bad == 'float_split': split = split.astype(float)
    if bad == 'split': split[0] = 3
    if bad == 'weight': w[0] = -1
    if bad == 'no_train': w[split == 0] = 0
    if bad == 'threads': threads = 0
    with pytest.raises(ValueError):
        api.fit_candidate_bdt(X, labels, split, w, nthread=threads)


def test_feature_builder_rejects_nonfinite_and_bad_kinematics():
    api = module()
    photons, proton, beam = vectors()
    for bad in (np.nan, np.inf, -1):
        changed = photons.copy()
        changed[0, 0, 3] = bad
        with pytest.raises(ValueError):
            api.candidate_features(changed, proton, beam)
