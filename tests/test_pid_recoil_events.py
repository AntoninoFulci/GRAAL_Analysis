"""Synthetic tests of the recoil sample before event-level and PID cuts."""
from collections import Counter
from itertools import permutations

import awkward as ak
import numpy as np
import pytest

from scripts import pid_recoil_events as recoil


RUN = dict(run=2159, period="1999_d1", target="D", role="training")


def event(code=7):
    e = [recoil.M_PI0 / 2] * 2 + [recoil.M_ETA / 2] * 2
    return dict(
        Idrun=2159, Idevt=3, Ncstrip=1, Eg_tag_strip=[1.2],
        Nass_3=4, Itipo_track=[11] * 4, Iass_3=[[j, 0, 0] for j in (2, 1, 4, 3)],
        Nb_traces_cyl=0, I_bar_track=[0] * 4, Nbar=1, Ibar=[4], Ebar=[3.],
        Thet_centr_track=[90.] * 4, Phi_centr_track=[0., 180., 90., 270.],
        Eclusc_track=e, Dedx_track=[0.] * 4, T_bar_track=[0.] * 4,
        Nbclus=4, Eclus=e, Mclus=[3] * 4, Emax=e,
        Sx1=e, Sy1=e, Sx2=e, Sy2=e,
        Nparf=1, N_traf=2, Index_trf=[2], Iass_trf=[1, code],
        Ind_traf=[[0, 0, 1], [1, 1, 2 if code == 7 else 0]],
        Theta_trf=[3.], Phi_trf=[0.], Tof_trf=[18.], De_trf=[220.],
        Nshow=2, Eshow=[999., 8.], Tshow=[888., 27.],
        Nppln2=1, M_wal=1, Wal_par=[[1., 2., 15., 200., 14., 192., 15., 200.]],
        Iass_track=[0],
    )


def arrays(*rows):
    return {k: ak.Array([r[k] for r in rows]) for k in rows[0]}


def sample(*rows):
    counts = Counter()
    data = recoil.chunk(recoil.flatten(arrays(*rows)), RUN, 100, counts)
    return data, counts


def test_complete_event_order_signs_and_component_links():
    a, b = event(6), event(7)
    a["Iass_track"] = [10]
    b["Eshow"] = [1000., 42.]
    data, counts = sample(a, b)
    assert counts["primary"] == 2 and counts["nonfinite_x"] == 0
    assert data["entry"].tolist() == [100, 101]
    assert data["slot"].tolist() == [0, 0]
    assert data["X"].dtype == np.float32
    np.testing.assert_array_equal(data["X"], [[220, 18, 15, 200, 0, 0, 1, 0, 0, 0],
                                             [220, 18, 15, 200, 14, 192, 0, 1, 42, 27]])
    assert data["eta_pi0"].all()
    np.testing.assert_allclose(data["other"], recoil.M_ETA)
    np.testing.assert_allclose(data["q"], 1.2)
    np.testing.assert_allclose(data["y"], 0., atol=1e-14)
    np.testing.assert_allclose(data["theta"], np.deg2rad(3.))
    np.testing.assert_allclose(data["angle"], data["theta"])
    for key, mass in (("rp", recoil.M_PROTON), ("rd", recoil.M_DEUTERON)):
        expected = 1.2 - recoil.M_PI0 - recoil.M_ETA + mass - np.hypot(1.2, mass)
        np.testing.assert_allclose(data[key], expected)
    ref = recoil.pid.reference_masks("1999_d1", "forward", 2159, np.array([6, 7]),
                                     dedx=data["X"][:, 0], tof=data["X"][:, 1])
    for key in ("proton", "pion", "deuteron", "unknown"):
        np.testing.assert_array_equal(data[key], ref[key])


def test_mass_and_angle_failures_retained_and_pid_inputs_do_not_define_recoil():
    a, b, c = event(), event(), event()
    b["Theta_trf"] = [65.]
    c["Eclusc_track"] = [.002] * 4
    d = event(6)
    d.update(Tof_trf=[2.], De_trf=[1.])
    data, counts = sample(a, b, c, d)
    assert len(data["X"]) == 4 and counts["primary"] == 2
    assert data["eta_pi0"].tolist() == [True, True, False, True]
    assert np.isnan(data["other"][2])
    assert data["angle"][1] > recoil.ALIGNMENT
    for k in ("eg", "q", "y", "angle", "theta", "rp", "rd", "eta_pi0", "other"):
        assert data[k][0] == data[k][-1]


