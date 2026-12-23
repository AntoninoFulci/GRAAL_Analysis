"""Synthetic pre-PID response and component joins."""
import json

import pytest

from scripts import audit_pid_raw_observables as obs


SOURCE = obs.q.InputIdentity("a" * 64, "/synthetic/run1321.root", (), 1321,
                             "training", 123, "synthetic")


@pytest.fixture
def row():
    return dict(
        Idrun=1321, Idevt=42, Nass_3=3, Itipo_track=[13, 11, 21],
        Iass_3=[[2, 1, 0], [1, 0, 0], [3, 0, 0]], I_bar_track=[9, 0, 0],
        Thet_centr_track=[40., 45., 55.], Phi_centr_track=[30., 10., 20.],
        Eclusc_track=[.7, .1, .003], Dedx_track=[3., -1., -1.], T_bar_track=[45., -1.003, -1.003],
        Nbclus=2, Mclus=[3, 1], Tetclus=[45., 40.], Phiclus=[10., 30.],
        Emax=[.05, .6], Eclusc=[.1, .7], Sx1=[float("nan"), 0.],
        Nbclus_sp=1, Mclus_sp=[1], Tetclus_sp=[55.], Phiclus_sp=[20.],
        Nbar=1, Ibar=[9], Ebar=[1.9], Timbar=[45.],
        Nb_traces_cyl=0, Teta_trace_cyl=[], Phi_trace_cyl=[],
        Nparf=2, Index_trf=[2, 1], N_traf=2, Iass_trf=[6, 1], Ind_traf=[[1, 1, 0], [0, 0, 1]],
        Theta_trf=[8., 10.], Phi_trf=[12., 22.], Tof_trf=[12., 15.], De_trf=[35., 200.],
        Nppln2=1, X_pc=[2.], Y_pc=[3.], M_wal=1, Iass_track=[0],
        Wal_par=[[1., 2., 15., 200., 14., 192., 15., 200.]],
        Nshow=1, Tetshow=[8.], Phishow=[12.], Tshow=[12e-9], Eshow=[.036],
    )


def test_original_slots_join_components_by_raw_reference_and_skip_sp(row):
    report = obs.inventory(SOURCE, [(100, [row])])
    groups = report["groups"]
    assert report["events"] == 1
    assert sum(group["slots"] for group in groups.values()) == 5
    assert groups["central/13"]["signals"]["Emax"]["median"] == .6
    assert groups["central/13"]["signals"]["Sx1"]["zero"] == 1
    assert groups["central/13"]["signals"]["Ebar"]["min"] == 1.9
    assert groups["central/13"]["checks"]["T_bar_track_equals_Timbar"] == 1
    assert groups["central/11"]["signals"]["Sx1"]["nonfinite"] == 1
    assert groups["central/11"]["signals"]["Dedx_track"]["negative"] == 1
    assert "Ebar" not in groups["central/11"]["signals"]
    assert groups["central/21"]["issues"]["unsupported_type"] == 1
    assert groups["central/21"]["joined"] == 0
    assert groups["forward/1"]["signals"]["Eshow"]["median"] == .036
    assert "Eshow" not in groups["forward/6"]["signals"]
    assert groups["forward/6"]["signals"]["Wal_par_6"]["median"] == 192.
    assert groups["forward/6"]["checks"]["ow_w1_w2"] == 1
    json.dumps(report, allow_nan=False)


def test_positive_decoded_pair_does_not_imply_second_plane(row):
    row["Iass_track"] = [10]
    row["Wal_par"][0][4:6] = [.011474609375, .011474609375]
    checks = obs.inventory(SOURCE, [(0, [row])])["groups"]["forward/6"]["checks"]
    assert checks["ow_w1_only_equal_positive_w2"] == 1
    assert checks["ow_w1_w2"] == 0


@pytest.mark.parametrize("index", [0, 3])
def test_index_zero_and_overflow_never_borrow_another_association(row, index):
    row["Index_trf"][0] = index
    groups = obs.inventory(SOURCE, [(0, [row])])["groups"]
    assert groups["forward/unknown"]["joined"] == 0
    assert groups["forward/6"]["slots"] == 1
    assert "forward/1" not in groups


def test_mismatched_component_mask_and_shared_references_are_quarantined(row):
    row["Iass_trf"][0] = 7
    row["Iass_3"][0][0] = 1
    groups = obs.inventory(SOURCE, [(10, [row])])["groups"]
    assert groups["forward/7"]["issues"]["component_mask_mismatch"] == 1
    assert groups["central/11"]["issues"]["shared_reference:bgo"] == 1
    assert not groups["central/13"]["signals"]


def test_normal_type_must_not_read_sp_as_ordinary_cluster(row):
    row["Iass_3"][0][0] = 3
    row["Iass_3"][2][0] = 2
    group = obs.inventory(SOURCE, [(0, [row])])["groups"]["central/13"]
    assert group["issues"]["sp_cluster"] == 1
    assert group["joined"] == 0


def test_partial_missing_arrays_and_quantiles_are_explicit(row):
    partial = {**row, "Emax": [.7], "Ebar": [None]}
    report = obs.inventory(SOURCE, [(0, [row, partial]), (20, [{**row, "Emax": [.1, .2]}])])
    group = report["groups"]["central/13"]
    assert group["signals"]["Emax"]["missing"] == 1
    assert group["signals"]["Emax"]["p95"] == pytest.approx(.58)
    assert group["signals"]["Ebar"]["missing"] == 1
    assert group["issues"]["nonnumeric:Ebar"] == 1
    assert report["missing_or_malformed_column_events"]["Emax"] == 1
    assert report["missing_or_malformed_column_events"]["Dz_trace_int"] == 3


def test_holdout_rejected_before_hashing_or_root_access(monkeypatch, tmp_path):
    monkeypatch.setattr(obs.owner, "_hash_file", lambda *args: pytest.fail("read protected input"))
    monkeypatch.setattr(obs.owner, "_open_root", lambda *args: pytest.fail("opened protected input"))
    with pytest.raises(ValueError, match="protected"):
        obs.main(["data_test/raw_data/1998_uv/run1328.root", "--output-dir", str(tmp_path / "report")])
    assert not (tmp_path / "report").exists()
