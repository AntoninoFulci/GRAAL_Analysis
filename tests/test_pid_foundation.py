"""Foundation boundary tests plus opt-in real, offline checkpoint inference."""
import os
from pathlib import Path

import numpy as np
import pytest

from scripts import pid_foundation as foundation


def config(path):
    return dict(checkpoint_path=str(path), checkpoint_sha256=foundation.CHECKPOINT_SHA256,
                context_limit=100, seed=20261124, device='cpu')


def sample():
    rng = np.random.default_rng(7)
    X = rng.normal(size=(24, 3)).astype(np.float32)
    return X, (X[:, 0] > 0).astype(np.int64)


@pytest.mark.parametrize('case', ['weights', 'limit', 'one_class', 'nonfinite'])
def test_rejects_invalid_context_before_loading_checkpoint(case, monkeypatch):
    def forbidden(*args):
        pytest.fail('invalid context reached checkpoint validation')
    monkeypatch.setattr(foundation, '_config', forbidden)
    X, y = sample()
    weights = np.ones(len(y))
    cfg = config('/not-read.ckpt')
    if case == 'weights': weights[0] = .5
    if case == 'limit': cfg['context_limit'] = 4
    if case == 'one_class': y[:] = 0
    if case == 'nonfinite': X[0, 0] = np.nan
    with pytest.raises(ValueError):
        foundation.fit_foundation(X, y, weights, cfg)


def test_missing_or_changed_checkpoint_fails_before_import(tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail('unverified checkpoint reached classifier import')
    monkeypatch.setattr(foundation, '_classifier', forbidden)
    X, y = sample()
    path = tmp_path / 'checkpoint.ckpt'
    with pytest.raises(FileNotFoundError):
        foundation.fit_foundation(X, y, np.ones(len(y)), config(path))
    path.write_bytes(b'wrong')
    with pytest.raises(ValueError, match='SHA-256'):
        foundation.fit_foundation(X, y, np.ones(len(y)), config(path))


def test_constructor_disables_automatic_download(monkeypatch):
    import sys
    from types import SimpleNamespace
    captured = {}
    def constructor(**kwargs):
        captured.update(kwargs)
        return object()
    monkeypatch.setattr(foundation, 'version', lambda _: foundation.TABICL_VERSION)
    monkeypatch.setitem(sys.modules, 'tabicl', SimpleNamespace(TabICLClassifier=constructor))
    foundation._classifier(config('/local/checkpoint.ckpt'))
    assert captured['allow_auto_download'] is False
    assert captured['model_path'] == '/local/checkpoint.ckpt'
    assert captured['checkpoint_version'] == foundation.CHECKPOINT_VERSION
    assert captured['n_jobs'] == 1


def test_real_checkpoint_offline_prediction_and_reload(tmp_path, monkeypatch):
    checkpoint = os.environ.get('GRAAL_TEST_TABICL_CHECKPOINT')
    if not checkpoint:
        pytest.skip('set GRAAL_TEST_TABICL_CHECKPOINT for actual offline foundation smoke')
    import socket
    def forbidden(*args, **kwargs):
        pytest.fail('offline TabICL attempted a network connection')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    X, y = sample()
    model = foundation.fit_foundation(X, y, np.ones(len(y)), config(Path(checkpoint)))
    scores = model.predict_proba(X[:6])
    assert scores.shape == (6, 2)
    assert np.allclose(scores.sum(1), 1., atol=1e-6)
    assert model.training_info['context_candidates'] == len(y)
    path = tmp_path / 'context.npz'
    model.save(path)
    with pytest.raises(FileExistsError): model.save(path)
    restored = foundation.FoundationPredictor.load(path)
    assert np.allclose(scores, restored.predict_proba(X[:6]), rtol=0, atol=1e-7)
    assert np.allclose(scores, np.vstack([restored.predict_proba(X[:3]),
                                         restored.predict_proba(X[3:6])]), rtol=0, atol=1e-6)
    with pytest.raises(ValueError, match='feature count'):
        restored.predict_proba(X[:, :2])
