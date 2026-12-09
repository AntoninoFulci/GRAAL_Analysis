"""Truth matching uses photon response, never meson mass preference."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest


_PATH = Path(__file__).resolve().parents[1] / "04_bdt_training/dataset/stage2_matching.py"
_SPEC = importlib.util.spec_from_file_location("stage2_matching", _PATH)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
match_photons = _MODULE.match_photons


def photons():
    return np.array([[.06, 0, 0, .06], [-.06, 0, 0, .06],
                     [0, .27, 0, .27], [0, -.27, 0, .27]])


def test_recovers_known_shuffle_and_inverse_truth_permutation():
    truth = photons()
    order = np.array([3, 0, 2, 1])
    result = match_photons(truth[order][None], truth[None])
    np.testing.assert_array_equal(result["truth_indices"], order[None])
    assert result["valid"].tolist() == [True]
    assert result["cost"][0] == pytest.approx(0)
    assert result["stable_assignment"].tolist() == [True]
    reordered = match_photons(truth[order][None], truth[order][None])
    np.testing.assert_array_equal(reordered["truth_indices"], np.arange(4)[None])


@pytest.mark.parametrize("angle", [0., .01])
def test_identical_or_near_duplicate_photons_are_ambiguous(angle):
    truth = photons()
    truth[1] = [.06 * np.cos(angle), .06 * np.sin(angle), 0, .06]
    result = match_photons(truth[None], truth[None])
    assert not result["valid"][0]
    assert result["gap"][0] < 4
    assert np.all(result["truth_indices"] == -1)


@pytest.mark.parametrize("component,value", [(0, np.nan), (1, np.inf), (3, 0), (3, -.1)])
@pytest.mark.parametrize("side", ["observed", "true"])
def test_invalid_photons_never_produce_labels(component, value, side):
    observed, truth = photons()[None], photons()[None]
    (observed if side == "observed" else truth)[0, 0, component] = value
    result = match_photons(observed, truth)
    assert not result["valid"][0]
    assert np.all(result["truth_indices"] == -1)
    assert np.isinf(result["cost"][0])


def test_zero_direction_and_merged_reconstructed_photons_rejected():
    truth = photons()
    observed = np.stack([truth.copy(), truth.copy()])
    observed[0, 0, :3] = 0
    observed[1, 1] = observed[1, 0]
    assert not match_photons(observed, np.stack([truth, truth]))["valid"].any()


def test_mass_favored_swap_does_not_change_individual_matching():
    truth = photons()
    # The declared first pair has mass .12 and the second .54: a mass-based
    # eta/pi0 label would swap them. Photon identity must still stay unchanged.
    identity_penalty = ((.12 - .548) / .06)**2 + ((.54 - .135) / .025)**2
    swapped_penalty = ((.54 - .548) / .06)**2 + ((.12 - .135) / .025)**2
    assert swapped_penalty < identity_penalty
    result = match_photons(truth[None], truth[None])
    np.testing.assert_array_equal(result["truth_indices"], np.arange(4)[None])
    assert result["valid"][0]


def test_residual_limits_reject_unique_but_distant_response():
    truth = photons()
    observed = truth.copy() * 2
    result = match_photons(observed[None], truth[None])
    assert not result["valid"][0]
    assert result["max_abs_log_energy"][0] == pytest.approx(np.log(2))
    assert result["gap"][0] > 4


def test_empty_batch_has_typed_aligned_outputs():
    result = match_photons(np.empty((0, 4, 4)), np.empty((0, 4, 4)))
    assert result["truth_indices"].shape == (0, 4)
    assert result["truth_indices"].dtype.kind == "i"
    assert result["valid"].shape == (0,)
    assert result["valid"].dtype.kind == "b"


@pytest.mark.parametrize("kwargs", [{"angle_scale_deg": 0}, {"log_energy_scale": np.inf},
                                     {"max_angle_deg": -1}, {"min_cost_gap": -1}])
def test_invalid_configuration_rejected(kwargs):
    with pytest.raises(ValueError):
        match_photons(photons()[None], photons()[None], **kwargs)


def test_shape_mismatch_rejected():
    with pytest.raises(ValueError, match="shape"):
        match_photons(photons(), photons()[None])


def test_angular_tie_is_unstable_independent_of_photon_order():
    truth = np.array([[.1, 0, 0, .1], [0, .2, 0, .2],
                      [.3, 0, 0, .3], [0, 0, .4, .4]])
    for order in (np.arange(4), np.array([2, 1, 0, 3])):
        result = match_photons(truth[order][None], truth[None])
        assert result["valid"][0]
        np.testing.assert_array_equal(result["truth_indices"][0], order)
        assert not result["stable_assignment"][0]
