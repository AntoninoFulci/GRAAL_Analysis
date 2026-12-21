"""Real ROOT round trip of no-fit selection, counters, and input identity."""
from array import array
import hashlib
import json
from pathlib import Path

import ROOT
import numpy as np
import pytest

from reconstruction.core import reco_physics as rp
from reconstruction.runtime import reco_core
from observable_extraction.io.reconstructed_events import read_reconstructed
from reconstruction.tests.test_stage2_pairing import runtime_bundle


def _selected(path, *, metadata=None, empty=False):
    source = ROOT.TFile(str(path), "RECREATE")
    tree = ROOT.TTree("h85", "h85")
    beam = ROOT.TLorentzVector(0, 0, 1.2, 1.2)
    vector_type = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"
    four_vector = getattr(ROOT, vector_type)
    vectors = {name: ROOT.std.vector(vector_type)() for name in ("gammas", "protons", "neutrons")}
    for name, value in vectors.items():
        tree.Branch(name, value, 32000, 0)
    tree.Branch("beam", "TLorentzVector", beam, 32000, 0)
    scalars = {"RunNumber": array("i", [811]), "Polarization": array("i", [1]), "Xstrip": array("f", [17])}
    for name, value in scalars.items():
        tree.Branch(name, value, f"{name}/{'F' if name == 'Xstrip' else 'I'}")
    for vector in ((.1, 0, .2, .25), (-.1, 0, .2, .25), (0, .05, .1, .12), (0, -.05, .1, .12)):
        vectors["gammas"].push_back(four_vector(*vector))
    vectors["protons"].push_back(four_vector(0, 0, .1, .95))
    if not empty:
        tree.Fill()
        vectors["protons"].clear()
        tree.Fill()
    tree.Write()
    if metadata is not None:
        ROOT.TNamed("preanalysis_provenance", json.dumps(metadata)).Write()
    source.Close()


@pytest.mark.parametrize("mutate_model", [False, True])
def test_no_fit_root_records_selection_and_reopens_without_fit_branches(tmp_path, monkeypatch, mutate_model):
    selected = tmp_path / "selected"
    selected.mkdir()
    path = selected / "input.root"
    _selected(path)
    cfg = reco_core.RecoConfig(selected, tmp_path / "reco.root", output_tree="reco",
                               chi2_cut=1000, missing_mass_window=None, pairing_method='chi2')
    gate = None
    if mutate_model:
        cfg.model_dir = tmp_path / "model"
        cfg.model_dir.mkdir()
        for name in ("bdt_stage1.json", "stage1_threshold.txt", "stage1_provenance.json"):
            (cfg.model_dir / name).write_bytes(b"original")
        class Gate:
            threshold = 0.5
            def scores_many(self, *args):
                (cfg.model_dir / "bdt_stage1.json").write_bytes(b"changed during reconstruction")
                return np.array([0.9])
        gate = Gate()
    assert reco_core.run_reconstruction(cfg, rp.ETA_PI0, gate=gate) == 1
    output = ROOT.TFile.Open(str(cfg.output_file))
    metadata = json.loads(output.Get("reconstruction_provenance").GetTitle())
    if mutate_model:
        assert metadata["model_inputs"][0]["sha256"] == hashlib.sha256(b"original").hexdigest()
    assert metadata["schema"] == 2
    assert metadata["selection_algorithm"] == "pairing_missing_mass"
    assert metadata["input_tree"] == "h85"
    assert metadata["selection"]["chi2_cut"] == 1000
    assert metadata["selection"]["chi2_resolution_relative"] == .08
    assert metadata["selection"]["missing_mass_window_gev"] is None
    assert metadata["inputs"][0]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert metadata["forward_pid_policies"] == [{
        "path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "available": False, "policy": None, "reason": "legacy_unspecified",
    }]
    assert metadata["central_pid_policies"] == metadata["forward_pid_policies"]
    assert metadata["counts_by_run_state"] == [{"run": 811, "polarization": 1, "input": 2, "written": 1, "not_one_proton": 1}]
    assert not any("fit" in b.GetName() for b in output.Get("reco").GetListOfBranches())
    output.Close()
    assert len(read_reconstructed(cfg.output_file, "reco")) == 1


