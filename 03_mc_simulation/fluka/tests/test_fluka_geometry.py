"""Native FLUKA primitive boundaries, including their Boolean complements."""
import importlib.util
from pathlib import Path
import re

import numpy as np
import pytest


SOURCE = Path(__file__).resolve().parents[1] / "geometry/convert_geometry.py"
SPEC = importlib.util.spec_from_file_location("fluka_geometry_converter", SOURCE)
geometry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(geometry)


def vertices():
    return np.array([[-2., -1., 0.], [2., -1., 0.], [2., 1., 0.], [-2., 1., 0.],
                     [-3., -1.5, 4.], [3., -1.5, 4.], [3., 1.5, 4.], [-3., 1.5, 4.]])


def transformed(points):
    a, b = .37, -.23
    rotation = np.array([[np.cos(a), -np.sin(a), 0.], [np.sin(a), np.cos(a), 0.], [0., 0., 1.]])
    tilt = np.array([[1., 0., 0.], [0., np.cos(b), -np.sin(b)], [0., np.sin(b), np.cos(b)]])
    return points @ (rotation @ tilt).T + [143., -72., 13.]


def value(body, point):
    kind, _, p = body
    if kind == "PLA":
        return p[:3] @ (point - p[3:])
    if kind == "RPP":
        return max(p[0] - point[0], point[0] - p[1], p[2] - point[1],
                   point[1] - p[3], p[4] - point[2], point[2] - p[5])
    x, y, z = point
    return p @ [x*x, y*y, z*z, x*y, x*z, y*z, x, y, z, 1.]


@pytest.mark.parametrize("transform", [lambda p: p, transformed])
def test_planar_arb8_faces_are_planes_with_outward_normals(transform):
    points = transform(vertices())
    bodies = geometry.trap_bodies("B000001", points)
    assert [b[0] for b in bodies] == ["PLA"] * 6
    assert all(value(b, points.mean(axis=0)) < 0 for b in bodies)
    for edge in range(4):
        face = points[[edge, (edge+1) % 4, edge+4, (edge+1) % 4+4]]
        assert all(abs(value(bodies[edge+2], p)) < 1e-11 for p in face)
        assert value(bodies[edge+2], face.mean(axis=0) + bodies[edge+2][2][:3] * .01) > 0


@pytest.mark.parametrize("twist", [1e-5, 1e-9])
def test_small_real_twist_stays_quadric_under_rotation(twist):
    points = vertices()
    points[5, 1] += twist
    points = transformed(points)
    bodies = geometry.trap_bodies("B000002", points)
    assert bodies[2][0] == "QUA"
    assert bodies[4][0] == "PLA"
    for fraction in [.1, .5, .9]:
        a = (1-fraction)*points[0] + fraction*points[4]
        b = (1-fraction)*points[1] + fraction*points[5]
        middle = (a+b)/2
        assert abs(value(bodies[2], middle)) < 1e-9
        toward_centre = points.mean(axis=0) - middle
        assert value(bodies[2], middle + .001*toward_centre) < 0
        assert value(bodies[2], middle - .001*toward_centre) > 0


def test_axis_aligned_box_becomes_rpp_without_erasing_small_rotation():
    box = np.array([[1., 2., 3.], [2., 0., 0.], [0., -4., 0.], [0., 0., 6.]])
    [body] = geometry.box_bodies("B000003", box)
    assert body[0] == "RPP"
    assert body[2] == pytest.approx([1., 3., -2., 2., 3., 9.])
    box[1, 1] = 1e-12
    box[2, 0] = 2e-12
    assert [b[0] for b in geometry.box_bodies("B000003", box)] == ["PLA"] * 6


def test_rotated_box_plane_membership():
    points = transformed(np.array([[0., 0., 0.], [2., 0., 0.], [0., 4., 0.], [0., 0., 6.]]))
    origin = points[0]
    edges = points[1:] - origin
    bodies = geometry.box_bodies("B000004", np.vstack([origin, edges]))
    for fractions, inside in [([.5, .5, .5], True), ([-.001, .5, .5], False),
                              ([.5, 1.001, .5], False), ([.5, .5, 1.001], False)]:
        assert all(value(b, origin + np.array(fractions) @ edges) <= 0 for b in bodies) == inside


