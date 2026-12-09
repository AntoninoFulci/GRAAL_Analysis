"""Small offline PID neural models and an explicitly adapted T-JEPA experiment.

No file discovery or candidate access occurs here. Pretraining receives training
features only; tuning chooses supervised epochs. This is not a paper reproduction.
"""
from __future__ import annotations

import copy
import hashlib
import math
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

DEFAULTS = dict(seed=20261124, width=32, epochs=100, pretrain_epochs=50,
                batch_size=256, learning_rate=1e-3, weight_decay=1e-4,
                patience=10, device='cpu')
FAMILIES = ('mlp', 'resnet', 'transformer', 'tjepa')
EMA_MOMENTUM = .996
COLLAPSE_STD = 1e-4


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _configuration(family, config):
    _require(family in FAMILIES, 'unknown neural family')
    _require(isinstance(config, dict) and not set(config) - set(DEFAULTS), 'unknown neural configuration keys')
    result = dict(DEFAULTS, **config)
    for name in ('seed', 'width', 'epochs', 'pretrain_epochs', 'batch_size', 'patience'):
        _require(type(result[name]) is int and result[name] >= (0 if name in ('seed', 'pretrain_epochs') else 1),
                 f'invalid neural {name}')
    for name in ('learning_rate', 'weight_decay'):
        value = result[name]
        _require(type(value) in (int, float) and math.isfinite(value)
                 and value >= 0 and (name != 'learning_rate' or value > 0), f'invalid neural {name}')
    _require(family not in ('transformer', 'tjepa') or result['width'] % 4 == 0,
             'transformer width must be divisible by four attention heads')
    device = torch.device(result['device'])
    _require(device.type in ('cpu', 'cuda') and (device.type != 'cuda' or torch.cuda.is_available()),
             'neural device must be available CPU or CUDA')
    result['device'] = str(device)
    return result


def _features(values, n_features=None, *, allow_empty=False):
    values = np.asarray(values, dtype=np.float64)
    _require(values.ndim == 2 and values.shape[1] >= 2
             and (n_features is None or values.shape[1] == n_features)
             and (allow_empty or len(values) > 0), 'invalid neural feature shape or empty input')
    _require(np.isfinite(values).all(), 'neural features must be finite; no imputation is performed')
    return values


def _targets(labels, weights, size, *, require_both=False):
    labels, weights = np.asarray(labels), np.asarray(weights, dtype=np.float64)
    _require(labels.shape == weights.shape == (size,) and np.isin(labels, [0, 1]).all(),
             'neural labels must be binary with matching sample weights')
    _require(np.isfinite(weights).all() and (weights >= 0).all() and weights.sum() > 0,
             'neural sample weights must be finite, nonnegative and nonzero')
    _require(math.isfinite(float(weights.sum())), 'neural sample weight sum must be finite')
    _require(not require_both or set(labels[weights > 0].tolist()) == {0, 1},
             'neural training requires both positive-weight classes')
    return labels.astype(np.float32), weights


class _ResidualBlock(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.block = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, width * 2),
                                   nn.GELU(), nn.Dropout(.1), nn.Linear(width * 2, width))

    def forward(self, values):
        return values + self.block(values)


class _DenseClassifier(nn.Module):
    def __init__(self, n_features, width, residual=False):
        super().__init__()
        self.encoder = (nn.Sequential(nn.Linear(n_features, width), nn.GELU(),
                                     _ResidualBlock(width), _ResidualBlock(width), nn.LayerNorm(width))
                        if residual else nn.Sequential(nn.Linear(n_features, width), nn.GELU(),
                                                       nn.Linear(width, width), nn.GELU()))
        self.head = nn.Linear(width, 1)

    def forward(self, values):
        return self.head(self.encoder(values)).squeeze(-1)


class _FeatureEncoder(nn.Module):
    """Feature-specific affine scalar embeddings with an explicit REG token."""
    def __init__(self, n_features, width):
        super().__init__()
        self.feature_weight = nn.Parameter(torch.empty(n_features, width))
        self.feature_bias = nn.Parameter(torch.empty(n_features, width))
        self.reg_token = nn.Parameter(torch.empty(1, 1, width))
        nn.init.normal_(self.feature_weight, std=.02)
        nn.init.normal_(self.feature_bias, std=.02)
        nn.init.normal_(self.reg_token, std=.02)
        layer = nn.TransformerEncoderLayer(width, 4, dim_feedforward=width * 2,
                                           dropout=.1, activation='gelu', batch_first=True, norm_first=True)
        self.transformer = nn.TransformerEncoder(layer, 2, norm=nn.LayerNorm(width),
                                                 enable_nested_tensor=False)

    def forward(self, values, feature_indices=None):
        if feature_indices is None:
            feature_indices = torch.arange(values.shape[1], device=values.device)
        feature_indices = feature_indices.to(values.device)
        # Index before embedding: target values cannot enter the student context.
        selected = values[:, feature_indices]
        tokens = selected.unsqueeze(-1) * self.feature_weight[feature_indices] + self.feature_bias[feature_indices]
        reg = self.reg_token.expand(len(values), -1, -1)
        return self.transformer(torch.cat((reg, tokens), dim=1))


