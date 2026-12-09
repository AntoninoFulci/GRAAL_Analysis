"""Public azimuth policy reaches controls and empty-output provenance."""
from argparse import Namespace
from types import SimpleNamespace

import pytest

from observable_extraction import beam_asymmetry, workflow, period_workflow
from observable_extraction import compare_gate, compare_mass_selection, compare_track_selection, compare_bdt_models

CLIS = (beam_asymmetry, compare_gate, compare_mass_selection, compare_track_selection, compare_bdt_models)


@pytest.mark.parametrize("module", CLIS)
def test_all_public_clis_default_to_pair_sum_and_parse_complementary(module):
    parser = module.build_parser()
    required = []
    selected_parser = parser
    if module is compare_mass_selection:
        required.append("compare")
        selected_parser = next(a for a in parser._actions if a.dest == "command").choices["compare"]
    for action in selected_parser._actions:
        if action.required:
            required.extend([action.option_strings[0], next(iter(action.choices)) if action.choices else "placeholder"])
    assert parser.parse_args(required).azimuth_policy == "pair_sum"
    assert parser.parse_args(required + ["--azimuth-policy", "complementary"]).azimuth_policy == "complementary"
    with pytest.raises(SystemExit):
        parser.parse_args(required + ["--azimuth-policy", "invalid"])


@pytest.mark.parametrize("runner", [workflow.run_single, period_workflow.run_periods,
    compare_gate.run, compare_mass_selection.run, compare_track_selection.run, compare_bdt_models.run])
def test_invalid_policy_fails_before_input_access(runner):
    with pytest.raises(ValueError, match="azimuth"):
        runner(Namespace(azimuth_policy="invalid"))


def test_empty_period_preserves_selected_policy(tmp_path, monkeypatch):
    from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events
    import numpy as np
    source = _synthetic_events()
    events = source.take(np.zeros(len(source), dtype=bool))
    args = beam_asymmetry.build_parser().parse_args(["--output-dir", str(tmp_path), "--azimuth-policy", "complementary"])
    args.raw = None
    seen = []
    def extract(**kwargs):
        seen.append(kwargs["azimuth_policy"])
        return SimpleNamespace(points=(), binning_candidates=(), candidate_ratio_objects=())
    monkeypatch.setattr(workflow, "extract_sample", extract)
    monkeypatch.setattr(workflow, "write_root_output", lambda *a: None)
    payload = workflow._run_single(args, prepared=({(args.raw_bdt, "reco_eta_pi0_bdt"): events}, {}),
                                   metadata={}, period="1998_uv")
    assert seen == ["complementary"]
    assert payload.point_context["azimuth_policy"] == "complementary"
    assert payload.extraction_metadata["azimuth_policy"] == "complementary"
    assert payload.uncertainty_metadata["azimuth_policy"] == "complementary"
    assert "azimuth_policy=complementary" in payload.provenance


