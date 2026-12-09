#!/usr/bin/env python3
"""Broad BDT-gated eta-pi0 reconstruction for background sidebands.

Keeps same topology guards, Stage-1 model, and best-pairing algorithm as
nominal BDT reconstruction. Disables the chi-square ceiling and
missing-mass window so raw eta mass, pi0 mass, and proton missing-mass
sidebands remain available downstream.
"""

import argparse
from pathlib import Path

from graal_common.physics.beam_profiles import BEAM_PROFILES, get_beam_profile
from graal_common.physics.energy_binning import add_energy_arguments, energy_binning_from_args
from reconstruction.core.reco_physics import ETA_PI0
from reconstruction.runtime.cli_options import (
    add_common_reconstruction_arguments,
    reco_config_from_args,
)
from reconstruction.runtime.reco_core import run_reconstruction
from reconstruction.runtime.stage1_gate import MODEL_VARIANTS, Stage1Gate, resolve_model_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_reconstruction_arguments(
        parser,
        default_output_file=Path(
            "results/reco/reco_eta_pi0_bdt_sideband.root"
        ),
        partner_help="recoil partner of the eta-pi0 system",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        help="explicit bundle folder; overrides --bdt-variant",
    )
    parser.add_argument("--bdt-variant", choices=MODEL_VARIANTS, default="geant4",
                        help="profile-specific validated BDT (default: geant4)")
    parser.set_defaults(
        chi2_cut=float("inf"),
        missing_mass_window=0.0,
    )
    parser.add_argument("--profile", choices=BEAM_PROFILES, default=None)
    parser.add_argument("--pairing-method", choices=("auto", "chi2", "stage2"), default="stage2",
                        help="stage2 (default): require the selected UV/VIS ranker; "
                             "auto: alias for stage2; chi2: Stage-1 gate with chi2 pairing")
    parser.add_argument("--stage2-model-dir", type=Path, default=None,
                        help="explicit selected Stage-2 bundle; implies Stage-2 and requires explicit profile, "
                             "workers=1 and exactly four photons after Stage 1")
    add_energy_arguments(parser)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.stage2_model_dir is not None and args.pairing_method == "chi2":
        parser.error("cannot combine --pairing-method chi2 with --stage2-model-dir")
    if args.stage2_model_dir is not None or args.pairing_method in ("auto", "stage2"):
        if args.profile is None:
            parser.error("Stage-2 requires explicit --profile uv|vis")
        if args.workers != 1:
            parser.error("Stage-2 reconstruction is serial only (--workers 1)")
    try:
        args.model_dir = resolve_model_dir(
            args.profile, args.bdt_variant, args.model_dir,
            repo_root=Path(__file__).resolve().parents[1],
        )
    except ValueError as exc:
        parser.error(str(exc))
    gate = Stage1Gate.load(args.model_dir)
    gate.check_hypothesis(ETA_PI0.hypothesis)
    config = reco_config_from_args(
        args,
        output_tree="reco_eta_pi0_bdt_sideband",
    )
    grid = energy_binning_from_args(args, args.profile)
    config.model_dir = args.model_dir
    config.stage2_model_dir = args.stage2_model_dir
    config.pairing_method = args.pairing_method
    if grid is not None:
        gate.check_profile(get_beam_profile(args.profile), energy_range_gev=grid.energy_range_gev)
        config.energy_range_gev = grid.energy_range_gev
        config.beam_profile = args.profile
    run_reconstruction(config, ETA_PI0, gate=gate)


if __name__ == "__main__":
    main()
