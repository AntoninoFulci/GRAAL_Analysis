"""Convert period GDML to a FLUKA geometry candidate and preserve detector IDs."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import textwrap
import xml.etree.ElementTree as ET

import numpy as np
import uproot


FIELDS = ("region_name", "region_id", "subsystem", "channel", "copy_number",
          "path", "sensitive", "volume", "channel_kind", "material")
ROLES = ("", "bgo", "barrel", "tof_h", "tof_v", "shower", "cyl_surface_1",
         "cyl_surface_2", "plane_1", "plane_2", "cyl_gas_1", "cyl_gas_2",
         "disk_1", "disk_2", "bc448")
BLACKHOLE = dict.fromkeys(FIELDS, "")
BLACKHOLE.update(region_name="BLKHOLE", subsystem="passive", path="/BLKHOLE:0",
                 copy_number=0, channel=0, sensitive=0, volume="BLKHOLE", material="BLCKHOLE")


def geometry_rows(gdml, reference):
    """Traverse placements in the order used by the converter's region registry."""
    volumes = {node.attrib["name"]: node for node in gdml.findall("structure/volume")}
    world = gdml.find("setup/world").attrib["ref"]
    placements = []

    def visit(name, parent, copy, label):
        node = volumes[name]
        aux = {e.attrib["auxtype"]: e.attrib["auxvalue"] for e in node.findall("auxiliary")}
        volume = aux["geant3_volume"]
        path = f"{parent}/{volume}:{copy}"
        for child in node.findall("physvol"):
            visit(child.find("volumeref").attrib["ref"], path, int(child.get("copynumber", "0")),
                  child.attrib["name"])
        sensitive = int(aux["geant3_sensitive"])
        material_id = int(aux["geant3_material"])
        role = ROLES[sensitive] if 0 < sensitive < len(ROLES) else ""
        row = {"path": path, "copy_number": copy, "volume": volume, "sensitive": sensitive if role else 0,
               "subsystem": role or "passive", "channel": copy - (100 if sensitive == 2 else 0) if role else 0,
               "channel_kind": "", "material": f"GRAAL_transport_{material_id}"}
        if role:
            expected = reference.pop(path)
            for key in ("copy_number", "volume", "sensitive", "subsystem", "channel", "material"):
                if row[key] != expected[key]:
                    raise ValueError(f"GDML disagrees with Geant4 channels at {path}/{key}")
            row["channel_kind"] = expected["channel_kind"]
        placements.append((label, row))

    visit(world, "", 1, world)
    if reference:
        raise ValueError(f"GDML missing Geant4 sensitive paths: {sorted(reference)}")
    return placements


def read_reference(transport):
    rename = {"detector": "subsystem", "legacy_channel": "channel", "copy": "copy_number"}
    with uproot.open(transport) as data:
        channels = data["channels"].arrays(library="np")
        rows = {}
        for index, path in enumerate(channels["path"]):
            if path in rows:
                raise ValueError(f"Repeated Geant4 path: {path}")
            rows[path] = {rename.get(key, key): values[index] for key, values in channels.items()}
        materials = json.loads(str(data["materials"]))
        header = str(data["conditions"]).splitlines()[0].split()
    if materials["policy"] != "diagnostic_materials_v1":
        raise ValueError("Unexpected effective materials policy")
    if len(header) != 7 or header[0] != "GRAAL_PERIOD_V1":
        raise ValueError("Expected recorded period conditions")
    return rows, materials, header


def verify_target(gdml, materials, conditions):
    _, period, target, length, centre, diameter, _ = conditions
    world_name = gdml.find("setup/world").attrib["ref"]
    world = gdml.find(f"structure/volume[@name='{world_name}']")
    placement = world.find("physvol[@name='CIBM']")
    volume_name = placement.find("volumeref").attrib["ref"]
    volume = gdml.find(f"structure/volume[@name='{volume_name}']")
    solid_name = volume.find("solidref").attrib["ref"]
    cell = gdml.find(f"solids/tube[@name='{solid_name}']")
    position = placement.find("position")
    if cell.attrib["lunit"] != "mm" or (position is not None and position.attrib["unit"] != "mm"):
        raise ValueError("Expected millimetre target cell")
    centre_xyz = [0., 0., 0.] if position is None else [float(position.attrib[key]) for key in "xyz"]
    dimensions = [float(cell.attrib["z"]), 2 * float(cell.attrib["rmax"]), *centre_xyz]
    expected = [float(length), float(diameter), 0., 0., float(centre)]
    if not np.allclose(dimensions, expected, atol=1e-10, rtol=0):
        raise ValueError("GDML target cell disagrees with Geant4 replay conditions")
    [active] = [row for row in materials["materials"] if row["id"] == 1]
    [element] = active["elements"]
    [isotope] = element["isotopes"]
    expected_isotope, density = {"P": (1, .0708), "D": (2, .162)}[target]
    if (element["Z"] != 1 or isotope["A"] != expected_isotope or element["fraction"] != 1
            or isotope["abundance"] != 1 or abs(active["density_g_cm3"] - density) > 1e-6):
        raise ValueError("Effective target isotopes/density disagree with replay conditions")
    return {"period": period, "length_mm": dimensions[0], "diameter_mm": dimensions[1],
            "centre_mm": centre_xyz, "isotope_A": expected_isotope,
            "density_g_cm3": active["density_g_cm3"]}


def normalize_multiunions(gdml):
    """Preserve GRAAL's axially translated MultiUnion nodes in pyg4ometry 1.4.6."""
    solids = gdml.find("solids")
    for multi in solids.findall("multiUnion"):
        name = multi.attrib["name"]
        nodes = list(multi)
        if not name.startswith(("ENVM__", "TROM__")) or len(nodes) < 2:
            raise ValueError(f"Unexpected MultiUnion: {name}")
        references = []
        offsets = []
        for node in nodes:
            if [child.tag for child in node] != ["solid", "position"]:
                raise ValueError(f"Expected translated MultiUnion node: {name}")
            position = node.find("position")
            if position.attrib["unit"] != "mm" or any(float(position.attrib[axis]) != 0 for axis in "xy"):
                raise ValueError(f"Expected axial translation in millimetres: {name}")
            references.append(node.find("solid").attrib["ref"])
            offsets.append(float(position.attrib["z"]))
        anchor = offsets[0]
        level = list(solids).index(multi)
        solids.remove(multi)
        previous = references[0]
        for index, (reference, offset) in enumerate(zip(references[1:], offsets[1:], strict=True), 1):
            union_name = name if index == len(references) - 1 else f"{name}_binary_{index}"
            union = ET.Element("union", name=union_name)
            ET.SubElement(union, "first", ref=previous)
            ET.SubElement(union, "second", ref=reference)
            ET.SubElement(union, "position", name=f"{union_name}_pos", unit="mm", x="0", y="0",
                          z=f"{offset - anchor:.17g}")
            solids.insert(level, union)
            level += 1
            previous = union_name
        volumes = [volume for volume in gdml.findall("structure/volume")
                   if volume.find("solidref").attrib["ref"] == name]
        [volume] = volumes
        if volume.findall("physvol"):
            raise ValueError(f"Cannot translate a MultiUnion with daughters: {name}")
        physical = [pv for pv in gdml.findall("structure/volume/physvol")
                    if pv.find("volumeref").attrib["ref"] == volume.attrib["name"]]
        [placement] = physical
        if any(child.tag not in {"volumeref", "position"} for child in placement):
            raise ValueError(f"Expected translated MultiUnion placement: {name}")
        position = placement.find("position")
        if position.attrib["unit"] != "mm":
            raise ValueError(f"Expected millimetre MultiUnion placement: {name}")
        position.set("z", f"{float(position.attrib['z']) + anchor:.17g}")


