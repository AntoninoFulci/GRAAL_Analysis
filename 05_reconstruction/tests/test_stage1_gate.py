import subprocess
import sys

import numpy as np
import pytest

from graal_common.physics.channels import ETA_PI0_HYP, TWO_PI0_HYP
from graal_common.physics.beam_profiles import UV_PROFILE, VIS_PROFILE
from graal_common.stage1.artifacts import (
    MODEL_FILE as SHARED_MODEL_FILE,
    PROVENANCE_FILE as SHARED_PROVENANCE_FILE,
    THRESHOLD_FILE as SHARED_THRESHOLD_FILE,
)
from graal_common.stage1.features import compute_stage1_features
from reconstruction.runtime.stage1_gate import (
    MODEL_FILE,
    PROVENANCE_FILE,
    THRESHOLD_FILE,
    Stage1Gate,
)


class FakeModel:
    """Records the feature matrix it was scored on; returns fixed scores.

    One row of scores per input row, the way a real model does — the gate asks
    about a whole chunk at once.
    """

    def __init__(self, *scores):
        self.scores = np.asarray(scores, dtype=float)
        self.seen = None

    def predict_proba(self, X):
        self.seen = X
        assert len(X) == len(self.scores), (
            f"the gate asked about {len(X)} events but this fake was primed "
            f"with {len(self.scores)} scores"
        )
        return np.column_stack([1.0 - self.scores, self.scores])


def _events(n=1):
    """n synthetic events: 4 photons, a proton, a beam each. Values arbitrary."""
    photons = np.array([
        [0.20, 0.10, 0.30, 0.374],
        [-0.15, 0.05, 0.25, 0.297],
        [0.05, -0.20, 0.40, 0.450],
        [-0.10, 0.02, 0.35, 0.365],
    ])
    proton = np.array([0.10, -0.05, 0.30, 0.995])
    beam = np.array([0.0, 0.0, 1.4, 1.4])
    return (
        np.repeat(photons[None], n, axis=0),
        np.repeat(proton[None], n, axis=0),
        np.repeat(beam[None], n, axis=0),
    )


def test_accepts_when_the_score_is_above_the_threshold():
    gate = Stage1Gate(FakeModel(0.9), threshold=0.5)
    assert gate.accepts_many(*_events()).tolist() == [True]


def test_scores_many_returns_signal_probability_before_thresholding():
    gate = Stage1Gate(FakeModel(0.2, 0.9), threshold=0.6)

    scores = gate.scores_many(*_events(2))

    np.testing.assert_allclose(scores, [0.2, 0.9])
    assert gate.accepts_many(*_events(2)).tolist() == [False, True]


