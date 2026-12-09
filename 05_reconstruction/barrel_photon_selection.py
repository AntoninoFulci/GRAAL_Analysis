"""Score measured barrel-photon hypotheses with the standard UV ηπ⁰ selection."""

from pathlib import Path

import numpy as np

from graal_common.physics.beam_profiles import UV_PROFILE
from graal_common.physics.pairing import best_pairing
from graal_common.stage1.artifacts import Stage1ArtifactPaths
from reconstruction.core.event_logic import EventInput, PairingCuts, ReconstructedEvent, reconstruct_event
from reconstruction.core.reco_physics import ETA_PI0
from reconstruction.runtime.provenance import file_identities
from reconstruction.runtime.stage1_gate import Stage1Gate


def score_hypotheses(photons, protons, beams, model_dir: Path):
    """Evaluate matched four-photon hypotheses; four-vectors are [px, py, pz, E] in GeV."""
    photons, protons, beams = (np.asarray(a, dtype=np.float64) for a in (photons, protons, beams))
    if photons.ndim != 3 or photons.shape[1:] != (4, 4):
        raise ValueError("Expected four photon four-vectors per event")
    if protons.shape != beams.shape or beams.shape != (len(photons), 4):
        raise ValueError("Expected one proton and one beam four-vector per event")
    if not all(np.isfinite(values).all() for values in (photons, protons, beams)):
        raise ValueError("Photon-probe scoring requires finite measured four-vectors")
    low, high = UV_PROFILE.energy_range_gev
    if np.any((beams[:, 3] < low) | (beams[:, 3] > high)):
        raise ValueError("Photon-probe scoring requires a beam inside the UV test window")

    paths = Stage1ArtifactPaths.from_directory(model_dir)
    inputs = [paths.model, paths.threshold, paths.provenance]
    identities = file_identities(inputs)
    gate = Stage1Gate.load(Path(model_dir))
    gate.check_hypothesis(ETA_PI0.hypothesis)
    if gate.supported_profiles is None and gate.energy_range_gev is not None:
        # A single-profile bundle has an exact training domain. Our test window
        # can occupy a subset, as in the frozen 0.93–1.50 GeV UV campaign.
        gate.check_profile(UV_PROFILE, energy_range_gev=gate.energy_range_gev)
        if not gate.energy_range_gev[0] <= low < high <= gate.energy_range_gev[1]:
            raise ValueError("Stage-1 model does not cover the full photon-probe window")
    else:
        gate.check_profile(UV_PROFILE, energy_range_gev=(low, high))
    if not np.isfinite(gate.threshold) or not 0 <= gate.threshold <= 1:
        raise ValueError("Invalid Stage-1 threshold")
    if identities != file_identities(inputs):
        raise ValueError("Stage-1 inputs changed while loading photon-probe selection")

    scores = gate.scores_many(photons, protons, beams) if len(photons) else np.empty(0)
    cuts = PairingCuts()
    accepted = np.zeros(len(scores), dtype=bool)
    for i, (gamma, proton, beam) in enumerate(zip(photons, protons, beams)):
        # Run, polarization and strip are carried to output by the caller.
        # These identifiers and the neutron do not enter the pairing decision.
        event = EventInput(gamma, proton, np.zeros(4), beam, 0, 0, 0.0)
        decision = reconstruct_event(event, ETA_PI0, cuts, pairing_fn=best_pairing)
        accepted[i] = isinstance(decision, ReconstructedEvent)
    return {
        "stage1_score": scores.tolist(),
        "pass_chi2": accepted.tolist(),
        "pass_bdt": (accepted & (scores >= gate.threshold)).tolist(),
    }, {
        "model_inputs": identities, "threshold": gate.threshold, "signal_channel": gate.signal_channel,
        "beam_profile": UV_PROFILE.name, "energy_range_gev": [low, high],
        "selection_algorithm": "pairing_missing_mass", "chi2_cut": cuts.chi2_cut,
        "partner_mass_gev": cuts.partner_mass, "missing_mass_window_gev": cuts.missing_mass_window,
    }
