"""Polarized flux totals shared by the fits of one selected sample."""

from __future__ import annotations

from collections.abc import Mapping
from typing import NamedTuple

import numpy as np
from observable_extraction.core.binning import validate_edges
from observable_extraction.core.models import FluxExposure


class ExposureTotals(NamedTuple):
    flux_vertical: float
    flux_horizontal: float
    polarization_vertical: float
    polarization_horizontal: float


def _totals(strata: list[FluxExposure]) -> ExposureTotals:
    # Keep the original iteration order and scalar sums for both estimators.
    if not strata:
        return ExposureTotals(0.0, 0.0, 0.0, 0.0)
    fv = float(sum(item.flux_vertical for item in strata))
    fh = float(sum(item.flux_horizontal for item in strata))
    return ExposureTotals(
        fv, fh,
        float(sum(item.flux_vertical * item.polarization_vertical for item in strata) / fv),
        float(sum(item.flux_horizontal * item.polarization_horizontal for item in strata) / fh),
    )


class ExposureGrid:
    """Classify all measured strata once, including runs with no selected events."""

    def __init__(
        self, exposures: Mapping[tuple[int, int], FluxExposure], energy_edges: np.ndarray,
    ) -> None:
        edges = validate_edges(energy_edges)
        strata = tuple(exposures.values())
        energies = np.fromiter((item.energy_gev for item in strata), dtype=np.float64)
        if not np.all(np.isfinite(energies)):
            raise ValueError("bin value must be finite")
        # Match bin_index: left-closed bins, with the final upper edge included.
        indices = np.searchsorted(edges, energies, side="right") - 1
        indices[energies == edges[-1]] = len(edges) - 2
        groups = [[] for _ in range(len(edges) - 1)]
        for index, item in zip(indices, strata):
            if 0 <= index < len(groups):
                groups[index].append(item)
        self.edges = tuple(edges)
        self.totals = tuple(_totals(group) for group in groups)