def test_importing_gate_does_not_import_training_package():
    script = """
import sys
import reconstruction.runtime.stage1_gate

loaded = sorted(name for name in sys.modules if name.startswith("bdt_training"))
if loaded:
    raise SystemExit(f"training modules loaded: {loaded}")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr


def test_gate_reexports_shared_artifact_filenames():
    assert MODEL_FILE is SHARED_MODEL_FILE
    assert THRESHOLD_FILE is SHARED_THRESHOLD_FILE
    assert PROVENANCE_FILE is SHARED_PROVENANCE_FILE


def test_rejects_when_the_score_is_below_the_threshold():
    gate = Stage1Gate(FakeModel(0.1), threshold=0.5)
    assert gate.accepts_many(*_events()).tolist() == [False]


def test_each_event_in_a_chunk_gets_its_own_answer_in_order():
    # The whole point of batching: one call, one verdict per event, in order.
    # A gate that returned a single verdict for the chunk, or shuffled them,
    # would pass every other test in this file.
    gate = Stage1Gate(FakeModel(0.9, 0.1, 0.7, 0.2), threshold=0.5)
    assert gate.accepts_many(*_events(4)).tolist() == [True, False, True, False]


def test_accepts_exactly_at_the_threshold():
    gate = Stage1Gate(FakeModel(0.5), threshold=0.5)
    assert gate.accepts_many(*_events()).tolist() == [True]


def test_the_model_is_scored_on_the_features_it_was_trained_on():
    # Regression test for the misaligned feature vector: the gate must hand the
    # model exactly what compute_stage1_features produces, in that order.
    model = FakeModel(0.9, 0.9, 0.9)
    gate = Stage1Gate(model, threshold=0.5)
    photons, protons, beams = _events(3)

    gate.accepts_many(photons, protons, beams)

    expected = compute_stage1_features(photons, protons, beams)
    assert model.seen.shape == (3, 26)
    np.testing.assert_allclose(model.seen, expected, rtol=1e-6)


def test_load_raises_when_the_model_is_missing(tmp_path):
    # A missing model must not silently disable the gate: that would turn the
    # BDT run into a chi2 run and make the comparison between them a lie.
    with pytest.raises(FileNotFoundError) as caught:
        Stage1Gate.load(tmp_path)

    message = str(caught.value)
    assert "bdt_stage1.json" in message
    assert "validated profile-specific bundle" in message
    assert "No alternative model" in message
    assert "run_pipeline.sh" not in message


def test_load_raises_when_the_threshold_is_missing(tmp_path):
    (tmp_path / "bdt_stage1.json").write_text("{}")
    with pytest.raises(FileNotFoundError, match="stage1_threshold.txt"):
        Stage1Gate.load(tmp_path)


def test_load_raises_when_the_provenance_is_missing(tmp_path):
    # Without it the gate cannot know which channel the model hunts, nor which
    # mesons its features were built around. Defaulting would be a guess about
    # physics dressed up as a default.
    (tmp_path / "bdt_stage1.json").write_text("{}")
    (tmp_path / "stage1_threshold.txt").write_text("0.5\n")
    with pytest.raises(FileNotFoundError, match="stage1_provenance.json"):
        Stage1Gate.load(tmp_path)


def test_the_features_follow_the_hypothesis_the_model_was_trained_on():
    # A gate holding a 2pi0 model must build 2pi0 features, not eta+pi0 ones.
    model = FakeModel(0.9)
    gate = Stage1Gate(model, threshold=0.5, hypothesis=TWO_PI0_HYP)
    photons, protons, beams = _events()

    gate.accepts_many(photons, protons, beams)

    expected = compute_stage1_features(photons, protons, beams, TWO_PI0_HYP)
    np.testing.assert_allclose(model.seen, expected, rtol=1e-6)


def test_check_hypothesis_passes_when_the_model_matches_the_reconstruction():
    gate = Stage1Gate(FakeModel(0.9), threshold=0.5, hypothesis=ETA_PI0_HYP)
    gate.check_hypothesis(ETA_PI0_HYP)  # must not raise


def test_check_hypothesis_refuses_a_model_trained_on_another_final_state():
    # The point of the gate is that it is the ONLY difference between the chi2
    # run and the BDT run. A model trained to find something else still returns
    # a score for every event, so this has to fail loudly rather than gate on it.
    gate = Stage1Gate(
        FakeModel(0.9), threshold=0.5, hypothesis=TWO_PI0_HYP, signal_channel="pi0pi0"
    )
    with pytest.raises(ValueError, match="trained on the '2pi0' hypothesis"):
        gate.check_hypothesis(ETA_PI0_HYP)


def test_legacy_model_is_rejected_for_vis():
    gate = Stage1Gate(FakeModel(0.9), 0.5, beam_profile=None)

    with pytest.raises(ValueError, match="legacy.*VIS"):
        gate.check_profile(VIS_PROFILE)


def test_legacy_model_remains_accepted_for_uv():
    gate = Stage1Gate(FakeModel(0.9), 0.5, beam_profile=None)

    gate.check_profile(UV_PROFILE)


def test_profiled_model_rejects_extrapolation():
    gate = Stage1Gate(
        FakeModel(0.9),
        0.5,
        beam_profile="vis",
        energy_range_gev=(0.95, 1.10),
    )

    with pytest.raises(ValueError, match="energy range"):
        gate.check_profile(VIS_PROFILE)


@pytest.mark.parametrize("profile,bounds", [(UV_PROFILE, (0.93, 1.5)), (VIS_PROFILE, (0.93, 1.1))])
def test_profiled_model_accepts_common_domain_inside_training(profile, bounds):
    gate = Stage1Gate(FakeModel(0.9), 0.5, beam_profile=profile.name, energy_range_gev=bounds)
    gate.check_profile(profile)
    assert gate.energy_range_gev == bounds  # The training provenance is not rewritten.


@pytest.mark.parametrize("bounds", [None, 1.0, (float("nan"), 1.5), (0.93, float("inf")), (1.5, 0.93), (0.93,), (True, 1.5)])
def test_profiled_model_rejects_missing_or_malformed_training_domain(bounds):
    gate = Stage1Gate(FakeModel(0.9), 0.5, beam_profile="uv", energy_range_gev=bounds)
    with pytest.raises(ValueError, match="energy range"):
        gate.check_profile(UV_PROFILE)


@pytest.mark.parametrize("requested", [1.0, (0.9, 1.5), (1.1, 1.6), (1.2, 1.1), (float("nan"), 1.5), (1.1, float("inf")), (True, 1.5)])
def test_profiled_model_rejects_invalid_requested_domain(requested):
    gate = Stage1Gate(FakeModel(0.9), 0.5, beam_profile="uv", energy_range_gev=(0.93, 1.5))
    with pytest.raises(ValueError, match="energy range"):
        gate.check_profile(UV_PROFILE, energy_range_gev=requested)


def test_model_resolver_requires_profile_without_explicit_override(tmp_path):
    from reconstruction.runtime.stage1_gate import resolve_model_dir
    with pytest.raises(ValueError, match="--profile"):
        resolve_model_dir(None)
    assert resolve_model_dir(None, model_dir=tmp_path) == tmp_path


@pytest.mark.parametrize("profile", ["uv", "vis"])
def test_model_resolver_default_and_named_variant(profile):
    from pathlib import Path
    from reconstruction.runtime.stage1_gate import resolve_model_dir
    root = Path(__file__).resolve().parents[2] / "results/_cache/bdt_models"
    assert resolve_model_dir(profile) == root / "geant4" / profile
    assert resolve_model_dir(profile, "phase-space") == root / "phase_space" / profile


def test_gate_loader_requires_an_explicit_resolved_path():
    with pytest.raises(TypeError, match="model_dir"):
        Stage1Gate.load()


def test_model_resolver_honors_source_checkout_root(tmp_path):
    from reconstruction.runtime.stage1_gate import resolve_model_dir
    assert resolve_model_dir("vis", repo_root=tmp_path) == tmp_path / "results/_cache/bdt_models/geant4/vis"
    assert resolve_model_dir("uv", "phase-space", repo_root=tmp_path) == tmp_path / "results/_cache/bdt_models/phase_space/uv"
    explicit = tmp_path / "explicit"
    assert resolve_model_dir(None, model_dir=explicit, repo_root=tmp_path) == explicit
