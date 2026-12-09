"""Independent model selections must share inputs, analysis and run draws."""

import copy
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

from graal_common.stage1.features import FEATURE_NAMES_S1
from observable_extraction.tests.test_gate_comparison import metadata
from observable_extraction.tests.test_mass_comparison import exposures, sample


def bundle(tmp_path, name, bounds, threshold):
    from observable_extraction.compare_bdt_models import load_bundle_identity
    directory = tmp_path / name
    directory.mkdir()
    # Synthetic bundle bytes certify the contract fixture, without inference.
    (directory / "bdt_stage1.json").write_text(json.dumps({"fixture": name}))
    (directory / "stage1_threshold.txt").write_text(repr(threshold) + "\n")
    (directory / "stage1_provenance.json").write_text(json.dumps(dict(
        signal_channel="eta_pi0", hypothesis="eta_pi0", signal_prior=.5,
        beam_reweighted=True, phase_space_sampling="accept-reject-unweighted",
        tagger_resolution_fwhm_gev=.016, tagger_resolution_sigma_gev=.0067945744,
        detector_covariance_status="legacy-uncalibrated", feature_names=FEATURE_NAMES_S1,
        beam_profile="uv", energy_min_gev=bounds[0], energy_max_gev=bounds[1])))
    return directory, load_bundle_identity(directory)


@pytest.fixture
def contracts(tmp_path):
    bundles = {}
    records = {}
    paths = {}
    for name, bounds, threshold in (("baseline", [.93, 1.5], .399045),
                                     ("candidate", [1.1, 1.5], .4123456789012345)):
        paths[name], bundles[name] = bundle(tmp_path, name, bounds, threshold)
        record = metadata(threshold)
        record.update(beam_profile="uv", bdt_domain=bundles[name]["domain"],
                      model_inputs=bundles[name]["identities"], output_tree="reco_eta_pi0_bdt")
        record["selection"]["energy_range_gev"] = bounds
        for detector in ("forward", "central"):
            record[f"{detector}_pid_policies"] = [dict(
                path="input.root", sha256="abc", available=False, policy=None,
                reason="legacy_unspecified")]
        records[name] = record
    return records, bundles, paths


def validate(records, bundles, energy_range=(1.1, 1.5)):
    from observable_extraction.compare_bdt_models import validate_model_comparison
    return validate_model_comparison(records, bundles, "uv", energy_range)


def test_contract_accepts_broader_baseline_and_binds_full_precision_threshold(contracts):
    records, bundles, _ = contracts
    contract = validate(records, bundles)
    assert contract["common_energy_range_gev"] == [1.1, 1.5]
    assert contract["thresholds"]["candidate"] == .4123456789012345
    assert contract["input_run_states"] == [dict(run=1, polarization=1, input=100)]


def test_model_comparison_rejects_identical_stage2_pairing_markers(contracts):
    records, bundles, _ = contracts
    for record in records.values():
        record['selection']['pairing'] = {'algorithm': 'stage2_candidate_bdt'}
    with pytest.raises(ValueError, match='Stage-1-only'):
        validate(records, bundles)


@pytest.mark.parametrize("change", [
    "inputs", "source_files", "input_tree", "channel", "selection", "universe",
    "duplicate_universe", "missing_universe", "invalid_universe", "forward_pid_policies",
    "central_pid_policies", "bundle", "threshold", "domain", "uncovered", "schema",
])
def test_contract_rejects_different_or_unproven_analysis_conditions(contracts, change):
    records, bundles, _ = contracts
    changed = records["candidate"]
    if change in ("inputs", "source_files"):
        changed[change][0]["sha256"] = "different"
    elif change in ("input_tree", "channel"):
        changed[change] = "other"
    elif change == "selection":
        changed["selection"]["chi2_cut"] = 11.
    elif change == "universe":
        changed["counts_by_run_state"][0]["input"] += 1
    elif change == "duplicate_universe":
        changed["counts_by_run_state"] *= 2
    elif change == "missing_universe":
        changed["counts_by_run_state"] = []
    elif change == "invalid_universe":
        changed["counts_by_run_state"][0]["input"] = True
    elif change.endswith("pid_policies"):
        changed[change][0]["policy"] = {"name": "different"}
    elif change == "bundle":
        changed["model_inputs"] = copy.deepcopy(bundles["baseline"]["identities"])
    elif change == "threshold":
        changed["selection"]["bdt_threshold"] = .412345
    elif change == "domain":
        changed["bdt_domain"] = {"beam_profile": "uv", "energy_range_gev": [1.2, 1.5]}
    elif change == "uncovered":
        changed["selection"]["energy_range_gev"] = [1.2, 1.5]
    elif change == "schema":
        changed["schema"] = 1
    with pytest.raises(ValueError):
        validate(records, bundles)


