"""Run the complete UV/VIS eta-pi0 analysis from pre-analysis files."""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
import shutil
import sys
import textwrap

from calibration.run_manifest import validate_manifest
from graal_common.parallel import available_cpus, validate_workers
from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.energy_binning import EnergyBinning, load_energy_config
from graal_common.physics.channels import get_channel
from observable_extraction.core.binning import PHI_BIN_CHOICES
from observable_extraction.core.kinematics import AZIMUTH_POLICIES
from . import artifact_manifest as cache
from . import logging as console
from .configuration import load_config
from .publication import organize_campaign_reports
from .report_manifest import complete_campaign
from .models import ModeConfig, PipelineError, PipelinePaths, PreflightResult, Stage, ArtifactGroup, flatten_stages, PROFILE_PATTERNS, UV_CHANNELS, VIS_CHANNELS
from .paths import mode_config, build_paths, preflight, pipeline_lock, prepare_output_dirs, validate_test_output, validate_production_output, _replace_test_output, resolve_repo_root
from .planning import build_pipeline_plan
from .execution import execute_cached_plan
from .resources import configure_resources, bounded_runner


def _use_color() -> bool:
    return console.use_color()


def _print_table(title: str, rows: Sequence[tuple[str, str]], *, warning: bool = False) -> None:
    """Render a table within the current terminal width, including long paths."""
    columns = shutil.get_terminal_size(fallback=(80, 24)).columns
    color = _use_color()
    border_code = "\x1b[2;33m" if warning else "\x1b[2;36m"
    title_code = "\x1b[1;33m" if warning else "\x1b[1;36m"
    key_code = "\x1b[33m" if warning else "\x1b[36m"

    def paint(value: str, code: str) -> str:
        return f"{code}{value}\x1b[0m" if color and code else value

    def wrapped(value: str, width: int) -> list[str]:
        return textwrap.wrap(
            value, width=width, break_on_hyphens=False,
            drop_whitespace=False, replace_whitespace=False,
        ) or [""]

    print()
    for line in wrapped(title, max(columns, 1)):
        print(paint(line, title_code))
    if columns < 8:
        for label, value in rows:
            for line in wrapped(f"{label}: {value}", max(columns, 1)):
                print(paint(line, key_code))
        return
    if columns < 56:
        cell_width = columns - 4
        top = f"╭{'─' * (columns - 2)}╮"
        middle = f"├{'─' * (columns - 2)}┤"
        bottom = f"╰{'─' * (columns - 2)}╯"
        print(paint(top, border_code))
        for index, (label, value) in enumerate(rows):
            if index:
                print(paint(middle, border_code))
            for line in wrapped(label, cell_width):
                print(f"{paint('│', border_code)} {paint(f'{line:<{cell_width}}', key_code)} {paint('│', border_code)}")
            for line in wrapped(value, cell_width):
                print(f"{paint('│', border_code)} {line:<{cell_width}} {paint('│', border_code)}")
        print(paint(bottom, border_code), flush=True)
        return

    label_width = min(max(len("Campo"), *(len(label) for label, _ in rows)), max(5, (columns - 7) // 3))
    value_width = columns - label_width - 7
    top = f"╭{'─' * (label_width + 2)}┬{'─' * (value_width + 2)}╮"
    middle = f"├{'─' * (label_width + 2)}┼{'─' * (value_width + 2)}┤"
    bottom = f"╰{'─' * (label_width + 2)}┴{'─' * (value_width + 2)}╯"

    def print_row(label: str, value: str, *, header: bool = False) -> None:
        left_lines = wrapped(label, label_width)
        right_lines = wrapped(value, value_width)
        for index in range(max(len(left_lines), len(right_lines))):
            left = left_lines[index] if index < len(left_lines) else ""
            right = right_lines[index] if index < len(right_lines) else ""
            left_code = "\x1b[1m" if header else key_code
            right_code = "\x1b[1m" if header else ("\x1b[1;33m" if warning else "")
            print(
                f"{paint('│', border_code)} {paint(f'{left:<{label_width}}', left_code)} "
                f"{paint('│', border_code)} {paint(f'{right:<{value_width}}', right_code)} "
                f"{paint('│', border_code)}"
            )

    print(paint(top, border_code))
    print_row("Campo", "Valore", header=True)
    print(paint(middle, border_code))
    for label, value in rows:
        print_row(label, value)
    print(paint(bottom, border_code), flush=True)


def print_preflight_warnings(checked: PreflightResult) -> None:
    if checked.old_preanalysis_inputs:
        _print_table(
            f"Avvisi pre-analisi ({len(checked.old_preanalysis_inputs)})",
            [(f"{index:02d} · oltre 10 giorni", str(path))
             for index, path in enumerate(checked.old_preanalysis_inputs, 1)],
            warning=True,
        )


def print_run_summary(
    config: ModeConfig,
    paths: PipelinePaths,
    args: argparse.Namespace,
    stages: Sequence[Stage | ArtifactGroup],
) -> None:
    """Show the validated campaign configuration before touching its outputs."""
    def relative(path: Path) -> str:
        return str(path.relative_to(config.repo_root) if path.is_relative_to(config.repo_root) else path)

    rows = [
        ("Modalità", config.name),
        ("Repository", str(config.repo_root)),
        ("Input h80", relative(paths.preanalysis_dir)),
        ("Risultati", relative(paths.output_root)),
        ("Flux input", relative(paths.raw_flux)),
        ("Studio flussi", getattr(args, "flux_study", "off")),
        ("Run manifest", relative(paths.manifest)),
        ("Iperparametri BDT", relative(paths.hyperparams)),
        ("Riferimento AJAKA", relative(paths.ajaka_reference)),
        ("Eventi MC/canale", str(config.mc_events)),
    ]
    if getattr(args, "config_file", None) is not None:
        rows.insert(1, ("Configurazione YAML", str(args.config_file.expanduser().resolve())))
    for profile, channels in (("uv", UV_CHANNELS), ("vis", VIS_CHANNELS)):
        grid = load_energy_config(getattr(args, "energy_config", None)).get(
            profile, EnergyBinning(get_beam_profile(profile).energy_edges_gev))
        energy_min, energy_max = grid.energy_range_gev
        channels = tuple(name for name in channels if get_channel(name).production_threshold_gev < energy_max)
        rows.extend((
            (f"{profile.upper()} h80", ", ".join(
                path.name for path in sorted(paths.preanalysis_dir.glob(PROFILE_PATTERNS[profile]))
                if path.is_file()
            )),
            (f"{profile.upper()} energia", f"{energy_min:g}-{energy_max:g} GeV"),
            (f"{profile.upper()} canali MC", ", ".join(channels)),
            (f"{profile.upper()} selected", relative(paths.selected_dir(profile))),
            (f"{profile.upper()} MC", relative(paths.mc_dir(profile))),
            (f"{profile.upper()} BDT", relative(paths.bdt_dir(profile))),
        ))
    rows.extend((
        ("Estrazione", f"ratio + likelihood; azimut {getattr(args, 'azimuth_policy', 'pair_sum')}; phi bins {'best 8/12/16' if getattr(args, 'best_binning', False) else args.phi_bins}; bootstrap 0; workers {getattr(args, 'extraction_workers', 1)}"),
        ("Plot", "UV, VIS e confronto combinato"),
    ))
    if config.name == "production":
        rows.extend((
            ("Cache", "selected, MC, BDT: riuso se validi entro 10 giorni; decisione RUN/SKIP durante esecuzione"),
            ("Forzatura", ", ".join(
                f"force-{name}={'sì' if getattr(args, f'force_{name}') else 'no'}"
                for name in ("selected", "mc", "bdt")
            )),
            ("Scrittura", "intermedi persistenti in results/_cache/; risultati in nuova campagna"),
        ))
    else:
        rows.extend((
            ("Cache", "disattivata; selected, MC e BDT sempre rigenerati"),
            ("Flag force", "ignorati in test_data"),
            ("Sovrascrittura", "intermedi e risultati nella campagna results_test/"),
        ))
    commands = flatten_stages(stages)
    rows.append(("Stage previsti", str(len(commands))))
    rows.extend((f"{index:02d}", stage.name) for index, stage in enumerate(commands, 1))
    _print_table("Riepilogo pipeline", rows)


def confirm_run() -> bool:
    try:
        answer = input("Avviare la pipeline? [s/N]: ")
    except EOFError:
        return False
    return answer.strip().casefold() in {"s", "si", "sì", "y", "yes"}


def build_parser(*, require_mode: bool = True) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config_file", nargs="?", type=Path,
                        help="YAML launch defaults; explicit CLI options take precedence")
    parser.add_argument("--legacy-phase-space-training", action="store_true",
                        help="explicitly use the legacy phase-space MC/training workflow instead of the nominal preset")
    parser.add_argument('--pairing-method', choices=('stage2', 'auto', 'chi2'), default='stage2',
                        help='photon pairing after Stage 1 (default: stage2; auto is an alias)')
    parser.add_argument('--include-chi2-comparison', action=argparse.BooleanOptionalAction, default=False,
                        help='also reconstruct the ungated chi2 reference (default: off)')
    parser.add_argument("--repo-root", type=Path, help="GRAAL checkout containing native resources (required for wheel installs)")
    parser.add_argument(
        "--mode", required=require_mode, choices=("test_data", "production")
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="empty or absent campaign output root",
    )
    parser.add_argument("--cpus", type=int, default=available_cpus(), help="total CPU budget for each active stage")
    parser.add_argument("--extraction-workers", type=lambda value: validate_workers(int(value)), default=1,
                        help="observable extraction processes (default: 1); must not exceed --cpus")
    parser.add_argument("--seed", type=int, default=42, help="reproducible MC and feature master seed")
    parser.add_argument("--color", choices=("auto", "always", "never"), default="auto",
                        help="terminal colors (default: auto); NO_COLOR disables colors in all modes")
    parser.add_argument("--preanalysis-dir", type=Path, help="explicit fresh h80 input directory")
    parser.add_argument("--require-current-preanalysis", action=argparse.BooleanOptionalAction, default=False, help="reject h80 without tagger-discard marker and raw identities")
    parser.add_argument("--force-selected", action=argparse.BooleanOptionalAction, default=False, help="rebuild production selection")
    parser.add_argument("--force-mc", action=argparse.BooleanOptionalAction, default=False, help="regenerate production MC")
    parser.add_argument("--force-bdt", action=argparse.BooleanOptionalAction, default=False, help="retrain production BDT")
    parser.add_argument("--phi-bins", type=int, choices=PHI_BIN_CHOICES, default=12,
                        help="azimuth bins for UV/VIS ratio fits (default: 12)")
    parser.add_argument("--azimuth-policy", choices=AZIMUTH_POLICIES, default="pair_sum",
                        help="pair_sum (default), or experimental complementary azimuth for eta_pi0 and p_eta")
    parser.add_argument("--best-binning", action=argparse.BooleanOptionalAction, default=True,
                        help="select each ratio point from 8/12/16 phi-bin fits (default); --no-best-binning uses --phi-bins")
    parser.add_argument("--energy-config", type=Path, help="JSON UV/VIS energy grids; default: historical bins")
    parser.add_argument("--flux-study", choices=("off", "audit", "study"), default="off",
                        help="optional offline missing-flux stage (default: off)")
    parser.add_argument("--flux-study-metadata", type=Path,
                        help="acquisition conditions and independent exposure JSON")
    parser.add_argument("--check", action="store_true", help="validate and preview without executing or writing campaign output")
    parser.add_argument("--set", action="append", default=[], dest="stage_overrides", metavar="KEY=VALUE",
                        help="typed leaf override for structured YAML (repeatable; applied last)")
    return parser


def parse_args(argv: Sequence[str] | None = None, *, default_repo_root: Path | None = None) -> argparse.Namespace:
    """Merge explicit CLI values over validated YAML defaults, then built-ins."""
    from .configuration import read_config
    from .stage_configuration import normalize_stage_configuration

    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser(require_mode=False)
    args = parser.parse_args(arguments)
    args.stage_configuration = None
    implicit_preset = args.config_file is None and not args.legacy_phase_space_training
    if args.legacy_phase_space_training and args.config_file is not None:
        parser.error("--legacy-phase-space-training cannot be combined with a YAML configuration")
    if implicit_preset:
        checkout = resolve_repo_root(args.repo_root or default_repo_root)
        args.config_file = checkout / "config/pipeline.yaml"
    if args.config_file is not None:
        try:
            values, source_text = read_config(args.config_file)
            if "schema_version" in values:
                if implicit_preset and args.mode is not None:
                    mode = mode_config(args.mode, checkout)
                    values['campaign']['output_dir'] = str(mode.default_output)
                    values['inputs']['preanalysis_dir'] = str(mode.preanalysis_dir)
                # Suppressed defaults distinguish explicit flags, including false/default values.
                explicit_parser = build_parser(require_mode=False)
                for action in explicit_parser._actions:
                    if action.option_strings:
                        action.default = argparse.SUPPRESS
                explicit = vars(explicit_parser.parse_args(arguments))
                explicit.pop("config_file", None)
                explicit.pop("legacy_phase_space_training", None)
                overrides = explicit.pop("stage_overrides", [])
                config = normalize_stage_configuration(
                    values, source=args.config_file, source_text=source_text,
                    cli_overrides=explicit, overrides=overrides,
                )
                args.stage_configuration = config
                for name in ("mode", "repo_root", "output_dir"):
                    setattr(args, name, config.data["campaign"][name])
                for name in ("cpus", "seed", "color"):
                    setattr(args, name, config.data["execution"][name])
                args.check = config.data["execution"]["check_only"]
                flux = config.data["stages"]["flux_study"]
                args.flux_study = flux["mode"] if flux["enabled"] else "off"
                return args
            defaults = load_config(args.config_file, parser._actions)
        except (ValueError, OSError) as exc:
            parser.error(f"{args.config_file}: {exc}")
        parser.set_defaults(**defaults)
        args = parser.parse_args(arguments)
        args.stage_configuration = None
    if args.stage_overrides:
        parser.error("--set requires structured YAML with schema_version: 1")
    if args.mode is None:
        parser.error("--mode is required, either on CLI or as 'mode' in YAML")
    return args


def run(args: argparse.Namespace, *, repo_root: Path | None = None) -> int:
    if getattr(args, "stage_configuration", None) is not None:
        from .staged_workflow import run_stage_configuration
        return run_stage_configuration(args.stage_configuration,
                                       repo_root=repo_root or getattr(args, "repo_root", None),
                                       assume_yes=getattr(args, "yes", False))
    if repo_root is None:
        repo_root = resolve_repo_root(getattr(args, "repo_root", None))
    config = mode_config(args.mode, repo_root)
    if getattr(args, "preanalysis_dir", None) is not None:
        config = replace(config, preanalysis_dir=args.preanalysis_dir.expanduser().resolve())
    cpus = validate_workers(getattr(args, "cpus", 1))
    extraction_workers = validate_workers(getattr(args, "extraction_workers", 1))
    if extraction_workers > cpus:
        raise PipelineError("--extraction-workers must not exceed --cpus")
    paths = build_paths(config, args.output_dir)
    flux_mode = getattr(args, "flux_study", "off")
    flux_metadata = getattr(args, "flux_study_metadata", None)
    if flux_metadata is not None:
        if flux_mode == "off":
            raise PipelineError("--flux-study-metadata requires --flux-study audit or study")
        from flux_studies.metadata import load_metadata
        try:
            load_metadata(flux_metadata, validate_manifest(paths.manifest))
        except (OSError, ValueError) as exc:
            raise PipelineError(f"invalid flux study metadata: {exc}") from exc
    if config.name == "test_data":
        validate_test_output(paths)
    else:
        validate_production_output(paths)
    with (nullcontext() if getattr(args, "check", False) else pipeline_lock(config.repo_root, mode=config.name)):
        if getattr(args, "require_current_preanalysis", False):
            for pattern in PROFILE_PATTERNS.values():
                cache.validate_current_preanalysis(sorted(paths.preanalysis_dir.glob(pattern)))
        checked = preflight(config, paths)
        stages = build_pipeline_plan(config, paths, checked, phi_bins=args.phi_bins,
                                     pairing_method=getattr(args, 'pairing_method', 'stage2'),
                                     include_chi2_comparison=getattr(args, 'include_chi2_comparison', False),
                                     flux_study=flux_mode, flux_study_metadata=flux_metadata,
                                     best_binning=getattr(args, "best_binning", False),
                                     azimuth_policy=getattr(args, "azimuth_policy", "pair_sum"),
                                     energy_binnings=load_energy_config(getattr(args, "energy_config", None)))
        stages = configure_resources(stages, cpus=cpus, seed=getattr(args, "seed", 42),
                                     extraction_workers=extraction_workers)
        console.emit(f"CPU budget: {cpus}; MC/feature master seed: {getattr(args, 'seed', 42)}", "info")
        print_run_summary(config, paths, args, stages)
        print_preflight_warnings(checked)
        if getattr(args, "check", False):
            return 0
        if not confirm_run():
            console.emit("Pipeline annullata.", "warning")
            return 0
        publication = _replace_test_output(paths) if config.name == "test_data" else nullcontext()
        with publication:
            prepare_output_dirs(paths)
            execute_cached_plan(
                stages, config, paths,
                force_selected=args.force_selected,
                force_mc=args.force_mc,
                force_bdt=args.force_bdt,
                cpus=cpus, runner=bounded_runner,
            )
            organize_campaign_reports(paths.output_root)
            complete_campaign(paths.output_root, repo_root=paths.repo_root, mode=config.name)
    console.emit(f"\nPipeline complete: {paths.output_root}", "success")
    return 0


def main(argv: Sequence[str] | None = None, *, default_repo_root: Path | None = None) -> int:
    try:
        args = parse_args(argv, default_repo_root=default_repo_root)
    except PipelineError as exc:
        console.emit(f"ERROR: {exc}", "error", stream=sys.stderr)
        return 1
    if args.repo_root is None:
        args.repo_root = default_repo_root
    with console.color_mode(args.color):
        try:
            return run(args)
        except KeyboardInterrupt:
            console.emit("ERROR: pipeline interrupted", "error", stream=sys.stderr)
            return 130
        except PipelineError as exc:
            console.emit(f"ERROR: {exc}", "error", stream=sys.stderr)
            return 1