def normalize_square_frames(gdml):
    """Represent the four square GDML PGON frames as exact box subtractions."""
    solids = gdml.find("solids")
    for poly in solids.findall("polyhedra"):
        name = poly.attrib["name"]
        [lower, upper] = poly.findall("zplane")
        length = float(upper.attrib["z"]) - float(lower.attrib["z"])
        if (not name.startswith(("CAA", "CAS")) or poly.attrib["numsides"] != "4"
                or poly.attrib["aunit"] != "deg" or poly.attrib["lunit"] != "mm"
                or float(poly.attrib["startphi"]) != 45 or float(poly.attrib["deltaphi"]) != 360
                or float(lower.attrib["z"]) != -float(upper.attrib["z"]) or length <= 0
                or any(lower.attrib[key] != upper.attrib[key] for key in ("rmin", "rmax"))):
            raise ValueError(f"Unexpected square frame geometry: {name}")
        index = list(solids).index(poly)
        solids.remove(poly)
        outer = f"{name}_outer"
        inner = f"{name}_inner"
        for ref, key, axial in [(outer, "rmax", length), (inner, "rmin", 2 * length)]:
            side = f"{2 * float(lower.attrib[key]):.17g}"
            box = ET.Element("box", name=ref, lunit="mm", x=side, y=side, z=f"{axial:.17g}")
            solids.insert(index, box)
            index += 1
        frame = ET.Element("subtraction", name=name)
        ET.SubElement(frame, "first", ref=outer)
        ET.SubElement(frame, "second", ref=inner)
        solids.insert(index, frame)


def normalize_planar_chamber_interfaces(gdml):
    """Restore only the four source-proven PLF/PLG contacts in the working GDML.

    lagplch.F defines gas half-length 1 cm, foil half-length .0035 cm,
    and foil centres ZP +/- 1.0035 cm. G3 REAL placement arithmetic was
    exported independently as float32; anchor the unchanged gas and retain
    each exported foil thickness. Bounds below are float32 export errors,
    not a distance within which arbitrary detector faces may be snapped.
    Validate both chambers before mutating any placement.
    """
    def reject(detail):
        raise ValueError(f"Unsupported planar chamber geometry: {detail}")

    def auxiliary(volume):
        return {node.get("auxtype"): node.get("auxvalue") for node in volume.findall("auxiliary")}

    volumes = gdml.findall("structure/volume")
    by_name = {node.get("name"): node for node in volumes}
    by_role = {}
    for volume in volumes:
        by_role.setdefault(auxiliary(volume).get("geant3_volume"), []).append(volume)
    setup = gdml.find("setup/world")
    world = None if setup is None else by_name.get(setup.get("ref"))
    if world is None or auxiliary(world).get("geant3_volume") != "LAGR":
        reject("expected LAGR world")

    def unique(role, material, sensitive):
        candidates = by_role.get(role, [])
        if len(candidates) != 1:
            reject(f"expected one {role} volume")
        [volume] = candidates
        aux = auxiliary(volume)
        if aux.get("geant3_material") != str(material) or aux.get("geant3_sensitive") != str(sensitive):
            reject(f"changed {role} material/sensitive identity")
        solidref = volume.find("solidref")
        solid = None if solidref is None else gdml.find(f"solids/box[@name='{solidref.get('ref')}']")
        if solid is None or solid.get("lunit") != "mm":
            reject(f"expected millimetre {role} box")
        dimensions = np.array([float(solid.get(axis, "nan")) for axis in "xyz"])
        if not np.isfinite(dimensions).all() or np.any(dimensions <= 0):
            reject(f"invalid {role} dimensions")
        return volume, dimensions

    def placement_values(placement):
        if any(child.tag not in {"volumeref", "position", "rotation"} for child in placement):
            reject("unsupported placement transform")
        position = placement.find("position")
        if position is None or position.get("unit") != "mm":
            reject("expected explicit millimetre position")
        xyz = np.array([float(position.get(axis, "nan")) for axis in "xyz"])
        rotation = placement.find("rotation")
        angles = np.zeros(3)
        if rotation is not None:
            if rotation.get("unit") != "deg":
                reject("expected degree rotation")
            angles = np.array([float(rotation.get(axis, "nan")) for axis in "xyz"])
        if not np.isfinite(xyz).all() or not np.isfinite(angles).all():
            reject("nonfinite placement")
        return position, xyz, angles

    # One half-ULP is the rounding error of a G3 REAL quantity; all
    # coordinates here are GDML mm exported from G3 cm. Include dimensions
    # as half-lengths, the quantities actually stored in the Fortran PAR.
    def export_error_mm(value_mm):
        return abs(float(np.spacing(np.float32(value_mm / 10)))) * 5

    corrections, interfaces, pending = [], [], []
    for index in (1, 2):
        gas_role, foil_role = f"PLG{index}", f"PLF{index}"
        gas, gas_size = unique(gas_role, 18, 310)
        foil, foil_size = unique(foil_role, 10, 280)
        plane, plane_size = unique(f"PLN{index}", 18, index + 7)
        expected_foil = float(np.float32(.0035)) * 20
        if (gas_size[2] != 20 or not np.array_equal(gas_size[:2], foil_size[:2])
                or abs(foil_size[2] - expected_foil) > 8 * np.finfo(float).eps * expected_foil
                or foil.findall("physvol") or plane.findall("physvol")
                or abs(plane_size[2] - float(np.float32(.01)) * 20) > 8 * np.finfo(float).eps
                or np.any(plane_size[:2] > gas_size[:2])):
            reject(f"changed {gas_role}/{foil_role} source dimensions or daughters")
        children = gas.findall("physvol")
        if len(children) != 2:
            reject(f"expected two sensitive daughters of {gas_role}")
        for copy, child in enumerate(sorted(children, key=lambda pv: int(pv.get("copynumber", "0"))), 1):
            _, xyz, angles = placement_values(child)
            if (child.find("volumeref").get("ref") != plane.get("name")
                    or child.get("copynumber") != str(copy)
                    or not np.array_equal(xyz, [0, 0, -5 if copy == 1 else 5]) or np.any(angles)):
                reject(f"changed {gas_role} sensitive daughter placement")
        instances = {role: [] for role in (gas_role, foil_role)}
        for parent in volumes:
            for pv in parent.findall("physvol"):
                reference = pv.find("volumeref")
                for role, volume in ((gas_role, gas), (foil_role, foil)):
                    if reference is not None and reference.get("ref") == volume.get("name"):
                        if parent is not world:
                            reject(f"{role} is not a direct LAGR daughter")
                        instances[role].append(pv)
        if len(instances[gas_role]) != 1 or len(instances[foil_role]) != 2:
            reject(f"unexpected {gas_role}/{foil_role} instance count")
        [gas_pv] = instances[gas_role]
        _, gas_xyz, gas_angles = placement_values(gas_pv)
        expected_angles = [0, 0, -45 if index == 1 else 0]
        if (gas_pv.get("copynumber") != "1" or np.any(gas_xyz[:2])
                or not np.array_equal(gas_angles, expected_angles)):
            reject(f"changed {gas_role} orientation or copy")
        foils = sorted(instances[foil_role], key=lambda pv: int(pv.get("copynumber", "0")))
        if [pv.get("copynumber") for pv in foils] != ["1", "2"]:
            reject(f"unexpected {foil_role} copies")
        for side, pv in zip((-1, 1), foils, strict=True):
            position, xyz, angles = placement_values(pv)
            if np.any(xyz[:2]) or not np.array_equal(angles, gas_angles):
                reject(f"changed {foil_role} orientation or transverse placement")
            half_gas, half_foil = gas_size[2] / 2, foil_size[2] / 2
            desired = gas_xyz[2] + side * (half_gas + half_foil)
            shift = desired - xyz[2]
            bound = sum(export_error_mm(value) for value in
                        (gas_xyz[2], xyz[2], half_gas, half_foil))
            if abs(shift) > bound:
                reject(f"{foil_role} discrepancy exceeds float32 export bound")
            record = {"chamber": gas_role, "foil": foil_role, "side": side,
                                    "placement": pv.get("name"), "copy_number": int(pv.get("copynumber")),
                                    "old_centre_mm": float(xyz[2]), "new_centre_mm": float(desired),
                                    "gas_face_mm": float(gas_xyz[2] + side * half_gas),
                                    "foil_thickness_mm": float(foil_size[2]), "shift_mm": float(shift),
                                    "float32_export_bound_mm": bound}
            interfaces.append(record)
            if shift:
                corrections.append(record)
                pending.append((position, f"{desired:.17g}"))
    source = Path(__file__).resolve().parents[3] / "docs/reference/fortran/prog/laggen/src/lagplch.F"
    report = {"policy": "source_proven_PLF_contact_gas_anchored_exported_thickness",
              "source": str(source.relative_to(Path(__file__).resolve().parents[3])),
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "source_definition": "PLG half-z=1 cm; PLF half-z=.0035 cm; PLF centres ZP +/- 1.0035 cm",
              "interfaces": interfaces, "corrections": corrections}
    for position, value in pending:
        position.set("z", value)
    return report