def test_contract_rejects_expansion_beyond_either_bundle(contracts):
    records, bundles, _ = contracts
    with pytest.raises(ValueError, match="cover"):
        validate(records, bundles, (.93, 1.5))


def test_contract_rejects_reconstruction_broader_than_its_own_model(contracts):
    records, bundles, _ = contracts
    records["candidate"]["selection"]["energy_range_gev"] = [.93, 1.5]
    with pytest.raises(ValueError, match="cover"):
        validate(records, bundles)


def test_bundle_rejects_changed_feature_order_and_invalid_threshold(tmp_path):
    from observable_extraction.compare_bdt_models import load_bundle_identity
    directory, _ = bundle(tmp_path, "bundle", [1.1, 1.5], .5)
    path = directory / "stage1_provenance.json"
    record = json.loads(path.read_text())
    record["feature_names"] = list(reversed(record["feature_names"]))
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="feature"):
        load_bundle_identity(directory)
    record["feature_names"] = FEATURE_NAMES_S1
    path.write_text(json.dumps(record))
    (directory / "stage1_threshold.txt").write_text("nan")
    with pytest.raises(ValueError, match="threshold"):
        load_bundle_identity(directory)


def test_identical_models_reproduce_both_estimators_with_paired_zero_error():
    from observable_extraction.comparison import compare_samples
    events = sample()
    report, arrays = compare_samples(dict(baseline=events, candidate=events), exposures(),
                                     {1: "p", 2: "p", 3: "zero"}, [1.1, 1.3],
                                     replicas=3, seed=12)
    common = [row for row in report["rows"] if row["status"] == "both_estimable"]
    assert len(common) == 6
    assert {row["estimator"] for row in common} == {"ratio", "likelihood"}
    assert all(row["delta"] == 0 for row in common)
    np.testing.assert_allclose(report["bootstrap"]["difference_covariance"], 0, atol=1e-18)
    assert report["bootstrap"]["zero_event_runs"] == {"baseline": (3,), "candidate": (3,)}
    assert all(3 in draw for draw in arrays["run_draws"])
    assert report["sample_names"] == ("baseline", "candidate")


def test_nonnested_selections_keep_covariance_and_model_labels():
    from observable_extraction.comparison import compare_samples
    all_events = sample()
    index = np.arange(len(all_events))
    baseline = all_events.take(index % 5 != 0)
    candidate = all_events.take(index % 7 != 0)
    report, arrays = compare_samples(dict(baseline=baseline, candidate=candidate), exposures(),
                                     {1: "p", 2: "p", 3: "zero"}, [1.1, 1.3],
                                     replicas=4, seed=12)
    assert report["event_counts"] == {"baseline": 960, "candidate": 1028}
    assert "migration" not in report
    assert "retention" not in report["cutflow"][0]
    assert "removed" not in report["cutflow"][0]
    assert sum(row["count_delta"] for row in report["cutflow"]) == 68
    keys = report["bootstrap"]["available_keys"]
    assert keys and report["bootstrap"]["unavailable_keys"] == []
    values = arrays["values"]
    differences = values[:, len(keys):] - values[:, :len(keys)]
    np.testing.assert_allclose(report["bootstrap"]["difference_covariance"],
                               np.cov(differences, rowvar=False, ddof=1), atol=1e-14)
    assert all(key.startswith(("baseline:", "candidate:")) for key in arrays["keys"])


