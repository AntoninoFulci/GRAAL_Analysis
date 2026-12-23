"""Geometry and paired selection accounting at historical PID boundaries."""
import json

import numpy as np
import pytest

from scripts.pid_edge_comparison import candidate_distance, comparison, signed_polygon_distance
from scripts.pid_raw_reference import cut_vertices, reference_masks


BOX = np.array([[0., 0.], [2., 0.], [2., 10.], [0., 10.]])


def test_finite_segment_projection_closes_open_box_and_counts_repeated_vertices():
    x = [1., 0., 2., 2., 3., 3., -.5]
    y = [5., 5., 0., 2., 5., 15., 4.]
    # At (3,15) the nearest point is the corner. Neither infinite line suffices.
    expected = [-.5, 0., 0., 0., .5, np.hypot(.5, .5), .25]
    for vertices in (BOX, BOX[::-1], BOX[[0, 0, 1, 2, 3, 0]]):
        np.testing.assert_allclose(signed_polygon_distance(x, y, vertices), expected)


def test_sloping_segment_and_independent_changes_of_axis_units_or_origin():
    vertices = np.array([[0., 0.], [4., 0.], [0., 1.]])
    points = np.array([[2., .5], [2., .75], [2., .25], [5., -.25]])
    expected = np.array([0., .25, -.25, .5]) / np.sqrt(2)
    for scale, offset in [([1., 1.], [0., 0.]), ([1e3, .01], [-13., 7.]), ([-2., 8.], [1., -6.])]:
        v = vertices * scale + offset
        x, y = (points * scale + offset).T
        np.testing.assert_allclose(signed_polygon_distance(x, y, v), expected, atol=1e-12)
        assert signed_polygon_distance(x[:1], y[:1], v)[0] == 0


def test_concave_contour_is_not_its_convex_hull():
    v = [(0, 0), (3, 0), (3, 1), (1, 1), (1, 3), (0, 3)]
    d = signed_polygon_distance([1.5, .75, 1.], [1.5, .75, 1.], v)
    np.testing.assert_allclose(d, [1/6, -np.hypot(.25, .25)/3, 0.])
    assert signed_polygon_distance([], [], v).shape == (0,)


@pytest.mark.parametrize("detector,species,period,run,code,x,y", [
    ("central", "proton", "1998_uv", 1321, 13, .1, 7.),
    ("forward", "pion", "1998_uv", 1321, 6, 10., 120.),
    ("forward", "deuteron", "1999_d1", 2159, 7, 40., 45.),
    ("forward", "deuteron", "2002_d1", 3987, 7, 40., 45.),
])
def test_actual_h70_contours_match_historical_sign_away_from_exact_edges(
        detector, species, period, run, code, x, y):
    a, b = cut_vertices(period, detector, species)[0]
    signals = dict(dedx=[y, 0., b], tof=[x, -1., a] if detector == "forward" else None,
                   energy=[x, -1., a] if detector == "central" else None)
    d = candidate_distance(period, detector, species, **signals)
    ref = reference_masks(period, detector, run, [code] * 3, **signals)
    assert d[0] < 0 < d[1] and d[2] == 0
    assert np.array_equal(d[:2] < 0, ref[f"polygon_{species}"][:2])


def test_neutral_distances_are_ns_and_do_not_change_precedence_at_threshold():
    t = [6., 7.5, 9.75, 11., 12., 12.5, 15.]
    gamma = candidate_distance("1998_uv", "neutral", "photon", tof=t)
    n = candidate_distance("1998_uv", "neutral", "neutron", tof=t)
    assert gamma.tolist() == [1.5, 0., -2.25, -1., 0., .5, 3.]
    assert n.tolist() == [6., 4.5, 2.25, 1., 0., -.5, -3.]
    ref = reference_masks("1998_uv", "forward", 1321, [1] * len(t), tof=t, dedx=[0.] * len(t))
    assert ref["photon"][1] and not ref["photon"][4] and ref["neutron"][4]