def test_every_disjoint_pairing_and_nearest_pi0_without_eta():
    k = np.array([[recoil.M_PI0 / 2, 0, 0], [-recoil.M_PI0 / 2, 0, 0],
                  [0, recoil.M_ETA / 2, 0], [0, -recoil.M_ETA / 2, 0]])
    ok, other = recoil.photon_pairs(np.stack([k[list(p)] for p in permutations(range(4))]))
    assert ok.all()
    np.testing.assert_allclose(other, recoil.M_ETA)
    k[2:] *= .5
    ok, other = recoil.photon_pairs(k[None])
    assert not ok[0] and other[0] == pytest.approx(recoil.M_ETA / 2)


@pytest.mark.parametrize("changes", [
    dict(Idevt=-1), dict(Theta_trf=[180.]), dict(Tof_trf=[0.]), dict(De_trf=[np.nan]),
    dict(Itipo_track=[11, 11, 11, 13]), dict(Itipo_track=[11, 11, 11, 12]),
    dict(Nparf=2, Index_trf=[1, 2], Theta_trf=[13., 3.], Phi_trf=[22., 0.],
         Tof_trf=[10., 18.], De_trf=[3., 220.]),
    dict(Index_trf=[3]), dict(Ind_traf=[[0, 0, 1], [1, 1, 3]]),
    dict(Ind_traf=[[0, 0, 1], [1, 1, 0]]), dict(Eg_tag_strip=[1., 2.], Ncstrip=2),
    dict(Iass_3=[[1, 0, 0], [1, 0, 0], [3, 0, 0], [4, 0, 0]]),
])
def test_bad_event_never_borrows_a_later_event(changes):
    first = dict(event(), **changes)
    data, _ = sample(first, event())
    assert data["entry"].tolist() == [101]
    empty, _ = sample(first)
    assert empty["X"].shape == (0, 10)


def test_nonfinite_rw_is_counted_and_unassociated_showers_ignored():
    a, b = event(), event(6)
    a["Eshow"] = b["Eshow"] = [3., np.nan]
    data, counts = sample(a, b)
    assert data["entry"].tolist() == [101]
    assert counts["nonfinite_x"] == counts["nonfinite_x_primary"] == 1
    assert np.isfinite(data["X"]).all()
    a["Eshow"] = [3.]
    with pytest.raises(ValueError, match="Eshow"):
        sample(a)


def test_manifest_and_embedded_run_checked_before_analysis():
    recoil.validate([RUN], "training")
    for records in ([RUN, RUN], [dict(RUN, role="tuning")], [dict(RUN, target="P")],
                    [dict(RUN, period="2005_d1")], []):
        with pytest.raises(ValueError):
            recoil.validate(records, "training")
    with pytest.raises(ValueError, match="embedded run"):
        sample(dict(event(), Idrun=2160))


def test_extraction_checks_input_digest_and_entries_before_writing(tmp_path, monkeypatch):
    class Tree:
        num_entries = 3

        def iterate(self, branches, **kwargs):
            assert {"Eshow", "Tshow"} <= set(branches)
            assert "Typeshow" not in branches
            yield arrays(event(6), dict(event(), Idevt=-1))
            yield arrays(event())

    tree = Tree()

    class File:
        def __enter__(self):
            return {"h70": tree}

        def __exit__(self, *exc):
            pass

    raw = tmp_path / "1999_d1"
    raw.mkdir()
    (raw / "run2159.root").write_bytes(b"synthetic h70")
    monkeypatch.setattr(recoil.uproot, "open", lambda _: File())
    with pytest.raises(ValueError, match="digest"):
        recoil.extract((dict(RUN, source_sha256="changed"), tmp_path, tmp_path))
    tree.num_entries = 4
    with pytest.raises(ValueError, match="partial"):
        recoil.extract((RUN, tmp_path, tmp_path))
    assert not (tmp_path / "2159.npz").exists()
    tree.num_entries = 3
    receipt = recoil.extract((RUN, tmp_path, tmp_path))
    assert receipt["entries"] == 3 and receipt["count"] == receipt["primary"] == 2
    assert receipt["sha256"] == recoil.sha256_file(tmp_path / "2159.npz")
    with np.load(tmp_path / "2159.npz", allow_pickle=False) as data:
        assert data["entry"].tolist() == [0, 2]
        assert data["X"][:, 7].tolist() == [0, 1]