def test_missing_candidate_bins_remain_explicit_with_unavailable_uncertainty():
    from observable_extraction.comparison import compare_samples
    events = sample()
    empty = events.take(np.zeros(len(events), dtype=bool))
    report, arrays = compare_samples(dict(baseline=events, candidate=empty), exposures(),
                                     {1: "p", 2: "p", 3: "p"}, [1.1, 1.3],
                                     replicas=2, seed=12)
    assert report["coverage"]["baseline_only"] == 6
    assert report["bootstrap"]["status"] == "no_common_estimable_bins"
    assert all(row["delta"] is None and row["delta_run_error"] is None for row in report["rows"])
    assert report["exposure"]["vertical"] == 3.
    assert arrays["values"].shape == (0, 0)


def test_comparison_rejects_events_outside_declared_common_interval():
    from observable_extraction.comparison import compare_samples
    events = replace(sample(), beam_energy_gev=np.full(1200, 1.0))
    with pytest.raises(ValueError, match="common"):
        compare_samples(dict(baseline=events, candidate=events), exposures(),
                        {1: "p", 2: "p", 3: "p"}, [1.1, 1.3], replicas=2, seed=12)


def write_model_tree(path, events, record):
    import ROOT
    from array import array
    output = ROOT.TFile(str(path), "RECREATE")
    tree = ROOT.TTree("reco_eta_pi0_bdt", "synthetic model-comparison fixture")
    integers = {name: array("i", [0]) for name in ("RunNumber", "Polarization", "n_photons_input")}
    floats = {name: array("f", [0]) for name in ("Xstrip", "eta_mass", "pi0_mass", "bdt_score")}
    vectors = {name: ROOT.TLorentzVector() for name in ("beam", "eta", "pi0", "proton", "missing")}
    for name, buffer in integers.items():
        tree.Branch(name, buffer, f"{name}/I")
    for name, buffer in floats.items():
        tree.Branch(name, buffer, f"{name}/F")
    for name, vector in vectors.items():
        tree.Branch(name, "TLorentzVector", vector)
    for index in range(len(events)):
        integers["RunNumber"][0] = int(events.run_number[index])
        integers["Polarization"][0] = int(events.polarization[index])
        integers["n_photons_input"][0] = 4
        floats["Xstrip"][0] = 1
        floats["eta_mass"][0] = events.eta_mass_gev[index]
        floats["pi0_mass"][0] = events.pi0_mass_gev[index]
        floats["bdt_score"][0] = 1.
        energy = events.beam_energy_gev[index]
        vectors["beam"].SetPxPyPzE(0, 0, energy, energy)
        vectors["missing"].SetPxPyPzE(0, 0, 0, .938272)
        for name in ("eta", "pi0", "proton"):
            vectors[name].SetPxPyPzE(*getattr(events, name)[index])
        tree.Fill()
    tree.Write()
    ROOT.TNamed("reconstruction_provenance", json.dumps(record)).Write()
    output.Close()


@pytest.fixture
def cli_inputs(tmp_path, contracts):
    from calibration.run_manifest import RunRecord, write_manifest
    from observable_extraction.tests.test_calibration_io import _row, _write_rows
    records, bundles, paths = contracts
    manifest = tmp_path / "runs.csv"
    write_manifest([RunRecord(run, "1998_uv", "P", "UV", "P_UV", "automatic",
                              f"1998_uv/run{run}.root") for run in (1, 2, 3)], manifest)
    flux = tmp_path / "flux.csv"
    _write_rows(flux, [_row(run_number=run, xstrip=1, energy_median_gev=1.2,
                           source_period="1998_uv", flux_pol1=1., flux_pol2=1., flux_brem=0.)
                       for run in (1, 2, 3)])
    files = {}
    for name in ("baseline", "candidate"):
        events = sample()
        if name == "baseline":
            events = replace(events, beam_energy_gev=np.r_[np.full(20, 1.05), np.full(1180, 1.2)])
        records[name]["counts_by_run_state"] = [dict(run=run, polarization=state, input=1000)
                                                for run in (1, 2, 3) for state in (1, 2)]
        files[name] = tmp_path / f"{name}.root"
        write_model_tree(files[name], events, records[name])
    args = []
    for name in ("baseline", "candidate"):
        args.extend((f"--{name}", str(files[name]), f"--{name}-model-dir", str(paths[name])))
    args.extend(("--profile", "uv", "--energy-edges", "1.1", "1.3", "--flux-file", str(flux),
                 "--run-manifest", str(manifest), "--replicas", "3", "--seed", "12",
                 "--output-dir", str(tmp_path / "study")))
    return args, tmp_path / "study", paths


