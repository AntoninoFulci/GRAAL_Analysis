"""Small binary CPU adaptation of TabM (arXiv:2410.24210), offline PID only."""
import copy
import math

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from scripts.pid_neural_models import _features, _targets


class Adapter(nn.Module):
    """Shared matrix, with member-specific input/output scales and bias."""

    def __init__(self, inputs, outputs, members, first=False):
        super().__init__()
        self.linear = nn.Linear(inputs, outputs, bias=False)
        self.r = nn.Parameter(torch.ones(members, inputs))
        self.s = nn.Parameter(torch.ones(members, outputs))
        self.bias = nn.Parameter(torch.empty(members, outputs))
        bound = 1 / math.sqrt(inputs)
        nn.init.uniform_(self.bias, -bound, bound)
        if first:
            with torch.no_grad():
                self.r.bernoulli_().mul_(2).sub_(1)

    def forward(self, x):
        return self.linear(x * self.r) * self.s + self.bias


class Ensemble(nn.Module):
    def __init__(self, inputs, width=48, members=8):
        super().__init__()
        self.blocks = nn.Sequential(
            Adapter(inputs, width, members, first=True), nn.ReLU(), nn.Dropout(.1),
            Adapter(width, width, members), nn.ReLU(), nn.Dropout(.1))
        self.weight = nn.Parameter(torch.empty(members, width))
        self.bias = nn.Parameter(torch.zeros(members))
        nn.init.uniform_(self.weight, -1 / math.sqrt(width), 1 / math.sqrt(width))

    def forward(self, x):
        hidden = self.blocks(x[:, None, :])
        return (hidden * self.weight).sum(-1) + self.bias


class Encoder:
    """Training-only standardization or clipped piecewise linear encoding."""

    def __init__(self, x, ple):
        self.mean = x.mean(axis=0)
        self.scale = x.std(axis=0)
        self.scale[self.scale == 0] = 1.
        self.knots = None
        if ple:
            self.knots = [np.unique(np.quantile(col, np.linspace(0, 1, 13))) for col in x.T]

    def transform(self, x):
        if self.knots is None:
            values = (x - self.mean) / self.scale
        else:
            columns = []
            for col, edges in zip(x.T, self.knots, strict=True):
                if len(edges) == 1:
                    columns.append(np.zeros((len(col), 1)))
                else:
                    columns.append(np.clip((col[:, None] - edges[:-1]) / np.diff(edges), 0., 1.))
            values = np.column_stack(columns)
        return torch.as_tensor(values, dtype=torch.float32)


def probability(model, x):
    return torch.sigmoid(model(x)).mean(dim=1)


class TabMPredictor:
    def __init__(self, encoder, model, epoch):
        self.encoder = encoder
        self.model = model.eval()
        self.training_info = dict(best_epoch=epoch)

    @torch.no_grad()
    def predict_proba(self, x):
        x = _features(x, len(self.encoder.mean), allow_empty=True)
        scores = np.empty(len(x))
        for start in range(0, len(x), 2048):
            batch = self.encoder.transform(x[start:start + 2048])
            scores[start:start + len(batch)] = probability(self.model, batch).numpy()
        return np.column_stack((1 - scores, scores))


def fit_tabm(x, y, xt, yt, *, ple, seed, epochs):
    x = _features(x)
    xt = _features(xt, x.shape[1])
    y = _targets(y, np.ones(len(x)), len(x), require_both=True)[0]
    yt = _targets(yt, np.ones(len(xt)), len(xt), require_both=True)[0]
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    encoder = Encoder(x, ple)
    train, tune = map(encoder.transform, (x, xt))
    labels, targets = map(torch.from_numpy, (y, yt))
    model = Ensemble(train.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=.003, weight_decay=.0001)
    best, checkpoint = math.inf, None
    for epoch in range(1, epochs + 1):
        model.train()
        for ids in torch.randperm(len(x)).split(512):
            logits = model(train[ids])
            loss = F.binary_cross_entropy_with_logits(logits, labels[ids, None].expand_as(logits))
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            scores = torch.cat([probability(model, b) for b in tune.split(2048)])
            assigned = torch.where(targets.bool(), scores.double(), 1 - scores.double())
            value = float(-assigned.log().mean())
        if value < best:
            best = value
            checkpoint = TabMPredictor(encoder, copy.deepcopy(model), epoch)
        if checkpoint and epoch >= checkpoint.training_info['best_epoch'] + 6:
            break
    if checkpoint is None:
        raise ValueError('no finite TabM tuning loss')
    return checkpoint