def prepare_geometry(gdml, placements, destination):
    """Disambiguate Geant4's repeated inline placement labels for pyg4ometry."""
    normalize_multiunions(gdml)
    normalize_square_frames(gdml)
    for number, physical in enumerate(gdml.findall("structure/volume/physvol")):
        label = f"pv{number}"
        for transform in physical:
            if transform.tag in {"position", "rotation"}:
                transform.set("name", f"{label}_{transform.tag}")
        physical.set("name", label)
    # Preserve actual instance order by repeating the same walk after renaming.
    world = gdml.find("setup/world").attrib["ref"]
    volumes = {node.attrib["name"]: node for node in gdml.findall("structure/volume")}

    def walk(name, label):
        for child in volumes[name].findall("physvol"):
            yield from walk(child.find("volumeref").attrib["ref"], child.attrib["name"])
        yield label

    gdml.write(destination, encoding="utf-8", xml_declaration=True)
    return [(label, row) for label, (_, row) in zip(walk(world, world), placements, strict=True)]


def apply_effective_materials(pg, greg, materials):
    """Give the converter one stable placeholder material per effective material."""
    greg.materialDict.clear()
    materials_by_id = {}
    for material in materials["materials"]:
        mid = material["id"]
        label = f"GRAAL_transport_{mid}"
        density = material["density_g_cm3"]
        materials_by_id[mid] = pg.geant4.MaterialSingleElement(label, 1, 1.0, density, greg)
    for lv in greg.logicalVolumeDict.values():
        mid = int(lv.material.name.split("_")[1])
        lv.material = materials_by_id[mid]


def fluka_material_cards(materials, names):
    """Use FLUKA natural elemental data, the reference mass fractions and a pure target isotope."""
    elements = sorted({e["Z"] for m in materials["materials"] for e in m["elements"]})
    cards = [f"MATERIAL,{z},,1.,,,,EL{z:02}" for z in elements]
    for material in materials["materials"]:
        mid = material["id"]
        name = names[f"GRAAL_transport_{mid}"]
        density = material["density_g_cm3"]
        components = material["elements"]
        if len(components) == 1:
            [element] = components
            mass_number = element["isotopes"][0]["A"] if mid == 1 else ""
            cards.append(f"MATERIAL,{element['Z']},,{density:.17g},,,{mass_number},{name}")
        else:
            cards.append(f"MATERIAL,,,{density:.17g},,,,{name}")
            for start in range(0, len(components), 3):
                fields = [value for e in components[start:start + 3]
                          for value in (f"{-e['fraction']:.17g}", f"EL{e['Z']:02}")]
                cards.append(",".join(["COMPOUND", *fields, *([""] * (6 - len(fields))), name]))
    return cards


def planar_normal(vertices):
    """Return a face normal only within floating-point construction roundoff.

    Baked GDML coordinates have undergone dot products and a translation. Bound
    their coordinate roundoff and the scalar triple product's arithmetic error;
    this is scale dependent, not a tunable distance for flattening real twists.
    Four coplanar corners imply the whole bilinear arb8 side lies in the plane.
    """
    u, v, w = vertices[1:] - vertices[0]
    normal = np.cross(u, v)
    size = np.linalg.norm(normal)
    if size == 0:
        raise ValueError("Degenerate arb8 face")
    permanent = np.abs(u) @ (np.abs(np.roll(v, -1) * np.roll(w, 1))
                             + np.abs(np.roll(v, 1) * np.roll(w, -1)))
    coordinate_scale = np.max(np.abs(vertices))
    perturbation = sum(np.abs(np.cross(a, b)).sum() for a, b in ((u, v), (v, w), (w, u)))
    bound = np.finfo(float).eps * (32 * permanent + 16 * coordinate_scale * perturbation)
    return normal / size if abs(normal @ w) <= bound else None


def box_bodies(name, vectors):
    """Replace a BOX by an exact RPP or its six oriented face half-spaces."""
    vectors = np.asarray(vectors, dtype=float)
    if vectors.shape != (4, 3) or not np.isfinite(vectors).all():
        raise ValueError(f"Invalid BOX coordinates: {name}")
    origin, *edges = vectors
    edges = np.array(edges)
    lengths = np.linalg.norm(edges, axis=1)
    if np.any(lengths == 0):
        raise ValueError(f"Degenerate BOX: {name}")
    axes = edges / lengths[:, None]
    if np.any(np.abs(axes @ axes.T - np.eye(3)) > 64 * np.finfo(float).eps):
        raise ValueError(f"Non-orthogonal BOX edges: {name}")
    # Exact zeros only: even a very small real rotation must survive.
    if np.all(np.count_nonzero(edges, axis=1) == 1) and np.all(np.count_nonzero(edges, axis=0) == 1):
        opposite = origin + edges.sum(axis=0)
        return [("RPP", name, np.column_stack([np.minimum(origin, opposite),
                                               np.maximum(origin, opposite)]).ravel())]
    definitions = []
    for index, (axis, edge) in enumerate(zip(axes, edges, strict=True)):
        definitions.extend([("PLA", f"C{name[1:]}{2*index}", np.r_[-axis, origin]),
                            ("PLA", f"C{name[1:]}{2*index+1}", np.r_[axis, origin + edge])])
    return definitions


def trap_bodies(name, vertices):
    """Represent the two end planes and four interpolated GDML arb8 edges."""
    vertices = np.asarray(vertices, dtype=float)
    if vertices.shape != (8, 3) or not np.isfinite(vertices).all():
        raise ValueError(f"Invalid GDML arb8 coordinates: {name}")
    origin = vertices[0]
    x_axis = vertices[1] - origin
    if np.linalg.norm(x_axis) == 0:
        raise ValueError(f"Degenerate GDML arb8 edge: {name}")
    x_axis /= np.linalg.norm(x_axis)
    z_axis = planar_normal(vertices[:4])
    upper_normal = planar_normal(vertices[4:])
    if z_axis is None or upper_normal is None:
        raise ValueError(f"Invalid GDML arb8 end faces: {name}")
    if (vertices[4] - origin) @ z_axis < 0:
        z_axis = -z_axis
    y_axis = np.cross(z_axis, x_axis)
    axes = np.array([x_axis, y_axis, z_axis])
    local = (vertices - origin) @ axes.T
    length = local[4:, 2].mean()
    roundoff = 128 * np.finfo(float).eps * np.max(np.abs(vertices))
    if length <= 0 or not np.allclose(local[:, 2], [0] * 4 + [length] * 4, atol=roundoff, rtol=0):
        raise ValueError(f"Invalid GDML arb8 end faces: {name}")
    points = local[:, :2]
    for section in (points[:4], (points[:4] + points[4:]) / 2, points[4:]):
        edges = np.roll(section, -1, axis=0) - section
        turns = edges[:, 0] * np.roll(edges[:, 1], -1) - edges[:, 1] * np.roll(edges[:, 0], -1)
        if not (np.all(turns > 0) or np.all(turns < 0)):
            raise ValueError(f"Non-convex GDML arb8 section: {name}")
    centre = local.mean(axis=0)
    shift = -axes @ origin
    names = [f"C{name[1:]}{face}" for face in range(6)]
    definitions = [
        ("PLA", names[0], np.r_[-z_axis, origin]),
        ("PLA", names[1], np.r_[z_axis, origin + length * z_axis]),
    ]
    for edge in range(4):
        next_edge = (edge + 1) % 4
        face = vertices[[edge, next_edge, edge + 4, next_edge + 4]]
        normal = planar_normal(face)
        if normal is not None:
            if normal @ (vertices.mean(axis=0) - face[0]) > 0:
                normal = -normal
            definitions.append(("PLA", names[2 + edge], np.r_[normal, face[0]]))
            continue
        a = points[edge]
        a_slope = (points[edge + 4] - a) / length
        direction = points[next_edge] - a
        slope = (points[next_edge + 4] - points[edge + 4] - direction) / length
        ex, ey = direction
        sx, sy = slope
        ax, ay = a
        tx, ty = a_slope
        # E(z) x (P - A(z)) vanishes at the corresponding interpolated edge.
        quad = np.array([[0, 0, -sy / 2], [0, 0, sx / 2], [-sy / 2, sx / 2, sy * tx - sx * ty]])
        linear = np.array([-ey, ex, ey * tx + sy * ax - ex * ty - sx * ay])
        constant = ey * ax - ex * ay
        sign = -1 if centre @ quad @ centre + linear @ centre + constant > 0 else 1
        q_global = axes.T @ quad @ axes
        l_global = (2 * shift @ quad + linear) @ axes
        c_global = shift @ quad @ shift + linear @ shift + constant
        coefficients = np.r_[q_global.diagonal(), 2 * q_global[0, 1], 2 * q_global[0, 2],
                             2 * q_global[1, 2], l_global, c_global]
        definitions.append(("QUA", names[2 + edge], sign * coefficients))
    return definitions


