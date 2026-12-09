"""Source-proven chamber contacts and finite axial primitive replacements."""
import importlib.util
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
import pytest


SPEC = importlib.util.spec_from_file_location(
    "fluka_interface_converter", Path(__file__).resolve().parents[1] / "geometry/convert_geometry.py")
geometry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(geometry)


def chambers():
    root = ET.Element("gdml")
    solids = ET.SubElement(root, "solids")
    structure = ET.SubElement(root, "structure")
    world = ET.SubElement(structure, "volume", name="WORLD")
    ET.SubElement(world, "auxiliary", auxtype="geant3_volume", auxvalue="LAGR")
    ET.SubElement(ET.SubElement(root, "setup"), "world", ref="WORLD")
    for index, positions in enumerate(((944.000015258789, 933.964996337891, 954.035034179688),
                                       (1343.99993896484, 1333.96499633789, 1354.0348815918)), 1):
        for kind, material, sensitive, thickness in (("G", 18, 310, "20"),
                                                      ("F", 10, 280, "0.0700000021606684"),
                                                      ("N", 18, index + 7, "0.1999999955296516")):
            name = f"PL{kind}{index}"
            ET.SubElement(solids, "box", name=name, lunit="mm", x="987", y="987", z=thickness)
            volume = ET.SubElement(structure, "volume", name=name)
            ET.SubElement(volume, "solidref", ref=name)
            for key, value in (("volume", name), ("material", material), ("sensitive", sensitive)):
                ET.SubElement(volume, "auxiliary", auxtype=f"geant3_{key}", auxvalue=str(value))
        gas = structure.find(f"volume[@name='PLG{index}']")
        for copy, z in ((1, -5), (2, 5)):
            pv = ET.SubElement(gas, "physvol", name=f"plane{index}_{copy}", copynumber=str(copy))
            ET.SubElement(pv, "volumeref", ref=f"PLN{index}")
            ET.SubElement(pv, "position", unit="mm", x="0", y="0", z=str(z))
        for kind, copy, z in (("G", 1, positions[0]), ("F", 1, positions[1]), ("F", 2, positions[2])):
            pv = ET.SubElement(world, "physvol", name=f"{kind}{index}_{copy}", copynumber=str(copy))
            ET.SubElement(pv, "volumeref", ref=f"PL{kind}{index}")
            ET.SubElement(pv, "position", unit="mm", x="0", y="0", z=str(z))
            if index == 1:
                ET.SubElement(pv, "rotation", unit="deg", x="0", y="0", z="-45")
    return ET.ElementTree(root)


def test_all_four_foils_join_gas_without_moving_gas_sensitive_children_or_solids():
    gdml = chambers()
    protected = [gdml.find("solids"), *gdml.findall("structure/volume")[1:]]
    before = [ET.tostring(node) for node in protected]
    gas_positions = [ET.tostring(pv) for pv in gdml.findall("structure/volume/physvol")
                     if pv.find("volumeref").get("ref").startswith("PLG")]
    report = geometry.normalize_planar_chamber_interfaces(gdml)
    assert len(report["corrections"]) == 4
    assert [ET.tostring(node) for node in protected] == before
    assert [ET.tostring(pv) for pv in gdml.findall("structure/volume/physvol")
            if pv.find("volumeref").get("ref").startswith("PLG")] == gas_positions
    for correction in report["corrections"]:
        assert abs(correction["shift_mm"]) <= correction["float32_export_bound_mm"]
        assert correction["foil_thickness_mm"] == 0.0700000021606684
        index = correction["chamber"][-1]
        world = gdml.find("structure/volume[@name='WORLD']")
        gas = next(pv for pv in world.findall("physvol") if pv.find("volumeref").get("ref") == f"PLG{index}")
        foil = next(pv for pv in world.findall("physvol") if pv.get("name") == correction["placement"])
        centre = float(gas.find("position").get("z"))
        assert float(foil.find("position").get("z")) == centre + correction["side"] * (
            10 + correction["foil_thickness_mm"] / 2)
    assert geometry.normalize_planar_chamber_interfaces(gdml)["corrections"] == []


@pytest.mark.parametrize("invalid", ["foil_rotation", "large_shift", "gas_material", "sensitive_child",
                                     "extra_foil", "foil_daughter", "gas_height"])
