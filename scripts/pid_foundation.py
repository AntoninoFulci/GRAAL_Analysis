"""Offline TabICLv2 context adapter for the declared initial-PID benchmark.

TabICL does not fit network weights or accept sample weights. Callers must supply
the same event-balanced, unit-weight context used by the other model families.
"""
from __future__ import annotations

import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import time

import numpy as np

TABICL_VERSION = '2.2.0'
CHECKPOINT_VERSION = 'tabicl-classifier-v2-20260212.ckpt'
CHECKPOINT_SHA256 = 'bdc7dbd5e4ff21f8f0456fcf90c6b7cdf72dbea960f2d05b19bec19f9b3d4ed0'


def _digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _config(config):
    required = {'checkpoint_path', 'checkpoint_sha256', 'context_limit', 'seed', 'device'}
    if set(config) != required:
        raise ValueError(f'TabICL config requires exactly {sorted(required)}')
    result = dict(config)
    result['checkpoint_path'] = str(Path(result['checkpoint_path']).resolve(strict=True))
    if result['checkpoint_sha256'] != CHECKPOINT_SHA256:
        raise ValueError('unsupported TabICLv2 checkpoint identity')
    if _digest(result['checkpoint_path']) != CHECKPOINT_SHA256:
        raise ValueError('TabICLv2 checkpoint SHA-256 mismatch')
    if type(result['context_limit']) is not int or result['context_limit'] <= 0:
        raise ValueError('context_limit must be a positive integer; no implicit truncation')
    if type(result['seed']) is not int or not 0 <= result['seed'] < 2**32:
        raise ValueError('seed must be an unsigned 32-bit integer')
    if result['device'] not in ('cpu', 'cuda'):
        raise ValueError('TabICL device must be explicitly cpu or cuda')
    return result


def _features(X, *, width=None):
    X = np.asarray(X, dtype=np.float32)
    if X.ndim != 2 or X.shape[1] not in (2, 3) or not np.isfinite(X).all():
        raise ValueError('PID features must be a finite matrix with two or three columns')
    if width is not None and X.shape[1] != width:
        raise ValueError('PID feature count differs from fitted context')
    return np.ascontiguousarray(X)


def _classifier(config):
    if version('tabicl') != TABICL_VERSION:
        raise RuntimeError(f'requires tabicl=={TABICL_VERSION}')
    from tabicl import TabICLClassifier
    return TabICLClassifier(
        model_path=config['checkpoint_path'], allow_auto_download=False,
        checkpoint_version=CHECKPOINT_VERSION, device=config['device'],
        n_estimators=4, batch_size=1, n_jobs=1, random_state=config['seed'],
        use_amp=False, use_fa3=False, offload_mode='cpu', verbose=False,
    )


class FoundationPredictor:
    """Persist context as numeric arrays; load never unpickles a fitted estimator."""

    def __init__(self, estimator, X, y, config, elapsed):
        self.estimator = estimator
        self.X = X.copy()
        self.y = y.copy()
        self.config = dict(config)
        self.training_info = dict(
            family='tabicl', method='frozen_weight_in_context_learning',
            training_weights='unit_event_balanced_context', context_candidates=len(y),
            features=X.shape[1], context_limit=config['context_limit'],
            context_sha256=hashlib.sha256(X.tobytes() + y.tobytes()).hexdigest(),
            checkpoint_version=CHECKPOINT_VERSION, checkpoint_sha256=CHECKPOINT_SHA256,
            package_version=TABICL_VERSION, n_estimators=4, seed=config['seed'],
            device=config['device'], context_setup_seconds=elapsed,
            native_status='offline_not_native_ready',
        )

    def predict_proba(self, X):
        X = _features(X, width=self.X.shape[1])
        if not len(X):
            return np.empty((0, 2), dtype=np.float64)
        scores = np.asarray(self.estimator.predict_proba(X), dtype=np.float64)
        if (scores.shape != (len(X), 2) or not np.isfinite(scores).all()
                or (scores < 0).any() or (scores > 1).any()
                or not np.allclose(scores.sum(axis=1), 1., rtol=0, atol=1e-6)):
            raise ValueError('invalid TabICL binary probabilities')
        return scores

    def save(self, path):
        if _digest(self.config['checkpoint_path']) != CHECKPOINT_SHA256:
            raise ValueError('TabICLv2 checkpoint changed before publication')
        metadata = dict(schema=1, family='tabicl', config=self.config,
                        training_info=self.training_info)
        with Path(path).open('xb') as stream:
            np.savez_compressed(stream, X=self.X, y=self.y,
                                metadata=np.array(json.dumps(metadata, sort_keys=True, allow_nan=False)))

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as payload:
            if set(payload.files) != {'X', 'y', 'metadata'}:
                raise ValueError('invalid TabICL context artifact fields')
            metadata = json.loads(str(payload['metadata'].item()))
            X, y = payload['X'].copy(), payload['y'].copy()
        if metadata.get('schema') != 1 or metadata.get('family') != 'tabicl':
            raise ValueError('unsupported TabICL context artifact')
        # fit here rehydrates the fixed context, not network-weight training.
        result = fit_foundation(X, y, np.ones(len(y)), metadata['config'])
        current = dict(result.training_info)
        current['context_setup_seconds'] = metadata['training_info']['context_setup_seconds']
        if current != metadata['training_info']:
            raise ValueError('TabICL context artifact metadata mismatch')
        result.training_info = current
        return result


def fit_foundation(X, y, sample_weight, config):
    """Set up all declared context rows; never sample or download implicitly."""
    X = _features(X)
    y = np.asarray(y)
    weights = np.asarray(sample_weight, dtype=np.float64)
    if (y.shape != (len(X),) or len(X) == 0 or not np.isin(y, [0, 1]).all()
            or set(y.tolist()) != {0, 1}):
        raise ValueError('TabICL context requires both binary classes and matching nonempty rows')
    if weights.shape != y.shape or not np.array_equal(weights, np.ones(len(y))):
        raise ValueError('TabICL requires unit weights from the common event-balanced cohort')
    if type(config.get('context_limit')) is not int or len(X) > config['context_limit']:
        raise ValueError('TabICL context_limit exceeded or invalid; no implicit truncation')
    config = _config(config)
    y = np.asarray(y, dtype=np.int64)
    start = time.monotonic()
    estimator = _classifier(config)
    estimator.fit(X, y)
    if list(estimator.classes_) != [0, 1]:
        raise ValueError('TabICL class order differs from pion=0, proton=1')
    if _digest(config['checkpoint_path']) != CHECKPOINT_SHA256:
        raise ValueError('TabICLv2 checkpoint changed during context setup')
    return FoundationPredictor(estimator, X, y, config, time.monotonic() - start)