def replace_native_bodies(bodies, expected_arb_count=None):
    """Remove deprecated BOX/ARB bodies without changing their region meaning."""
    lines = iter(bodies.splitlines())
    output = []
    substitutions = {}
    arb_count = 0
    for line in lines:
        if not line.startswith(("ARB ", "BOX ")):
            output.append(line)
            continue
        kind, name, *fields = line.split()
        count = 30 if kind == "ARB" else 12
        while len(fields) < count:
            continuation = next(lines, "")
            tokens = continuation.split()
            try:
                numeric = [float(token) for token in tokens]
            except ValueError:
                numeric = []
            if not numeric:
                raise ValueError(f"Truncated converter {kind} body: {name}")
            fields.extend(tokens)
        if len(fields) != count:
            raise ValueError(f"Unexpected converter {kind} format for {name}")
        if kind == "ARB":
            arb_count += 1
            # pyg4ometry's eight-vertex trap ordering is the only supported ARB.
            codes = np.array(fields[24:], dtype=float)
            if not np.isfinite(codes).all() or np.any(codes != np.floor(codes)):
                raise ValueError(f"Unsupported converter ARB face topology: {name}")
            faces = [str(int(code)) for code in codes]
            if any(len(face) != 4 or len(set(face)) != 4 for face in faces):
                raise ValueError(f"Unsupported converter ARB face topology: {name}")

            def canonical_cycle(face):
                return min(cycle[start:] + cycle[:start]
                           for cycle in (face, face[::-1]) for start in range(4))

            expected = ("1234", "5678", "1265", "2376", "3487", "4158")
            if sorted(map(canonical_cycle, faces)) != sorted(map(canonical_cycle, expected)):
                raise ValueError(f"Unsupported converter ARB face topology: {name}")
            definitions = trap_bodies(name, np.array(fields[:24], dtype=float).reshape(8, 3))
        else:
            definitions = box_bodies(name, np.array(fields, dtype=float).reshape(4, 3))
        for kind, face_name, params in definitions:
            body = " ".join([kind, face_name, *(f"{value:.17g}" for value in params)])
            output.append(textwrap.fill(body, width=118, subsequent_indent="        ",
                                        break_long_words=False, break_on_hyphens=False))
        if len(definitions) > 1:
            substitutions[name] = " ".join("+" + face_name for _, face_name, _ in definitions)
    if expected_arb_count is not None and arb_count != expected_arb_count:
        raise ValueError(f"Expected {expected_arb_count} ARB replacements for the BGO")
    return "\n".join(output), substitutions


def rewrite_region_expression(line, substitutions):
    """Keep the complement of an intersection parenthesized as one operand."""
    line = re.sub(r"-\(\s*\+(\w+)\s*\)", r"-\1", line)
    return re.sub(r"([+-])\s*(\w+)\b", lambda match:
                  f"{match[1]}( {substitutions[match[2]]} )"
                  if match[2] in substitutions else match[0], line)


def rewrite_signed_aliases(regions, aliases):
    """An opposite half-space alias reverses the sign, including in mothers."""
    def replace(match):
        sign, name = match.groups()
        if name not in aliases:
            return match[0]
        target, orientation = aliases[name]
        return (sign if orientation == 1 else ("-" if sign == "+" else "+")) + target
    return re.sub(r"([+-])\s*(\w+)\b", replace, regions)


def share_planar_chamber_faces(bodies, regions, substitutions, rows, report):
    """Share only the four interfaces proven by the chamber normalization.

    Pyg4ometry independently divides the normalized mm placements and box
    half-lengths into cm, leaving occasional float64 residuals. Explicit
    planes on these identified boxes let a foil use the gas plane with the
    opposite sign; its outer plane retains the exported foil thickness.
    """
    if re.search(r"^\s*\$(?:start|end)_", bodies, re.M):
        raise ValueError("Native chamber sharing requires baked transforms")

    def definitions(text):
        lines = text.splitlines()
        found = {}
        index = 0
        while index < len(lines):
            match = re.match(r"^(RPP|PLA)\s+(\w+)\s+(.*)$", lines[index])
            if match is None:
                index += 1
                continue
            kind, name, fields = match.groups()
            start = index
            fields = fields.split()
            while len(fields) < 6:
                index += 1
                if index == len(lines):
                    raise ValueError(f"Truncated native chamber body: {name}")
                fields.extend(lines[index].split())
            try:
                params = np.array(fields, dtype=float)
            except ValueError as error:
                raise ValueError(f"Invalid native chamber body: {name}") from error
            if len(params) != 6 or not np.isfinite(params).all():
                raise ValueError(f"Invalid native chamber body: {name}")
            found[name] = kind, params, start, index + 1
            index += 1
        return lines, found

    def render(lines, changes):
        output, index = [], 0
        while index < len(lines):
            if index in changes:
                end, replacement = changes[index]
                output.extend(replacement)
                index = end
            else:
                output.append(lines[index])
                index += 1
        return "\n".join(output)

    def body_line(kind, name, parameters):
        return " ".join([kind, name, *(f"{p:.17g}" for p in parameters)])

    statements = {match[1]: match[2] for match in re.finditer(
        r"^(\w+)\s+\d+\s+\|?\s*\+\s*(\w+)", regions, re.M)}
    targets = {}
    for interface in report["interfaces"]:
        for role, copy in ((interface["chamber"], 1), (interface["foil"], interface["copy_number"])):
            matching = [row for row in rows if row["volume"] == role and int(row["copy_number"]) == copy]
            if (len(matching) != 1 or int(matching[0]["sensitive"]) != 0
                    or matching[0]["path"] != f"/LAGR:1/{role}:{copy}"):
                raise ValueError(f"Unexpected native chamber identity: {role}:{copy}")
            row = matching[0]
            name = statements.get(row["region_name"])
            if name is None or not re.fullmatch(r"B\d{6}", name):
                raise ValueError(f"Unexpected native chamber region: {role}:{copy}")
            targets[role, copy] = name
    lines, found = definitions(bodies)
    changes = {}
    for name in set(targets.values()):
        if name in substitutions:
            # BOX was already expanded to six outward PLA half-spaces.
            expected = " ".join(f"+C{name[1:]}{face}" for face in range(6))
            if substitutions[name] != expected:
                raise ValueError(f"Unsupported native chamber box: {name}")
            continue
        if name not in found or found[name][0] != "RPP":
            raise ValueError(f"Missing native chamber box: {name}")
        _, p, start, end = found[name]
        origin = p[::2]
        generated = []
        for axis in range(3):
            normal = np.eye(3)[axis]
            for side, coordinate in ((0, p[2*axis]), (1, p[2*axis+1])):
                face = f"C{name[1:]}{2*axis+side}"
                if face in found:
                    raise ValueError(f"Native chamber face name collision: {face}")
                anchor = origin.copy(); anchor[axis] = coordinate
                generated.append(body_line("PLA", face, np.r_[normal * (2*side-1), anchor]))
        changes[start] = end, generated
        substitutions[name] = " ".join(f"+C{name[1:]}{face}" for face in range(6))
    bodies = render(lines, changes)
    lines, found = definitions(bodies)
    changes, aliases, evidence = {}, {}, []
    for interface in report["interfaces"]:
        side = interface["side"]
        gas = targets[interface["chamber"], 1]
        foil = targets[interface["foil"], interface["copy_number"]]
        gas_cap = f"C{gas[1:]}{4 if side == -1 else 5}"
        inner = f"C{foil[1:]}{5 if side == -1 else 4}"
        outer = f"C{foil[1:]}{4 if side == -1 else 5}"
        try:
            gas_def, inner_def, outer_def = (found[name] for name in (gas_cap, inner, outer))
        except KeyError as error:
            raise ValueError("Missing native chamber axial face") from error
        g, i, o = (definition[1] for definition in (gas_def, inner_def, outer_def))
        thickness = interface["foil_thickness_mm"] / 10
        bound = 128 * np.finfo(float).eps * max(1, abs(g[5]), abs(i[5]), abs(o[5]))
        if (not np.array_equal(g[:3], [0, 0, side])
                or not np.array_equal(i[:3], -g[:3]) or not np.array_equal(o[:3], g[:3])
                or abs(i[5] - g[5]) > bound or abs(abs(o[5]-i[5])-thickness) > bound):
            raise ValueError("Native chamber faces exceed float64 construction bound")
        replacement = o.copy(); replacement[5] = g[5] + side * thickness
        changes[inner_def[2]] = inner_def[3], []
        changes[outer_def[2]] = outer_def[3], [body_line("PLA", outer, replacement)]
        aliases[inner] = gas_cap, -1
        evidence.append({"chamber": interface["chamber"], "foil": interface["foil"], "side": side,
                         "gas_face_body_before_compaction": gas_cap,
                         "removed_foil_inner_face": inner, "gas_face_cm": float(g[5]),
                         "old_foil_inner_face_cm": float(i[5]), "old_foil_outer_face_cm": float(o[5]),
                         "new_foil_outer_face_cm": float(replacement[5]),
                         "foil_thickness_cm": thickness, "float64_construction_bound_cm": bound})
    report["native_shared_interfaces"] = evidence
    return render(lines, changes), aliases