def test_chamber_correction_rejects_unproven_geometry_without_partial_mutation(invalid):
    gdml = chambers()
    world = gdml.find("structure/volume[@name='WORLD']")
    foil = world.find("physvol[@name='F2_2']")
    if invalid == "foil_rotation":
        ET.SubElement(foil, "rotation", unit="deg", x="0", y="0.001", z="0")
    elif invalid == "large_shift":
        foil.find("position").set("z", "1354.04")
    elif invalid == "gas_material":
        gdml.find("structure/volume[@name='PLG2']/auxiliary[@auxtype='geant3_material']").set("auxvalue", "10")
    elif invalid == "sensitive_child":
        gdml.find("structure/volume[@name='PLN2']/auxiliary[@auxtype='geant3_sensitive']").set("auxvalue", "8")
    elif invalid == "extra_foil":
        world.append(ET.fromstring(ET.tostring(foil)))
    elif invalid == "foil_daughter":
        ET.SubElement(gdml.find("structure/volume[@name='PLF2']"), "physvol")
    else:
        gdml.find("solids/box[@name='PLG2']").set("z", "20.001")
    before = ET.tostring(gdml.getroot())
    with pytest.raises(ValueError, match="chamber"):
        geometry.normalize_planar_chamber_interfaces(gdml)
    assert ET.tostring(gdml.getroot()) == before


def parsed_bodies(text):
    result = {}
    counts = {"RPP": 6, "PLA": 6, "QUA": 10, "XCC": 3, "YCC": 3, "ZCC": 3,
              "XYP": 1, "XZP": 1, "YZP": 1}
    lines = iter(text.splitlines())
    for line in lines:
        kind, name, *parameters = line.split()
        while len(parameters) < counts[kind]:
            parameters.extend(next(lines).split())
        result[name] = kind, np.array(parameters, dtype=float)
    return result


def member(expression, bodies, point):
    def inside(name):
        kind, p = bodies[name]
        if kind == "RPP":
            return np.all(point >= p[::2]) and np.all(point <= p[1::2])
        if kind == "PLA":
            return p[:3] @ (point-p[3:]) <= 0
        if kind.endswith("CC"):
            axis = "XYZ".index(kind[0])
            return np.sum((np.delete(point, axis) - p[:2])**2) <= p[2]**2
        if kind in {"YZP", "XZP", "XYP"}:
            return point[{"YZP": 0, "XZP": 1, "XYP": 2}[kind]] <= p[0]
        x, y, z = point
        return p @ [x*x, y*y, z*z, x*y, x*z, y*z, x, y, z, 1] <= 0
    tokens = iter(re.findall(r"[+-]|\(|\)|[A-Za-z]\w*", expression))
    def intersection():
        result = True
        for sign in tokens:
            if sign == ")":
                return result
            operand = next(tokens)
            value = intersection() if operand == "(" else inside(operand)
            result = result and (value if sign == "+" else not value)
        return result
    return intersection()


@pytest.mark.parametrize("axis", [0, 1, 2])
@pytest.mark.parametrize("height", [-4., 4.])
@pytest.mark.parametrize("radii", [(2.,), (2., 3.), (3., 2.), (2., 2.)])
def test_axial_cylinder_and_cone_replacement_preserves_finite_set_and_complement(axis, height, radii):
    base = np.array([8., -12., 16.])
    vector = np.zeros(3); vector[axis] = height
    kind = "RCC" if len(radii) == 1 else "TRC"
    parameters = " ".join(map(str, [*base, *vector, *radii]))
    bodies, regions = geometry.replace_axial_bodies(f"{kind} BODY {parameters}", "REG 5 + BODY\nMOM 5 - BODY")
    assert "RCC" not in bodies and "TRC" not in bodies
    positive, negative = [line.split(maxsplit=2)[2] for line in regions.splitlines()]
    definitions = parsed_bodies(bodies)
    for fraction in [-.001, .001, .25, .75, .999, 1.001]:
        radius = radii[0] if len(radii) == 1 else radii[0] + fraction * (radii[1]-radii[0])
        for offset in [-1e-7, 1e-7]:
            point = base.copy(); point[axis] += fraction*height
            point[(axis+1) % 3] += radius + offset
            expected = 0 < fraction < 1 and offset < 0
            assert member(positive, definitions, point) == expected
            assert member(negative, definitions, point) != expected
    # Both endpoint circles satisfy the radial equation; cutter coordinates
    # explicitly reproduce the finite endpoints rather than an infinite cone.
    for fraction in [0., 1.]:
        radius = radii[0] if len(radii) == 1 else radii[int(fraction)]
        point = base.copy(); point[axis] += fraction*height
        point[(axis+1) % 3] += radius
        radial = next(item for item in definitions.values() if item[0] in {"QUA", "XCC", "YCC", "ZCC"})
        if radial[0] == "QUA":
            x, y, z = point
            assert radial[1] @ [x*x,y*y,z*z,x*y,x*z,y*z,x,y,z,1] == pytest.approx(0, abs=1e-10)
    assert sorted(p[0] for k, p in definitions.values() if k in {"YZP", "XZP", "XYP"}) == sorted([base[axis], base[axis]+height])


