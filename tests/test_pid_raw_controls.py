"""Synthetic four-species kinematic controls, independent of charged PID."""
from collections import Counter

import awkward as ak
import numpy as np
import pytest

from scripts import pid_raw_controls as pid


def _control(central, forward, *, target="P", beam=(1.,)):
    """Single event, tuples (code, theta, phi, measured energy if central)."""
    def table(rows, detector):
        codes = np.array([r[0] for r in rows], dtype=int)
        values = dict(e=np.zeros(len(rows), int), code=codes, valid=np.ones(len(rows), bool),
                      theta=np.array([r[1] for r in rows]), phi=np.array([r[2] for r in rows]),
                      charged=np.isin(codes, (13, 14) if detector == "central" else (6, 7)))
        # A tag depending on the candidate PID signals would fail here.
        if detector == "central":
            values["energy"] = np.array([r[3] for r in rows])
        return values

    sample = dict(Idrun=np.array([1321 if target == "P" else 2159]), Idevt=np.array([3]),
                  Ncstrip=np.array([len(beam)]), Eg_tag_strip=np.array(beam))
    c, f = pid.controls(sample, table(central, "central"), table(forward, "forward"), target)
    return c.tolist(), f.tolist()


def test_angle_only_npi_requires_one_beam_and_coplanarity():
    # 1 GeV incident photon, pi+ at 140 degrees in the CM.
    pion = [(14, 113.018109, 0., np.nan)]
    neutron = [(1, 17.158922, 180.)]
    assert _control(pion, neutron) == (["npi_pi"], ["npi_n"])
    assert _control(pion, [(1, 17.158922, 160.)]) == ([""], [""])
    assert _control(pion, [(1, 17.158922, 540.)]) == ([""], [""])
    assert _control(pion, neutron, target="D") == ([""], [""])
    for beam in [(), (1., 1.), (np.nan,), (-1.,)]:
        assert _control(pion, neutron, beam=beam) == ([""], [""])


def test_forward_photon_uses_other_photon_and_directions_only():
    # pi0 at 32 degrees in the CM, two-body proton recoil.
    p = (13, 69.895359, 180., np.nan)
    gamma = (11, 25.149651, 314.517908, .1692484)
    f = [(1, 18.593287, 11.901260)]
    assert _control([p, gamma], f) == (["", ""], ["pi0_gamma"])
    assert _control([p, (*gamma[:3], .9)], f) == (["", ""], [""])


@pytest.mark.parametrize("theta,phi,energy,recoil,tag", [
    (111.761556, 20.745508, .20514823, 17.186873, "gg_p"),
    (123.147708, 17.022082, .27534999, 18.718822, "gg_d"),
    # Low recoil, both masses plausible on D. No species assignment.
    (18.593287, 11.901260, .77997183, 69.895359, ""),
])
def test_neutral_pair_separates_proton_and_deuteron(theta, phi, energy, recoil, tag):
    pair = [(11, theta, phi, energy),
            (11, theta, 360 - phi, energy) if tag else (11, 25.149651, 314.517908, .16924840)]
    charged = [(6, recoil, 180.)]
    assert _control(pair, charged, target="D") == (["", ""], [tag])
    assert _control(pair, [(6, recoil, 150.)], target="D") == (["", ""], [""])
    if tag == "gg_d":
        assert _control(pair, charged) == (["", ""], [""])


def test_three_charged_maps_permuted_proton_and_rejects_singular_case():
    # Uniformly spaced azimuth, equal transverse momenta, longitudinal
    # momenta (.78, .08, .14) GeV/c. Proton stored last, in forward.
    c = [(14, 74.617959, 120., np.nan), (13, 64.291965, 240., np.nan)]
    assert _control(c, [(7, 20.446110, 0.)]) == (["three_pi", "three_pi"], ["three_p"])
    assert _control(c, [(7, *c[0][1:3])]) == (["", ""], [""])


@pytest.mark.parametrize("angles,expected", [
    ((20.446110, 74.617959, 64.291965), "three_p"),
    ((25.008937, 77.600239, 68.955531), "three_d"),
    ((56.706799, 20.841182, 16.938096), ""),  # d and p within the 50 MeV gap
])
def test_three_charged_d_target_compares_all_six_assignments(angles, expected):
    a, b, c = angles
    central = [(14, b, 120., np.nan), (13, c, 240., np.nan)]
    forward = [(6, a, 0.)]
    other = "three_pi" if expected else ""
    assert _control(central, forward, target="D") == ([other, other], [expected])
    if expected == "three_d":
        assert _control(central, forward) == (["", ""], [""])


