"""Stage-1 BDT gate: rejects background-like events before the chi2 pairing.

The feature vector comes from compute_stage1_features — the same function that
built the training set. There is deliberately no second implementation here:
the previous inline one had drifted out of the layout the model was trained on,
and was scoring the model on noise.

For the same reason the gate does not assume which mesons the model was trained
against. The trainer stamps the signal channel and the hypothesis next to the
model, and the gate reads them back and builds its features around those. A
model trained to find eta+pi0 and asked to gate a 2pi0 reconstruction would
otherwise score happily and mean nothing.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from graal_common.physics.beam_profiles import BEAM_PROFILES, BeamProfile, UV_PROFILE
from graal_common.physics.channels import ETA_PI0_HYP, HYPOTHESES, Hypothesis
from graal_common.stage1.artifacts import (
    MODEL_FILE,
    PROVENANCE_FILE,
    THRESHOLD_FILE,
    Stage1ArtifactPaths,
    Stage1Provenance,
)
from graal_common.stage1.features import N_FEATURES_S1, compute_stage1_features, feature_names

MODEL_VARIANTS = ("geant4", "phase-space")
MODEL_ROOT = Path(__file__).resolve().parents[2] / "results/_cache/bdt_models"


def resolve_model_dir(profile, variant="geant4", model_dir=None, *, repo_root=None) -> Path:
    """Resolve a named, profile-specific bundle; explicit paths take precedence."""
    if model_dir is not None:
        return Path(model_dir)
    if profile not in BEAM_PROFILES:
        raise ValueError("--profile uv|vis is required unless --model-dir is explicit")
    if variant not in MODEL_VARIANTS:
        raise ValueError(f"unknown BDT variant: {variant!r}")
    root = MODEL_ROOT if repo_root is None else Path(repo_root) / "results/_cache/bdt_models"
    return root / variant.replace("-", "_") / profile


def _valid_energy_range(bounds) -> bool:
    return (isinstance(bounds, (tuple, list, np.ndarray)) and len(bounds) == 2
            and all(not isinstance(x, (bool, np.bool_)) and isinstance(x, (int, float, np.number))
                    and np.isfinite(x) for x in bounds)
            and 0 < bounds[0] < bounds[1])


class Stage1Gate:
    """Accept an event if the stage-1 BDT scores it at or above the threshold."""

    def __init__(
        self,
        model,
        threshold: float,
        hypothesis: Hypothesis = ETA_PI0_HYP,
        signal_channel: str = "eta_pi0",
        beam_profile: str | None = None,
        energy_range_gev: tuple[float, float] | None = None,
        supported_profiles: dict[str, list[float]] | None = None,
    ):
        self.model = model
        self.threshold = float(threshold)
        self.hypothesis = hypothesis
        self.signal_channel = signal_channel
        self.beam_profile = beam_profile
        self.energy_range_gev = energy_range_gev
        self.supported_profiles = supported_profiles

    @classmethod
    def load(cls, model_dir: Path) -> "Stage1Gate":
        artifacts = Stage1ArtifactPaths.from_directory(model_dir)

        if not artifacts.model.exists():
            raise FileNotFoundError(
                f"stage-1 model not found: {artifacts.model}. "
                "Install the validated profile-specific bundle or supply --model-dir. "
                "No alternative model is selected automatically."
            )
        if not artifacts.threshold.exists():
            raise FileNotFoundError(
                f"stage-1 threshold not found: {artifacts.threshold}"
            )
        if not artifacts.provenance.exists():
            raise FileNotFoundError(
                f"stage-1 provenance not found: {artifacts.provenance}. It records which "
                "channel the model was trained to find and which mesons its features "
                "were built around; without it the gate cannot know what it is "
                "gating. Retrain with bdt_training.train_bdt_stage1 to produce it."
            )

        import xgboost as xgb

        model = xgb.XGBClassifier(n_jobs=1)
        model.load_model(str(artifacts.model))
        # Saved models may carry their training thread count. Inference runs
        # inside reconstruction workers, so each model must remain single-threaded.
        model.set_params(n_jobs=1)
        model.get_booster().set_param({"nthread": 1})
        threshold = float(artifacts.threshold.read_text().strip())
        if not np.isfinite(threshold) or not 0 <= threshold <= 1:
            raise ValueError("stage-1 threshold must be finite and in [0, 1]")

        provenance = Stage1Provenance.from_json(artifacts.provenance.read_text())
        hypothesis = HYPOTHESES[provenance.hypothesis]
        if provenance.feature_names != tuple(feature_names(hypothesis)):
            raise ValueError("stage-1 feature names/order differ from the canonical 26-feature schema")
        if model.get_booster().num_features() != N_FEATURES_S1:
            raise ValueError("stage-1 model must have exactly 26 features")
        signal_channel = provenance.signal_channel

        print(
            f"[stage1] loaded {artifacts.model}, threshold={threshold:.4f}, "
            f"signal={signal_channel}, hypothesis={hypothesis.name}"
        )
        energy_range_gev = None
        if provenance.energy_min_gev is not None:
            energy_range_gev = (
                provenance.energy_min_gev,
                provenance.energy_max_gev,
            )
        return cls(
            model,
            threshold,
            hypothesis,
            signal_channel,
            provenance.beam_profile,
            energy_range_gev,
            supported_profiles=(provenance.shared_training["supported_profiles"]
                                if provenance.shared_training is not None else None),
        )

    def check_hypothesis(self, expected: Hypothesis) -> None:
        """Refuse to gate a reconstruction the model was not trained for.

        The gate exists so that the only difference between the chi2 run and the
        BDT run is the gate. A model taught to recognise a different final state
        still returns a score for every event, and that score would quietly
        become the difference instead.
        """
        if self.hypothesis.name != expected.name:
            raise ValueError(
                f"this stage-1 model was trained on the {self.hypothesis.name!r} "
                f"hypothesis (signal channel {self.signal_channel!r}), but the "
                f"reconstruction is asking it about {expected.name!r}. Train a "
                f"model for that channel first: build_background_features "
                f"--signal-channel <ch> --hypothesis {expected.name}"
            )

    def check_profile(self, expected: BeamProfile, *, energy_range_gev=None) -> None:
        """Require the same profile and a requested domain within training bounds.

        Restricting the selected events to a subset of the certified training
        domain is valid; extrapolating is not. The stored training bounds remain
        unchanged so reconstruction provenance distinguishes both domains.
        """
        requested = expected.energy_range_gev if energy_range_gev is None else energy_range_gev
        if not _valid_energy_range(requested):
            raise ValueError(f"invalid requested energy range {requested}")
        requested = tuple(requested)
        if self.supported_profiles is not None:
            bounds = self.supported_profiles.get(expected.name)
            if (not _valid_energy_range(bounds)
                    or not bounds[0] <= requested[0] < requested[1] <= bounds[1]):
                raise ValueError(f"shared Stage-1 model does not cover profile {expected.name!r} range {requested}")
            return
        if self.beam_profile is None:
            if expected.name == "uv" and requested == UV_PROFILE.energy_range_gev:
                return
            raise ValueError(
                "legacy Stage-1 model has no profile metadata and cannot gate VIS or a custom energy range"
            )
        if self.beam_profile != expected.name:
            raise ValueError(
                f"Stage-1 model profile {self.beam_profile!r} does not match "
                f"requested profile {expected.name!r}"
            )
        if (not _valid_energy_range(self.energy_range_gev)
                or not self.energy_range_gev[0] <= requested[0] < requested[1] <= self.energy_range_gev[1]):
            raise ValueError(
                f"Stage-1 model energy range {self.energy_range_gev} does not cover "
                f"requested range {requested}"
            )

    def scores_many(
        self, photons: np.ndarray, protons: np.ndarray, beams: np.ndarray
    ) -> np.ndarray:
        """Return signal probability for a whole chunk of events.

        photons: (N,4,4); protons, beams: (N,4) — all [px, py, pz, E].
        Returns an (N,) float array before thresholding.

        Asked one event at a time this cost 0.335 ms each — 0.098 building the
        features, 0.237 calling the model — and almost none of that was the model
        thinking. It was per-call overhead, and it dominated: on 17M events the
        gate alone was 75 minutes of the 85 the whole chain took. numpy and
        xgboost both amortise that away over a chunk, together by a factor of
        roughly 300.
        """
        X = compute_stage1_features(photons, protons, beams, self.hypothesis)
        return np.asarray(self.model.predict_proba(X)[:, 1], dtype=np.float64)

    def accepts_many(
        self, photons: np.ndarray, protons: np.ndarray, beams: np.ndarray
    ) -> np.ndarray:
        """Return one threshold decision per event."""
        return self.scores_many(photons, protons, beams) >= self.threshold