def test_replacement_retains_composite_complement_and_body_tokens():
    bodies, substitutions = geometry.replace_native_bodies(
        "BOX B000001 0 0 0 1 1 0 -1 1 0 0 0 2\nRPP B000010 -1 1 -1 1 -1 1")
    assert "BOX" not in bodies
    assert bodies.count("PLA ") == 6
    line = geometry.rewrite_region_expression("REG1 5 +B000010 -B000001 | +B000001", substitutions)
    assert "-B000001" not in line
    assert "-( +C0000010 +C0000011 +C0000012 +C0000013 +C0000014 +C0000015 )" in line
    assert "+B000010" in line


@pytest.mark.parametrize("bad", [np.zeros((8, 3)), np.full((8, 3), np.nan), np.zeros((7, 3))])
def test_malformed_arb8_is_rejected(bad):
    with pytest.raises(ValueError, match="arb8"):
        geometry.trap_bodies("B000001", bad)


@pytest.mark.parametrize("bad", [np.zeros((4, 3)), np.full((4, 3), np.inf),
                                 np.array([[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 0., 1.]])])
def test_malformed_box_is_rejected(bad):
    with pytest.raises(ValueError, match="BOX"):
        geometry.box_bodies("B000001", bad)


def test_truncated_legacy_body_is_rejected():
    with pytest.raises(ValueError, match="BOX"):
        geometry.replace_native_bodies("BOX B000001 0 0 0")


def test_unsupported_arb_face_indices_are_rejected():
    fields = " ".join(str(x) for x in vertices().ravel())
    with pytest.raises(ValueError, match="ARB"):
        geometry.replace_native_bodies(f"ARB B000001 {fields} 1235 5678 1256 2367 3478 1458")


@pytest.mark.parametrize("bad_face", ["1324", "11234"])
def test_crossed_or_repeated_arb_face_is_rejected(bad_face):
    fields = " ".join(str(x) for x in vertices().ravel())
    with pytest.raises(ValueError, match="ARB face topology"):
        geometry.replace_native_bodies(f"ARB B000001 {fields} {bad_face} 5678 1265 2376 3487 4158")


def identity_deck(nonzero=0.):
    return ("$start_transform IDENT\nPLA C0000010 0 0 1 0 0 0\n$end_transform\n"
            + "\n".join(f"ROT-DEFI, {3000+i}.0, 0.0, -0.0, {nonzero}, 0.0, 0.0, IDENT"
                        for i in range(1, 4)))


def test_only_verified_identity_transform_is_removed():
    assert geometry.remove_identity_transform(identity_deck()).strip() == "PLA C0000010 0 0 1 0 0 0"
    real_transform = identity_deck(nonzero=1e-12)
    assert geometry.remove_identity_transform(real_transform) == real_transform


def test_unbalanced_identity_transform_is_rejected():
    with pytest.raises(ValueError, match="transform"):
        geometry.remove_identity_transform(identity_deck().replace("$end_transform\n", ""))


def test_pyg4ometry_float_arb_topology_is_supported():
    fields = "\n".join(" ".join(str(x) for x in row) for row in vertices())
    bodies, substitutions = geometry.replace_native_bodies(
        f"ARB B000001 {fields} 4321.0 5678.0 2651.0 3762.0 7843.0 5841.0")
    assert bodies.count("PLA ") == 6
    assert len(substitutions) == 1


def test_compaction_removes_only_unreferenced_supported_bodies():
    bodies = "RPP B000001 0 1 0 1 0 1\nPLA C0000010 0 0 1 0 0 0\nRCC B000002 0 0 0 0 0 2 1"
    regions = "REG1 5 +B000001 -B000002"
    compact, rewritten = geometry.compact_native_bodies(bodies, regions)
    assert compact == "RPP B000001 0 1 0 1 0 1\nRCC B000002 0 0 0 0 0 2 1"
    assert rewritten == regions


