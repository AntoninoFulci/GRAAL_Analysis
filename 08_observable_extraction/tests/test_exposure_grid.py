"""Verify bin inclusivity, normalization and exposure reuse during extraction."""

import numpy as np
import pytest
from observable_extraction.core.binning import energy_bin_index
from observable_extraction.core.exposure_grid import ExposureGrid
from observable_extraction.core.models import FluxExposure
from observable_extraction.core.ratio_fit import extract_ratio_grid
from observable_extraction.extraction import extract_sample
from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events


def test_totals_match_scalar_classification_exactly_at_and_around_edges():
    edges = np.array([0.9313, 1.1, 1.2, 1.5])
    energies = np.concatenate([
        np.nextafter(edges, -np.inf), edges, np.nextafter(edges, np.inf),
        np.random.default_rng(42).uniform(0.9, 1.6, 500),
    ])
    strata = {
        (run, 17): FluxExposure(run, 17, float(energy), 1.2 / run, 0.9 * run,
                                None, 0.6, 0.55, brem_status="missing")
        for run, energy in enumerate(energies, start=1)
    }
    grid = ExposureGrid(strata, edges)
    assert len(grid.totals) == len(edges) - 1
    for index, totals in enumerate(grid.totals):
        selected = [s for s in strata.values() if energy_bin_index(s.energy_gev, edges) == index]
        fv = float(sum(s.flux_vertical for s in selected))
        fh = float(sum(s.flux_horizontal for s in selected))
        assert totals == (
            fv, fh,
            sum(s.flux_vertical * s.polarization_vertical for s in selected) / fv,
            sum(s.flux_horizontal * s.polarization_horizontal for s in selected) / fh,
        )


def test_occupied_ratio_bin_requires_flux_for_its_exact_grid():
    edges = np.array([1.1, 1.2, 1.3])
    grid = ExposureGrid({}, edges)
    args = {
        "pair": "p_pi0", "mass_gev": [1.02], "phi_rad": [0.0],
        "beam_energy_gev": [1.3], "polarization": [1], "exposures": grid,
    }
    with pytest.raises(ValueError, match="no flux exposure for energy bin 1"):
        extract_ratio_grid(**args, energy_edges=edges)
    with pytest.raises(ValueError, match="does not match energy edges"):
        extract_ratio_grid(**args, energy_edges=np.array([1.1, 1.25, 1.3]))


def test_adaptive_extraction_shares_zero_yield_strata_but_fits_likelihood_per_event():
    class CountedExposures(dict):
        scans = 0

        def values(self):
            self.scans += 1
            return super().values()

    nominal = {(811, 17): FluxExposure(811, 17, 1.15, 1.2, .9, .2, .6, .55)}
    extended = CountedExposures(nominal)
    extended[812, 18] = FluxExposure(812, 18, 1.2, 1.2, .9, None, .3, .25, "missing")
    options = {
        "sample_name": "raw_bdt", "events": _synthetic_events(), "estimator": "both",
        "energy_edges": np.array([1.1, 1.2]), "best_binning": True, "retain_ratio_objects": True,
    }
    baseline = extract_sample(**options, exposures=nominal)
    result = extract_sample(**options, exposures=extended)
    assert extended.scans == 1
    assert {item.estimator for item in result.points} == {"ratio", "likelihood"}
    for item in result.points + result.binning_candidates:
        assert item.flux_vertical == 2.4
        assert item.flux_horizontal == 1.8
        assert item.polarization_vertical == (1.2 * .6 + 1.2 * .3) / 2.4
        assert item.polarization_horizontal == (.9 * .55 + .9 * .25) / 1.8
    assert [p.point for p in result.points if p.estimator == "likelihood"] == [
        p.point for p in baseline.points if p.estimator == "likelihood"
    ]
