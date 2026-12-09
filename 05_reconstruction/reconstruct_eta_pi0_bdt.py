#!/usr/bin/env python3
"""Reconstruction of gamma p -> p eta pi0 behind the stage-1 BDT gate.

Pairing uses the selected profile-specific Stage-2 ranker after Stage 1 for UV
and VIS, with Geant4 or phase-space gates. --pairing-method chi2 explicitly
selects Stage-1 gating followed by chi2 for comparison.

Run:
    python -m reconstruction.reconstruct_eta_pi0_bdt --profile uv --input-dir results/_cache/03_selected/uv
"""
import argparse
from pathlib import Path

from graal_common.physics.beam_profiles import BEAM_PROFILES, get_beam_profile
from graal_common.physics.energy_binning import add_energy_arguments, energy_binning_from_args
from reconstruction.runtime.cli_options import (
    add_common_reconstruction_arguments,
    reco_config_from_args,
)
from reconstruction.runtime.reco_core import AUTO_TREE, RecoConfig, run_reconstruction
from reconstruction.core.reco_physics import ETA_PI0, PARTNER_MASSES, partner_mass
from reconstruction.runtime.stage1_gate import MODEL_VARIANTS, Stage1Gate, resolve_model_dir


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_common_reconstruction_arguments(
        p,
        default_output_file=Path("results/reco/reco_eta_pi0_bdt.root"),
        partner_help="recoil partner of the eta-pi0 system; sets the missing-"
        "mass the cut centres on (default proton)",
    )
    p.add_argument("--model-dir", type=Path,
                   help="explicit bundle folder; overrides --bdt-variant")
    p.add_argument("--bdt-variant", choices=MODEL_VARIANTS, default="geant4",
                   help="profile-specific validated BDT (default: geant4)")
    p.add_argument("--profile", choices=BEAM_PROFILES, default=None)
    p.add_argument("--pairing-method", choices=("auto", "chi2", "stage2"), default="stage2",
                   help="stage2 (default): require the selected UV/VIS ranker; "
                        "auto: alias for stage2; chi2: Stage-1 gate with chi2 pairing")
    p.add_argument("--stage2-model-dir", type=Path, default=None,
                   help="explicit selected Stage-2 bundle; implies Stage-2 and requires explicit profile, "
                        "workers=1 and exactly four photons after Stage 1")
    add_energy_arguments(p)
    args = p.parse_args()
    if args.stage2_model_dir is not None and args.pairing_method == "chi2":
        p.error("cannot combine --pairing-method chi2 with --stage2-model-dir")
    if args.stage2_model_dir is not None or args.pairing_method in ("auto", "stage2"):
        if args.profile is None:
            p.error("Stage-2 requires explicit --profile uv|vis")
        if args.workers != 1:
            p.error("Stage-2 reconstruction is serial only (--workers 1)")

    try:
        args.model_dir = resolve_model_dir(
            args.profile, args.bdt_variant, args.model_dir,
            repo_root=Path(__file__).resolve().parents[1],
        )
    except ValueError as exc:
        p.error(str(exc))
    gate = Stage1Gate.load(args.model_dir)
    # The model must have been trained to find what this script reconstructs.
    # It would score a model trained on any other final state just as happily.
    gate.check_hypothesis(ETA_PI0.hypothesis)
    profile = get_beam_profile(args.profile) if args.profile else None
    grid = energy_binning_from_args(args, args.profile)
    if profile is not None:
        gate.check_profile(profile, energy_range_gev=grid.energy_range_gev)

    cfg = reco_config_from_args(
        args,
        output_tree="reco_eta_pi0_bdt",
    )
    cfg.model_dir = args.model_dir
    cfg.stage2_model_dir = args.stage2_model_dir
    cfg.pairing_method = args.pairing_method
    if profile is not None:
        cfg.energy_range_gev = grid.energy_range_gev
        cfg.beam_profile = args.profile
    run_reconstruction(cfg, ETA_PI0, gate=gate)


if __name__ == "__main__":
    main()
