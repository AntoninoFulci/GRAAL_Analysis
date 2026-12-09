"""Common extraction and paired-run bootstrap for selection diagnostics."""
from collections import Counter

import numpy as np

from graal_common.parallel import validate_workers
from graal_common.physics.energy_binning import EnergyBinning
from observable_extraction.extraction import extract_sample
from observable_extraction.core.binning import PHI_EDGES_RAD
from observable_extraction.core.gate_comparison import (
    align_points, difference_errors, paired_difference_summary, phi_retention,
    point_map, selected_cutflow,
)
from observable_extraction.core.periods import exposure_summary
from observable_extraction.core.systematics import paired_bootstrap_by_run


def extract_comparison_samples(samples, exposures, edges, *, workers=1, azimuth_policy="pair_sum"):
    validate_workers(workers)
    if not exposures:
        return {name: () for name in samples}
    return {name: extract_sample(sample_name=name, events=events, exposures=exposures,
                                 estimator="both", retain_ratio_objects=False,
                                 energy_edges=edges, phi_edges=PHI_EDGES_RAD, workers=workers,
                                 azimuth_policy=azimuth_policy).points
            for name, events in samples.items()}


def bootstrap_comparison(samples, exposures, strata, keys, edges, replicas, seed,
                         *, sample_names=("pairing", "bdt"), workers=1, azimuth_policy="pair_sum"):
    """Return diagnostics and raw draws, including an explicit empty-grid result."""
    validate_workers(workers)
    if not keys:
        return (dict(status="no_common_estimable_bins", replicas=0, seed=seed,
                     available_keys=[], unavailable_keys=[], difference_covariance=None,
                     failed_replicas_by_key={}, run_strata=strata),
                np.empty((0, 0)), (), ())
    counter = 0
    def estimate(replica_samples, replica_exposures):
        nonlocal counter
        counter += 1
        extracted = extract_comparison_samples(replica_samples, replica_exposures, edges,
                                                azimuth_policy=azimuth_policy)
        lookup = {name: point_map(items) for name, items in extracted.items()}
        if workers == 1 and counter % 10 == 0:
            print(f"paired replica {counter}/{replicas}", flush=True)
        return np.array([lookup[name][key].point.sigma
                         if key in lookup[name] and lookup[name][key].point.diagnostics.converged else np.nan
                         for name in sample_names for key in keys])
    ensemble = paired_bootstrap_by_run(
        estimate, samples, exposures, run_strata=strata,
        point_keys=[f"{name}:{key}" for name in sample_names for key in keys],
        replicas=replicas, seed=seed, workers=workers)
    diagnostic = paired_difference_summary(ensemble.replicas, keys)
    diagnostic.update(status="diagnostic_only", seed=seed, effective_runs=ensemble.effective_runs,
                      zero_event_runs=ensemble.zero_event_runs, run_strata=strata,
                      whole_ensemble_failures=ensemble.failures)
    return diagnostic, ensemble.replicas, ensemble.point_keys, ensemble.run_draws


def compare_samples(samples, exposures, periods, edges, *, replicas, seed, workers=1,
                    azimuth_policy="pair_sum"):
    """Compare two arbitrary selections using one energy/exposure/run universe."""
    validate_workers(workers)
    if len(samples) != 2:
        raise ValueError("comparison requires exactly two named samples")
    if replicas < 2:
        raise ValueError("at least two paired diagnostic replicas required")
    edges = np.asarray(EnergyBinning(edges).edges_gev)
    names = tuple(samples)
    runs = {exposure.run_number for exposure in exposures.values()}
    strata = {run: periods[run] for run in sorted(runs)}
    for name, events in samples.items():
        if not set(map(int, events.run_number)).issubset(runs):
            raise ValueError(f"sample {name} contains runs outside the common exposure universe")
        energies = events.beam_energy_gev
        if not (np.isfinite(energies) & (energies >= edges[0]) & (energies <= edges[-1])).all():
            raise ValueError(f"sample {name} contains events outside the common energy interval")
    fitted = extract_comparison_samples(samples, exposures, edges, workers=workers,
                                         azimuth_policy=azimuth_policy)
    rows = align_points(fitted[names[0]], fitted[names[1]], edges, sample_names=names)
    keys = [row["key"] for row in rows if row["status"] == "both_estimable"]
    diagnostic, values, replica_keys, draws = bootstrap_comparison(
        samples, exposures, strata, keys, edges, replicas, seed,
        sample_names=names, workers=workers, azimuth_policy=azimuth_policy)
    errors = difference_errors(diagnostic)
    for row in rows:
        error = errors.get(row["key"])
        row["delta_run_error"] = float(error) if error is not None else None
        row["delta_over_run_error"] = (float(row["delta"] / error)
                                       if error is not None and error > 0 else None)
    cutflow = selected_cutflow(samples[names[0]], samples[names[1]], exposures,
                               periods, edges, sample_names=names)
    for row in cutflow:
        row["count_delta"] = row[names[1]] - row[names[0]]
        del row["removed"], row["retention"]
    report = dict(
        schema=1, azimuth_policy=azimuth_policy, sample_names=names, energy_edges_gev=edges.tolist(),
        phi_edges_rad=PHI_EDGES_RAD.tolist(),
        event_counts={name: len(events) for name, events in samples.items()},
        exposure=exposure_summary(exposures), exposure_universe=sorted(runs),
        cutflow=cutflow, phi_counts=phi_retention(samples, edges, azimuth_policy=azimuth_policy), rows=rows,
        coverage=dict(Counter(row["status"] for row in rows)), bootstrap=diagnostic,
        delta_definition=f"{names[1]} minus {names[0]}",
        background="both samples use uncorrected asymmetries",
        delta_error_kind="paired stratified run-block diagnostic",
        central_error_kind="conditional statistical uncertainty from each nominal estimator",
        final_inference="diagnostic only; independent background and detector-bias controls unavailable",
    )
    arrays = dict(values=values, keys=np.asarray(replica_keys, dtype=str),
                  run_draws=np.asarray(draws, dtype=np.int64))
    return report, arrays
