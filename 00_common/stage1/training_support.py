"""Admission grid for the November 2026 weighted Geant4 Stage 1 protocol."""
from __future__ import annotations

import math

from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.channels import CHANNELS

MIN_FINAL_TRAIN_PER_CELL = 2_000
# Freeze the measured spectrum grid used for the TRIMA development audit.
FINAL_DENSITY_BINS = {"uv": 40, "vis": 17}


def required_channels(profile):
    upper = get_beam_profile(profile).energy_range_gev[1]
    return {name for name, channel in CHANNELS.items()
            if channel.production_threshold_gev < upper}


def validate_final_domain(support, profile, energy_range, signal, weighted):
    if (profile != support["profile"] or weighted is not True or signal != "eta_pi0"
            or energy_range != get_beam_profile(profile).energy_range_gev):
        raise ValueError("final weighted support is inconsistent with the training domain")


def validate_final_support(support, channels):
    """Validate the full profile and all counts before accepting a new artifact."""
    fields = {"profile", "minimum_train_per_cell", "energy_edges_gev", "counts"}
    if not isinstance(support, dict) or set(support) != fields:
        raise ValueError("invalid final weighted support record")
    profile = support["profile"]
    if (not isinstance(profile, str) or profile not in FINAL_DENSITY_BINS
            or set(channels) != required_channels(profile)):
        raise ValueError("final weighted support requires all channels of the profile")
    if (type(support["minimum_train_per_cell"]) is not int
            or support["minimum_train_per_cell"] != MIN_FINAL_TRAIN_PER_CELL):
        raise ValueError("invalid final weighted training minimum")
    nbins = FINAL_DENSITY_BINS[profile]
    lo, hi = get_beam_profile(profile).energy_range_gev
    edges = support["energy_edges_gev"]
    if (not isinstance(edges, list) or len(edges) != nbins + 1 or
            any(type(edge) not in (float, int) or
                not math.isclose(edge, lo + i * (hi - lo) / nbins, rel_tol=0, abs_tol=1e-12)
                for i, edge in enumerate(edges))):
        raise ValueError("final weighted support requires the complete reconstructed energy grid")
    counts = support["counts"]
    if not isinstance(counts, dict) or set(counts) != set(channels):
        raise ValueError("incomplete final weighted channel counts")
    failures = []
    for channel, per_split in counts.items():
        if not isinstance(per_split, dict) or set(per_split) != {"train", "validation", "test"}:
            raise ValueError("missing final weighted split counts")
        for values in per_split.values():
            if (not isinstance(values, list) or len(values) != nbins
                    or any(type(value) is not int or value < 0 for value in values)):
                raise ValueError("invalid final weighted cell counts")
        for i, count in enumerate(per_split["train"]):
            if count < MIN_FINAL_TRAIN_PER_CELL:
                failures.append(f"{profile}/{channel}[{edges[i]:.6g},{edges[i+1]:.6g}]={count}")
    if failures:
        raise ValueError(f"fewer than {MIN_FINAL_TRAIN_PER_CELL} training origins in "
                         + ", ".join(failures))
