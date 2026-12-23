"""Offline recoil diagnostics. Track roles and track/event pairing have distinct targets."""
from __future__ import annotations

import numpy as np

from graal_common.physics.channels import M_DEUTERON, M_PROTON
from scripts.benchmark_pid_raw import SEED, classify
from scripts.pid_recoil_events import ALIGNMENT, FEATURES

# Tof_trf already includes the cosine correction for forward codes 6 and 7.
FLIGHT_NS = 3.0153 / .299792458
TRACK = {
    'time': ('tof',),
    'standard': FEATURES[:2],
    'wall': FEATURES[:7],
    'presence': FEATURES[:8],
    'extended': FEATURES,
}
_TIMING = ('eg', 'tof', 'y', 'q', 'mass', 'physical', 'dt_p', 'dt_d')
EVENT = {
    'photons': ('eg', 'y', 'q', 'rp', 'rd'),  # identical in each pair
    'beam': ('eg', 'tof'),
    'scalar': ('eg', 'tof', 'y'),
    'recoil': ('eg', 'tof', 'y', 'q'),
    'timing': _TIMING,
    'energy': (*_TIMING, 'rp', 'rd'),
    'extended': (*_TIMING, 'rp', 'rd', *(k for k in FEATURES if k != 'tof')),
}
GROUPS = {'track': TRACK, 'event': EVENT}


def weak_roles(a):
    """Energy closure under alternative masses. No forward timing or PID cut here."""
    selected = a['eta_pi0'] & (a['angle'] < ALIGNMENT)
    rp, rd = abs(a['rp']), abs(a['rd'])
    tag = np.full(len(selected), -1, dtype=np.int8)
    tag[selected & (rp < .035) & (rd > .080)] = 0
    tag[selected & (rd < .035) & (rp > .080)] = 1
    return tag


def mixing(a, *, strict=False, seed=SEED):
    """Within-stratum random cycles. Each track occurs once per class or not at all."""
    keys = [a['run'], np.floor(a['eg'] * 10)]
    if strict:
        keys.extend([np.floor(np.rad2deg(a['theta']) / 5), a['X'][:, 6], a['X'][:, 7]])
    # Randomize order within each stratum before rotating by one position.
    rng = np.random.default_rng(seed)
    order = np.lexsort((rng.random(len(a['run'])), *keys))
    if not len(order):
        return order, order.copy()
    boundary = np.zeros(len(order), bool)
    boundary[0] = True
    for field in keys:
        boundary[1:] |= np.diff(field[order]) != 0
    starts = np.flatnonzero(boundary)
    donor = np.roll(order, -1)
    donor[np.r_[starts[1:] - 1, len(order) - 1]] = order[starts]
    keep = order != donor
    return order[keep], donor[keep]


def reconstructed_mass(q, tof):
    """Natural units. Undefined for non-physical speeds, never replace by a baryon."""
    q, tof = np.asarray(q, float), np.asarray(tof, float)
    if (q.ndim != 1 or q.shape != tof.shape or not np.isfinite(q).all() or np.any(q < 0)
            or not np.isfinite(tof).all() or np.any(tof <= 0)):
        raise ValueError('bad recoil or flight time')
    return q * np.sqrt(np.where(tof > FLIGHT_NS, (tof / FLIGHT_NS)**2 - 1., np.nan))


def matrix(a, task, variant, rows, tracks=None):
    """For mixed pairs, all readout columns come from the donor, angles stay hidden."""
    names = GROUPS[task][variant]
    if tracks is not None and task != 'event':
        raise ValueError('only the pairing diagnostic accepts mixed tracks')
    x = a['X'][rows if tracks is None else tracks]
    values = dict(zip(FEATURES, x.T, strict=True))
    if task == 'event':
        values.update({k: a[k][rows] for k in ('eg', 'y', 'q', 'rp', 'rd')})
        if 'mass' in names:
            q, tof = values['q'], values['tof']
            mass = reconstructed_mass(q, tof)
            # Zero and an explicit flag encode invalid beta, for scoring only.
            values.update(physical=np.isfinite(mass), mass=np.nan_to_num(mass, nan=0.))
            for k, m in [('dt_p', M_PROTON), ('dt_d', M_DEUTERON)]:
                values[k] = tof - FLIGHT_NS * np.hypot(q, m) / q
    result = np.column_stack([values[k] for k in names])
    if not np.isfinite(result).all():
        raise ValueError('nonfinite training inputs')
    return result


def examples(a, task, variant, *, limit=None, strict=False):
    """Labels, features and corresponding photon-row indices, split by run upstream."""
    if task == 'track':
        roles = weak_roles(a)
        rows = np.flatnonzero(roles >= 0)
        return matrix(a, task, variant, rows), roles[rows], rows
    anchor, donor = mixing(a, strict=strict)
    if limit is not None and len(anchor) > limit:
        # Keep identical track and photon marginals even after subsampling.
        # Select whole cycles by stratum, never truncate a cycle.
        groups, inverse, sizes = np.unique(
            np.column_stack((a['run'][anchor], np.floor(a['eg'][anchor] * 10))),
            axis=0, return_inverse=True, return_counts=True)
        order = np.random.default_rng(SEED).permutation(len(groups))
        keep = np.isin(inverse.reshape(-1), order[np.cumsum(sizes[order]) <= limit])
        anchor, donor = anchor[keep], donor[keep]
    rows = np.tile(anchor, 2)
    y = np.repeat([1, 0], len(anchor))
    return matrix(a, task, variant, rows, np.r_[anchor, donor]), y, rows


def event_cut(tag, score, auc):
    """Highest inclusive threshold keeping at least 90% of both weak roles."""
    if (len(tag) != len(score) or not np.isfinite(score).all()
            or np.any((score < 0) | (score > 1))):
        raise ValueError('invalid calibration')
    if auc is None or not np.isfinite(auc) or auc <= .5:
        return None
    samples = [np.sort(score[tag == k]) for k in (0, 1)]
    if min(map(len, samples)) < 20:
        return None
    return float(min(group[len(group) // 10] for group in samples))


def proposals(a, track, event, thresholds, cutoff):
    """Diagnostic flags. Neither score is an unconditional species probability."""
    for s in (track, event):
        if (s.shape != a['unknown'].shape or not np.all(np.isfinite(s) & (s >= 0) & (s <= 1))):
            raise ValueError('bad score')
    if cutoff is not None and not 0 <= cutoff <= 1:
        raise ValueError('bad event cutoff')
    mass = reconstructed_mass(a['q'], a['X'][:, 1])
    decision = classify(track, thresholds)
    compatible = event >= cutoff if cutoff is not None else np.zeros(len(event), bool)
    reference = np.where(decision == 1, M_DEUTERON, M_PROTON)
    add = (decision >= 0) & a['unknown'] & compatible & (abs(mass / reference - 1) < .15)
    return dict(tag=weak_roles(a), track=track, event=event, mass=mass,
                track_decision=decision, compatible=compatible, proposal=np.where(add, decision, -1))
