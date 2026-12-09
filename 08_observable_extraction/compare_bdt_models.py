"""Compare frozen Stage-1 models on reconstructions of identical selected inputs.

Run with ``python -m observable_extraction.compare_bdt_models --help``.
Both estimators use the explicit common energy interval, one exposure universe
and paired run resampling. The resulting differences are diagnostic evidence.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
import ROOT

from calibration.calibration_qa import load_calibration_qa, sha256_file
from calibration.run_manifest import validate_manifest
from calibration.run_quality import DEFAULT_RUN_QUALITY_PATH, load_run_quality
from graal_common.io.filesystem import atomic_output_directory
from graal_common.parallel import validate_workers
from graal_common.physics.beam_profiles import BEAM_PROFILES, get_beam_profile
from graal_common.physics.channels import M_PROTON
from graal_common.physics.energy_binning import EnergyBinning, load_energy_config
from graal_common.stage1.artifacts import Stage1ArtifactPaths, Stage1Provenance
from graal_common.stage1.features import FEATURE_NAMES_S1
from observable_extraction.calibration.flux_v2 import load_exposures
from observable_extraction.comparison import compare_samples, extract_comparison_samples
from observable_extraction.core.gate_comparison import align_points
from observable_extraction.core.kinematics import AZIMUTH_POLICIES, validate_azimuth_policy
from observable_extraction.core.periods import partition_runs, selection_audit
from observable_extraction.io.reconstructed_events import read_comparison_sample, read_run_universe, select_sigma_events
from observable_extraction.io.root_output import write_comparison_root
from observable_extraction.plotting.comparison import write_comparison_pdf
from reconstruction.runtime.provenance import file_identities, require_chi2_pairing, validate_energy_domain


NAMES = ("baseline", "candidate")
TREE = "reco_eta_pi0_bdt"


def load_bundle_identity(directory):
    """Read an immutable artifact identity and its declared inference contract."""
    artifacts = Stage1ArtifactPaths.from_directory(directory)
    identities = file_identities((artifacts.model, artifacts.threshold, artifacts.provenance))
    provenance = Stage1Provenance.from_json(artifacts.provenance.read_text())
    if (provenance.signal_channel != "eta_pi0" or provenance.hypothesis != "eta_pi0"
            or provenance.feature_names != tuple(FEATURE_NAMES_S1)):
        raise ValueError("model requires eta_pi0 and the canonical Stage-1 feature order")
    threshold = float(artifacts.threshold.read_text().strip())
    if not np.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("invalid Stage-1 threshold")
    domain = dict(beam_profile=provenance.beam_profile, energy_range_gev=None)
    if provenance.energy_min_gev is not None:
        domain["energy_range_gev"] = [provenance.energy_min_gev, provenance.energy_max_gev]
    if provenance.shared_training is not None:
        domain["supported_profiles"] = provenance.shared_training["supported_profiles"]
    return dict(identities=identities, threshold=threshold, domain=domain,
                provenance=json.loads(provenance.to_json()))


def _identity_signature(identities, *, filenames=False):
    if not isinstance(identities, list) or not identities:
        raise ValueError("missing file identities")
    result = []
    for item in identities:
        if (not isinstance(item, dict) or not isinstance(item.get("path"), str)
                or not item["path"] or type(item.get("size")) is not int
                or item["size"] < 0 or not isinstance(item.get("sha256"), str)
                or not item["sha256"]):
            raise ValueError("invalid file identity")
        path = Path(item["path"]).name if filenames else item["path"]
        result.append((path, item["size"], item["sha256"]))
    if len({row[0] for row in result}) != len(result):
        raise ValueError("duplicate file identity")
    return sorted(result)


def _input_universe(record):
    rows = record.get("counts_by_run_state")
    if not isinstance(rows, list) or not rows:
        raise ValueError("missing inclusive run/state universe")
    universe = {}
    for row in rows:
        if not isinstance(row, dict) or any(type(row.get(key)) is not int
                                             for key in ("run", "polarization", "input")):
            raise ValueError("invalid inclusive run/state universe")
        key = row["run"], row["polarization"]
        if row["run"] <= 0 or row["input"] < 0 or key in universe:
            raise ValueError("invalid or duplicate inclusive run/state universe")
        counts = {field: row[field] for field in ("input", "raw_input", "skipped_no_tagger") if field in row}
        if any(type(value) is not int or value < 0 for value in counts.values()):
            raise ValueError("invalid acquisition input counters")
        universe[key] = counts
    return universe


def validate_model_comparison(records, bundles, profile, energy_range):
    """Certify the shared analysis while binding each gate to its actual bundle."""
    selections = []
    universes = []
    for name in NAMES:
        record, bundle = records[name], bundles[name]
        require_chi2_pairing(record)
        if record.get("schema") != 2 or record.get("selection_algorithm") != "pairing_missing_mass":
            raise ValueError("comparison requires schema 2 / pairing_missing_mass")
        if record.get("channel") != "eta_pi0" or record.get("input_tree") != "h85":
            raise ValueError("comparison requires eta_pi0 reconstructions of the same h85 boundary")
        if record.get("output_tree") != TREE:
            raise ValueError("comparison requires the certified Stage-1 BDT output tree")
        validate_energy_domain(record, profile, energy_range, requires_bdt=True)
        validate_energy_domain(record, profile, record["selection"]["energy_range_gev"], requires_bdt=True)
        if record.get("bdt_domain") != bundle["domain"]:
            raise ValueError(f"{name} reconstruction domain differs from supplied model provenance")
        if (_identity_signature(record.get("model_inputs"), filenames=True)
                != _identity_signature(bundle["identities"], filenames=True)):
            raise ValueError(f"{name} reconstruction does not bind to the supplied bundle")
        selection = dict(record.get("selection", {}))
        if selection.pop("bdt_threshold", None) != bundle["threshold"]:
            raise ValueError(f"{name} reconstruction threshold differs from the supplied bundle")
        selection.pop("energy_range_gev", None)
        selections.append(selection)
        universes.append(_input_universe(record))
        for key in ("inputs", "source_files"):
            _identity_signature(record.get(key))
        for detector in ("forward", "central"):
            if not record.get(f"{detector}_pid_policies"):
                raise ValueError(f"missing {detector} PID policy provenance")
    baseline, candidate = (records[name] for name in NAMES)
    for key in ("inputs", "source_files"):
        if _identity_signature(baseline[key]) != _identity_signature(candidate[key]):
            raise ValueError(f"different reconstruction {key}")
    for detector in ("forward", "central"):
        key = f"{detector}_pid_policies"
        if baseline[key] != candidate[key]:
            raise ValueError(f"different reconstruction {key}")
    approved = dict(chi2_cut=10., chi2_resolution_relative=.08,
                    missing_mass_window_gev=.06, partner_mass_gev=M_PROTON,
                    photons="first_four_of_at_least_four", protons="exactly_one")
    if selections[0] != selections[1] or any(selections[0].get(key) != value for key, value in approved.items()):
        raise ValueError("reconstruction selection differs or departs from approved cuts")
    if universes[0] != universes[1]:
        raise ValueError("different inclusive run/state input universe")
    return dict(common_energy_range_gev=list(energy_range), shared_selection=selections[0],
                thresholds={name: bundles[name]["threshold"] for name in NAMES},
                input_run_states=[dict(run=run, polarization=state, **counts)
                                  for (run, state), counts in sorted(universes[0].items())])


def run(args):
    azimuth_policy = validate_azimuth_policy(getattr(args, "azimuth_policy", "pair_sum"))
    workers = validate_workers(args.workers)
    if args.replicas < 2:
        raise ValueError("at least two paired diagnostic replicas required")
    if args.output_dir.exists():
        raise FileExistsError(f"preserve existing study; choose a new output directory: {args.output_dir}")
    profile = get_beam_profile(args.profile)
    configured = load_energy_config(args.energy_config)
    if args.energy_edges is None and args.profile not in configured:
        raise ValueError("declare the explicit common energy interval with --energy-edges "
                         "or --energy-config containing the selected profile")
    grid = (EnergyBinning(args.energy_edges).validate_profile(profile)
            if args.energy_edges is not None else configured[args.profile])
    model_dirs = {name: getattr(args, f"{name}_model_dir") for name in NAMES}
    paths = [args.baseline, args.candidate, args.flux_file, args.run_manifest, DEFAULT_RUN_QUALITY_PATH]
    for directory in model_dirs.values():
        artifacts = Stage1ArtifactPaths.from_directory(directory)
        paths.extend((artifacts.model, artifacts.threshold, artifacts.provenance))
    if args.flux_qa:
        paths.append(args.flux_qa)
    if args.energy_config:
        paths.append(args.energy_config)
    identities = file_identities(set(paths))
    repo = Path(__file__).resolve().parents[1]
    code_paths = sorted(path for directory in ("00_common", "05_reconstruction", "06_calibration", "08_observable_extraction")
                        for path in (repo / directory).rglob("*.py") if "tests" not in path.parts)
    sources = file_identities(code_paths)
    bundles = {name: load_bundle_identity(directory) for name, directory in model_dirs.items()}
    events, records = {}, {}
    for name in NAMES:
        events[name], records[name] = read_comparison_sample(getattr(args, name), TREE)
    contract = validate_model_comparison(records, bundles, args.profile, grid.energy_range_gev)
    runs = {row["run"] for row in contract["input_run_states"]}
    cutflows = {}
    for name in NAMES:
        inclusive_runs, cutflows[name] = read_run_universe(getattr(args, name))
        if inclusive_runs != runs or not set(map(int, events[name].run_number)).issubset(runs):
            raise ValueError(f"{name} inclusive universe omits reconstructed events")
        observed = Counter(zip(map(int, events[name].run_number), map(int, events[name].polarization)))
        declared = {(row["run"], row["polarization"]): row for row in cutflows[name]}
        if not observed.keys() <= declared.keys():
            raise ValueError(f"{name} reconstructed run/state counts fall outside the inclusive universe")
        for key, row in declared.items():
            if observed[key] > row["input"]:
                raise ValueError(f"{name} reconstructed counts exceed inclusive input counts")
            if "written" in row and (type(row["written"]) is not int or row["written"] != observed[key]):
                raise ValueError(f"{name} written counts disagree with reconstructed events")
    groups = partition_runs(validate_manifest(args.run_manifest), runs,
                            target=profile.target, beam_type=profile.beam_type)
    periods = {run: period for period, members in groups.items() for run in members}
    calibration_qa = (load_calibration_qa(args.flux_qa, args.flux_file,
                                         expected_inputs={"manifest": sha256_file(args.run_manifest)})
                      if args.flux_qa else None)
    quality = load_run_quality()
    flux_audit = {}
    exposures = load_exposures(args.flux_file, manifest_path=args.run_manifest, run_numbers=runs,
                              polarization_model=profile.polarization, target=profile.target,
                              beam_type=profile.beam_type, energy_range=grid.energy_range_gev,
                              audit=flux_audit, allow_empty=True, run_quality=quality)
    samples = {name: select_sigma_events(event, exposures, energy_range=grid.energy_range_gev,
                                         drop_missing=True, run_quality=quality)
               for name, event in events.items()}
    report, arrays = compare_samples(samples, exposures, periods, grid.edges_gev,
                                     replicas=args.replicas, seed=args.seed, workers=workers, azimuth_policy=azimuth_policy)
    per_period = {}
    for period, members in groups.items():
        period_exposures = {key: exposure for key, exposure in exposures.items() if exposure.run_number in members}
        period_samples = {name: event.take(np.isin(event.run_number, members)) for name, event in samples.items()}
        fitted = extract_comparison_samples(period_samples, period_exposures, grid.edges_gev, workers=workers, azimuth_policy=azimuth_policy)
        per_period[period] = dict(event_counts={name: len(event) for name, event in period_samples.items()},
                                  rows=align_points(fitted["baseline"], fitted["candidate"], grid.edges_gev,
                                                    sample_names=NAMES),
                                  delta_uncertainty="unavailable per period")
    report.update(profile=args.profile, selection=contract, inputs=identities, source_files=sources, azimuth_policy=azimuth_policy,
                  command=list(sys.argv), reconstruction_provenance=records, frozen_bundles=bundles,
                  reconstruction_cutflow=cutflows, periods=per_period, flux_audit=flux_audit,
                  run_quality=quality, calibration_qa=calibration_qa,
                  preselection_audit={name: selection_audit(event, exposures, grid.energy_range_gev,
                                                           run_quality=quality) for name, event in events.items()},
                  excluded_runs_without_exposure=sorted(runs - set(report["exposure_universe"])),
                  versions=dict(python=sys.version, numpy=np.__version__, root=ROOT.gROOT.GetVersion()))
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        (output / "study.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")
        np.savez_compressed(output / "paired_replicas.npz", **arrays)
        write_comparison_root(output / "comparison.root", report)
        write_comparison_pdf(output / "comparison.pdf", report)
        if identities != file_identities(set(paths)) or sources != file_identities(code_paths):
            raise RuntimeError("inputs or analysis source changed during study; rerun against stable files")
    print(f"Saved {args.output_dir}; coverage {report['coverage']}", flush=True)
    return report


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--azimuth-policy", choices=AZIMUTH_POLICIES, default="pair_sum")
    for name in NAMES:
        parser.add_argument(f"--{name}", type=Path, required=True, help=f"frozen {name} reconstruction ROOT")
        parser.add_argument(f"--{name}-model-dir", type=Path, required=True)
    parser.add_argument("--profile", choices=BEAM_PROFILES, required=True)
    parser.add_argument("--energy-config", type=Path,
                        help="JSON declaring common energy_edges_gev for the selected profile")
    parser.add_argument("--energy-edges", type=float, nargs="+", metavar="GEV",
                        help="explicit common energy edges; overrides energy config")
    parser.add_argument("--flux-file", type=Path, required=True)
    parser.add_argument("--flux-qa", type=Path, help="calibrated-flux QA sidecar with content/manifest binding")
    parser.add_argument("--run-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--replicas", type=int, default=64)
    parser.add_argument("--seed", type=int, default=20261112)
    parser.add_argument("--workers", type=int, default=1)
    return parser


def main(argv=None):
    return run(build_parser().parse_args(argv))


if __name__ == "__main__":
    main()
