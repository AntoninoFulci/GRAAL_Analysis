"""Frozen, validation-selected Stage-2 candidate models; no operational gate."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

import numpy as np

from graal_common.physics.channels import ETA_PI0_HYP
from graal_common.physics.pairing import pairings
from bdt_training.training.stage2_diagnostic import FEATURE_NAMES, candidate_features

SEED = 20261125
FEATURE_SCHEMAS = {
    'mass2': FEATURE_NAMES[:2],
    'full18': FEATURE_NAMES,
    'geometry23': FEATURE_NAMES + ('eta_photon_costheta_min', 'eta_photon_costheta_max',
                                 'pi0_photon_costheta_min', 'pi0_photon_costheta_max', 'proton_costheta'),
}


@dataclass(frozen=True)
class ModelConfig:
    feature_set: str
    objective: str
    n_estimators: int
    max_depth: int

    def to_dict(self):
        return asdict(self)


GRID = tuple(ModelConfig(features, objective, trees, depth)
             for features in FEATURE_SCHEMAS for objective in ('classifier', 'ranker')
             for trees, depth in ((160, 2), (160, 3), (320, 3), (320, 4)))


def json_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def file_hash(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def feature_schema(feature_set):
    """Model input order, units and maintained pairing identity."""
    if feature_set not in FEATURE_SCHEMAS:
        raise ValueError('unknown feature set')
    return dict(schema_version=1, feature_set=feature_set,
                feature_names=list(FEATURE_SCHEMAS[feature_set]),
                four_vector_order=['px', 'py', 'pz', 'E'], energy_unit='GeV',
                pairing_order=[dict(heavy=list(p.heavy), light=list(p.light)) for p in pairings(ETA_PI0_HYP)],
                zero_momentum_cosine=0, score_semantics='candidate ranking; not calibrated event probability')


def build_features(photons, proton, beam_energy, feature_set):
    """Measured candidate features; invariant to photon order and lab azimuth."""
    feature_schema(feature_set)
    base = candidate_features(photons, proton, beam_energy)
    if feature_set == 'mass2':
        return base[..., :2].copy()
    if feature_set == 'full18':
        return base
    photons, proton = np.asarray(photons, dtype=float), np.asarray(proton, dtype=float)
    photon_cos = photons[..., 2] / np.linalg.norm(photons[..., :3], axis=-1)
    norm = np.linalg.norm(proton[:, :3], axis=-1)
    proton_cos = np.divide(proton[:, 2], norm, out=np.zeros_like(norm), where=norm > 0)
    extra = []
    for assignment in pairings(ETA_PI0_HYP):
        heavy, light = photon_cos[:, assignment.heavy], photon_cos[:, assignment.light]
        extra.append(np.column_stack((heavy.min(axis=1), heavy.max(axis=1),
                                      light.min(axis=1), light.max(axis=1), proton_cos)))
    return np.concatenate((base, np.stack(extra, axis=1).astype(np.float32)), axis=2)


def _features(features, config):
    if config not in GRID:
        raise ValueError('configuration is outside the frozen grid')
    X = np.asarray(features, dtype=np.float32)
    if (X.ndim != 3 or X.shape[1:] != (6, len(FEATURE_SCHEMAS[config.feature_set]))
            or not np.isfinite(X).all()):
        raise ValueError('features must be finite (N,6,F) in the declared schema')
    return X


def training_arrays(features, labels, split, config, *, qualified=None):
    """Return train-only contiguous candidate rows and equal event weights.

    Ranker weights are per group, classifier weights per candidate. Unqualified
    events and all nontraining rows are excluded before histogram construction.
    """
    X = _features(features, config)
    labels, split = np.asarray(labels), np.asarray(split)
    if labels.shape != (len(X),) or labels.dtype.kind not in 'iu':
        raise ValueError('labels must be an aligned integer vector')
    if split.shape != (len(X),) or split.dtype.kind not in 'iu' or not np.isin(split, (0, 1, 2)).all():
        raise ValueError('split must be integer train=0, validation=1, test=2')
    valid = np.ones(len(X), bool) if qualified is None else np.asarray(qualified)
    if valid.shape != (len(X),) or valid.dtype.kind != 'b':
        raise ValueError('qualified must be an aligned boolean vector')
    train = (split == 0) & valid
    if not train.any() or not np.isin(labels[train], np.arange(6)).all():
        raise ValueError('training requires qualified labels in 0..5')
    targets = (np.arange(6)[None, :] == labels[train, None]).astype(np.int8).ravel()
    n = int(train.sum())
    weights = np.ones(n) if config.objective == 'ranker' else np.full(6*n, 1/6)
    groups = np.full(n, 6, dtype=np.uint32) if config.objective == 'ranker' else None
    return X[train].reshape(6*n, -1), targets, weights, groups


def fit_model(features, labels, split, config, *, qualified=None, nthread=1):
    """Fit exactly one frozen configuration, with no held-out fit inputs."""
    from xgboost import XGBClassifier, XGBRanker
    if type(nthread) is not int or nthread < 1:
        raise ValueError('nthread must be a positive integer')
    rows, targets, weights, groups = training_arrays(features, labels, split, config, qualified=qualified)
    cls = XGBClassifier if config.objective == 'classifier' else XGBRanker
    model = cls(n_estimators=config.n_estimators, max_depth=config.max_depth,
                learning_rate=.05, objective='binary:logistic' if groups is None else 'rank:pairwise',
                tree_method='hist', device='cpu', n_jobs=nthread, random_state=SEED,
                subsample=1., colsample_bytree=1.)
    kwargs = {} if groups is None else {'group': groups}
    model.fit(rows, targets, sample_weight=weights, verbose=False, **kwargs)
    return model


def predict_scores(model, features, config):
    X = _features(features, config)
    if not len(X):
        return np.empty((0, 6), dtype=np.float32)
    rows = X.reshape(-1, X.shape[-1])
    scores = (model.predict_proba(rows)[:, 1] if config.objective == 'classifier'
              else model.predict(rows)).reshape(-1, 6)
    if not np.isfinite(scores).all():
        raise ValueError('model produced nonfinite scores')
    return scores


def selection_key(row):
    c = ModelConfig(**row['config'])
    if c not in GRID or type(row['validation_correct']) is not int or row['validation_correct'] < 0:
        raise ValueError('invalid validation result')
    return (-row['validation_correct'], c.n_estimators, c.max_depth,
            len(FEATURE_SCHEMAS[c.feature_set]), 0 if c.objective == 'classifier' else 1)


def select_validation(rows):
    if not rows:
        raise ValueError('validation results cannot be empty')
    return min(rows, key=selection_key)


def save_bundle(model, config, directory, provenance):
    """Save a freshly fitted model after checking its declared configuration.

    Training parameters must still be available; a reloaded inference model
    does not reliably retain them and is not a source for a new bundle.
    """
    _features(np.empty((0, 6, len(FEATURE_SCHEMAS[config.feature_set]))), config)
    booster = model.get_booster()
    fitted = json.loads(booster.save_config())['learner']
    tree = fitted['gradient_booster']['tree_train_param']
    params = model.get_params()
    expected_objective = 'binary:logistic' if config.objective == 'classifier' else 'rank:pairwise'
    if (fitted['objective']['name'] != expected_objective
            or booster.num_boosted_rounds() != config.n_estimators
            or int(tree['max_depth']) != config.max_depth
            or not np.isclose(float(tree['learning_rate']), .05, rtol=1e-7, atol=0)
            or params['max_depth'] != config.max_depth or params['learning_rate'] != .05
            or params['n_estimators'] != config.n_estimators
            or params['objective'] != expected_objective
            or booster.num_features() != len(FEATURE_SCHEMAS[config.feature_set])):
        raise ValueError('fitted model differs from declared frozen configuration')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    booster.set_attr(stage2_config_sha256=json_hash(config.to_dict()))
    model.save_model(directory / 'model.json')
    schema = feature_schema(config.feature_set)
    metadata = dict(bundle_schema_version=1, config=config.to_dict(), feature_schema=schema,
                    feature_schema_sha256=json_hash(schema), model_sha256=file_hash(directory/'model.json'),
                    provenance=provenance)
    (directory/'metadata.json').write_text(json.dumps(metadata, indent=2, allow_nan=False)+'\n')
    return metadata


def load_bundle(directory):
    from xgboost import Booster, XGBClassifier, XGBRanker
    directory = Path(directory)
    metadata = json.loads((directory/'metadata.json').read_text())
    config = ModelConfig(**metadata['config'])
    if metadata['bundle_schema_version'] != 1 or config not in GRID:
        raise ValueError('unsupported bundle schema or configuration')
    expected = feature_schema(config.feature_set)
    if (metadata['feature_schema'] != expected or metadata['feature_schema_sha256'] != json_hash(expected)
            or metadata['model_sha256'] != file_hash(directory/'model.json')):
        raise ValueError('bundle schema or model hash mismatch')
    booster = Booster(params={'nthread': 1})
    booster.load_model(directory/'model.json')
    actual_objective = json.loads(booster.save_config())['learner']['objective']['name']
    expected_objective = 'binary:logistic' if config.objective == 'classifier' else 'rank:pairwise'
    if (actual_objective != expected_objective
            or booster.num_boosted_rounds() != config.n_estimators
            or booster.attr('stage2_config_sha256') != json_hash(config.to_dict())):
        raise ValueError('model objective or configuration differs from metadata')
    model = XGBClassifier() if config.objective == 'classifier' else XGBRanker()
    model.load_model(directory/'model.json')
    model.set_params(n_jobs=1)
    if model.n_features_in_ != len(FEATURE_SCHEMAS[config.feature_set]):
        raise ValueError('model input width differs from feature schema')
    return model, metadata
