"""Fixtures for the charged PID report. No h70 payloads are used."""
from array import array
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json

import numpy as np
import pytest
import ROOT

from calibration.run_manifest import RunRecord, write_manifest
from calibration.run_quality import load_run_quality
from graal_common.io.raw_tracks import RawTrackWriter
from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.channels import M_PROTON
from observable_extraction.beam_asymmetry import build_parser as extraction_parser, run as extract
from observable_extraction.calibration.flux_v2 import load_exposures
from observable_extraction.core.binning import PAIR_NAMES, PHI_EDGES_RAD, pair_mass_edges
from observable_extraction.core.energy_audit import energy_bin_inventory
from observable_extraction.core.models import FitDiagnostics, SIGMA_FLUX_POLICY, SigmaPoint
from observable_extraction.io.reconstructed_events import read_reconstructed
from observable_extraction.io.root_output import (
    OutputPoint, RootOutputPayload, ordered_point_keys, write_root_output,
)
from observable_extraction.period_workflow import _period_metadata
from reconstruction.runtime.provenance import file_identities

ARMS = ("cuts", "ml")
RUNS = (811, 812)
EDGES = (1.1, 1.2, 1.3, 1.4, 1.5)
PERIOD = "1998_uv"
TREE = "reco_eta_pi0_chi2"
STATE = {0: 1, 1: 2, 2: 2, 3: 0, 4: 1}
REPO = Path(__file__).resolve().parents[1]


def _named(name, metadata):
    ROOT.TNamed(name, json.dumps(metadata)).Write("", ROOT.TObject.kOverwrite)


def _identity(path):
    return file_identities([path])[0]


def _policy(detector, *, ml=False):
    if not ml:
        return {"name": "data_period", "input_kind": "data", "algorithm": "TCutG",
                "source_sha256": "f" * 64}
    return {
        "name": "ml", "requested": "ml", "algorithm": "in_memory_callback",
        "precedence": "adapter_booleans", "model": {"name": detector, "version": "1", "sha256": "b" * 64},
        "runtime": {"name": "fixture", "version": "1", "config": {}}, "domain": {"target": "P"},
        "decision": {"rule": "larger calibrated score", "thresholds": {"proton": .6, "pion": .6}},
        "features": [{"name": "dedx", "unit": "MeV", "transform": "identity", "missingness": "nan"}],
        "controls": {"id": "fixture-controls"}, "splits": {"id": "fixture-split"},
        "input_identity": {"id": "fixture-training-input"},
    }


def _argmax_policy(detector):
    policy = _policy(detector, ml=True)
    policy["controls"].update(
        study_kind="exploratory_weak_kinematic", label_status="provisional_weak_kinematic",
        operating_point_kind="uncalibrated_argmax_sensitivity", calibration_gate_passed=False,
        primary_calibration_receipt_sha256="d" * 64, diagnostic_protocol_sha256="e" * 64,
    )
    policy["decision"] = dict(rule="exclusive_thresholds_else_data_period",
                              thresholds={"proton": .5, "pion": .5}, fallback="data_period")
    return policy


def _route(detector, run, kind, proton, pion, outside, ambiguous=0, invalid=0):
    return dict(detector=detector, run=run, type_or_association=kind,
                candidates=proton+pion+outside+ambiguous+invalid, ml_proton=proton, ml_pion=pion,
                fallback_unsupported_domain=outside, fallback_ambiguous_score=ambiguous,
                fallback_invalid_signal=invalid)