def test_switches_new_assignments_and_abstentions_partition_the_gain():
    manual = [True, True, True, False, False, False, False, False, True]
    ml = [True, False, False, True, True, True, False, False, False]
    other_manual = [True, False, False, True, False, False, False, True, False]
    other_ml = [False, True, False, False, False, False, False, True, False]
    eligible = [True] * 8 + [False]
    out = comparison(manual, ml, other_manual, None, [], eligible, other_ml)
    r = out["overall"]
    assert not out["bands"] and not out["bins"]
    assert r["n_compared"] == 8 and r["n_excluded"] == 1
    assert (r["both"], r["manual_only"], r["ml_only"], r["neither"]) == (1, 2, 3, 2)
    assert (r["from_unknown"], r["from_other"], r["n_unknown_manual"]) == (2, 1, 3)
    assert r["to_unknown"] == r["to_other"] == 1
    assert r["net_gain"] == 1 and r["net_over_manual"] == pytest.approx(1/3)
    assert r["net_over_compared"] == 1/8
    assert r["recovered_over_unknown"] == pytest.approx(2/3)
    assert r["jaccard"] == pytest.approx(1/6)


def test_signed_partition_and_nested_absolute_bands_include_upper_edges():
    d = np.array([-.11, -.1, -.05, -.02, 0., 0., .02, .05, .1, .11])
    manual = d < 0
    manual[4] = True  # ROOT may include one exact boundary and exclude another.
    ml = ~manual
    out = comparison(manual, ml, np.zeros_like(ml), d, [.02, .05, .1])
    assert [r["n_compared"] for r in out["bins"]] == [1, 1, 1, 1, 2, 1, 1, 1, 1]
    assert [(r["radius"], r["n_compared"]) for r in out["bands"]] == [(.02, 4), (.05, 6), (.1, 8)]
    assert [r["side"] for r in out["bins"]] == ["inside"] * 4 + ["edge"] + ["outside"] * 4
    assert [r["max_abs"] for r in out["bins"]] == [None, .1, .05, .02, 0, .02, .05, .1, None]
    assert out["bins"][4]["n_manual"] == out["bins"][4]["n_ml"] == 1
    assert out["bins"][0]["net_gain"] == -1
    assert out["bins"][0]["to_unknown"] is None
    for key in ("n_compared", "n_ml", "n_manual", "both", "net_gain", "from_unknown", "from_other"):
        assert sum(r[key] for r in out["bins"]) == out["overall"][key]
    json.dumps(out, allow_nan=False)


def test_zero_support_gives_undefined_rates_and_nonzero_absolute_gains_survive():
    mask = np.array([], dtype=bool)
    out = comparison(mask, mask, mask, [], [.02], other_ml=mask)
    for r in [out["overall"], *out["bins"], *out["bands"]]:
        assert r["n_compared"] == r["both"] == r["net_gain"] == 0
        for key in ("net_over_manual", "net_over_compared", "recovered_over_unknown", "jaccard"):
            assert r[key] is None
    gains = comparison([False], [True], [False], [.3], [.05])["overall"]
    assert gains["net_gain"] == gains["from_unknown"] == 1
    assert gains["net_over_manual"] is None
    json.dumps(out, allow_nan=False)


@pytest.mark.parametrize("vertices", [
    [(1, 0), (1, 2), (1, 3)], [(1, 0), (2, 1), (3, 2)], [(0, 1), (1, np.inf), (2, 5)],
    [(1, 2), (2, 3)], [(1, 2, 3)] * 4,
])
def test_invalid_or_collinear_contours_raise(vertices):
    with pytest.raises(ValueError):
        signed_polygon_distance([0], [1], vertices)


@pytest.mark.parametrize("d,edges", [
    ([.2], [0.]), ([.2], [-.3]), ([.2], [.1, .1]), ([.2], [.2, .1]),
    ([.2], [np.inf]), ([np.nan], [.2]), (None, [.15]), ([.2, .3], []),
])
def test_invalid_distances_and_bins_are_not_silently_discarded(d, edges):
    with pytest.raises(ValueError):
        comparison([True], [False], [False], d, edges)


def test_misalignment_or_nonboolean_flags_cannot_broadcast():
    with pytest.raises(ValueError):
        signed_polygon_distance([0., .2], [1.], BOX)
    with pytest.raises(ValueError):
        candidate_distance("1998_uv", "neutral", "proton", tof=[12.])
    with pytest.raises(ValueError):
        comparison([True], [False], [0], [0.], [])
    with pytest.raises(ValueError):
        comparison([True], [False], [False], [0.], [], other_ml=[True, False])