@pytest.fixture
def columns():
    # Two events reuse Idevt and component numbers. Reverse association order
    # within each event so an accidental slot-for-component join is observable.
    row = dict(
        Idrun=1321, Idevt=3, Ncstrip=1, Eg_tag_strip=[1.],
        Nass_3=2, Itipo_track=[13, 14], Iass_3=[[2, 1, 0], [1, 2, 1]],
        Nb_traces_cyl=1, I_bar_track=[4, 9], Nbar=2, Ibar=[4, 9], Ebar=[3., 6.],
        Thet_centr_track=[40., 43.], Phi_centr_track=[30., 80.],
        Eclusc_track=[.1, .2], Dedx_track=[7., 2.], T_bar_track=[9., 7.],
        Nbclus=2, Eclus=[.19, .09], Mclus=[3, 5], Emax=[.15, .08],
        Sx1=[1., 2.], Sy1=[3., 4.], Sx2=[5., 6.], Sy2=[7., 8.],
        Nparf=2, N_traf=2, Index_trf=[2, 1], Iass_trf=[6, 1],
        Ind_traf=[[1, 1, 0], [0, 0, 1]], Theta_trf=[17., 11.], Phi_trf=[180., 22.],
        Tof_trf=[11., 20.], De_trf=[30., 400.], Nshow=1, Nppln2=1, M_wal=1,
        Wal_par=[[1., 2., 15., 200., 14., 192., 15., 200.]], Iass_track=[0],
    )
    return {k: ak.Array([v, v]) for k, v in row.items()}


def test_original_entry_slot_order_and_distinct_wall_quality(columns):
    a = pid.flatten(columns)
    a["Iass_track"][1] = 10
    c, f = pid.tracks(a)
    assert c["valid"].all() and f["valid"].all()
    assert c["Mclus"].tolist() == [5, 3, 5, 3]
    assert c["Ebar"].tolist() == [3., 6., 3., 6.]
    assert f["code"].tolist() == [1, 6, 1, 6]
    assert f["wall_t2"][[1, 3]].tolist() == [14., 0.]
    assert f["wall_a2"][[1, 3]].tolist() == [192., 0.]
    assert f["wall_missing"][[1, 3]].tolist() == [0, 1]
    out = pid.extract_chunk(a, "1998_uv", 1321, "P", 99, Counter())
    assert out["central"]["entry"].tolist() == [100, 100]
    assert out["central"]["slot"].tolist() == [0, 1]
    assert out["neutral"]["slot"].tolist() == [0]
    assert out["forward"]["slot"].tolist() == [1]
    assert out["forward"]["proton"].tolist() == [True]
    assert out["forward"]["tag"].tolist() == [""]
    with pytest.raises(ValueError, match="embedded run"):
        pid.extract_chunk(a, "1998_uv", 1324, "P", 0, Counter())


def test_changing_both_reference_decisions_does_not_change_npi_tags(columns):
    a = pid.flatten(columns)
    for detector in ("Nass_3", "Nparf"):
        a[detector][:] = 1
        for key in pid.FIELDS[detector].split():
            a[key] = a[key][::2]
    a["Thet_centr_track"][:] = 113.018109
    a["Phi_centr_track"][:] = 0.
    a["Theta_trf"][:] = 17.158922
    a["Phi_trf"][:] = 180.
    a["Dedx_track"][:] = [7., 2.5]
    a["Tof_trf"][:] = [11., 13.]
    out = pid.extract_chunk(a, "1998_uv", 1321, "P", 13, Counter())
    c, n = out["central"], out["neutral"]
    assert c["entry"].tolist() == n["entry"].tolist() == [13, 14]
    assert c["proton"].tolist() == n["photon"].tolist() == [True, False]
    assert c["pion"].tolist() == n["neutron"].tolist() == [False, True]
    assert c["tag"].tolist() == ["npi_pi", "npi_pi"]
    assert n["tag"].tolist() == ["npi_n", "npi_n"]


@pytest.mark.parametrize("index,valid", [(0, [False, True]), (1, [False, False]), (3, [False, True])])
def test_invalid_or_shared_links_never_borrow_slots_from_next_event(columns, index, valid):
    a = pid.flatten(columns)
    a["Index_trf"][0] = index
    a["Ibar"][1] = a["I_bar_track"][1] = 4
    c, f = pid.tracks(a)
    assert c["valid"].tolist() == [False, False, True, True]
    assert f["valid"].tolist() == [*valid, True, True]


@pytest.mark.parametrize("key,values", [
    ("Nparf", [91, 2]), ("Nbar", [-1, 2]), ("Nbar", [2.4, 2.]),
    ("Ind_traf", [[[1, 0], [1, 0]]] * 2), ("Wal_par", [[[1.] * 6]] * 2),
    ("Index_trf", [[2., 1.]] * 2), ("De_trf", [[3.], [3.]]),
])
def test_invalid_counts_reference_types_and_component_shapes_fail_before_join(columns, key, values):
    columns[key] = ak.Array(values)
    with pytest.raises(ValueError):
        pid.flatten(columns)


@pytest.mark.parametrize("relative", ["1998_uv/run1322.root", "unknown/run1321.root", "2005_d1/run4583.root"])
def test_exclusions_precede_payload_access(tmp_path, relative):
    with pytest.raises(ValueError):
        pid.extract(tmp_path / relative, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_inclusive_keeps_untagged_roles_and_preserves_sample(columns):
    a = pid.flatten(columns)
    sampled = pid.extract_chunk(a, "1998_uv", 1321, "P", 99, Counter())
    counts = Counter()
    full = pid.extract_chunk(a, "1998_uv", 1321, "P", 99, counts, inclusive=True)
    for det, data in full.items():
        assert len(data['entry']) == counts[f'{det}_usable']
        assert len(data['entry']) > len(sampled[det]['entry'])
        mask = data['sample'] | (data['tag'] != '')
        for field in data:
            np.testing.assert_array_equal(data[field][mask], sampled[det][field])