def remove_identity_transform(deck):
    """Remove only pyg4ometry's verified three-card, exactly zero IDENT."""
    lines = deck.splitlines()
    cards = [line for line in lines if line.startswith("ROT-DEFI")
             and line.split(",")[-1].strip() == "IDENT"]
    if len(cards) != 3:
        return deck
    try:
        values = [list(map(float, line.split(",")[1:-1])) for line in cards]
    except ValueError:
        return deck
    if (sorted(row[0] for row in values) != [3001., 3002., 3003.]
            or any(len(row) != 6 or any(value != 0 for value in row[1:]) for row in values)):
        return deck
    output, stack = [], []
    for line in lines:
        if line.startswith("$start_transform"):
            stack.append(line.split()[-1])
            if stack[-1] == "IDENT":
                continue
        elif line.startswith("$end_transform"):
            if not stack:
                raise ValueError("Unbalanced FLUKA transform end")
            if stack.pop() == "IDENT":
                continue
        if line not in cards:
            output.append(line)
    if stack:
        raise ValueError("Unbalanced FLUKA transform start")
    return "\n".join(output) + ("\n" if deck.endswith("\n") else "")


def compact_native_bodies(bodies, regions):
    """Drop unused bodies and share exactly equal untransformed primitives."""
    if re.search(r"^\s*\$(?:start|end)_", bodies, re.M):
        return bodies, regions
    counts = {"RPP": 6, "PLA": 6, "QUA": 10, "RCC": 7, "TRC": 8,
              "XCC": 3, "YCC": 3, "ZCC": 3, "XYP": 1, "XZP": 1, "YZP": 1}
    referenced = set(re.findall(r"[+-]\s*(\w+)\b", regions))
    lines = iter(bodies.splitlines())
    output, first, substitutions = [], {}, {}
    for line in lines:
        match = re.match(r"^(RPP|PLA|QUA|RCC|TRC|XCC|YCC|ZCC|XYP|XZP|YZP)\s+(\w+)\s+(.*)$", line)
        if match is None:
            output.append(line)
            continue
        kind, name, parameters = match.groups()
        definition, fields = [line], parameters.split()
        while len(fields) < counts[kind]:
            continuation = next(lines, "")
            if not continuation:
                raise ValueError(f"Truncated native {kind} body: {name}")
            definition.append(continuation)
            fields.extend(continuation.split())
        try:
            values = tuple(map(float, fields))
        except ValueError as error:
            raise ValueError(f"Invalid native {kind} body: {name}") from error
        if len(values) != counts[kind] or not np.isfinite(values).all():
            raise ValueError(f"Invalid native {kind} body: {name}")
        if name not in referenced:
            continue
        key = kind, values
        if kind == "PLA":
            # Different anchor points or positive normal scales can define the
            # same oriented half-space. Compare exact binary-float rationals;
            # never merge nearby planes or opposite half-spaces by tolerance.
            normal = tuple(Fraction(value) for value in values[:3])
            scale = max(map(abs, normal))
            if not scale:
                raise ValueError(f"Invalid plane normal: {name}")
            offset = sum(n * Fraction(p) for n, p in zip(normal, values[3:], strict=True))
            key = kind, tuple(n / scale for n in normal) + (offset / scale,)
        if key in first:
            substitutions[name] = first[key]
        else:
            first[key] = name
            output.extend(definition)
    regions = re.sub(r"([+-]\s*)(\w+)\b", lambda match:
                     match[1] + substitutions.get(match[2], match[2]), regions)
    return "\n".join(output), regions


