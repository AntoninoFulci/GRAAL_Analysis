"""Isolated candidate-wise eta/pi0 pairing; never an operational Stage-1 gate.

Candidate order is the maintained ``pairings(ETA_PI0_HYP)`` order. Features
are symmetric within each pair and invariant under rotation about the beam.
Truth indices and persisted origin splits are supplied by the audited caller;
this module neither matches photons nor invents a new split.
"""
from __future__ import annotations

import numpy as np

from graal_common.physics.channels import CHI2_RESOLUTION, ETA_PI0_HYP
from graal_common.physics.pairing import chi2_per_pairing, pair_masses, pair_slot, pairings

FEATURE_NAMES = (
    'eta_mass', 'pi0_mass', 'eta_mass_pull', 'pi0_mass_pull', 'chi2',
    'eta_energy', 'pi0_energy', 'eta_energy_asym', 'pi0_energy_asym',
    'eta_opening_cos', 'pi0_opening_cos', 'eta_costheta', 'pi0_costheta',
    'eta_pi0_cos', 'eta_proton_cos', 'pi0_proton_cos', 'beam_energy',
    'proton_momentum',
)


def _cosine(a, b):
    denominator = np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1)
    return np.clip(np.divide(np.sum(a * b, axis=-1), denominator,
                            out=np.zeros_like(denominator), where=denominator > 0), -1, 1)


def candidate_features(photons, proton, beam_energy):
    """Return finite float32 features ``(N,6,F)`` from px,py,pz,E arrays.

    Zero candidate momentum has cosine zero by convention; individual observed
    photons must have positive energy and a defined direction.
    """
    photons, proton, energy = (np.asarray(v, dtype=np.float64)
                               for v in (photons, proton, beam_energy))
    if energy.ndim != 1:
        raise ValueError('beam energy must be an aligned vector')
    n = len(energy)
    if photons.shape != (n, 4, 4) or proton.shape != (n, 4):
        raise ValueError('expected four photons and one proton per event')
    if (not all(np.isfinite(v).all() for v in (photons, proton, energy))
            or np.any(photons[..., 3] <= 0) or np.any(proton[:, 3] <= 0)
            or np.any(energy <= 0) or np.any(np.linalg.norm(photons[..., :3], axis=-1) == 0)):
        raise ValueError('kinematics must be finite with positive energies and photon directions')
    masses = pair_masses(photons)
    scores = chi2_per_pairing(masses, ETA_PI0_HYP)
    result = []
    axis = np.array([0., 0., 1.])
    for i, assignment in enumerate(pairings(ETA_PI0_HYP)):
        h1, h2 = (photons[:, j] for j in assignment.heavy)
        l1, l2 = (photons[:, j] for j in assignment.light)
        heavy, light = h1 + h2, l1 + l2
        mh, ml = masses[:, pair_slot(*assignment.heavy)], masses[:, pair_slot(*assignment.light)]
        result.append(np.column_stack((
            mh, ml,
            (mh - ETA_PI0_HYP.heavy_mass) / (CHI2_RESOLUTION * ETA_PI0_HYP.heavy_mass),
            (ml - ETA_PI0_HYP.light_mass) / (CHI2_RESOLUTION * ETA_PI0_HYP.light_mass),
            scores[:, i], heavy[:, 3], light[:, 3],
            np.abs(h1[:, 3] - h2[:, 3]) / heavy[:, 3],
            np.abs(l1[:, 3] - l2[:, 3]) / light[:, 3],
            _cosine(h1[:, :3], h2[:, :3]), _cosine(l1[:, :3], l2[:, :3]),
            _cosine(heavy[:, :3], axis), _cosine(light[:, :3], axis),
            _cosine(heavy[:, :3], light[:, :3]),
            _cosine(heavy[:, :3], proton[:, :3]), _cosine(light[:, :3], proton[:, :3]),
            energy, np.linalg.norm(proton[:, :3], axis=-1),
        )))
    return _features(np.stack(result, axis=1))


def labels_from_truth_indices(match_indices):
    """Return candidate indices, or -1 for incomplete/non-bijective matches.

    ``match_indices[event, observed_slot]`` names a truth photon: 0,1 belong
    to eta and 2,3 to pi0. This contract does not certify match quality.
    """
    indices = np.asarray(match_indices)
    if indices.ndim != 2 or indices.shape[1] != 4 or indices.dtype.kind not in 'iu':
        raise ValueError('truth matches must be an integer (N,4) array')
    valid = np.all(np.sort(indices, axis=1) == np.arange(4), axis=1)
    labels = np.full(len(indices), -1, dtype=np.int64)
    for i, assignment in enumerate(pairings(ETA_PI0_HYP)):
        heavy = indices[:, assignment.heavy]
        labels[valid & np.all(heavy < 2, axis=1)] = i
    return labels


def _features(features):
    values = np.asarray(features, dtype=np.float32)
    if values.ndim != 3 or values.shape[1:] != (6, len(FEATURE_NAMES)) or not np.isfinite(values).all():
        raise ValueError('features must be finite (N,6,F) in the declared schema')
    return values


def fit_candidate_bdt(features, correct_candidate, split, event_weight=None, *, nthread=4, seed=20261125):
    """Fit the frozen diagnostic model on split 0 only; return XGBClassifier.

    Each event contributes its supplied weight in total, divided equally among
    six candidate rows. No class rebalance, early stopping, evaluation-set fit,
    calibration, or test-driven selection is performed. The caller must audit
    source-origin membership before calling; all six candidates stay together.
    """
    from xgboost import XGBClassifier

    X = _features(features)
    labels, split = np.asarray(correct_candidate), np.asarray(split)
    n = len(X)
    if labels.shape != (n,) or labels.dtype.kind not in 'iu' or not np.isin(labels, np.arange(6)).all():
        raise ValueError('correct candidate must be an integer 0..5 for every event')
    if split.shape != (n,) or split.dtype.kind not in 'iu' or not np.isin(split, (0, 1, 2)).all():
        raise ValueError('split must be integer train=0, validation=1, test=2')
    weights = np.ones(n) if event_weight is None else np.asarray(event_weight, dtype=np.float64)
    if weights.shape != (n,) or not np.isfinite(weights).all() or np.any(weights < 0):
        raise ValueError('event weights must be aligned finite nonnegative values')
    if type(nthread) is not int or nthread < 1 or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError('threads must be positive and seed an unsigned 32-bit integer')
    # Excluding zero-weight rows also prevents their feature values influencing
    # the histogram cut sketch used by some XGBoost versions.
    train = (split == 0) & (weights > 0)
    if not np.any(train):
        raise ValueError('training requires positive event weight')
    model = XGBClassifier(n_estimators=160, max_depth=3, learning_rate=.05,
                          objective='binary:logistic', tree_method='hist',
                          device='cpu', n_jobs=nthread, random_state=seed,
                          subsample=1., colsample_bytree=1., eval_metric='logloss')
    targets = np.arange(6)[None, :] == labels[train, None]
    model.fit(X[train].reshape(-1, len(FEATURE_NAMES)), targets.ravel().astype(np.int8),
              sample_weight=np.repeat(weights[train] / 6., 6), verbose=False)
    return model


def predict_candidates(model, features):
    """Return ``(N,6)`` ranking scores, not calibrated event probabilities."""
    X = _features(features)
    if not len(X):
        return np.empty((0, 6), dtype=np.float32)
    scores = model.predict_proba(X.reshape(-1, len(FEATURE_NAMES)))[:, 1].reshape(-1, 6)
    if not np.isfinite(scores).all():
        raise ValueError('model produced nonfinite candidate scores')
    return scores