class _TransformerClassifier(nn.Module):
    def __init__(self, n_features, width):
        super().__init__()
        self.encoder = _FeatureEncoder(n_features, width)
        self.head = nn.Linear(width, 1)

    def forward(self, values):
        return self.head(self.encoder(values)[:, 0]).squeeze(-1)


class _TargetPredictor(nn.Module):
    def __init__(self, n_features, width):
        super().__init__()
        self.position = nn.Embedding(n_features, width)
        self.mask_token = nn.Parameter(torch.zeros(1, width))
        self.network = nn.Sequential(nn.Linear(width * 2, width * 2), nn.GELU(), nn.Linear(width * 2, width))

    def forward(self, context_reg, target_indices):
        target_tokens = self.position(target_indices) + self.mask_token
        contexts = context_reg[:, None, :].expand(-1, len(target_indices), -1)
        targets = target_tokens[None, :, :].expand(len(context_reg), -1, -1)
        return self.network(torch.cat((contexts, targets), dim=-1))


def _build_model(family, n_features, width):
    if family in ('transformer', 'tjepa'):
        return _TransformerClassifier(n_features, width)
    return _DenseClassifier(n_features, width, residual=family == 'resnet')


def sample_feature_masks(n_features, generator):
    """One shared feature partition per minibatch; both parts are nonempty."""
    _require(n_features >= 2, 'T-JEPA needs at least two features')
    order = torch.randperm(n_features, generator=generator)
    size = int(torch.randint(1, n_features, (1,), generator=generator).item())
    return order[:size].sort().values, order[size:].sort().values


def _make_teacher(student):
    return copy.deepcopy(student).requires_grad_(False).eval()


@torch.no_grad()
def _ema_update(teacher, student, momentum):
    for target, source in zip(teacher.parameters(), student.parameters()):
        target.mul_(momentum).add_(source, alpha=1. - momentum)
    for target, source in zip(teacher.buffers(), student.buffers()):
        target.copy_(source)


def _state_hash(state):
    digest = hashlib.sha256()
    for name, tensor in sorted(state.items()):
        digest.update(name.encode())
        digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def _weighted(values, weights):
    return (values * weights).sum() / weights.sum()


def _batches(size, batch_size, generator):
    order = torch.randperm(size, generator=generator)
    return order.split(batch_size)


@torch.no_grad()
def _representation_std(encoder, values, batch_size):
    was_training = encoder.training
    encoder.eval()
    tokens = torch.cat([encoder(batch)[:, 1:].cpu() for batch in values.split(batch_size)])
    encoder.train(was_training)
    # Across-row variation per feature, so distinct feature positions alone cannot
    # conceal a representation that is constant across training examples.
    return float(tokens.std(dim=0, unbiased=False).mean().item())


