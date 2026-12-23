"""Regression tests for the offline, measured-data PID reference."""
import re

import numpy as np
import pytest

from scripts import pid_raw_reference as ref


def test_period_contours_match_native_root_including_vertices():
    root = pytest.importorskip("ROOT")
    rng = np.random.default_rng(42)
    paths = sorted(ref.CUTS.glob("*.cpp"))
    assert paths
    for path in paths:
        species, region, period = re.fullmatch(
            r"(Proton|Deuteron|Pion)(Fwd|Cnt)Cut_(.*)", path.stem
        ).groups()
        detector = {"Fwd": "forward", "Cnt": "central"}[region]
        vertices = ref.cut_vertices(period, detector, species.lower())
        assert root.gROOT.LoadMacro(str(path)) == 0, path
        cut = getattr(root, path.stem)()
        assert cut.GetN() == len(vertices), path
        assert all((cut.GetPointX(i), cut.GetPointY(i)) == point
                   for i, point in enumerate(vertices)), path
        points = np.array(vertices)
        signals = rng.uniform(points.min(0), points.max(0), size=(100, 2)).astype("f")
        probes = np.vstack([points, signals])
        expected = [cut.IsInside(x, y) for x, y in probes]
        assert np.array_equal(ref._inside(*probes.T, vertices), expected), path


def test_central_historical_types_and_unassigned_slots():
    masks = ref.reference_masks("1998_uv", "central", 1321, [13, 14, 11, 12, 14, 14],
                                energy=[.1, .1, .1, .1, 5., .1],
                                dedx=[7., 2.5, np.nan, 2.5, 0., np.nan], tof=None)
    assert masks["proton"].tolist() == [True, False, False, False, False, False]
    assert masks["pion"].tolist() == [False, True, False, False, False, False]
    assert masks["photon"].tolist() == [False, False, True, False, False, False]
    assert masks["supported"].tolist() == [True, True, True, False, True, False]
    assert masks["unknown"].tolist() == [False, False, False, True, True, True]
    assert not (masks["neutron"] | masks["deuteron"] | masks["ambiguous"]).any()


def test_central_proton_precedence_preserves_raw_overlap(monkeypatch):
    monkeypatch.setattr(ref, "cut_vertices", lambda *args: ((0, 0), (1, 0), (1, 1), (0, 1)))
    masks = ref.reference_masks("1998_uv", "central", 1321, [13],
                                energy=[.1], dedx=[.4], tof=None)
    assert masks["polygon_proton"][0] and masks["polygon_pion"][0]
    assert masks["proton"][0] and not masks["pion"][0]
    assert not masks["ambiguous"][0]


def test_forward_neutral_order_and_2005_exclusion_apply_separately():
    masks = ref.reference_masks("2005_d1", "forward", [4578, 4583, 4584, 4586, 4604, 4604, 4605],
                                [1, 1, 1, 1, 1, 1, 7], tof=[7.49, 7.5, 11.99, 12., 12.5, np.nan, 20.],
                                dedx=[np.nan] * 6 + [400.])
    assert masks["photon"].tolist() == [False, True, True, False, False, False, False]
    assert masks["neutron"].tolist() == [False, False, False, True, True, False, False]
    assert masks["supported"].tolist() == [True, True, True, True, True, False, False]
    assert not masks["polygon_proton"].any()


@pytest.mark.parametrize("run", [4577, 4606])
def test_missing_required_2005_cuts_at_endpoints_fail_closed(run):
    with pytest.raises(FileNotFoundError, match="ProtonFwdCut_2005_d1"):
        ref.reference_masks("2005_d1", "forward", run, [6], dedx=[400], tof=[20])


def test_forward_deuterium_only_and_raw_charged_routing():
    masks = ref.reference_masks("1999_d1", "forward", 2159, [1, 5, 6, 7],
                                dedx=[45.] * 4, tof=[40.] * 4)
    assert masks["deuteron"].tolist() == [False, True, True, True]
    assert masks["neutron"].tolist() == [True, False, False, False]
    assert len(ref.cut_vertices("2002_d1", "forward", "deuteron")) == 18
    hydrogen = ref.reference_masks("1998_uv", "forward", 1321, [6, 7, 7],
                                   dedx=[45., 400., 120.], tof=[40., 20., 10.])
    assert not hydrogen["deuteron"].any()
    assert hydrogen["proton"].tolist() == [False, True, False]
    assert hydrogen["pion"].tolist() == [False, False, True]


def test_real_forward_contour_overlap_is_not_forced_to_a_single_class():
    masks = ref.reference_masks("2006_d", "forward", 4802, [6], dedx=[9.], tof=[13.7])
    assert masks["proton"][0] and masks["pion"][0] and masks["ambiguous"][0]
    assert not masks["unknown"][0]


def test_forward_beta_gate_changes_four_vectors_only(monkeypatch):
    monkeypatch.setattr(ref, "cut_vertices", lambda *args: ((8, 0), (12, 0), (12, 1), (8, 1)))
    masks = ref.reference_masks("1999_d1", "forward", 2159, [5, 6], dedx=[.4, .4], tof=[11., 11.])
    assert masks["proton"].tolist() == masks["deuteron"].tolist() == [False, True]
    assert masks["polygon_proton"].all() and masks["polygon_deuteron"].all()
    assert masks["pion"].all()


def test_bad_inputs_never_change_contours_or_broadcast_slots():
    with pytest.raises(ValueError, match="invalid period"):
        ref.cut_vertices("../1998_uv", "central", "proton")
    with pytest.raises(ValueError, match="misaligned"):
        ref.reference_masks("1998_uv", "forward", 1321, [1, 6], dedx=[1.], tof=[10., 11.])
    with pytest.raises(ValueError, match="association"):
        ref.reference_masks("1998_uv", "forward", 1321, [-1], dedx=[7.], tof=[11.])


def test_paired_overlap_accounts_for_exclusions_and_empty_union():
    metrics = ref.overlap([True, True, False, False, True], [True, False, True, False, False],
                          [True, True, True, True, False])
    assert metrics == dict(n_compared=4, n_excluded=1, both=1, manual_only=1, ml_only=1,
                           neither=1, n_manual=2, n_ml=2, n_union=3, jaccard=1/3,
                           common_over_manual=.5, common_over_ml=.5)
    assert ref.overlap([False], [False])["jaccard"] is None
    with pytest.raises(ValueError, match="aligned"):
        ref.overlap([True], [False, False])
    with pytest.raises(ValueError, match="boolean"):
        ref.overlap([True], [.75])