def test_compaction_unifies_exact_numeric_duplicates_and_preserves_signs():
    bodies = ("RCC B000001 0 0 0 0 0 2 1\nRCC B000002 0.0 -0.0 0 0 0 2.0 1\n"
              "RPP B000010 0 1 0 1 0 1")
    compact, regions = geometry.compact_native_bodies(
        bodies, "REG1 5 +( +B000001 -B000002 ) | -( +B000002 -B000010 )")
    assert compact == "RCC B000001 0 0 0 0 0 2 1\nRPP B000010 0 1 0 1 0 1"
    assert regions == "REG1 5 +( +B000001 -B000001 ) | -( +B000001 -B000010 )"


def test_compaction_keeps_near_equal_bodies_and_different_kinds():
    bodies = ("RPP B000001 0 1 0 1 0 1\nRPP B000002 0 1.000000000001 0 1 0 1\n"
              "PLA C0000010 0 1 0 1 0 1")
    regions = "REG1 5 +B000001 -B000002 +C0000010"
    assert geometry.compact_native_bodies(bodies, regions) == (bodies, regions)


def test_compaction_skips_bodies_with_remaining_transforms():
    bodies = ("RPP B000001 0 1 0 1 0 1\n$start_transform MOVE\n"
              "RPP B000002 0 1 0 1 0 1\n$end_transform\nPLA C0000010 0 0 1 0 0 0")
    regions = "REG1 5 +B000001 -B000002"
    assert geometry.compact_native_bodies(bodies, regions) == (bodies, regions)


@pytest.mark.parametrize("sign", ["+", "-"])
def test_compaction_preserves_spaced_positive_and_negative_operands(sign):
    bodies = "RPP B000001 0 1 0 1 0 1\nRPP B000002 0 1 0 1 0 1"
    compact, regions = geometry.compact_native_bodies(
        bodies, f"REG1 5 + B000001 | -( {sign}  B000002 )")
    assert compact == "RPP B000001 0 1 0 1 0 1"
    assert regions == f"REG1 5 + B000001 | -( {sign}  B000001 )"


def test_compaction_shares_same_oriented_plane_with_different_anchor_and_scale():
    bodies = ("PLA P1 1 2 0 3 4 0\nPLA P2 2 4 0 5 3 80\n"
              "PLA P3 -1 -2 0 3 4 0\nPLA P4 1 2 0 3 4.000000000001 0")
    compact, regions = geometry.compact_native_bodies(bodies, "R1 5 +P1 - P2 +P3 -P4")
    assert compact == ("PLA P1 1 2 0 3 4 0\nPLA P3 -1 -2 0 3 4 0\n"
                       "PLA P4 1 2 0 3 4.000000000001 0")
    assert regions == "R1 5 +P1 - P1 +P3 -P4"
    for point in ((3, 3, -100), (4, 4, 90), (3, 4, 0)):
        assert np.sign(np.dot([1, 2, 0], np.array(point) - [3, 4, 0])) == np.sign(
            np.dot([2, 4, 0], np.array(point) - [5, 3, 80]))


def test_compaction_rejects_zero_plane_normal():
    with pytest.raises(ValueError, match="plane normal"):
        geometry.compact_native_bodies("PLA P1 0 0 0 1 2 3", "R1 5 +P1")


def aric_fixture(intervals):
    bodies = ["PLA HALF 0 -1 0 0 0 0"]
    regions, rows = [], []
    for index, (low, high) in enumerate(intervals, 1):
        bodies.extend([f"TRC OUT{index} 0 0 {low} 0 0 {high-low} 12 13",
                       f"TRC IN{index} 0 0 {low} 0 0 {high-low} 10 10"])
        regions.append(f"R{index} 5 | +OUT{index} -IN{index} -HALF")
        rows.append(dict(region_name=f"R{index}", region_id=index, volume="ARIC", subsystem="passive",
                         sensitive=0, material="GRAAL_transport_7", path=f"/LAGR:1/NID1:1/ARIC:{index}"))
    return "\n".join(bodies), "\n".join(regions), rows