def _pretrain(model, values, weights, config):
    info = dict(kind='adapted_tjepa_not_paper_reproduction', epochs=config['pretrain_epochs'],
                input_scope='selected_training_features_only', mask_policy='disjoint_nonempty_partition_per_minibatch',
                teacher_context='full_row_with_REG', target_normalization='layer_norm_per_target_token',
                downstream_deviation='retain_REG_pooled_supervised_head_instead_of_reference_REG_discard',
                ema_momentum=EMA_MOMENTUM, ema_updates=0, teacher_gradients_observed=False,
                collapse_std_threshold=COLLAPSE_STD, history=[])
    if not config['pretrain_epochs']:
        return info
    devices = [values.device.index] if values.device.type == 'cuda' else []
    with torch.random.fork_rng(devices=devices):
        torch.manual_seed(config['seed'] + 1000003)
        generator = torch.Generator().manual_seed(config['seed'] + 1000003)
        teacher = _make_teacher(model.encoder)
        predictor = _TargetPredictor(values.shape[1], config['width']).to(values.device)
        optimizer = torch.optim.AdamW([*model.encoder.parameters(), *predictor.parameters()],
                                       lr=config['learning_rate'], weight_decay=config['weight_decay'])
        for epoch in range(1, config['pretrain_epochs'] + 1):
            model.encoder.train()
            total, weight_sum = 0., 0.
            for indices in _batches(len(values), config['batch_size'], generator):
                indices = indices.to(values.device)
                if weights[indices].sum() == 0:
                    continue
                context, target = sample_feature_masks(values.shape[1], generator)
                context, target = context.to(values.device), target.to(values.device)
                optimizer.zero_grad(set_to_none=True)
                context_reg = model.encoder(values[indices], context)[:, 0]
                with torch.no_grad():
                    target_tokens = teacher(values[indices])[:, target + 1]
                    target_tokens = F.layer_norm(target_tokens, (config['width'],))
                predicted = predictor(context_reg, target)
                row_loss = (predicted - target_tokens).square().mean(dim=(1, 2))
                loss = _weighted(row_loss, weights[indices])
                _require(bool(torch.isfinite(loss)), 'nonfinite T-JEPA latent loss')
                loss.backward()
                optimizer.step()
                _ema_update(teacher, model.encoder, EMA_MOMENTUM)
                info['ema_updates'] += 1
                info['teacher_gradients_observed'] |= any(parameter.grad is not None for parameter in teacher.parameters())
                weight = float(weights[indices].sum().item())
                total += float(loss.detach().item()) * weight
                weight_sum += weight
            student_std = _representation_std(model.encoder, values, config['batch_size'])
            teacher_std = _representation_std(teacher, values, config['batch_size'])
            info['history'].append(dict(epoch=epoch, weighted_latent_loss=total / weight_sum,
                                        student_representation_std=student_std, teacher_representation_std=teacher_std,
                                        collapse_detected=min(student_std, teacher_std) < COLLAPSE_STD))
    return info


@torch.no_grad()
def _logloss(model, values, labels, weights, batch_size):
    model.eval()
    total, weight_sum = 0., 0.
    for first in range(0, len(values), batch_size):
        selected = slice(first, first + batch_size)
        losses = F.binary_cross_entropy_with_logits(model(values[selected]), labels[selected], reduction='none')
        total += float((losses.double() * weights[selected].double()).sum().item())
        weight_sum += float(weights[selected].double().sum().item())
    loss = total / weight_sum
    _require(math.isfinite(loss), 'nonfinite supervised neural logloss')
    return loss


class NeuralPredictor:
    """Owned train-only scaler and network; one safe weights-only checkpoint."""
    def __init__(self, family, model, mean, scale, config, training_info):
        self.family, self.model = family, model.eval()
        self.mean, self.scale = np.asarray(mean, dtype=np.float64), np.asarray(scale, dtype=np.float64)
        self.config, self.training_info = dict(config), training_info

    def predict_proba(self, values):
        values = _features(values, len(self.mean), allow_empty=True)
        if not len(values):
            return np.empty((0, 2), dtype=np.float64)
        device = next(self.model.parameters()).device
        result = []
        self.model.eval()
        with torch.no_grad():
            for first in range(0, len(values), self.config['batch_size']):
                batch = (values[first:first + self.config['batch_size']] - self.mean) / self.scale
                logits = self.model(torch.as_tensor(batch, dtype=torch.float32, device=device))
                result.append(logits.sigmoid().cpu().numpy().astype(np.float64))
        scores = np.concatenate(result)
        _require(np.isfinite(scores).all() and ((scores >= 0) & (scores <= 1)).all(),
                 'neural model produced nonfinite or invalid probabilities')
        return np.column_stack((1. - scores, scores))

    def save(self, path):
        payload = dict(schema=1, family=self.family, n_features=len(self.mean), config=self.config,
                       mean=torch.tensor(self.mean, dtype=torch.float64),
                       scale=torch.tensor(self.scale, dtype=torch.float64),
                       state_dict={name: value.detach().cpu() for name, value in self.model.state_dict().items()},
                       training_info=self.training_info)
        with Path(path).open('xb') as stream:
            torch.save(payload, stream)

    @classmethod
    def load(cls, path):
        payload = torch.load(Path(path), weights_only=True, map_location='cpu')
        _require(isinstance(payload, dict) and payload.get('schema') == 1, 'unsupported neural checkpoint schema')
        family = payload['family']
        config = _configuration(family, dict(payload['config'], device='cpu'))
        mean, scale = payload['mean'].numpy(), payload['scale'].numpy()
        _require(mean.shape == scale.shape == (payload['n_features'],)
                 and len(mean) >= 2 and np.isfinite(mean).all() and np.isfinite(scale).all()
                 and (scale > 0).all(), 'invalid checkpoint scaler')
        with torch.random.fork_rng(devices=[]):
            model = _build_model(family, len(mean), config['width'])
        model.load_state_dict(payload['state_dict'], strict=True)
        _require(all(torch.isfinite(value).all() for value in model.state_dict().values()),
                 'nonfinite neural checkpoint state')
        return cls(family, model, mean, scale, config, payload['training_info'])