@pytest.mark.parametrize("policy_kind", ["historical", "ml"])
@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize("detector", ["forward", "central"])
def test_pid_policies_remain_bound_to_each_input_including_empty_files(tmp_path, workers, detector, policy_kind):
    selected = tmp_path / "selected"
    selected.mkdir()
    mc_policy = {"name": "legacy_mc_etadeu_ow" if detector == "forward" else "legacy_mc_etadeu_bgo",
                 "algorithm": "legacy_300_grid", "precedence": ["pion", "proton"]}
    if policy_kind == "ml":
        # Break caught: reconstruction normalizes or drops declared ML identity,
        # ordered feature transforms/missingness, thresholds or control/split data.
        mc_policy = {
            "name": "ml", "requested": "ml", "algorithm": "in_memory_callback",
            "precedence": "adapter_booleans",
            "model": {"name": "test_only", "version": "1", "sha256": "a" * 64},
            "runtime": {"name": "test_only_cpp", "version": "1", "config": {}},
            "features": [
                {"name": "tof", "unit": "ns", "transform": "identity", "missingness": "nan_allowed"},
                {"name": "dedx", "unit": "MeV", "transform": "identity", "missingness": "nan_allowed"},
            ],
            "decision": {"thresholds": {"proton": 0.5, "pion": 0.5}, "rule": "test_only_booleans"},
            "domain": {"detectors": [detector], "purpose": "test_only"},
            "controls": {"id": "test_only"}, "splits": {"id": "test_only"},
            "input_identity": {"id": "test_only_synthetic_h70"},
        }
    data_policy = {"name": "data_period", "period": "1998_uv"}
    expected = []
    for name, policy, empty in (("a_mc.root", mc_policy, False),
                                ("b_data.root", data_policy, True),
                                ("c_historical.root", None, False)):
        path = selected / name
        metadata = {f"{detector}_pid_policy": policy} if policy is not None else {}
        _selected(path, metadata=metadata, empty=empty)
        record = {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "available": policy is not None, "policy": policy}
        if policy is None:
            record["reason"] = "legacy_unspecified"
        expected.append(record)
    cfg = reco_core.RecoConfig(selected, tmp_path / "reco.root", chi2_cut=1000,
                               missing_mass_window=None, workers=workers)
    assert reco_core.run_reconstruction(cfg, rp.ETA_PI0) == 2
    output = ROOT.TFile.Open(str(cfg.output_file))
    try:
        metadata = json.loads(output.Get("reconstruction_provenance").GetTitle())
        assert metadata[f"{detector}_pid_policies"] == expected
        other_detector = "central" if detector == "forward" else "forward"
        assert metadata[f"{other_detector}_pid_policies"] == [
            {"path": record["path"], "sha256": record["sha256"],
             "available": False, "policy": None, "reason": "legacy_unspecified"}
            for record in expected
        ]
        assert metadata["schema"] == 2
        assert metadata["selection_algorithm"] == "pairing_missing_mass"
    finally:
        output.Close()


@pytest.mark.parametrize("policy", [None, [], {}, {"name": ""}])
@pytest.mark.parametrize("detector", ["forward", "central"])
def test_malformed_declared_pid_policy_is_not_treated_as_historical(tmp_path, policy, detector):
    selected = tmp_path / "selected"
    selected.mkdir()
    _selected(selected / "input.root", metadata={f"{detector}_pid_policy": policy})
    cfg = reco_core.RecoConfig(selected, tmp_path / "reco.root", chi2_cut=1000,
                               missing_mass_window=None)
    with pytest.raises(ValueError, match=f"invalid preanalysis provenance {detector}_pid_policy"):
        reco_core.run_reconstruction(cfg, rp.ETA_PI0)
    assert not cfg.output_file.exists()


def test_output_cannot_replace_stage2_receipt(tmp_path, runtime_bundle):
    f = runtime_bundle
    selected = tmp_path / 'selected'
    selected.mkdir()
    _selected(selected / 'input.root')
    receipt = f.path.parent / 'selection.json'
    original = receipt.read_bytes()
    cfg = reco_core.RecoConfig(selected, receipt, model_dir=f.stage1, stage2_model_dir=f.path,
                              beam_profile='uv', energy_range_gev=(1.1, 1.5))
    with pytest.raises(ValueError, match="must not overwrite an input"):
        reco_core.run_reconstruction(cfg, rp.ETA_PI0, f.gate)
    assert receipt.read_bytes() == original