def test_axial_contacts_share_exact_plane_without_merging_nearby_caps():
    bodies = "RCC A 0 0 0 0 0 2 1\nRCC B 0 0 2 0 0 2 1\nRCC C 0 0 2.000000001 0 0 2 1"
    converted, regions = geometry.replace_axial_bodies(bodies, "R1 5 +A\nR2 5 +B\nR3 5 +C")
    converted, regions = geometry.compact_native_bodies(converted, regions)
    definitions = parsed_bodies(converted)
    assert sum(k == "ZCC" for k, _ in definitions.values()) == 1
    assert sum(k == "XYP" and p[0] == 2 for k, p in definitions.values()) == 1
    assert sum(k == "XYP" and p[0] == 2.000000001 for k, p in definitions.values()) == 1


def test_axial_replacement_preserves_unhandled_directions_and_transform_context():
    bodies = "RCC TILT 0 0 0 0.000000001 0 2 1"
    regions = "R1 5 +TILT"
    assert geometry.replace_axial_bodies(bodies, regions) == (bodies, regions)
    bodies = "$start_transform MOVE\nRCC TILT 0 0 0 0 0 2 1\n$end_transform"
    assert geometry.replace_axial_bodies(bodies, regions) == (bodies, regions)


def test_source_proven_chamber_uses_one_native_plane_on_each_side_and_keeps_foil_thickness():
    bodies = ("RPP B000001 -2 2 -2 2 10 12\n"
              "RPP B000002 -2 2 -2 2 9.99299999999999 9.99999999999999\n"
              "RPP B000003 -2 2 -2 2 12.00000000000001 12.00700000000001")
    regions = "GAS 5 +B000001\nLOW 5 +B000002\nHIGH 5 +B000003\nMOTHER 5 -B000001 -B000002 -B000003"
    rows = [dict(region_name=region, volume=volume, copy_number=copy, sensitive=0,
                 path=f"/LAGR:1/{volume}:{copy}") for region, volume, copy in
            (("GAS", "PLG2", 1), ("LOW", "PLF2", 1), ("HIGH", "PLF2", 2))]
    report = {"interfaces": [dict(chamber="PLG2", foil="PLF2", side=side, copy_number=copy,
                                  foil_thickness_mm=.07) for copy, side in ((1, -1), (2, 1))]}
    substitutions = {}
    converted, aliases = geometry.share_planar_chamber_faces(bodies, regions, substitutions, rows, report)
    rewritten = geometry.rewrite_region_expression(regions, substitutions)
    rewritten = geometry.rewrite_signed_aliases(rewritten, aliases)
    assert "C0000025" not in rewritten and "C0000034" not in rewritten
    assert "+C0000014" in rewritten.splitlines()[0]
    assert "-C0000014" in rewritten.splitlines()[1]
    assert "-C0000015" in rewritten.splitlines()[2]
    definitions = parsed_bodies(converted)
    assert definitions["C0000024"][1][5] == 10 - .007
    assert definitions["C0000035"][1][5] == 12 + .007
    assert len(report["native_shared_interfaces"]) == 2
    for z, expected in ((9.9929, "MOTHER"), (9.9931, "LOW"), (9.999999, "LOW"),
                        (10.000001, "GAS"), (11.999999, "GAS"), (12.000001, "HIGH"),
                        (12.0069, "HIGH"), (12.0071, "MOTHER")):
        memberships = [name for line in rewritten.splitlines()
                       for name, _, expression in [line.split(maxsplit=2)]
                       if member(expression, definitions, np.array([0., 0., z]))]
        assert memberships == [expected]


def casc_fixture():
    """Actual first-module exported bounds, repeated at the 16 source positions."""
    lead = ((336.22499999403954, 336.52500000596046),
            (331.72499999403954, 332.02500000596046),
            (340.72499999403954, 341.02500000596046))
    mylar = ((331.62500018998981, 331.72500019147992),
             (332.02499980852008, 332.12499981001019),
             (336.12499999627471, 336.22499999776483),
             (336.52500000223517, 336.62500000372529),
             (340.62500018998981, 340.72500019147992),
             (341.02499980852008, 341.12499981001019))
    bodies, regions, rows = [], [], []
    for module in range(1, 17):
        x = float(np.float32(float(np.float32(-144.15)) + (module-1)*float(np.float32(19.22))))
        xy = (x-9.5, x+9.5, -148.20000004768372, 151.79999995231628)
        children = []
        for number, (role, copy, bounds) in enumerate(
                [("CASC", module, (327.625, 345.125))]
                + [("PLOM", i, z) for i, z in enumerate(lead, 1)]
                + [("GMMR", i, z) for i, z in enumerate(mylar, 1)]):
            name = f"B{module*10+number:06}"
            region = f"R{module*10+number:04}"
            bodies.append(" ".join(["RPP", name, *map(str, (*xy, *bounds))]))
            path = f"/LAGR:1/CASC:{module}" + (f"/{role}:{copy}" if role != "CASC" else "")
            rows.append(dict(region_name=region, region_id=module*10+number, volume=role,
                             copy_number=copy, sensitive=5 if role == "CASC" else 0,
                             subsystem="shower" if role == "CASC" else "passive", path=path,
                             channel=module if role == "CASC" else 0,
                             material="GRAAL_transport_" + str({"CASC": 14, "PLOM": 6, "GMMR": 10}[role])))
            if role != "CASC":
                regions.append(f"{region} 5 | +{name}")
                children.append(name)
            else:
                mother = f"{region} 5 | +{name}"
        regions.append(mother + "".join(f" -{name}" for name in children))
    bodies.append("RPP UNRELATED -1 1 -1 1 -1 1")
    return "\n".join(bodies), "\n".join(regions), rows