def disjoint_aric_regions(bodies, regions, rows, shared_inner_substitutions=None):
    """Give proven same-parent AIR cone intersections to the earlier region.

    Restrict this correction to passive ARIC annular, axial TRCs cut by one
    azimuth half-plane. All interval/radius proofs use exact input-float
    rationals. No body coordinate, source gap or material is changed.
    """
    eligible = [row for row in rows if row["volume"] == "ARIC" and row["subsystem"] == "passive"
                and int(row["sensitive"]) == 0 and row["material"] == "GRAAL_transport_7"]
    if not eligible:
        return regions, []
    if re.search(r"^\s*\$(?:start|end)_", bodies, re.M):
        raise ValueError("ARIC ownership requires baked transforms")
    definitions = {}
    lines = iter(bodies.splitlines())
    for line in lines:
        match = re.match(r"^(TRC|RCC|PLA)\s+(\w+)\s+(.*)$", line)
        if match is None:
            continue
        kind, name, parameters = match.groups()
        fields = parameters.split()
        count = {"TRC": 8, "RCC": 7, "PLA": 6}[kind]
        while len(fields) < count:
            continuation = next(lines, "")
            if not continuation:
                raise ValueError(f"Truncated ARIC primitive: {name}")
            fields.extend(continuation.split())
        values = tuple(float(value) for value in fields)
        if len(values) != count or not np.isfinite(values).all():
            raise ValueError(f"Invalid ARIC primitive: {name}")
        definitions[name] = kind, tuple(map(Fraction, values))
    statements = []
    for line in regions.splitlines():
        if line and line[0].isspace():
            statements[-1] += " " + line.strip()
        elif line:
            statements.append(line)
    registry = {}
    for index, line in enumerate(statements):
        match = re.match(r"^(\w+)\s+(\d+)\s+(.*)$", line)
        if match:
            registry[match[1]] = index, match[2], match[3]
    cones, substitutions = [], []
    for row in sorted(eligible, key=lambda row: int(row["region_id"])):
        name = row["region_name"]
        if name not in registry:
            raise ValueError(f"ARIC region absent from deck: {name}")
        index, neighbors, expression = registry[name]
        match = re.fullmatch(r"\s*\|?\s*\+\s*(\w+)\s*-\s*(\w+)\s*([+-])\s*(\w+)\s*", expression)
        if match is None:
            raise ValueError(f"Unsupported ARIC region expression: {name}")
        outer_name, inner_name, sign, plane_name = match.groups()
        try:
            outer_kind, outer = definitions[outer_name]
            inner_kind, inner = definitions[inner_name]
            plane_kind, plane = definitions[plane_name]
        except KeyError as error:
            raise ValueError(f"Missing ARIC primitive: {name}") from error
        if (outer_kind != "TRC" or inner_kind != "TRC" or plane_kind != "PLA"
                or outer[:6] != inner[:6] or outer[3:5] != (0, 0) or outer[5] <= 0
                or min(inner[6:]) < 0 or not all(a > b for a, b in zip(outer[6:], inner[6:]))
                or plane[2] != 0 or not any(plane[:2])
                or sum(n * (p - a) for n, p, a in zip(plane[:3], outer[:3], plane[3:])) != 0):
            raise ValueError(f"Unsupported ARIC annular axial cone/half-plane: {name}")
        low, high = outer[2], outer[2] + outer[5]
        if inner[6] == inner[7]:
            for cylinder, (kind, params) in definitions.items():
                if (kind == "RCC" and params[:2] == outer[:2] and params[3:5] == (0, 0)
                        and params[5] > 0 and params[6] == inner[6]
                        and params[2] <= low and params[2] + params[5] >= high):
                    substitutions.append({"region": name, "path": row["path"],
                                          "outer_cone": outer_name, "inner_cone": inner_name,
                                          "cylinder": cylinder})
                    inner_name = cylinder
                    break
        # Keep originals before any ownership subtraction, including chains.
        original = f"+{outer_name} -{inner_name} {sign}{plane_name}"
        plane_scale = max(map(abs, plane[:3]))
        orientation = 1 if sign == "+" else -1
        plane_key = tuple(orientation * n / plane_scale for n in plane[:3]) + (
            orientation * sum(n * p for n, p in zip(plane[:3], plane[3:])) / plane_scale,)
        cones.append(dict(row=row, index=index, neighbors=neighbors, original=original,
                          outer=outer, inner=inner, low=low, high=high, plane=plane_key,
                          exclusions=[]))

    def radius(parameters, z, endpoint):
        return parameters[endpoint] + (z - parameters[2]) * (parameters[endpoint + 1] - parameters[endpoint]) / parameters[5]

    evidence = []
    for later_index, later in enumerate(cones):
        for earlier in cones[:later_index]:
            first, second = earlier["row"], later["row"]
            if (first["path"].rsplit("/", 1)[0] != second["path"].rsplit("/", 1)[0]
                    or earlier["outer"][:2] != later["outer"][:2] or earlier["plane"] != later["plane"]):
                continue
            low, high = max(earlier["low"], later["low"]), min(earlier["high"], later["high"])
            if low >= high:
                continue
            # Annuli overlap iff each outer radius exceeds the other inner
            # radius. Both differences are affine in z; intersect their exact
            # positive intervals, rather than inferring overlap from z alone.
            for outside, inside in ((earlier["outer"], later["inner"]),
                                    (later["outer"], earlier["inner"])):
                left = radius(outside, low, 6) - radius(inside, low, 6)
                right = radius(outside, high, 6) - radius(inside, high, 6)
                if left <= 0 and right <= 0:
                    high = low
                    break
                if left <= 0 or right <= 0:
                    root = low - left * (high-low) / (right-left)
                    if left <= 0:
                        low = root
                    else:
                        high = root
            if low < high:
                later["exclusions"].append(earlier["original"])
                evidence.append({"owner_region": first["region_name"], "owner_path": first["path"],
                                 "clipped_region": second["region_name"], "clipped_path": second["path"],
                                 "overlap_z_cm": [float(low), float(high)],
                                 "material": first["material"], "ownership": "earlier_region_id"})
    for cone in cones:
        expression = cone["original"] + "".join(f" -( {prior} )" for prior in cone["exclusions"])
        row = cone["row"]
        # Leave unrelated regions and already canonical untouched expressions
        # as emitted. Only the guarded ARIC policy can change a statement.
        if cone["exclusions"] or any(item["region"] == row["region_name"] for item in substitutions):
            statements[cone["index"]] = f"{row['region_name']} {cone['neighbors']} | {expression}"
    if shared_inner_substitutions is not None:
        shared_inner_substitutions.extend(substitutions)
    if not evidence and not substitutions:
        return regions, []
    rewritten = "\n".join(textwrap.fill(line, width=118, subsequent_indent="        ",
                                        break_long_words=False, break_on_hyphens=False) for line in statements)
    for replacement in substitutions:
        # Mother regions subtract original child envelopes too. The enclosing
        # outer cone must be the immediately preceding positive operand: a
        # lone negative inner cone is not equivalent to the longer cylinder.
        pattern = (r"(\+\s*" + re.escape(replacement["outer_cone"]) + r"\b\s*-\s*)"
                   + re.escape(replacement["inner_cone"]) + r"\b")
        rewritten = re.sub(pattern, lambda match: match[1] + replacement["cylinder"], rewritten)
    return rewritten, evidence


def replace_axial_bodies(bodies, regions, provenance=None):
    """Use analytic infinite sides plus explicit finite caps for axial solids.

    FLUKA basic geometry training, slide 30, recommends shared cutter
    planes rather than independently computed touching RCC/TRC caps.
    Only exactly coordinate-aligned, untransformed bodies are replaced;
    no nearby coordinates or small real rotations are identified.
    """
    if re.search(r"^\s*\$(?:start|end)_", bodies, re.M):
        return bodies, regions
    used_names = set(re.findall(r"^\w{3}\s+(\w+)\b", bodies, re.M))
    output, substitutions, records = [], {}, []
    lines = iter(bodies.splitlines())
    for line in lines:
        match = re.match(r"^(RCC|TRC)\s+(\w+)\s+(.*)$", line)
        if match is None:
            output.append(line)
            continue
        kind, name, parameters = match.groups()
        definition, fields = [line], parameters.split()
        count = 7 if kind == "RCC" else 8
        while len(fields) < count:
            continuation = next(lines, "")
            if not continuation:
                raise ValueError(f"Truncated axial {kind}: {name}")
            definition.append(continuation)
            fields.extend(continuation.split())
        try:
            values = np.array(fields, dtype=float)
        except ValueError as error:
            raise ValueError(f"Invalid axial {kind}: {name}") from error
        if len(values) != count or not np.isfinite(values).all():
            raise ValueError(f"Invalid axial {kind}: {name}")
        nonzero = np.flatnonzero(values[3:6])
        if not len(nonzero) or np.any(values[6:] < 0) or not np.any(values[6:]):
            raise ValueError(f"Degenerate axial {kind}: {name}")
        if len(nonzero) != 1:
            output.extend(definition)
            continue
        axis = int(nonzero[0])
        base = values[axis]
        height = values[3 + axis]
        lower, upper = sorted((base, base + height))
        if lower == upper:
            raise ValueError(f"Unrepresentable axial {kind} caps: {name}")
        cap_names = [f"L{name}", f"H{name}"]
        if any(len(cap) > 8 or cap in used_names for cap in cap_names):
            raise ValueError(f"Axial cutter name collision: {name}")
        used_names.update(cap_names)
        transverse = [i for i in range(3) if i != axis]
        r0, r1 = values[6], values[6] if kind == "RCC" else values[7]
        if r0 == r1:
            radial_kind = ("XCC", "YCC", "ZCC")[axis]
            parameters = [*values[transverse], r0]
        else:
            # Exact input-float rationals minimize intermediate cancellation;
            # round only once per emitted global quadric coefficient.
            v = list(map(Fraction, values))
            slope = (v[7] - v[6]) / v[3 + axis]
            intercept = v[6] - slope * v[axis]
            quadratic = [Fraction(1)] * 3
            quadratic[axis] = -slope * slope
            linear = [-2 * p for p in v[:3]]
            linear[axis] = -2 * intercept * slope
            constant = sum(v[i]**2 for i in transverse) - intercept**2
            parameters = [*quadratic, 0, 0, 0, *linear, constant]
            radial_kind = "QUA"
        output.append(" ".join([radial_kind, name, *(f"{float(p):.17g}" for p in parameters)]))
        plane_kind = ("YZP", "XZP", "XYP")[axis]
        output.extend(f"{plane_kind} {cap} {coordinate:.17g}"
                      for cap, coordinate in zip(cap_names, (lower, upper), strict=True))
        substitutions[name] = f"+{name} -{cap_names[0]} +{cap_names[1]}"
        records.append({"source_body": name, "source_kind": kind, "axis": "xyz"[axis],
                        "source_parameters": list(map(float, values)), "radial_kind": radial_kind,
                        "axial_bounds_cm": [float(lower), float(upper)]})
    rewritten = "\n".join(rewrite_region_expression(line, substitutions) for line in regions.splitlines())
    if provenance is not None:
        provenance.update(policy="exact_axial_infinite_side_explicit_caps_no_coordinate_snapping",
                          conversions=records)
    return "\n".join(output), rewritten