def test_real_stage2_root_preserves_stage1_score_and_captured_artifacts(tmp_path, runtime_bundle, monkeypatch):
    from reconstruction.runtime.provenance import validate_reconstruction_selection, validate_energy_domain
    from graal_common.physics.pairing import chi2_per_pairing, pair_masses, pairings
    from bdt_training.training import stage2_optimization as opt
    f = runtime_bundle
    selected = tmp_path / 'selected'
    selected.mkdir()
    _selected(selected / 'input.root')
    photons = np.array([[(.1, 0, .2, .25), (-.1, 0, .2, .25),
                         (0, .05, .1, .12), (0, -.05, .1, .12)]])
    protons = np.array([[0, 0, .1, .95]])
    beams = np.array([[0, 0, 1.2, 1.2]])
    stage1_score = float(f.gate.scores_many(photons, protons, beams)[0])
    scores = opt.predict_scores(f.trained, opt.build_features(photons, protons, beams[:, 3],
                                f.config.feature_set), f.config)
    index = int(scores.argmax(axis=1)[0])
    expected_chi2 = chi2_per_pairing(pair_masses(photons), rp.ETA_PI0.hypothesis)[0, index]
    original_hash = opt.file_hash(f.path / 'metadata.json')
    original_scores = f.gate.scores_many
    def mutate_after_load(*args):
        (f.path / 'metadata.json').write_text('{}')
        return original_scores(*args)
    monkeypatch.setattr(f.gate, 'scores_many', mutate_after_load)
    cfg = reco_core.RecoConfig(selected, tmp_path / 'stage2.root', output_tree='reco_eta_pi0_bdt',
        chi2_cut=float('inf'), missing_mass_window=None, model_dir=f.stage1,
        stage2_model_dir=f.path, beam_profile='uv', energy_range_gev=(1.1, 1.5))
    assert reco_core.run_reconstruction(cfg, rp.ETA_PI0, f.gate) == 1
    output = ROOT.TFile.Open(str(cfg.output_file))
    try:
        tree = output.Get('reco_eta_pi0_bdt')
        metadata = validate_reconstruction_selection(output, tree)
        validate_energy_domain(metadata, 'uv', (1.1, 1.5), requires_bdt=True)
        tree.GetEntry(0)
        assert tree.bdt_score == pytest.approx(stage1_score)
        assert tree.chi2 == pytest.approx(expected_chi2)
        assert tree.eta_gamma1.E() == photons[0, pairings(rp.ETA_PI0.hypothesis)[index].heavy[0], 3]
        assert metadata['selection']['pairing']['metadata_sha256'] == original_hash
        assert metadata['schema'] == 2 and metadata['selection_algorithm'] == 'pairing_missing_mass'
        assert len(metadata['model_inputs']) == 3
        assert len(metadata['stage2_model_inputs']) == 7
        assert {'stage2_optimization.py', 'stage2_diagnostic.py'} <= {
            Path(row['path']).name for row in metadata['source_files']}
    finally:
        output.Close()
    assert len(read_reconstructed(cfg.output_file, 'reco_eta_pi0_bdt')) == 1


def test_real_stage2_batches_preserve_raw_source_rows(tmp_path, runtime_bundle, monkeypatch):
    from reconstruction.tests.test_parallel_reconstruction import _selected as selected_with_raw
    from graal_common.io.raw_tracks import snapshot_raw_tracks
    f = runtime_bundle
    selected = tmp_path / 'selected'
    selected.mkdir()
    selected_with_raw(selected / 'input.root', (0, 1, 2, 3, 4, 5))
    monkeypatch.setattr(reco_core, '_GATE_CHUNK', 2)
    cfg = reco_core.RecoConfig(selected, tmp_path / 'raw-stage2.root', output_tree='reco',
        chi2_cut=float('inf'), missing_mass_window=None, model_dir=f.stage1,
        stage2_model_dir=f.path, beam_profile='uv', energy_range_gev=(1.1, 1.5))
    assert reco_core.run_reconstruction(cfg, rp.ETA_PI0, f.gate) == 4
    output = ROOT.TFile.Open(str(cfg.output_file))
    try:
        observed = [(int(row.Xstrip), snapshot_raw_tracks(row)['RawSourceEntry'])
                    for row in output.Get('reco')]
        assert observed == [(0, 100), (2, 102), (3, 103), (4, 104)]
    finally:
        output.Close()