def _event_state(entry):
    return STATE[entry] if entry in STATE else (1 + ((entry - 5) // 12) % 2)


def _acquisition(arm, defect, dense, argmax=False, period=PERIOD):
    inputs, counts, states = [], [], []
    for run in RUNS:
        source = f"/synthetic/acquisition/{period}/run{run}.root"
        digest = "c" * 64 if run == 811 else "d" * 64
        if arm == "ml" and run == 811 and defect == "digest":
            digest = "e" * 64
        inputs.append({"path": source, "size": 123, "sha256": digest, "mtime_ns": 0})
        extra = 24 if dense and run == 811 else 0
        rows = [{"run": run, "polarization": state, "input": count, "skipped_no_tagger": skipped}
                for state, count, skipped in ((0, 1, 0), (1, 2 + extra, 0), (2, 3 + extra, 1))]
        states.extend(rows)
        counts.append(dict(source=source, input=6 + 2 * extra, skipped_no_tagger=1,
                           written=5 + 2 * extra, input_run_states=rows))
    forward, central = _policy("forward"), _policy("central", ml=arm == "ml")
    if argmax and arm == "ml":
        forward, central = _argmax_policy("forward"), _argmax_policy("central")
        counts[0]["pid_candidate_counts"] = [
            _route("central", RUNS[0], 13, 2, 3, 1, ambiguous=1),
            _route("forward", RUNS[0], 5, 0, 0, 3),
            _route("forward", RUNS[0], 6, 1, 1, 0),
        ]
        counts[1]["pid_candidate_counts"] = [
            _route("central", RUNS[1], 13, 1, 1, 0, invalid=1),
        ]
        if defect == "argmax_conflict":
            forward["controls"]["diagnostic_protocol_sha256"] = "f" * 64
        if defect == "argmax_partial":
            del forward["controls"]["operating_point_kind"]
        if defect == "argmax_mixed_legacy":
            forward = _policy("forward", ml=True)
        if defect == "argmax_decision":
            central["decision"]["thresholds"]["pion"] = .6
        if defect == "route_wrong_run":
            counts[0]["pid_candidate_counts"][0]["run"] = RUNS[1]
        if defect == "route_no_tagger_entries":
            counts[1].update(written=0, skipped_no_tagger=6)
            for state in counts[1]["input_run_states"]:
                state["skipped_no_tagger"] = state["input"]
        if defect == "route_wrong_detector":
            forward = _policy("forward")
        if defect == "route_bad_total":
            counts[0]["pid_candidate_counts"][0]["candidates"] += 1
        if defect == "route_bool":
            counts[0]["pid_candidate_counts"][1]["ml_proton"] = False
        if defect == "route_duplicate":
            counts[1]["pid_candidate_counts"].append(dict(counts[1]["pid_candidate_counts"][0]))
        if defect == "route_missing":
            del counts[1]["pid_candidate_counts"]
    return dict(
        schema=1, acquisition=period, tagger_policy="discard_zero", inputs=inputs, counts=counts,
        input_run_states=states, forward_pid_policy=forward, central_pid_policy=central,
        forward_pid_policies={period: forward}, central_pid_policies={period: central},
        source_sha256="f" * 64, sources=[],
    )


def _reconstruction(base, arm, entries, defect, *, dense, argmax=False, strips=None, profile="uv"):
    beam = get_beam_profile(profile)
    acquisition = _acquisition(arm, defect, dense, argmax=argmax, period=f"1998_{profile}")
    strips = {} if strips is None else strips
    selected_path = base / arm / "h85.root"
    selected_path.parent.mkdir()
    reco_path = base / arm / "reco.root"
    selection = dict(chi2_cut=10., chi2_resolution_relative=.08, missing_mass_window_gev=.06,
                     partner_mass_gev=M_PROTON, energy_range_gev=list(beam.energy_range_gev),
                     photons="first_four_of_at_least_four", protons="exactly_one", bdt_threshold=None)
    if defect == "selection" and arm == "ml":
        selection["chi2_cut"] = 9.
    source_files = [_identity(REPO / "05_reconstruction/runtime/provenance.py")]
    if defect == "source" and arm == "ml":
        source_files[0]["sha256"] = "a" * 64
    for path, name in [(selected_path, "h85"), (reco_path, TREE)]:
        output = ROOT.TFile(str(path), "RECREATE")
        tree = ROOT.TTree(name, name)
        tracks = RawTrackWriter(tree)
        ints = {field: array("i", [0]) for field in ("RunNumber", "Polarization", "n_photons_input")}
        floats = {field: array("f", [0.]) for field in ("Xstrip", "eta_mass", "pi0_mass")}
        vectors = {field: ROOT.TLorentzVector() for field in
                   ("eta", "pi0", "beam", "proton", "missing",
                    "eta_gamma1", "eta_gamma2", "pi0_gamma1", "pi0_gamma2")}
        for field, value in ints.items():
            tree.Branch(field, value, f"{field}/I")
        for field, value in floats.items():
            tree.Branch(field, value, f"{field}/F")
        for field, value in vectors.items():
            tree.Branch(field, value)
        for entry in entries:
            track_entry = 0 if defect == "duplicate" and arm == "ml" and entry == 4 and name == TREE else entry
            fields = dict(Nass_3=0, Nparf=0, N_traf=0, Nparf_strange=0, RawSourceEntry=track_entry,
                          RawSourceFile=acquisition["inputs"][0]["path"], Itipo_track=(), Index_trf=(), Iass_trf=())
            tracks.assign(fields)
            ints["RunNumber"][0], ints["Polarization"][0], ints["n_photons_input"][0] = 811, _event_state(entry), 4
            floats["Xstrip"][0] = strips.get(entry, 50 if entry != 2 else 1)
            eta_mass = .55 if defect == "neutral" and arm == "ml" and entry == 0 else .54
            vectors["eta"].SetPxPyPzE(0, 0, 0, eta_mass)
            vectors["pi0"].SetPxPyPzE(0, 0, 0, .135)
            for meson, mass in (("eta", eta_mass), ("pi0", .135)):
                for index, sign in ((1, 1), (2, -1)):
                    vectors[f"{meson}_gamma{index}"].SetPxPyPzE(sign * mass / 2, 0, 0, mass / 2)
            energy = 1.25 if profile == "uv" else 1.0
            vectors["beam"].SetPxPyPzE(0, 0, energy, energy)
            phi = ((entry - 5) % 12) * np.pi / 6 if dense else 0.
            pt = .2 if arm == "ml" else .1
            vectors["proton"].SetPxPyPzE(pt * np.cos(phi), pt * np.sin(phi), .05, .97)
            vectors["missing"].SetPxPyPzE(0, 0, 0, M_PROTON)
            floats["eta_mass"][0], floats["pi0_mass"][0] = eta_mass, .135
            tree.Fill()
        tree.Write()
        if name == "h85":
            _named("preanalysis_provenance", acquisition)
        else:
            identity = _identity(selected_path)
            by_state = Counter(_event_state(entry) for entry in entries)
            cutflow = []
            for row in acquisition["input_run_states"]:
                written = by_state[row["polarization"]] if row["run"] == 811 else 0
                cutflow.append(dict(row, input=written, raw_input=row["input"], written=written))
            _named("reconstruction_provenance", dict(
                schema=2, selection_algorithm="pairing_missing_mass", channel="eta_pi0",
                beam_profile=("vis" if defect == "reco_profile" and arm == "ml" else
                              "vis" if defect == "catalog_profile" else
                              None if defect == "missing_profile" else
                              "infrared" if defect == "unknown_profile" else profile),
                input_tree="h85", output_tree=TREE, bdt_domain=None,
                inputs=[identity], source_files=source_files, model_inputs=[], selection=selection,
                raw_track_metadata={"available": True, "cut": "disabled_pending_definition"},
                counts_by_run_state=cutflow,
                **{f"{detector}_pid_policies": [
                    dict(path=identity["path"], sha256=identity["sha256"], available=True,
                         policy=acquisition[f"{detector}_pid_policy"])
                ] for detector in ("central", "forward")},
            ))
        output.Close()
    return reco_path, cutflow


def _flux(path, *, paired, edges=EDGES):
    output = ROOT.TFile(str(path), "RECREATE")
    for run in RUNS:
        for state in (("POL1", "POL2") if paired else ("POL1",)):
            hist = ROOT.TH1D(f"run{run}_{state}", "", 128, edges[0], edges[-1])
            hist.SetBinContent(50, 1000. if state == "POL1" else 1200.)
            hist.Write()
    output.Close()


def _known_point(estimator, sigma, mass_bin, *, pair="eta_pi0"):
    masses = pair_mass_edges(pair)
    low, high = masses[mass_bin:mass_bin + 2]
    point = SigmaPoint(pair, 1, mass_bin, 1.2, 1.3, low, high, (low + high) / 2,
                       sigma, .12, .18, FitDiagnostics(True, 1., 1, .5, False))
    return OutputPoint(sample="raw", estimator=estimator, point=point, sigma_uncorrected=sigma,
                       systematic_total=0., background_fraction=0., count_vertical=1, count_horizontal=1,
                       flux_vertical=2000., flux_horizontal=2400., polarization_vertical=.8,
                       polarization_horizontal=.8, phi_bins=12 if estimator == "ratio" else 0)


def _stage08(path, options, events, cutflow, exposures, audit, arm, estimable, defect):
    points = ()
    if estimable:
        points = (_known_point("ratio", .45 if arm == "ml" else .2, 1),
                  _known_point("likelihood", -.3 if arm == "ml" else -.2, 1))
        if arm == "cuts":
            points += (_known_point("ratio", .1, 2, pair="p_pi0"),)
        polarization = exposures[(811, 50)].polarization_vertical
        points = tuple(replace(item, count_vertical=2 if arm == "ml" else 1,
                               polarization_vertical=polarization,
                               polarization_horizontal=polarization) for item in points)
        if arm == "ml":
            if defect == "saved_counts":
                points = (replace(points[0], count_vertical=1), *points[1:])
            if defect == "saved_flux":
                points = (replace(points[0], flux_vertical=1.), *points[1:])
            if defect == "saved_polarization":
                points = (replace(points[0], polarization_horizontal=0.1), *points[1:])
            if defect == "saved_no_uncertainty":
                zero = replace(points[0].point, stat_low=0., stat_high=0.)
                points = (replace(points[0], point=zero), *points[1:])
            if defect == "saved_eventless":
                points = (*points, _known_point("ratio", .1, 2))
    args = vars(options)
    command = {key: str(value) if isinstance(value, Path) else value for key, value in args.items()}
    paths = [options.raw, options.flux_file, options.run_manifest, options.run_quality]
    identities = file_identities(paths)
    if defect == "extraction" and arm == "ml":
        next(item for item in identities if item["path"] == str(options.raw))["sha256"] = "a" * 64
    profile = get_beam_profile(options.profile)
    from graal_common.physics.energy_binning import EnergyBinning
    grid = EnergyBinning(EDGES)
    metadata = _period_metadata("pooled", RUNS, {"raw": events}, exposures, audit,
                                {"raw": cutflow}, profile, grid)
    if defect == "exposure" and arm == "ml":
        metadata["exposure_strata"][0] = dict(metadata["exposure_strata"][0], flux_vertical=4.)
    chosen = {(item.estimator, item.point.pair, item.point.energy_bin, item.point.mass_bin)
              for item in points}
    context = dict(campaign=str(path), period="pooled", profile="uv", selection="pairing_missing_mass")
    source_files = [_identity(REPO / "08_observable_extraction/period_workflow.py")]
    metadata.update(
        azimuth_policy="pair_sum",
        status="estimable" if points else "not_estimable",
        command_options=command, universe_source="reconstruction_cutflow", input_identities=identities,
        source_files=source_files, source_revision="fixture", versions=dict(python="fixture", numpy="fixture"),
        bins=[dict(sample="raw", estimator=estimator, pair=pair, energy_bin=e, mass_bin=m,
                   status="estimable" if (estimator, pair, e, m) in chosen else "not_estimable")
              for estimator in ("ratio", "likelihood") for pair in PAIR_NAMES
              for e in range(len(EDGES) - 1) for m in range(10)],
        energy_bins=energy_bin_inventory({"raw": events}, exposures, EDGES, points,
                                         run_quality=audit["_run_quality"]),
        energy_edges_gev=list(EDGES), point_keys=ordered_point_keys(points, context),
        estimable_points=len(points), failed_fit_keys=[], failed_fit_diagnostics=[],
        brem_control=dict(exposure=metadata["exposure"], selection=metadata["samples"]["raw"]),
    )
    if defect == "failed_fit":
        metadata["failed_fit_keys"] = [dict(context, azimuth_policy="pair_sum", sample="raw",
                                            estimator="likelihood", pair="p_eta", energy_bin=0, mass_bin=0)]
        metadata["failed_fit_diagnostics"] = [dict(converged=False)]
    provenance = (f"profile={options.profile}\nperiod=pooled\nenergy_edges_gev={json.dumps(EDGES)}\n"
                  f"phi_bins=12\nphi_bin_divisor=0.9549\n"
                  f"run_quality={json.dumps(audit['_run_quality'])}\n"
                  "phi_bin_correction=ratio_only_rounded\nfinal_inference=suspended")
    if points:
        provenance += ("\nsample=raw\nestimator=both\nPOL1=vertical\nPOL2=horizontal"
                       f"\nBREM=independent-control\nflux_policy={SIGMA_FLUX_POLICY}\nbackground=uncorrected")
    path.mkdir()
    matrix = np.eye(len(points)) * .02
    write_root_output(path / "beam_asymmetry.root", RootOutputPayload(
        points=points, energy_edges=np.array(EDGES), phi_edges=PHI_EDGES_RAD,
        mass_edges={pair: pair_mass_edges(pair) for pair in PAIR_NAMES}, ratio_objects=(),
        covariance_total=matrix, statistical_covariance=matrix, systematic_covariances={},
        provenance=provenance, point_context=context, extraction_metadata=metadata,
    ))
    period_dir = path / "periods"
    period_dir.mkdir()
    named = dict(metadata, period=PERIOD, root=f"{PERIOD}/beam_asymmetry.root",
                 point_keys=[dict(key, period=PERIOD) for key in metadata["point_keys"]],
                 failed_fit_keys=[dict(key, period=PERIOD) for key in metadata["failed_fit_keys"]])
    (period_dir / "index.json").write_text(json.dumps(dict(
        schema_version=1, profile="vis" if defect == "index_profile" and arm == "ml" else options.profile,
        flux_policy=SIGMA_FLUX_POLICY, run_quality=audit["_run_quality"],
        source_files=source_files, source_revision="fixture", versions=metadata["versions"],
        universe_source="reconstruction_cutflow", command_options=command,
        inputs=identities, aggregate=metadata, periods=[named],
        closure=dict(same_selected_counts=True, same_estimable_bins=True, same_event_counts=True,
                     same_exposure_strata=True, selected_counts={"raw": metadata["samples"]["raw"]["selected"]}),
    )))


def _fixture(tmp_path, *, defect=None, empty=(), paired=True, real_extraction=False, argmax=False,
             strips=None, profile="uv", energy_edges=None, azimuth_policy="pair_sum"):
    beam = get_beam_profile(profile)
    edges = beam.energy_edges_gev if energy_edges is None else energy_edges
    period = f"1998_{profile}"
    manifest = tmp_path / "manifest.csv"
    write_manifest([RunRecord(run, period, beam.target, beam.beam_type, beam.manifest_group,
                              "manual", f"{period}/run{run}.root")
                    for run in RUNS], manifest)
    quality = tmp_path / "quality.json"
    quality.write_text(json.dumps(dict(
        schema_version=2, scope="whole_run", selection_basis="inspected_development_data",
        criterion=dict(lower_ratio=.01, upper_ratio=100.,
                       reference="period_state_median_positive_finite_flux_per_event"),
        evidence_sources={"fixture": "a" * 64}, excluded_runs=[],
    )))
    flux = tmp_path / "flux.root"
    _flux(flux, paired=paired, edges=edges)
    audit = {}
    exposures = load_exposures(flux, manifest_path=manifest, run_numbers=RUNS, allow_empty=True,
                              run_quality=load_run_quality(quality), audit=audit,
                              polarization_model=beam.polarization, target=beam.target,
                              beam_type=beam.beam_type, energy_range=beam.energy_range_gev)
    command = ["--flux-file", str(flux), "--run-manifest", str(manifest), "--run-quality", str(quality),
               "--output-dir", str(tmp_path / "report")]
    dense = real_extraction and not empty
    for arm, entries in (("cuts", (0, 1, 2, 3)), ("ml", (4, 1, 0))):
        entries = range(5, 53) if dense else () if arm in empty else entries
        reco, cutflow = _reconstruction(tmp_path, arm, entries, defect, dense=dense, argmax=argmax,
                                       strips=strips, profile=profile)
        asymmetry = tmp_path / arm / "asymmetry"
        options = extraction_parser().parse_args([
            "--raw", str(reco), "--raw-bdt", str(tmp_path / "absent.root"),
            "--flux-file", str(flux), "--run-manifest", str(manifest), "--run-quality", str(quality),
            "--nominal-sample", "raw", "--profile", profile, "--by-period",
            "--no-best-binning", "--azimuth-policy", azimuth_policy,
            "--energy-edges", *map(str, edges),
            "--output-dir", str(asymmetry),
        ])
        if real_extraction:
            extract(options)
        else:
            _stage08(asymmetry, options, read_reconstructed(reco, TREE), cutflow, exposures,
                     audit, arm, bool(entries and paired), defect)
        command.extend([f"--{arm}-reco", str(reco), f"--{arm}-asymmetry-dir", str(asymmetry)])
    return command


def _run(command):
    from scripts import compare_pid
    return compare_pid.run(compare_pid.build_parser().parse_args(command))


def test_original_pid_comparison_rejects_complementary_azimuth(tmp_path):
    from scripts import compare_pid
    _fixture(tmp_path, real_extraction=True, empty=ARMS, azimuth_policy="complementary")
    with pytest.raises(ValueError, match="grid or policy"):
        compare_pid._grid_contract(tmp_path / "cuts/asymmetry/beam_asymmetry.root", False, "uv")


def test_current_azimuth_identity_preserves_explicit_failed_fits(tmp_path):
    _run(_fixture(tmp_path, defect="failed_fit"))


def test_nonnested_arms_share_raw_cohort_and_keep_zero_yield_run(tmp_path):
    command = _fixture(tmp_path)
    report = _run(command)
    assert report["overlap"]["reconstructed"] == dict(common=2, cuts_only=2, ml_only=1,
                                                      differing_proton_vectors=2)
    assert report["overlap"]["paired_pol"] == dict(common=2, cuts_only=0, ml_only=1,
                                                   differing_proton_vectors=2)
    assert report["exposed_runs"] == [811, 812]
    assert report["zero_yield_runs"] == {"cuts": [812], "ml": [812]}
    assert report["cohort"]["blind_status"] == "unverified"
    assert report["pid_operating_point"] is None
    assert report["selection_audit"]["cuts"]["selected_without_measured_brem"] == 2
    assert report["missing_pol_pairs"] == [{"run": 811, "strip": 1, "cuts": 1, "ml": 0}]
    hist = report["mass_histograms"]["reconstructed"]["cuts"]["eta"]
    assert hist["events"] == 4 and sum(hist["counts"]) == 4
    match = next(row for row in report["rows"] if row["key"] == "ratio:eta_pi0:E1:M1")
    assert match["cuts"]["point"]["stat_low"] == pytest.approx(.12)
    assert match["ml"]["point"]["stat_high"] == pytest.approx(.18)
    assert match["delta"] == pytest.approx(.25)
    assert match["delta_run_error"] is None
    assert report["coverage"] == {"both_estimable": 2, "cuts_only": 1, "neither_estimable": 237}
    assert (tmp_path / "report" / "mass_comparison.pdf").is_file()
    assert (tmp_path / "report" / "sigma_comparison.pdf").is_file()
    assert not (tmp_path / "report" / "paired_replicas.npz").exists()
    with pytest.raises(FileExistsError):
        _run(command)
    assert json.loads((tmp_path / "report" / "comparison.json").read_text())["coverage"] == report["coverage"]


@pytest.mark.parametrize("strips,unexposed_strip", [
    ({0: 50.5}, 1),
    ({2: 129.}, 129),
])
def test_reconstructed_strips_follow_stage08_exposure_selection(tmp_path, strips, unexposed_strip):
    report = _run(_fixture(tmp_path, strips=strips))
    assert report["mass_histograms"]["reconstructed"]["cuts"]["eta"]["events"] == 4
    assert report["mass_histograms"]["paired_pol"]["cuts"]["eta"]["events"] == 2
    assert report["overlap"]["paired_pol"]["common"] == 2
    assert report["missing_pol_pairs"] == [{"run": 811, "strip": unexposed_strip, "cuts": 1, "ml": 0}]


def test_argmax_report_discloses_failed_gate_and_source_bound_routing(tmp_path):
    command = _fixture(tmp_path, argmax=True)
    _run(command)
    report = json.loads((tmp_path / "report" / "comparison.json").read_text())
    point = report["pid_operating_point"]
    assert point["operating_point_kind"] == "uncalibrated_argmax_sensitivity"
    assert point["calibration_gate_passed"] is False
    assert point["diagnostic_protocol_sha256"] == "e" * 64
    assert point["primary_calibration_receipt_sha256"] == "d" * 64
    assert "Uncalibrated argmax hybrid" in point["caption"]
    assert "Primary calibration gate failed" in point["caption"]
    routing = report["pid_candidate_routing"]["ml"]
    assert routing["status"] == "recorded"
    assert routing["by_detector"]["central"] == dict(
        candidates=10, ml_proton=3, ml_pion=4, fallback_unsupported_domain=1,
        fallback_ambiguous_score=1, fallback_invalid_signal=1,
    )
    assert routing["by_detector"]["forward"]["candidates"] == 5
    assert routing["by_detector_type"] == [
        {key: value for key, value in row.items() if key != "run"} for row in (
            _route("central", 0, 13, 3, 4, 1, ambiguous=1, invalid=1),
            _route("forward", 0, 5, 0, 0, 3),
            _route("forward", 0, 6, 1, 1, 0),
        )
    ]
    source = routing["by_source"][0]
    assert source["source_sha256"] == "c" * 64
    assert {row["run"] for row in source["counts"]} == {811}
    assert report["pid_candidate_routing"]["cuts"]["status"] == "historical_only"
    assert (tmp_path / "report" / "mass_comparison.pdf").is_file()
    assert (tmp_path / "report" / "sigma_comparison.pdf").is_file()


@pytest.mark.parametrize("defect,message", [
    ("argmax_conflict", "argmax operating point"), ("argmax_partial", "argmax operating point"),
    ("argmax_mixed_legacy", "argmax operating point"), ("argmax_decision", "argmax decision"),
    ("route_wrong_run", "candidate route"), ("route_wrong_detector", "candidate route"),
    ("route_bad_total", "candidate route"), ("route_bool", "candidate route"),
    ("route_duplicate", "candidate route"), ("route_missing", "candidate route"),
])
def test_argmax_incomplete_metadata_and_forged_route_counts_fail_closed(tmp_path, defect, message):
    command = _fixture(tmp_path, argmax=True, defect=defect)
    with pytest.raises(ValueError, match=message):
        _run(command)
    assert not (tmp_path / "report").exists()


def test_argmax_route_cannot_reference_run_with_no_tagger_eligible_events():
    from scripts import compare_pid

    acquisition = _acquisition("ml", "route_no_tagger_entries", False, argmax=True)
    policies = {detector: acquisition[f"{detector}_pid_policy"] for detector in ("central", "forward")}
    states = compare_pid._state_rows(acquisition["input_run_states"], "fixture acquisition")
    _, paths = compare_pid._acquisition_ledger(acquisition, states)
    with pytest.raises(ValueError, match="candidate route"):
        compare_pid._candidate_routing(acquisition, policies, paths, required=True)


@pytest.mark.parametrize("defect, message", [
    ("digest", "raw cohort"), ("duplicate", "duplicate raw event"), ("neutral", "neutral"),
    ("selection", "reconstruction selection"), ("source", "reconstruction source"),
    ("extraction", "extraction input identity"), ("exposure", "exposure strata"),
    ("saved_counts", "nominal fit event counts"), ("saved_eventless", "nominal fit event counts"),
    ("saved_flux", "nominal fit exposure"), ("saved_polarization", "nominal fit exposure"),
    ("saved_no_uncertainty", "nominal fit conditional uncertainty"),
])
def test_incompatible_products_fail_before_publication(tmp_path, defect, message):
    command = _fixture(tmp_path, defect=defect)
    with pytest.raises(ValueError, match=message):
        _run(command)
    assert not (tmp_path / "report").exists()


@pytest.mark.parametrize("case", ["complete", "missing_source", "conflicting_source", "conflicting_detector"])
def test_declared_scope_requires_each_source_and_consistent_detector_roles(case):
    from scripts.compare_pid import _cohort_scope

    digests = ("a" * 64, "b" * 64, "c" * 64)
    runs = (811, 812, 811)
    ledger = {digest: (100, 3, {(run, 1): {}}) for digest, run in zip(digests, runs)}
    rows = [dict(sha256=digest, run=run, role="test") for digest, run in zip(digests, runs)]
    if case == "missing_source":
        rows.pop()
    if case == "conflicting_source":
        rows[-1]["role"] = "training"
    policies = {"central": {"name": "ml", "splits": {"inputs": rows}}}
    if case == "conflicting_detector":
        policies["forward"] = {"name": "ml", "splits": {
            "inputs": [dict(row, role="calibration") for row in rows]}}
    report = _cohort_scope({"ml": SimpleNamespace(policies=policies, ledger=ledger)}, set(runs))
    assert report["scope"] == ("declared_held_out" if case == "complete" else "observed_runs")
    assert report["blind_status"] == "unverified"


@pytest.mark.parametrize("binding", ["absent", "valid", "ambiguous", "duplicate_path"])
def test_raw_source_alias_uses_persisted_digest_independent_of_symlink(tmp_path, binding):
    from scripts.compare_pid import _acquisition_ledger

    primary, alternate = (tmp_path / name for name in ("primary.root", "alternate.root"))
    alias = tmp_path / "staged.root"
    alias.symlink_to(alternate)  # The stage-time target is no longer current.
    state = dict(run=811, polarization=1, input=1, skipped_no_tagger=0)
    rows = [dict(source=str(path), input=1, skipped_no_tagger=0, written=1, input_run_states=[state])
            for path in (alias, alternate)]
    if binding != "absent":
        rows[0]["source_sha256"] = ("d" if binding == "ambiguous" else "c") * 64
    if binding == "duplicate_path":
        rows[1].update(source=str(alias), source_sha256="d" * 64)
    record = dict(inputs=[dict(path=str(path), size=100, sha256=digit * 64)
                          for path, digit in ((primary, "c"), (alternate, "d"))], counts=rows)
    states = {(811, 1): dict(state, input=2)}
    if binding == "valid":
        _, keys = _acquisition_ledger(record, states)
        assert keys[alias] == "c" * 64
        assert keys[alternate] == "d" * 64
        alias.unlink()
        assert _acquisition_ledger(record, states)[1] == keys
    else:
        with pytest.raises(ValueError, match="unbound raw cohort source|duplicate raw cohort"):
            _acquisition_ledger(record, states)


@pytest.mark.parametrize("field, value", [
    ("features", "dedx"),
    ("features", [{"name": "dedx", "unit": "GeV", "transform": "identity", "missingness": "nan"}]),
    ("features", [{"name": "dedx", "unit": "MeV", "transform": "identity", "missingness": "nan"}] * 2),
    ("runtime", {"name": "fixture", "version": "1", "config": []}),
    ("domain", "P"), ("controls", {"id": 17}), ("splits", []),
])
def test_unchanged_but_malformed_ml_pid_descriptor_is_rejected(field, value):
    from scripts.compare_pid import _validate_policies

    identity = dict(path="/fixture/h85.root", sha256="a" * 64)
    policy = dict(_policy("central", ml=True), **{field: value})
    metadata = {"central_pid_policies": [{**identity, "available": True, "policy": policy}]}
    with pytest.raises(ValueError, match="frozen central ML PID descriptor"):
        _validate_policies("ml", {"central": policy}, metadata, identity)


@pytest.mark.parametrize("empty, paired, expected, has_figure", [
    (("ml",), True, {"cuts_only": 3, "neither_estimable": 237}, True),
    (("cuts", "ml"), True, {"neither_estimable": 240}, False),
    ((), False, {"neither_estimable": 240}, False),
])
def test_valid_empty_and_unpaired_products(tmp_path, empty, paired, expected, has_figure):
    command = _fixture(tmp_path, empty=empty, paired=paired)
    report = _run(command + ["--replicas", "3"])
    assert report["coverage"] == expected
    assert all(row["delta"] is None for row in report["rows"])
    assert (tmp_path / "report" / "sigma_comparison.pdf").exists() is has_figure
    assert not (tmp_path / "report" / "paired_replicas.npz").exists()
    assert report["bootstrap"]["status"] == (
        "no_common_estimable_bins" if paired else "insufficient_exposed_runs")
    assert report["exposed_runs"] == ([811, 812] if paired else [])


def test_empty_artifacts_from_stage08_producer_are_accepted(tmp_path):
    command = _fixture(tmp_path, empty=ARMS, real_extraction=True)
    report = _run(command)
    assert report["coverage"] == {"neither_estimable": 240}


def test_estimable_artifacts_from_stage08_producer_are_accepted(tmp_path):
    report = _run(_fixture(tmp_path, real_extraction=True))
    assert report["coverage"]["both_estimable"] > 0
    assert {row["estimator"] for row in report["rows"] if row["delta"] is not None} == {"ratio", "likelihood"}
    assert report["selection_audit"]["ml"]["selected"] == 48


@pytest.mark.parametrize("edges", [(0.9313, 1.1), (0.9313, .98, 1.05, 1.1)])
def test_vis_uses_saved_grid_and_visible_polarization_exposure(tmp_path, edges):
    report = _run(_fixture(tmp_path, real_extraction=True, profile="vis", energy_edges=edges))
    assert report["profile"] == "vis"
    assert report["period"] == "1998_vis"
    assert report["energy_edges_gev"] == list(edges)
    assert report["coverage"]["both_estimable"] > 0
    assert len(report["rows"]) == 60 * (len(edges) - 1)
    assert report["ratio_phi_bin_divisor"] == .9549
    assert report["likelihood_phi_bin_divisor"] is None
    assert report["selection_audit"]["ml"]["selected"] == 48
    assert report["exposed_runs"] == [811, 812]
    assert report["zero_yield_runs"] == {"cuts": [812], "ml": [812]}
    # Flux remains paired and measured. The laser wavelength changes the
    # polarization, even when the tagged energy and measured flux are fixed.
    vis_polarization = get_beam_profile("vis").polarization(
        .9313 + (49.5 / 128) * (1.1 - .9313))
    uv_polarization = get_beam_profile("uv").polarization(
        .9313 + (49.5 / 128) * (1.1 - .9313))
    points = [row["ml"] for row in report["rows"] if row["ml"] is not None]
    assert points
    for point in points:
        assert point["flux_vertical"] == 2000.
        assert point["flux_horizontal"] == 2400.
        assert point["polarization_vertical"] == pytest.approx(vis_polarization)
        assert point["polarization_vertical"] != pytest.approx(uv_polarization)


@pytest.mark.parametrize("defect,message", [
    ("reco_profile", "beam profiles differ"),
    ("missing_profile", "beam profile"),
    ("unknown_profile", "beam profile"),
    ("catalog_profile", "conflicts with selected target/profile"),
    ("index_profile", "period index"),
])
def test_profile_mismatch_fails_before_publication(tmp_path, defect, message):
    command = _fixture(tmp_path, defect=defect)
    with pytest.raises(ValueError, match=message):
        _run(command)
    assert not (tmp_path / "report").exists()


def test_vis_rejects_uv_extraction_profile_on_physically_compatible_grid(tmp_path):
    command = _fixture(tmp_path, real_extraction=True, profile="vis")
    # This low-energy grid is physically valid under UV too. Reject the
    # mismatch itself, rather than relying on the Compton endpoint to fail.
    path = tmp_path / "ml" / "asymmetry" / "beam_asymmetry.root"
    with ROOT.TFile(str(path), "UPDATE") as output:
        provenance = output.Get("provenance").GetTitle().replace("profile=vis\n", "profile=uv\n")
        ROOT.TNamed("provenance", provenance).Write("", ROOT.TObject.kOverwrite)
    with pytest.raises(ValueError, match="extraction grid or policy"):
        _run(command)
    assert not (tmp_path / "report").exists()


def test_input_change_prevents_atomic_publication(tmp_path, monkeypatch):
    from scripts import compare_pid

    command = _fixture(tmp_path, empty=ARMS)
    write_pdf = compare_pid._write_mass_pdf

    def write_pdf_then_change_policy(*args):
        write_pdf(*args)
        policy = tmp_path / "quality.json"
        policy.write_text(policy.read_text() + "\n")

    monkeypatch.setattr(compare_pid, "_write_mass_pdf", write_pdf_then_change_policy)
    with pytest.raises(RuntimeError, match="input changed during execution"):
        _run(command)
    assert not (tmp_path / "report").exists()


def test_shared_run_draws_preserve_failed_bins_and_use_paired_covariance(tmp_path, monkeypatch):
    from observable_extraction import comparison

    command = _fixture(tmp_path)

    def synthetic_fits(samples, exposures, edges, *, azimuth_policy="pair_sum"):
        assert azimuth_policy == "pair_sum"
        # The common resampling engine relabels drawn runs. The draws below
        # pass their source membership through the number of retained events.
        n = len(samples["cuts"])
        ratio = .05 * n
        result = {}
        for arm in ARMS:
            shift = 0. if arm == "cuts" else .1 * n
            result[arm] = (_known_point("ratio", ratio + shift, 1),)
            if n and arm == "cuts":
                result[arm] += (_known_point("likelihood", ratio, 1),)
            if n == 2 and arm == "ml":
                result[arm] += (_known_point("likelihood", ratio + shift, 1),)
        return result

    monkeypatch.setattr(comparison, "extract_comparison_samples", synthetic_fits)
    report = _run(command + ["--replicas", "12", "--seed", "3"])
    boot = report["bootstrap"]
    assert boot["support"] == "low_support_run_sensitivity"
    assert boot["available_keys"] == ["ratio:eta_pi0:E1:M1"]
    assert boot["unavailable_keys"] == ["likelihood:eta_pi0:E1:M1"]
    assert 0 < boot["failed_replicas_by_key"]["likelihood:eta_pi0:E1:M1"] < 12
    with np.load(tmp_path / "report" / "paired_replicas.npz") as draws:
        assert draws["run_draws"].shape == (12, 2)
        assert draws["keys"].tolist() == [
            "cuts:ratio:eta_pi0:E1:M1", "cuts:likelihood:eta_pi0:E1:M1",
            "ml:ratio:eta_pi0:E1:M1", "ml:likelihood:eta_pi0:E1:M1"]
        retained = (draws["run_draws"] == 811).sum(axis=1) * 2
        np.testing.assert_allclose(draws["values"][:, 2] - draws["values"][:, 0], .1 * retained)
        assert np.isnan(draws["values"][:, 3]).any()
        delta_sd = np.std(.1 * retained, ddof=1)
    rows = {row["key"]: row for row in report["rows"]}
    assert rows["ratio:eta_pi0:E1:M1"]["delta_run_error"] == pytest.approx(delta_sd)
    assert rows["likelihood:eta_pi0:E1:M1"]["delta_run_error"] is None
    assert "delta_over_run_error" not in rows["ratio:eta_pi0:E1:M1"]