def normalize_casc_interfaces(bodies, regions, rows, provenance=None):
    """Restore lagcalo.F's 96 Pb/Mylar contacts, moving only GMMR RPPs.

    The source sets Pb half-z=.15, Mylar half-z=.05 and matching centre
    separations .2 cm. Independently rounded G3 REAL offsets/dimensions
    produce nanometre overlaps. Keep each actual lead face and the exported
    Mylar thickness; all references, including CASC's sensitive complement,
    then use the corrected RPP automatically. No GDML or region is edited.
    Validate the entire fixed 16-module topology before emitting a change.
    """
    relevant = [row for row in rows if row["volume"] in {"CASC", "PLOM", "GMMR"}]
    if not relevant:
        return bodies, regions

    def reject(detail):
        raise ValueError(f"Unsupported CASC interfaces: {detail}")

    if re.search(r"^\s*\$(?:start|end)_", bodies, re.M):
        reject("expected baked, axis-aligned geometry")
    modules = [row for row in relevant if row["volume"] == "CASC"]
    if len(relevant) != 160 or sorted(int(row["copy_number"]) for row in modules) != list(range(1, 17)):
        reject("expected sixteen CASC modules with three PLOM and six GMMR each")
    statements, current = {}, None
    for line in regions.splitlines():
        match = re.match(r"^(\w+)\s+\d+\s+(.*)$", line)
        if match:
            current, expression = match.groups()
            if current in statements:
                reject(f"duplicate region {current}")
            statements[current] = expression
        elif line[:1].isspace() and current is not None:
            statements[current] += " " + line.strip()
        else:
            current = None
    lines = bodies.splitlines()
    definitions, index = {}, 0
    while index < len(lines):
        match = re.match(r"^RPP\s+(\w+)\s+(.*)$", lines[index])
        if match is None:
            index += 1
            continue
        name, fields = match.groups()
        start = index
        fields = fields.split()
        while len(fields) < 6:
            index += 1
            if index == len(lines):
                reject(f"truncated RPP {name}")
            fields.extend(lines[index].split())
        try:
            values = np.array(fields, dtype=float)
        except ValueError:
            reject(f"invalid RPP {name}")
        if len(values) != 6 or not np.isfinite(values).all() or name in definitions:
            reject(f"invalid/duplicate RPP {name}")
        definitions[name] = values, start, index + 1
        index += 1

    def source_rounding(value):
        return abs(float(np.spacing(np.float32(value)))) / 2

    def construction_bound(parameters):
        return 64 * np.finfo(float).eps * max(1, np.max(np.abs(parameters)))

    def single_body(row):
        expression = statements.get(row["region_name"], "")
        match = re.fullmatch(r"\s*\|?\s*\+\s*(\w+)\s*", expression)
        if match is None or match[1] not in definitions:
            reject(f"expected a leaf RPP for {row['path']}")
        return match[1], definitions[match[1]][0]

    pending, corrections, used = {}, [], set()
    lead_offsets = {1: 0., 2: -4.5, 3: 4.5}
    # GMMR copy -> (PLOM copy, side of that lead plate, source offset).
    contacts = {1: (2, -1, -4.7), 2: (2, 1, -4.3), 3: (1, -1, -.2),
                4: (1, 1, .2), 5: (3, -1, 4.3), 6: (3, 1, 4.7)}
    for module in sorted(modules, key=lambda row: int(row["copy_number"])):
        copy = int(module["copy_number"])
        path = f"/LAGR:1/CASC:{copy}"
        if (module["path"] != path or module["material"] != "GRAAL_transport_14"
                or int(module["sensitive"]) != 5 or module["subsystem"] != "shower"
                or int(module["channel"]) != copy):
            reject(f"changed sensitive module identity {path}")
        children = [row for row in rows if row["path"].startswith(path + "/")]
        expected_children = {("PLOM", i) for i in (1, 2, 3)} | {("GMMR", i) for i in range(1, 7)}
        if len(children) != 9 or {(row["volume"], int(row["copy_number"])) for row in children} != expected_children:
            reject(f"changed daughter topology at {path}")
        child_bodies = {}
        for child in children:
            role, child_copy = child["volume"], int(child["copy_number"])
            material = 6 if role == "PLOM" else 10
            if (child["path"] != f"{path}/{role}:{child_copy}"
                    or child["material"] != f"GRAAL_transport_{material}"
                    or int(child["sensitive"]) != 0 or child["subsystem"] != "passive"
                    or int(child["channel"]) != 0):
                reject(f"changed child identity {child['path']}")
            name, parameters = single_body(child)
            if name in used:
                reject(f"shared child body {name}")
            used.add(name)
            child_bodies[role, child_copy] = child, name, parameters
        expression = statements.get(module["region_name"], "")
        match = re.fullmatch(r"\s*\|?\s*\+\s*(\w+)((?:\s*-\s*\w+){9})\s*", expression)
        if (match is None or match[1] not in definitions
                or set(re.findall(r"-\s*(\w+)", match[2])) != {item[1] for item in child_bodies.values()}):
            reject(f"changed sensitive mother complement at {path}")
        mother = definitions[match[1]][0]
        tolerance = construction_bound(mother)
        dimensions = mother[1::2] - mother[::2]
        centre = (mother[1::2] + mother[::2]) / 2
        x_design = -144.15 + (copy-1)*19.22
        x_export_bound = (source_rounding(-144.15) + (copy-1)*source_rounding(19.22)
                          + source_rounding((copy-1)*19.22) + source_rounding(x_design))
        if (np.any(np.abs(dimensions - [19, 300, 17.5]) > tolerance)
                or abs(centre[0] - x_design) > x_export_bound + tolerance
                or abs(centre[1] - float(np.float32(1.8))) > tolerance
                or abs(centre[2] - 336.375) > tolerance):
            reject(f"changed module dimensions/placement pattern at {path}")
        for (role, child_copy), (_, name, parameters) in child_bodies.items():
            thickness = parameters[5] - parameters[4]
            expected_thickness = float(np.float32(.15 if role == "PLOM" else .05)) * 2
            if (not np.array_equal(parameters[:4], mother[:4])
                    or abs(thickness - expected_thickness) > tolerance):
                reject(f"changed dimensions or transverse alignment of {name}")
            if role == "PLOM":
                expected_centre = centre[2] + lead_offsets[child_copy]
                if abs((parameters[4]+parameters[5])/2 - expected_centre) > tolerance:
                    reject(f"changed lead position {name}")
        for mylar_copy, (lead_copy, side, offset) in contacts.items():
            row, name, old = child_bodies["GMMR", mylar_copy]
            lead_row, lead_name, lead = child_bodies["PLOM", lead_copy]
            thickness = old[5] - old[4]
            inner, outer = (5, 4) if side == -1 else (4, 5)
            anchor = lead[4 if side == -1 else 5]
            original_centre = centre[2] + float(np.float32(offset))
            corrected_centre = anchor + side * thickness / 2
            actual_centre = (old[4]+old[5])/2
            if min(abs(actual_centre-original_centre), abs(actual_centre-corrected_centre)) > tolerance:
                reject(f"changed Mylar position {name}")
            new = old.copy()
            new[inner] = anchor
            new[outer] = float(Fraction(anchor) + side * Fraction(thickness))
            shift = new[inner] - old[inner]
            export_bound = source_rounding(offset) + source_rounding(.15) + source_rounding(.05)
            if abs(shift) > export_bound + tolerance or new[5]-new[4] != thickness:
                reject(f"contact/thickness exceeds float32 export bound for {name}")
            if shift:
                pending[name] = new
                corrections.append({"module_path": path, "mylar_region": row["region_name"],
                                    "mylar_path": row["path"], "mylar_body": name,
                                    "lead_region": lead_row["region_name"], "lead_body": lead_name,
                                    "side": side, "old_bounds_cm": old.tolist(), "new_bounds_cm": new.tolist(),
                                    "shift_cm": float(shift), "exported_thickness_cm": float(thickness),
                                    "float32_export_bound_cm": export_bound,
                                    "float64_construction_bound_cm": tolerance})
    source = Path(__file__).resolve().parents[3] / "docs/reference/fortran/prog/laggen/src/lagcalo.F"
    report = {"policy": "source_proven_CASC_GMMR_contact_PLOM_anchored_exported_thickness",
              "source": str(source.relative_to(Path(__file__).resolve().parents[3])),
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "source_definition": "lagcalo.F:19-49; Pb half-z=.15 at 0,+/-4.5 cm; Mylar half-z=.05 at +/- .2,4.3,4.7 cm",
              "validated_modules": 16, "validated_contacts": 96,
              "sensitive_complement_change": "GMMR translation also changes the CASC scintillator complement in the outer thin slabs",
              "corrections": corrections}
    changes = {definitions[name][1]: (definitions[name][2], name, values) for name, values in pending.items()}
    output, index = [], 0
    while index < len(lines):
        if index in changes:
            end, name, values = changes[index]
            output.append(textwrap.fill(" ".join(["RPP", name, *(f"{v:.17g}" for v in values)]),
                                        width=118, subsequent_indent="        ",
                                        break_long_words=False, break_on_hyphens=False))
            index = end
        else:
            output.append(lines[index])
            index += 1
    if provenance is not None:
        provenance.update(report)
    return "\n".join(output) + ("\n" if bodies.endswith("\n") else ""), regions