def aric_memberships(regions, intervals, point):
    x, y, z = point
    radius = np.hypot(x, y)
    inside = {"HALF": y >= 0, "SHARED": -1 <= z <= 7 and radius <= 10}
    for index, (low, high) in enumerate(intervals, 1):
        inside[f"OUT{index}"] = low <= z <= high and radius <= 12 + (z-low)/(high-low)
        inside[f"IN{index}"] = low <= z <= high and radius <= 10
    memberships = []
    for line in regions.splitlines():
        if not line or line[0].isspace():
            continue
        name, _, expression = line.split(maxsplit=2)
        tokens = iter(re.findall(r"[+-]|\(|\)|[A-Za-z]\w*", expression))

        def intersection():
            result = True
            for sign in tokens:
                if sign == ")":
                    return result
                operand = next(tokens)
                value = intersection() if operand == "(" else inside[operand]
                result = result and (value if sign == "+" else not value)
            return result

        if intersection():
            memberships.append(name)
    return memberships


def test_aric_overlap_has_one_owner_preserving_union_and_gap():
    intervals = [(0., 2.), (1.9, 3.), (3.1, 4.)]
    bodies, original, rows = aric_fixture(intervals)
    corrected, evidence = geometry.disjoint_aric_regions(bodies, original, rows)
    assert len(evidence) == 1
    assert evidence[0]["owner_region"] == "R1"
    assert evidence[0]["clipped_region"] == "R2"
    assert evidence[0]["overlap_z_cm"] == pytest.approx([1.9, 2.])
    assert aric_memberships(corrected, intervals, (11., -.1, 1.95)) == ["R1"]
    for z in [.1, 1.8, 1.95, 2.1, 3.05, 3.2, 4.1]:
        for radius in [9., 11., 14.]:
            assert bool(aric_memberships(corrected, intervals, (radius, -.1, z))) == bool(
                aric_memberships(original, intervals, (radius, -.1, z)))
    assert not aric_memberships(corrected, intervals, (11., -.1, 3.05))


def test_aric_chain_subtracts_original_prior_region_not_clipped_prior():
    intervals = [(0., 3.), (1., 4.), (2., 5.)]
    bodies, original, rows = aric_fixture(intervals)
    corrected, evidence = geometry.disjoint_aric_regions(bodies, original, rows)
    assert len(evidence) == 3
    assert "-( +OUT2 -IN2 -HALF )" in corrected
    for z, expected in [(2.5, ["R1"]), (3.5, ["R2"]), (4.5, ["R3"])]:
        assert aric_memberships(corrected, intervals, (11., -.1, z)) == expected


@pytest.mark.parametrize("change", [{"material": "GRAAL_transport_8"}, {"sensitive": 1},
                                    {"subsystem": "bgo"}, {"path": "/LAGR:1/NID2:1/ARIC:2"}])
def test_aric_other_material_sensitive_or_parent_is_untouched(change):
    bodies, original, rows = aric_fixture([(0., 2.), (1., 3.)])
    rows[1].update(change)
    corrected, evidence = geometry.disjoint_aric_regions(bodies, original, rows)
    assert corrected == original
    assert evidence == []


def test_aric_axial_intersection_without_radial_overlap_is_untouched():
    bodies, original, rows = aric_fixture([(0., 2.), (1., 3.)])
    bodies = bodies.replace("OUT2 0 0 1.0 0 0 2.0 12 13", "OUT2 0 0 1.0 0 0 2.0 16 17")
    bodies = bodies.replace("IN2 0 0 1.0 0 0 2.0 10 10", "IN2 0 0 1.0 0 0 2.0 15 15")
    assert geometry.disjoint_aric_regions(bodies, original, rows) == (original, [])


@pytest.mark.parametrize("invalid", ["transformed", "expression", "tilted_cone"])
def test_aric_unsupported_geometry_is_rejected(invalid):
    bodies, regions, rows = aric_fixture([(0., 2.), (1., 3.)])
    if invalid == "transformed":
        bodies = "$start_transform MOVE\n" + bodies + "\n$end_transform"
    elif invalid == "expression":
        regions = regions.replace("-HALF", "-HALF | +OUT1", 1)
    else:
        bodies = bodies.replace("OUT1 0 0 0.0 0 0 2.0", "OUT1 0 0 0.0 0.1 0 2.0")
    with pytest.raises(ValueError, match="ARIC"):
        geometry.disjoint_aric_regions(bodies, regions, rows)


