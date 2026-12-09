from dataclasses import replace

import numpy as np
import pytest

from observable_extraction.core.conditional_likelihood import (
    extract_likelihood_grid,
    fit_conditional_sigma,
    vertical_probability,
)
from observable_extraction.core.models import FluxExposure


EXPOSURES = {
    (811, 17): FluxExposure(811, 17, 1.15, 120.0, 80.0, 20.0, 0.62, 0.58),
    (812, 31): FluxExposure(812, 31, 1.15, 60.0, 110.0, 18.0, 0.48, 0.66),
    (813, 44): FluxExposure(813, 44, 1.15, 95.0, 90.0, 15.0, 0.55, 0.52),
}


def _toy(sigma, events_per_stratum=20_000, seed=9917):
    rng = np.random.default_rng(seed)
    phi_parts = []
    pol_parts = []
    run_parts = []
    strip_parts = []
    for (run, strip), exposure in EXPOSURES.items():
        phi = rng.uniform(0.0, 2.0 * np.pi, events_per_stratum)
        probability = vertical_probability(phi, sigma, exposure)
        polarization = np.where(rng.random(events_per_stratum) < probability, 1, 2)
        phi_parts.append(phi)
        pol_parts.append(polarization)
        run_parts.append(np.full(events_per_stratum, run))
        strip_parts.append(np.full(events_per_stratum, strip))
    return tuple(
        np.concatenate(parts)
        for parts in (phi_parts, pol_parts, run_parts, strip_parts)
    )


def test_conditional_likelihood_recovers_injected_sigma():
    phi, polarization, run, strip = _toy(0.42)

    result = fit_conditional_sigma(
        phi, polarization, run, strip, EXPOSURES
    )

    assert result.sigma == pytest.approx(0.42, abs=0.02)
    assert result.interval_low < 0.42 < result.interval_high
    assert result.converged is True


def test_vertical_probability_uses_fixed_pol1_vertical_sign():
    exposure = EXPOSURES[(811, 17)]

    probability = vertical_probability(np.array([0.0, np.pi / 2.0]), 0.4, exposure)

    assert probability[0] > exposure.flux_vertical / (
        exposure.flux_vertical + exposure.flux_horizontal
    )
    assert probability[1] < exposure.flux_vertical / (
        exposure.flux_vertical + exposure.flux_horizontal
    )


def test_missing_event_stratum_is_fatal():
    with pytest.raises(ValueError, match=r"missing exposure.*\(999, 1\)"):
        fit_conditional_sigma(
            np.array([0.0]),
            np.array([1]),
            np.array([999]),
            np.array([1]),
            EXPOSURES,
        )


def test_physical_boundary_and_unbounded_pressure_are_reported():
    exposure = {(811, 17): EXPOSURES[(811, 17)]}
    phi = np.zeros(500)
    polarization = np.ones(500, dtype=int)
    run = np.full(500, 811)
    strip = np.full(500, 17)

    result = fit_conditional_sigma(phi, polarization, run, strip, exposure)

    assert result.sigma == pytest.approx(1.0, abs=1e-4)
    assert result.interval_high == 1.0
    assert result.at_upper_boundary is True
    assert result.unbounded_sigma > 1.0
    assert result.pressure_against_boundary is True


def test_invalid_polarization_state_is_rejected():
    with pytest.raises(ValueError, match="polarization states"):
        fit_conditional_sigma(
            np.array([0.0]),
            np.array([0]),
            np.array([811]),
            np.array([17]),
            {(811, 17): EXPOSURES[(811, 17)]},
        )


def test_likelihood_grid_preserves_profile_errors_and_bin_identity():
    phi, polarization, run, strip = _toy(0.3, events_per_stratum=3_000, seed=12)
    mass = np.full(len(phi), 1.02)
    energy = np.full(len(phi), 1.15)

    (result,) = extract_likelihood_grid(
        pair="p_pi0",
        mass_gev=mass,
        phi_rad=phi,
        beam_energy_gev=energy,
        polarization=polarization,
        run_number=run,
        xstrip=strip,
        exposures=EXPOSURES,
    )

    assert result.point.energy_bin == 0
    assert result.point.mass_bin == 0
    assert result.point.sigma == pytest.approx(0.3, abs=0.04)
    assert result.point.stat_low > 0.0
    assert result.point.stat_high > 0.0


def _twenty_vis_events():
    centers = np.linspace(0.2, 2.8, 5)
    phi = np.repeat(centers, 4)
    polarization = np.tile([1, 1, 2, 2], 5)
    return phi, polarization


@pytest.mark.parametrize(("count", "expected"), [(19, 0), (20, 1)])
def test_likelihood_grid_requires_twenty_selected_events(count, expected):
    phi, polarization = _twenty_vis_events()
    exposure = {
        (811, 17): FluxExposure(811, 17, 1.0, 100.0, 100.0, 20.0, 0.6, 0.6)
    }

    results = extract_likelihood_grid(
        pair="p_pi0",
        mass_gev=np.full(count, 1.02),
        phi_rad=phi[:count],
        beam_energy_gev=np.full(count, 1.0),
        polarization=polarization[:count],
        run_number=np.full(count, 811),
        xstrip=np.full(count, 17),
        exposures=exposure,
        energy_edges=np.array([0.9313, 1.10]),
    )

    assert len(results) == expected