def test_nominal_sideband_and_brem_receive_same_policy(tmp_path, monkeypatch):
    from dataclasses import replace
    import numpy as np
    from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events
    from observable_extraction.core.models import FluxExposure
    from observable_extraction.extraction import extract_sample
    events = _synthetic_events()
    states = events.polarization.copy()
    states[0] = 0
    events = replace(events, polarization=states)
    exposures = {(811, 17): FluxExposure(811, 17, 1.15, 1.2, .9, .2, .6, .55)}
    args = beam_asymmetry.build_parser().parse_args([
        "--output-dir", str(tmp_path), "--azimuth-policy", "complementary",
        "--sideband", str(tmp_path / "side.root"), "--signal-mc", str(tmp_path / "mc.root"),
        "--estimator", "likelihood"])
    args.raw = None
    seen = {}
    def extract(**kwargs):
        seen["nominal"] = kwargs["azimuth_policy"]
        return extract_sample(**kwargs)
    def background(*args, **kwargs):
        seen["sideband"] = kwargs["azimuth_policy"]
        return {}
    original_project = workflow.project_all_pairs
    def project(*args, **kwargs):
        seen["brem"] = kwargs["azimuth_policy"]
        return original_project(*args, **kwargs)
    monkeypatch.setattr(workflow, "extract_sample", extract)
    monkeypatch.setattr(workflow, "_background_asymmetries", background)
    monkeypatch.setattr(workflow, "_estimate_background_fractions", lambda *a: ({}, 0.))
    monkeypatch.setattr(workflow, "project_all_pairs", project)
    for name in ("write_root_output", "_write_result_reports", "write_false_asymmetry_controls_pdf",
                 "write_photon_multiplicity_pdf", "write_background_control_pdf"):
        monkeypatch.setattr(workflow, name, lambda *a, **k: None)
    prepared = {(args.raw_bdt, "reco_eta_pi0_bdt"): events,
                (args.sideband, workflow.SIDEBAND_TREE): events,
                (args.signal_mc, workflow.SIDEBAND_TREE): events}
    payload = workflow._run_single(args, prepared=(prepared, exposures))
    assert seen == {"nominal": "complementary", "sideband": "complementary", "brem": "complementary"}
    assert payload.point_context["azimuth_policy"] == "complementary"
    assert payload.extraction_metadata["azimuth_policy"] == "complementary"
    assert payload.uncertainty_metadata["azimuth_policy"] == "complementary"


@pytest.mark.parametrize("module", [compare_mass_selection, compare_track_selection])
def test_selection_comparisons_share_policy_with_bootstrap_and_retention(module, monkeypatch):
    import numpy as np
    from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events
    events = _synthetic_events()
    seen = []
    def extract(*a, **kwargs):
        seen.append(("extract", kwargs["azimuth_policy"]))
        return {"before": (), "after": ()}
    def bootstrap(*a, **kwargs):
        seen.append(("bootstrap", kwargs["azimuth_policy"]))
        return {}, np.empty((0,0)), (), ()
    def retention(*a, **kwargs):
        seen.append(("retention", kwargs["azimuth_policy"]))
        return {}
    monkeypatch.setattr(module, "_extract", extract)
    monkeypatch.setattr(module, "bootstrap_comparison", bootstrap)
    monkeypatch.setattr(module, "_phi_retention", retention)
    monkeypatch.setattr(module, "difference_errors", lambda *a: {})
    monkeypatch.setattr(module, "selected_cutflow", lambda *a, **k: {})
    if module is compare_mass_selection:
        report, _ = module.compare_mass_samples(events, {}, {}, [1.1,1.5], None,
            replicas=2, seed=1, azimuth_policy="complementary")
    else:
        report, _ = module.compare_samples(events, events, {}, {}, [1.1,1.5],
            replicas=2, seed=1, azimuth_policy="complementary")
    assert report["azimuth_policy"] == "complementary"
    assert seen == [(name, "complementary") for name in ("extract", "bootstrap", "retention")]


def test_period_union_reextracts_with_same_policy(monkeypatch):
    from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events
    from observable_extraction.core.models import FluxExposure
    from observable_extraction.extraction import extract_sample
    from graal_common.physics.beam_profiles import UV_PROFILE
    events = _synthetic_events()
    exposures = {(811,17): FluxExposure(811,17,1.15,1.2,.9,.2,.6,.55)}
    args = beam_asymmetry.build_parser().parse_args(["--azimuth-policy", "complementary", "--estimator", "likelihood"])
    reference = extract_sample(sample_name="raw_bdt", events=events, exposures=exposures,
        estimator="likelihood", retain_ratio_objects=False, azimuth_policy="complementary",
        energy_edges=UV_PROFILE.energy_edges_gev)
    seen = []
    def extract(**kwargs):
        seen.append(kwargs["azimuth_policy"])
        return extract_sample(**kwargs)
    monkeypatch.setattr(period_workflow, "extract_sample", extract)
    closure = period_workflow._partition_closure(args, {"1998_uv": [811]}, {"input": events},
        {"raw_bdt": "input"}, exposures, reference, UV_PROFILE)
    assert seen == ["complementary"]
    assert closure["azimuth_policy"] == "complementary"
    assert closure["max_abs_sigma_difference"] < 1e-8