def test_all_96_casc_contacts_have_single_owner_with_fixed_lead_and_full_mother_complements():
    bodies, regions, rows = casc_fixture()
    original = parsed_bodies(bodies)
    report = {}
    corrected, unchanged_regions = geometry.normalize_casc_interfaces(bodies, regions, rows, report)
    assert unchanged_regions == regions
    assert len(report["corrections"]) == 96
    native = parsed_bodies(corrected)
    changed = set()
    for record in report["corrections"]:
        foil, lead = record["mylar_body"], record["lead_body"]
        old, new, anchor = original[foil][1], native[foil][1], native[lead][1]
        assert np.array_equal(original[lead][1], anchor)
        assert np.array_equal(old[:4], new[:4])
        assert new[5] - new[4] == old[5] - old[4]
        assert abs(record["shift_cm"]) <= record["float32_export_bound_cm"]
        side = record["side"]
        assert new[5 if side == -1 else 4] == anchor[4 if side == -1 else 5]
        x, y = (old[0]+old[1])/2, (old[2]+old[3])/2
        # Actual old positive-volume overlap must now be owned only by Pb.
        z = (max(old[4], anchor[4]) + min(old[5], anchor[5]))/2
        point = np.array([x, y, z])
        assert member(f"+{foil}", original, point) and member(f"+{lead}", original, point)
        memberships = [name for line in unchanged_regions.splitlines()
                       for name, _, expression in [line.split(maxsplit=2)]
                       if member(expression.lstrip("| "), native, point)]
        assert memberships == [record["lead_region"]]
        # The translated outer sliver changes the CASC mother complement too.
        outer = 4 if side == -1 else 5
        point[2] = (old[outer]+new[outer])/2
        memberships = [name for line in unchanged_regions.splitlines()
                       for name, _, expression in [line.split(maxsplit=2)]
                       if member(expression.lstrip("| "), native, point)]
        assert memberships == [record["mylar_region"]]
        changed.add(foil)
    assert {name for name in original if not np.array_equal(original[name][1], native[name][1])} == changed
    for line in bodies.splitlines():
        if line.split()[1] not in changed:
            assert line in corrected.splitlines()
    # A second pass is idempotent and does not reinterpret unrelated surfaces.
    assert geometry.normalize_casc_interfaces(corrected, regions, rows)[0] == corrected


@pytest.mark.parametrize("invalid", ["module_count", "material", "sensitive", "thickness", "offset", "xy", "mother"])
def test_casc_unproven_changes_fail_closed_without_partial_provenance(invalid):
    bodies, regions, rows = casc_fixture()
    if invalid == "module_count":
        rows = [r for r in rows if not r["path"].startswith("/LAGR:1/CASC:16")]
    elif invalid == "material":
        rows[-1]["material"] = "GRAAL_transport_6"
    elif invalid == "sensitive":
        rows[-1]["sensitive"] = 5
    elif invalid in {"thickness", "offset", "xy"}:
        lines = bodies.splitlines(); fields = lines[-2].split()
        if invalid == "thickness": fields[-1] = str(float(fields[-1]) + .0001)
        elif invalid == "offset":
            fields[-2:] = [str(float(v) + .0001) for v in fields[-2:]]
        else: fields[2] = str(float(fields[2]) + .0001)
        lines[-2] = " ".join(fields); bodies = "\n".join(lines)
    else:
        regions = regions.rsplit(" -B", 1)[0]
    report = {"preserve": "unchanged"}
    with pytest.raises(ValueError, match="CASC"):
        geometry.normalize_casc_interfaces(bodies, regions, rows, report)
    assert report == {"preserve": "unchanged"}