def test_cli_reads_real_root_and_flux_files_and_applies_common_domain(cli_inputs):
    from observable_extraction.compare_bdt_models import main
    import ROOT
    args, output, _ = cli_inputs
    report = main(args)
    assert report["event_counts"] == dict(baseline=1180, candidate=1200)
    assert report["preselection_audit"]["baseline"]["outside_energy"] == 20
    assert report["selection"]["common_energy_range_gev"] == [1.1, 1.3]
    assert report["exposure_universe"] == [1, 2, 3]
    assert report["periods"]["1998_uv"]["event_counts"] == dict(baseline=1180, candidate=1200)
    assert {row["estimator"] for row in report["rows"]} == {"ratio", "likelihood"}
    assert all((output / file).stat().st_size > 100 for file in
               ("study.json", "paired_replicas.npz", "comparison.root", "comparison.pdf"))
    with (output / "study.json").open() as stream:
        stored = json.load(stream)
    assert stored["event_counts"] == report["event_counts"]
    with ROOT.TFile.Open(str(output / "comparison.root")) as source:
        tree = source.Get("comparison")
        assert tree.GetBranch("sigma_baseline") and tree.GetBranch("sigma_candidate")
        assert tree.GetEntries() == 60
    with pytest.raises(FileExistsError):
        main(args)


def test_changes_during_cli_abort_atomic_output(cli_inputs, monkeypatch):
    from observable_extraction import compare_bdt_models as study
    args, output, paths = cli_inputs
    def mutate_bundle(*_):
        with (paths["candidate"] / "stage1_threshold.txt").open("a") as stream:
            stream.write("\n")
    monkeypatch.setattr(study, "write_comparison_pdf", mutate_bundle)
    with pytest.raises(RuntimeError, match="changed"):
        study.main(args)
    assert not output.exists()


@pytest.mark.parametrize("change", ["unrecorded_state", "exceeds_input", "written_mismatch"])
def test_cli_rejects_reconstructed_counts_incompatible_with_inclusive_inputs(cli_inputs, change):
    from observable_extraction.compare_bdt_models import main
    import ROOT
    args, output, _ = cli_inputs
    for name in ("baseline", "candidate"):
        path = Path(args[args.index(f"--{name}") + 1])
        with ROOT.TFile.Open(str(path), "UPDATE") as source:
            record = json.loads(source.Get("reconstruction_provenance").GetTitle())
            if change == "unrecorded_state":
                record["counts_by_run_state"] = [row for row in record["counts_by_run_state"]
                                                  if (row["run"], row["polarization"]) != (1, 2)]
            elif change == "exceeds_input":
                record["counts_by_run_state"][0]["input"] = 1
            else:
                record["counts_by_run_state"][0]["written"] = 0
            ROOT.TNamed("reconstruction_provenance", json.dumps(record)).Write("", ROOT.TObject.kOverwrite)
    with pytest.raises(ValueError, match="count|universe"):
        main(args)
    assert not output.exists()


@pytest.mark.parametrize("config", [None, {}, {"vis": {"energy_edges_gev": [.93, 1.1]}}])
def test_cli_requires_explicit_common_interval_for_selected_profile(cli_inputs, config):
    from observable_extraction.compare_bdt_models import main
    args, output, _ = cli_inputs
    index = args.index("--energy-edges")
    del args[index:index + 3]
    if config is not None:
        path = output.parent / "energy.json"
        path.write_text(json.dumps(config))
        args.extend(("--energy-config", str(path)))
    with pytest.raises(ValueError, match="explicit common energy"):
        main(args)
    assert not output.exists()


def test_cli_accepts_common_interval_declared_in_selected_profile_config(cli_inputs):
    from observable_extraction.compare_bdt_models import main
    args, output, _ = cli_inputs
    index = args.index("--energy-edges")
    del args[index:index + 3]
    path = output.parent / "energy.json"
    path.write_text(json.dumps({"uv": {"energy_edges_gev": [1.1, 1.3]}}))
    args.extend(("--energy-config", str(path)))
    report = main(args)
    assert report["energy_edges_gev"] == [1.1, 1.3]
    assert report["event_counts"] == dict(baseline=1180, candidate=1200)