def fit_neural(family, X, y, sample_weight, X_tune, y_tune, tune_weight, config):
    """Fit only X; choose the earliest best epoch using weighted tuning logloss."""
    config = _configuration(family, config)
    values = _features(X)
    tuning = _features(X_tune, values.shape[1])
    labels, weights = _targets(y, sample_weight, len(values), require_both=True)
    tune_labels, tune_weights = _targets(y_tune, tune_weight, len(tuning))
    mean = np.average(values, axis=0, weights=weights)
    variance = np.average((values - mean)**2, axis=0, weights=weights)
    scale = np.sqrt(variance)
    scale[scale == 0] = 1.
    _require(np.isfinite(mean).all() and np.isfinite(scale).all(), 'nonfinite train-only scaler')
    device = torch.device(config['device'])
    devices = [device.index if device.index is not None else torch.cuda.current_device()] if device.type == 'cuda' else []
    previous_threads = torch.get_num_threads()
    try:
        if device.type == 'cpu':
            torch.set_num_threads(1)
        with torch.random.fork_rng(devices=devices):
            torch.manual_seed(config['seed'])
            model = _build_model(family, values.shape[1], config['width']).to(device)
            initial_hash = _state_hash(model.state_dict())
            tensor = lambda data: torch.as_tensor(data, dtype=torch.float32, device=device)
            train_x, tune_x = tensor((values - mean) / scale), tensor((tuning - mean) / scale)
            train_y, train_w, tune_y, tune_w = map(tensor, (labels, weights, tune_labels, tune_weights))
            info = dict(family=family, architecture='feature_token_transformer_REG_2layers_4heads_dropout0.1'
                        if family in ('transformer', 'tjepa') else 'residual_mlp_2blocks' if family == 'resnet' else 'mlp_2hidden_layers',
                        config=dict(config), initial_state_sha256=initial_hash, torch_version=str(torch.__version__),
                        scaler=dict(fitted_on='selected_training_only', weighting='sample_weight',
                                    mean=mean.tolist(), scale=scale.tolist(), variance=variance.tolist()),
                        training_rows=len(values), tuning_rows=len(tuning), supervised_history=[],
                        selection='earliest_minimum_weighted_tuning_BCEWithLogits',
                        determinism='seeded_CPU_validated_CUDA_numerical_parity_not_asserted')
            info['pretraining'] = (_pretrain(model, train_x, train_w, config) if family == 'tjepa' else
                                    dict(kind='none', epochs=0, history=[]))
            # Identical supervised RNG/minibatch/dropout stream for scratch and JEPA,
            # independent of predictor initialization and pretraining duration.
            torch.manual_seed(config['seed'] + 2000003)
            generator = torch.Generator().manual_seed(config['seed'] + 2000003)
            optimizer = torch.optim.AdamW(model.parameters(), lr=config['learning_rate'],
                                           weight_decay=config['weight_decay'])
            best_loss, best_epoch, best_state, stale = math.inf, 0, None, 0
            for epoch in range(1, config['epochs'] + 1):
                model.train()
                for indices in _batches(len(train_x), config['batch_size'], generator):
                    indices = indices.to(device)
                    if train_w[indices].sum() == 0:
                        continue
                    optimizer.zero_grad(set_to_none=True)
                    losses = F.binary_cross_entropy_with_logits(model(train_x[indices]), train_y[indices], reduction='none')
                    loss = _weighted(losses, train_w[indices])
                    _require(bool(torch.isfinite(loss)), 'nonfinite supervised neural loss')
                    loss.backward()
                    optimizer.step()
                tuning_loss = _logloss(model, tune_x, tune_y, tune_w, config['batch_size'])
                info['supervised_history'].append(dict(epoch=epoch, tuning_log_loss=tuning_loss,
                                                       training_log_loss=_logloss(model, train_x, train_y, train_w, config['batch_size'])))
                if tuning_loss < best_loss:
                    best_loss, best_epoch, stale = tuning_loss, epoch, 0
                    best_state = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
                else:
                    stale += 1
                if stale >= config['patience']:
                    break
            model.load_state_dict(best_state)
            info.update(best_epoch=best_epoch, best_tuning_log_loss=best_loss,
                        epochs_trained=len(info['supervised_history']))
            return NeuralPredictor(family, model, mean, scale, config, info)
    finally:
        if device.type == 'cpu':
            torch.set_num_threads(previous_threads)