def test_aric_coextensive_inner_cones_use_exact_enclosing_cylinder():
    intervals = [(0., 2.), (1.9, 3.)]
    bodies, original, rows = aric_fixture(intervals)
    bodies += "\nRCC SHARED 0 0 -1 0 0 8 10"
    substitutions = []
    corrected, evidence = geometry.disjoint_aric_regions(
        bodies, original, rows, shared_inner_substitutions=substitutions)
    assert len(substitutions) == 2
    assert all(item["cylinder"] == "SHARED" for item in substitutions)
    assert "-IN1" not in corrected and "-IN2" not in corrected
    for point in [(11., -.1, 1.95), (9., -.1, 1.95), (11., -.1, 0.), (11., -.1, 3.)]:
        assert bool(aric_memberships(corrected, intervals, point)) == bool(aric_memberships(original, intervals, point))
    assert len(evidence) == 1


@pytest.mark.parametrize("cylinder", ["RCC SHARED 0 0 0 0 0 1 10", "RCC SHARED 0 0 -1 0 0 8 9.999999999999"])
def test_aric_inner_cones_are_not_replaced_without_exact_radius_and_cover(cylinder):
    bodies, original, rows = aric_fixture([(0., 2.)])
    substitutions = []
    assert geometry.disjoint_aric_regions(bodies + "\n" + cylinder, original, rows,
                                          shared_inner_substitutions=substitutions) == (original, [])
    assert substitutions == []


def test_actual_source_aric_9_13_junction_is_partitioned_without_moving_caps():
    bodies = ("TRC O9 0 0 16.80919933319094 0 0 3.70376014709473 10.099999427795401 12.1564235687256\n"
              "TRC I9 0 0 16.80919933319094 0 0 3.70376014709473 10 10\n"
              "TRC O13 0 0 15.462078094482429 0 0 1.34714126586914 11.9601020812988 10.099999427795401\n"
              "TRC I13 0 0 15.462078094482429 0 0 1.34714126586914 10 10\n"
              "PLA HALF 0.09801714032956024 0.9951847266721969 0 0 0 0")
    _, _, rows = aric_fixture([(0, 1), (0, 1)])
    rows[0].update(region_name="R0249", path="/LAGR:1/NID1:1/ARIC:9")
    rows[1].update(region_name="R0251", path="/LAGR:1/NID1:1/ARIC:13")
    regions = "R0249 5 | +O9 -I9 -HALF\nR0251 5 | +O13 -I13 -HALF"
    corrected, evidence = geometry.disjoint_aric_regions(bodies, regions, rows)
    assert corrected == regions + " -( +O9 -I9 -HALF )"
    assert evidence[0]["overlap_z_cm"] == pytest.approx([16.80919933319094, 16.80921936035157])
    assert evidence[0]["owner_path"] == "/LAGR:1/NID1:1/ARIC:9"
    assert evidence[0]["clipped_path"] == "/LAGR:1/NID1:1/ARIC:13"


def test_aric_inner_cylinder_replacement_preserves_mother_complement_context():
    intervals = [(0., 2.)]
    bodies, regions, rows = aric_fixture(intervals)
    bodies += "\nRCC SHARED 0 0 -1 0 0 8 10"
    regions += "\nMOTHER 5 | -( + OUT1 - IN1 -HALF )"
    corrected, _ = geometry.disjoint_aric_regions(bodies, regions, rows)
    assert "MOTHER 5 | -( + OUT1 - SHARED -HALF )" in corrected
    for point in [(9., -.1, 1.), (11., -.1, 1.), (14., -.1, 1.), (11., -.1, 3.)]:
        assert aric_memberships(corrected, intervals, point) == aric_memberships(regions, intervals, point)


def test_aric_unmatched_inner_uses_are_never_replaced():
    bodies, regions, rows = aric_fixture([(0., 2.)])
    bodies += "\nRCC SHARED 0 0 -1 0 0 8 10"
    regions += "\nUNMATCH 5 | -IN1\nOTHER 5 | +OTHEROUT -IN1\nNEST 5 | +OUT1 -( +IN1 )"
    corrected, _ = geometry.disjoint_aric_regions(bodies, regions, rows)
    assert "UNMATCH 5 | -IN1\nOTHER 5 | +OTHEROUT -IN1\nNEST 5 | +OUT1 -( +IN1 )" in corrected
