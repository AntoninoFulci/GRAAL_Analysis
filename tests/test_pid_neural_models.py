"""Actual-torch synthetic PID architecture and representation-learning contracts."""
import json

import numpy as np
import pytest

torch = pytest.importorskip('torch', reason='install pid-neural extra')

from scripts.pid_neural_models import (NeuralPredictor, _build_model, _ema_update,
                                       _make_teacher, fit_neural, sample_feature_masks)


def arrays(n_features=3):
    generator = np.random.default_rng(9)
    x = generator.normal(size=(24, n_features)).astype(np.float32)
    labels = (x[:, 0] + .2 * x[:, 1] > 0).astype(np.int64)
    return x, labels, np.linspace(.5, 1.5, len(x))


def config(**updates):
    return dict(seed=19, width=8, epochs=3, pretrain_epochs=2, batch_size=8,
                learning_rate=.01, patience=2, **updates)


@pytest.mark.parametrize('family', ['mlp', 'resnet', 'transformer', 'tjepa'])
@pytest.mark.parametrize('n_features', [2, 3])
def test_actual_training_complete_probabilities_and_safe_reload(tmp_path, family, n_features):
    x, labels, weights = arrays(n_features)
    predictor = fit_neural(family, x, labels, weights, x[:8], labels[:8], weights[:8], config())
    scores = predictor.predict_proba(x)
    assert scores.shape == (len(x), 2)
    assert np.isfinite(scores).all()
    assert np.allclose(scores.sum(axis=1), 1.)
    assert 1 <= predictor.training_info['best_epoch'] <= 3
    assert predictor.training_info['best_tuning_log_loss'] == min(
        row['tuning_log_loss'] for row in predictor.training_info['supervised_history'])
    json.dumps(predictor.training_info, allow_nan=False)
    path = tmp_path / 'model.pt'
    predictor.save(path)
    with pytest.raises(FileExistsError):
        predictor.save(path)
    payload = torch.load(path, weights_only=True, map_location='cpu')
    assert isinstance(payload['state_dict'], dict)
    reloaded = NeuralPredictor.load(path)
    assert np.array_equal(scores, reloaded.predict_proba(x))
    assert reloaded.training_info == predictor.training_info
    assert reloaded.predict_proba(np.empty((0, n_features))).shape == (0, 2)
    with pytest.raises(ValueError, match='finite'):
        reloaded.predict_proba(np.full((1, n_features), np.nan))


def test_scaler_fits_weighted_training_only_without_tuning_leakage():
    x, labels, weights = arrays()
    predictor = fit_neural('mlp', x, labels, weights, x[:8] + 10000, labels[:8], weights[:8], config())
    expected_mean = np.average(x.astype(np.float64), axis=0, weights=weights)
    expected_variance = np.average((x - expected_mean)**2, axis=0, weights=weights)
    assert np.allclose(predictor.mean, expected_mean)
    assert np.allclose(predictor.scale, np.sqrt(expected_variance))


def test_cpu_training_determinism_and_caller_rng_preserved():
    x, labels, weights = arrays()
    torch.manual_seed(551)
    before = torch.get_rng_state().clone()
    first = fit_neural('tjepa', x, labels, weights, x[:8], labels[:8], weights[:8], config())
    assert torch.equal(before, torch.get_rng_state())
    second = fit_neural('tjepa', x, labels, weights, x[:8], labels[:8], weights[:8], config())
    assert first.training_info == second.training_info
    assert np.array_equal(first.predict_proba(x), second.predict_proba(x))


def test_feature_masks_are_disjoint_nonempty_and_hide_target_values():
    generator = torch.Generator().manual_seed(5)
    model = _build_model('transformer', 3, 8).eval()
    x = torch.randn(4, 3)
    for _ in range(20):
        context, target = sample_feature_masks(3, generator)
        assert len(context) and len(target)
        assert not set(context.tolist()) & set(target.tolist())
        assert sorted(context.tolist() + target.tolist()) == [0, 1, 2]
        changed = x.clone()
        changed[:, target] += 100
        assert torch.equal(model.encoder(x, context), model.encoder(changed, context))


def test_teacher_ema_is_no_gradient_and_uses_expected_momentum():
    student = _build_model('transformer', 2, 8).encoder
    teacher = _make_teacher(student)
    assert not teacher.training
    assert all(not parameter.requires_grad for parameter in teacher.parameters())
    with torch.no_grad():
        for parameter in student.parameters():
            parameter.add_(1.)
    old = {name: value.clone() for name, value in teacher.state_dict().items()}
    _ema_update(teacher, student, .75)
    for name, value in teacher.state_dict().items():
        assert torch.allclose(value, .75 * old[name] + .25 * student.state_dict()[name])
    assert all(parameter.grad is None for parameter in teacher.parameters())


def test_pretraining_ablation_retains_identical_initialization_and_supervised_schedule():
    x, labels, weights = arrays()
    controls = config()
    controls['pretrain_epochs'] = 0
    scratch = fit_neural('transformer', x, labels, weights, x[:8], labels[:8], weights[:8], controls)
    ablated = fit_neural('tjepa', x, labels, weights, x[:8], labels[:8], weights[:8], controls)
    assert scratch.training_info['initial_state_sha256'] == ablated.training_info['initial_state_sha256']
    assert scratch.training_info['supervised_history'] == ablated.training_info['supervised_history']
    assert np.array_equal(scratch.predict_proba(x), ablated.predict_proba(x))
    pretrained = fit_neural('tjepa', x, labels, weights, x[:8], labels[:8], weights[:8], config())
    info = pretrained.training_info['pretraining']
    assert pretrained.training_info['initial_state_sha256'] == scratch.training_info['initial_state_sha256']
    assert info['ema_updates'] > 0
    assert info['teacher_gradients_observed'] is False
    assert info['target_normalization'] == 'layer_norm_per_target_token'
    assert len(info['history']) == 2
    assert all('teacher_representation_std' in row and 'collapse_detected' in row for row in info['history'])
    relabeled = fit_neural('tjepa', x, 1 - labels, weights, x[:8], 1 - labels[:8], weights[:8], config())
    assert relabeled.training_info['pretraining'] == info  # Labels never enter pretraining.


@pytest.mark.parametrize('defect', ['single_class', 'nan', 'negative_weight', 'zero_weight', 'wrong_shape'])
def test_invalid_training_contract_is_rejected(defect):
    x, labels, weights = arrays()
    if defect == 'single_class':
        labels[:] = 0
    elif defect == 'nan':
        x[0, 0] = np.nan
    elif defect == 'negative_weight':
        weights[0] = -1
    elif defect == 'zero_weight':
        weights[:] = 0
    else:
        x = x[:, 0]
    with pytest.raises(ValueError):
        fit_neural('mlp', x, labels, weights, arrays()[0][:8], arrays()[1][:8], arrays()[2][:8], config())