def adapt_native_deck(deck, materials, names, rows=None, aric_ownership=None, axial_native=None,
                      chamber_interfaces=None, casc_interfaces=None):
    """Keep the region expressions and write material cards accepted by FLUKA 4-5.2."""
    deck = remove_identity_transform(deck)
    bodies, regions, remainder = deck.split("\nEND\n")
    bodies, substitutions = replace_native_bodies(bodies, expected_arb_count=480)
    aliases = {}
    if chamber_interfaces is not None:
        bodies, aliases = share_planar_chamber_faces(
            bodies, regions, substitutions, rows, chamber_interfaces)
    statements = []
    for line in regions.splitlines():
        if line and line[0].isspace():
            statements[-1] += " " + line.strip()
        elif line:
            statements.append(line)
    def rewrite_region(line):
        line = rewrite_region_expression(line, substitutions)
        return textwrap.fill(line, width=118, subsequent_indent="        ",
                             break_long_words=False, break_on_hyphens=False)

    regions = "\n".join(rewrite_region(line) for line in statements)
    regions = rewrite_signed_aliases(regions, aliases)
    bodies, regions = compact_native_bodies(bodies, regions)
    if rows is not None:
        shared = []
        regions, overlaps = disjoint_aric_regions(bodies, regions, rows, shared_inner_substitutions=shared)
        bodies, regions = compact_native_bodies(bodies, regions)
        if aric_ownership is not None:
            aric_ownership.update(policy="earlier_region_id_same_material_ARIC_only", overlap_pairs=overlaps,
                                  shared_inner_substitutions=shared)
    bodies, regions = replace_axial_bodies(bodies, regions, provenance=axial_native)
    bodies, regions = compact_native_bodies(bodies, regions)
    if rows is not None:
        bodies, regions = normalize_casc_interfaces(bodies, regions, rows, provenance=casc_interfaces)
    regions = "\n".join(textwrap.fill(line, width=118, subsequent_indent="        ",
                                        break_long_words=False, break_on_hyphens=False)
                        for line in regions.splitlines())
    bodies = re.sub(r"^GEOBEGIN.*$", "GEOBEGIN,1,,,,,,COMBNAME", bodies, flags=re.M)
    native = []
    for line in remainder.splitlines():
        if line.startswith(("MATERIAL", "COMPOUND", "* material")):
            continue
        native.append(line)
        if line.startswith("GEOEND"):
            native.extend(fluka_material_cards(materials, names))
    return "\nEND\n".join([bodies, regions, "\n".join(native) + "\n"])


def convert(gdml_path, transport, output):
    import pyg4ometry as pg

    gdml = ET.parse(gdml_path)
    reference, materials, conditions = read_reference(transport)
    target = verify_target(gdml, materials, conditions)
    placements = geometry_rows(gdml, reference)
    chamber_interfaces = normalize_planar_chamber_interfaces(gdml)
    counts = Counter(row["subsystem"] for _, row in placements if row["sensitive"])
    bgo = sorted(row["channel"] for _, row in placements if row["subsystem"] == "bgo")
    if bgo != list(range(1, 481)):
        raise ValueError("BGO channel coverage differs from 1–480")
    output.mkdir()
    (output / "geant4_materials.json").write_text(json.dumps(materials, indent=2) + "\n")
    normalized = output / "converter_input.gdml"
    placements = prepare_geometry(gdml, placements, normalized)
    greg = pg.gdml.Reader(str(normalized)).getRegistry()
    apply_effective_materials(pg, greg, materials)
    freg = pg.convert.geant4Reg2FlukaReg(greg, bakeTransforms=True)
    regions = [(i, name, r) for i, (name, r) in enumerate(freg.regionDict.items(), 1)
               if name != "BLKHOLE"]
    for (index, name, region), (label, row) in zip(regions, placements, strict=True):
        if region.comment != label and not (row["path"].count("/") == 1 and not region.comment):
            raise ValueError(f"Unexpected region order or identity at {name}: {region.comment!r} != {label!r}")
        row.update(region_name=name, region_id=index)
    writer = pg.fluka.Writer()
    writer.addDetector(freg)
    deck = output / "geometry.inp"
    writer.write(str(deck))
    aric_ownership = {}
    axial_native = {}
    casc_interfaces = {}
    deck.write_text(adapt_native_deck(deck.read_text(), materials, freg.materialShortName,
                                      rows=[row for _, row in placements], aric_ownership=aric_ownership,
                                      axial_native=axial_native, chamber_interfaces=chamber_interfaces,
                                      casc_interfaces=casc_interfaces))
    with (output / "region_map.csv").open("x", newline="") as stream:
        csv_writer = csv.DictWriter(stream, fieldnames=FIELDS)
        csv_writer.writeheader()
        blackhole_id = list(freg.regionDict).index("BLKHOLE") + 1
        rows = [row for _, row in placements] + [dict(BLACKHOLE, region_id=blackhole_id)]
        csv_writer.writerows(sorted(rows, key=lambda row: row["region_id"]))
    with gdml_path.open("rb") as stream:
        gdml_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    with transport.open("rb") as stream:
        transport_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    provenance = {"placements": len(placements), "regions": len(rows), "sensitive": counts,
                  "gdml_sha256": gdml_hash, "geant4_transport_sha256": transport_hash,
                  "converter_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  "pyg4ometry": version("pyg4ometry"), "target": target,
                  "non_target_isotopes": "FLUKA natural elemental data",
                  "native_bodies": dict(Counter(re.findall(
                      r"^(RPP|PLA|QUA|RCC|TRC|SPH|XCC|YCC|ZCC|XYP|XZP|YZP)\s", deck.read_text(), re.M))),
                  "planarity_policy": "baked_coordinate_float64_roundoff_bound",
                  "passive_aric_ownership": aric_ownership,
                  "planar_chamber_interfaces": chamber_interfaces,
                  "axial_native_primitives": axial_native,
                  "casc_interfaces": casc_interfaces,
                  "status": "candidate_pending_native_navigation"}
    (output / "geometry.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(json.dumps(provenance))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gdml", type=Path)
    parser.add_argument("transport", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    convert(args.gdml, args.transport, args.output)