def test_likelihood_grid_skips_twenty_events_with_only_one_polarization():
    phi, _ = _twenty_vis_events()
    exposure = {
        (811, 17): FluxExposure(811, 17, 1.0, 100.0, 100.0, 20.0, 0.6, 0.6)
    }

    results = extract_likelihood_grid(
        pair="p_pi0",
        mass_gev=np.full(20, 1.02),
        phi_rad=phi,
        beam_energy_gev=np.full(20, 1.0),
        polarization=np.ones(20, dtype=int),
        run_number=np.full(20, 811),
        xstrip=np.full(20, 17),
        exposures=exposure,
        energy_edges=np.array([0.9313, 1.10]),
    )

    assert results == ()


def test_acceptance_none_and_zero_preserve_legacy_fit_exactly():
    args = (*_toy(0.3, events_per_stratum=300, seed=80), EXPOSURES)
    legacy = fit_conditional_sigma(*args)
    assert fit_conditional_sigma(*args, acceptance_log_ratio=None) == legacy
    assert fit_conditional_sigma(
        *args, acceptance_log_ratio=np.zeros_like(args[0])
    ) == legacy


def test_fixed_acceptance_offset_recovers_controlled_sigma_and_conditional_interval():
    exposure = {(811, 17): replace(EXPOSURES[(811, 17)],
        flux_vertical=100.0, flux_horizontal=100.0,
        polarization_vertical=0.6, polarization_horizontal=0.6)}
    count = 20_000
    sigma, offset = 0.3, 0.4
    probability = 1.0 / (1.0 + np.exp(-(
        np.log1p(0.6 * sigma) - np.log1p(-0.6 * sigma) + offset
    )))
    states = np.full(count, 2)
    states[:round(count * probability)] = 1
    args = (np.zeros(count), states, np.full(count, 811),
            np.full(count, 17), exposure)
    fitted = fit_conditional_sigma(*args, acceptance_log_ratio=np.full(count, offset))
    assert fitted.sigma == pytest.approx(sigma, abs=1e-4)
    assert fitted.interval_low < sigma < fitted.interval_high
    assert fit_conditional_sigma(*args).sigma > sigma + 0.2
    # Evaluate the independent fixed-offset binomial likelihood at the endpoints.
    def nll(value):
        h = np.log1p(0.6 * value) - np.log1p(-0.6 * value) + offset
        return np.sum(np.where(states == 1, np.logaddexp(0.0, -h),
                               np.logaddexp(0.0, h)))
    for endpoint in (fitted.interval_low, fitted.interval_high):
        assert nll(endpoint) - fitted.nll == pytest.approx(0.5, abs=1e-8)


def test_acceptance_vh_swap_reverses_sigma_and_offset_signs():
    phi, states, runs, strips = _toy(0.2, events_per_stratum=500, seed=13)
    offset = 0.07 * np.cos(2.0 * phi)
    swapped = {key: replace(value,
        flux_vertical=value.flux_horizontal, flux_horizontal=value.flux_vertical,
        polarization_vertical=value.polarization_horizontal,
        polarization_horizontal=value.polarization_vertical)
        for key, value in EXPOSURES.items()}
    fit = fit_conditional_sigma(phi, states, runs, strips, EXPOSURES,
                                acceptance_log_ratio=offset)
    reverse = fit_conditional_sigma(phi, 3 - states, runs, strips, swapped,
                                    acceptance_log_ratio=-offset)
    assert reverse.sigma == pytest.approx(-fit.sigma, abs=1e-7)
    assert reverse.interval_low == pytest.approx(-fit.interval_high, abs=1e-7)
    assert reverse.interval_high == pytest.approx(-fit.interval_low, abs=1e-7)
    assert reverse.nll == pytest.approx(fit.nll, abs=1e-10)


def test_extreme_finite_acceptance_offsets_avoid_probability_saturation():
    phi, states, runs, strips = _toy(0.1, events_per_stratum=100, seed=5)
    offset = np.where(np.arange(len(phi)) % 2, 1000.0, -1000.0)
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        result = fit_conditional_sigma(phi, states, runs, strips, EXPOSURES,
                                       acceptance_log_ratio=offset)
    assert np.isfinite(result.nll)
    assert np.isfinite(result.unbounded_nll)
    assert -1.0 <= result.interval_low <= result.sigma <= result.interval_high <= 1.0


def test_acceptance_offset_keeps_zero_base_rates_outside_likelihood_domain():
    # At physical endpoints one base rate is exactly zero. The offset branch
    # must reject those evaluations before taking logs, as the legacy owner does.
    exposure = {(811, 17): replace(EXPOSURES[(811, 17)],
        polarization_vertical=1.0, polarization_horizontal=1.0)}
    count = 100
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        result = fit_conditional_sigma(
            np.zeros(count), np.tile([1, 2], count // 2),
            np.full(count, 811), np.full(count, 17), exposure,
            acceptance_log_ratio=np.full(count, 0.1))
    assert -1.0 < result.interval_low < result.sigma < result.interval_high < 1.0
    assert np.isfinite(result.unbounded_nll)


@pytest.mark.parametrize("offset", [0.0, np.zeros((3, 1)), np.zeros(2),
                                    [0.0, np.nan, 0.0], [0.0, np.inf, 0.0]])
def test_invalid_acceptance_offset_is_rejected(offset):
    with pytest.raises(ValueError, match="acceptance_log_ratio"):
        fit_conditional_sigma(np.zeros(3), np.array([1, 2, 1]),
                              np.full(3, 811), np.full(3, 17), EXPOSURES,
                              acceptance_log_ratio=offset)
