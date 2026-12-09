"""Independent photon-response proxy labels for the Stage-2 diagnostic.

These matches are not detector ancestry. No meson mass, reconstructed pairing
score, or classifier output enters the assignment. All 24 one-to-one photon
maps are evaluated before residual and ambiguity cuts are applied.
"""
from itertools import permutations

import numpy as np


_PERMUTATIONS = np.array(list(permutations(range(4))), dtype=np.int64)
_RECO_INDICES = np.arange(4)
_SENSITIVITY_WEIGHTS = (0., .25, .5, 1., 2., 4.)


def match_photons(observed, true, *, angle_scale_deg=5., log_energy_scale=.25,
                  max_angle_deg=10., max_abs_log_energy=.5, min_cost_gap=4.):
    """Match `(N,4,4)` px,py,pz,E vectors to ordered generated photons.

    For each permutation, sum `(opening_angle / angle_scale_deg)**2` and
    `(log(E_observed/E_true) / log_energy_scale)**2 over all four photons.
    Accept only a strictly unique minimum with the required second-best cost
    gap and all four residuals within the declared limits. The scales define
    a diagnostic distance; the cost is not a calibrated statistical chi-square.

    `truth_indices[n,i]` is the zero-based true photon for observed photon i;
    every rejected event has four -1 labels. `best_truth_indices` retains the
    proposed map for finite input even if it fails cuts. Invalid input has
    infinite cost/residuals and zero gap. `stable_assignment` checks agreement
    of the nominal map across energy-term weights 0,.25,.5,1,2,4 (including
    angle only), requiring a finite, strictly positive runner-up gap for each;
    it is a diagnostic, not an additional acceptance criterion.
    Source joins, meson identities and event grouping belong to the caller.
    """
    observed = np.asarray(observed, dtype=np.float64)
    true = np.asarray(true, dtype=np.float64)
    if observed.ndim != 3 or observed.shape[1:] != (4, 4) or true.shape != observed.shape:
        raise ValueError("observed and true must have equal shape (N,4,4)")
    for name, value in (("angle_scale_deg", angle_scale_deg),
                        ("log_energy_scale", log_energy_scale)):
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
    for name, value in (("max_angle_deg", max_angle_deg),
                        ("max_abs_log_energy", max_abs_log_energy),
                        ("min_cost_gap", min_cost_gap)):
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")

    count = len(observed)
    result = {
        "truth_indices": np.full((count, 4), -1, dtype=np.int64),
        "best_truth_indices": np.full((count, 4), -1, dtype=np.int64),
        "valid": np.zeros(count, dtype=bool),
        "cost": np.full(count, np.inf),
        "gap": np.zeros(count),
        "max_angle_deg": np.full(count, np.inf),
        "max_abs_log_energy": np.full(count, np.inf),
        "stable_assignment": np.zeros(count, dtype=bool),
    }
    with np.errstate(over="ignore", invalid="ignore"):
        observed_norm = np.linalg.norm(observed[..., :3], axis=-1)
        true_norm = np.linalg.norm(true[..., :3], axis=-1)
    input_valid = (
        np.isfinite(observed).all(axis=(1, 2)) & np.isfinite(true).all(axis=(1, 2))
        & (observed[..., 3] > 0).all(axis=1) & (true[..., 3] > 0).all(axis=1)
        & np.isfinite(observed_norm).all(axis=1) & np.isfinite(true_norm).all(axis=1)
        & (observed_norm > 0).all(axis=1) & (true_norm > 0).all(axis=1)
    )
    rows = np.flatnonzero(input_valid)
    if not len(rows):
        return result

    reco = observed[rows]
    truth = true[rows]
    reco_direction = reco[..., :3] / observed_norm[rows, :, None]
    truth_direction = truth[..., :3] / true_norm[rows, :, None]
    cosine = np.einsum("nik,njk->nij", reco_direction, truth_direction)
    angles = np.rad2deg(np.arccos(np.clip(cosine, -1., 1.)))
    # Difference of logarithms avoids overflow/underflow of the energy ratio.
    log_energy = np.log(reco[..., 3])[:, :, None] - np.log(truth[..., 3])[:, None, :]
    with np.errstate(over="ignore", invalid="ignore"):
        angle_cost = ((angles / angle_scale_deg)**2)[:, _RECO_INDICES, _PERMUTATIONS].sum(axis=2)
        energy_cost = ((log_energy / log_energy_scale)**2)[:, _RECO_INDICES, _PERMUTATIONS].sum(axis=2)
        costs = angle_cost + energy_cost
        order = np.argsort(costs, axis=1, kind="stable")
        local_rows = np.arange(len(rows))
        best = order[:, 0]
        best_cost = costs[local_rows, best]
        gap = costs[local_rows, order[:, 1]] - best_cost
    proposed = _PERMUTATIONS[best]
    largest_angle = angles[local_rows[:, None], _RECO_INDICES, proposed].max(axis=1)
    largest_energy = np.abs(log_energy[local_rows[:, None], _RECO_INDICES, proposed]).max(axis=1)
    accepted = (np.isfinite(best_cost) & np.isfinite(gap) & (gap > 0)
                & (gap >= min_cost_gap) & (largest_angle <= max_angle_deg)
                & (largest_energy <= max_abs_log_energy))
    stable = np.isfinite(best_cost)
    with np.errstate(over="ignore", invalid="ignore"):
        for weight in _SENSITIVITY_WEIGHTS:
            weighted = angle_cost if weight == 0 else angle_cost + weight * energy_cost
            alternatives = np.argsort(weighted, axis=1, kind="stable")
            alternative_best = alternatives[:, 0]
            alternative_cost = weighted[local_rows, alternative_best]
            alternative_gap = weighted[local_rows, alternatives[:, 1]] - alternative_cost
            stable &= (np.isfinite(alternative_cost) & np.isfinite(alternative_gap)
                       & (alternative_gap > 0) & (alternative_best == best))

    result["best_truth_indices"][rows] = proposed
    result["truth_indices"][rows[accepted]] = proposed[accepted]
    result["valid"][rows] = accepted
    result["cost"][rows] = best_cost
    result["gap"][rows] = np.where(np.isfinite(gap), gap, 0.)
    result["max_angle_deg"][rows] = largest_angle
    result["max_abs_log_energy"][rows] = largest_energy
    result["stable_assignment"][rows] = stable
    return result
