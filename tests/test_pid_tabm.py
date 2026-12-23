"""Small checks for shared weights, frozen bin edges and replay on CPU."""
import numpy as np
import pytest

torch = pytest.importorskip('torch')

from scripts.benchmark_pid_extended import _load_model, _save_model
from scripts.pid_tabm import Adapter, Encoder, fit_tabm, probability


def test_separate_member_scales_and_mean_probability():
    layer = Adapter(2, 1, 2)
    with torch.no_grad():
        layer.linear.weight.fill_(1)
        layer.bias.zero_()
        layer.r[1, 1] = -1
        layer.s[1] = 2.
    x = torch.tensor([[2., 3.]])
    logits = layer(x[:, None, :]).squeeze(-1)
    torch.testing.assert_close(logits, torch.tensor([[5., -2.]]))
    torch.testing.assert_close(probability(lambda x: logits, x), logits.sigmoid().mean(1))
    assert not torch.allclose(probability(lambda x: logits, x), logits.mean(1).sigmoid())


def test_ple_constant_binary_and_out_of_sample():
    x = np.column_stack((np.ones(13), np.arange(13) > 5, np.arange(13)))
    encoder = Encoder(x, True)
    encoded = encoder.transform(np.array([[200, 1, 1000], [1, 0, -1.]]))
    assert encoded.shape == (2, 14)
    assert encoded[0].sum() == 13 and encoded[1].sum() == 0
    assert len(encoder.knots[2]) == 13


@pytest.mark.parametrize('ple', [True, False])
def test_fit_replay(tmp_path, ple):
    x = np.random.default_rng(42).normal(size=(200, 5))
    y = (x[:, 0] > 0).astype(int)

    def fitted():
        return fit_tabm(x[:150], y[:150], x[150:], y[150:], ple=ple, seed=3, epochs=3)

    a = fitted()
    pred = a.predict_proba(x)
    np.testing.assert_array_equal(pred, fitted().predict_proba(x))
    np.testing.assert_allclose(pred.sum(1), 1)
    assert a.predict_proba(x[:0]).shape == (0, 2)
    assert 1 <= a.training_info['best_epoch'] <= 3
    path = tmp_path / 'model.joblib'
    _save_model(a, 'tabm', path)
    np.testing.assert_array_equal(pred, _load_model('tabm', path).predict_proba(x))
    with pytest.raises(ValueError):
        a.predict_proba(x[:, :-1])
    with pytest.raises(ValueError):
        a.predict_proba(x * np.nan)
