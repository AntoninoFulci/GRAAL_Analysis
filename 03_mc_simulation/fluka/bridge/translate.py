"""Translate pilot-size FLUKA ROOT callback streams into common response inputs."""
import argparse
from array import array
from collections import defaultdict
import csv
from hashlib import file_digest
from itertools import groupby
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uproot

SCORER = "graal_fluka_scoring_v2"
LEGACY_SCORER = "graal_fluka_scoring_v1"
MAP_FIELDS = ("region_name", "region_id", "subsystem", "channel", "copy_number", "path",
              "sensitive", "volume", "channel_kind", "material", "medium", "material_id")
REGIONS = {"Region": "int32", "Name": "string"}
LEDGER = {"NCase": "int32", "Origin": "int64", "Closed": "bool"}
SOURCE = dict.fromkeys(("NCase", "ParticleID"), "int32") | dict.fromkeys(
    ("EKin", "P", "Vx", "Vy", "Vz", "Cx", "Cy", "Cz", "Weight"), "float64")
CALLBACK = dict.fromkeys(("NCase", "Kind", "Track", "Region", "ParticleID"), "int32") | dict.fromkeys(
    ("Charge", "Deposit", "PreX", "PreY", "PreZ", "PostX", "PostY", "PostZ", "Time"), "float64")
CALLBACK_V2 = CALLBACK | dict.fromkeys(("ICode", "OldRegion", "NewRegion"), "int32") | {"NativeEnergy": "float64", "Weight": "float64"}
TRACKS = dict.fromkeys(("NCase", "Track", "Parent", "ParticleID", "BirthKind", "BirthProcess",
                        "BirthTimeAvailable"), "int32") | dict.fromkeys(
    ("BirthX", "BirthY", "BirthZ", "BirthTime"), "float64")

ROLES = ("", "bgo", "barrel", "tof_h", "tof_v", "shower", "cyl_surface_1", "cyl_surface_2",
         "plane_1", "plane_2", "cyl_gas_1", "cyl_gas_2", "disk_1", "disk_2", "bc448")
PDG = {1: 2212, 7: 22}
CENTRAL = {6, 7, 10, 11}
GUSTEP = "laggen/src/gustep.F"
from mc_simulation.geant4.response_data import load_profile, verify_sources


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def rows(root, name, fields):
    """Yield typed callback data in native row order, in bounded read batches."""
    tree = root[name]
    require(tree.classname == "TTree", f"{name} must be a TTree")
    for columns in tree.iterate(list(fields), library="np"):
        for field, dtype in fields.items():
            column = columns[field]
            require(column.dtype.name == dtype or (dtype == "string" and all(isinstance(v, str) for v in column)),
                    f"{name}.{field} must be {dtype}")
        yield from zip(*(columns[key].tolist() for key in fields))


def load_map(path):
    regions = {}
    paths = set()
    names = {}
    seen_names = set()
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(MAP_FIELDS[:10]).issubset(reader.fieldnames or ()), "Incomplete FLUKA region map")
        for row in reader:
            region = int(row["region_id"])
            name = row["region_name"]
            role = int(row["sensitive"])
            require(0 < region and region not in regions and name and name not in seen_names,
                    "Duplicate or invalid FLUKA region")
            names[region] = name
            seen_names.add(name)
            require(0 <= role <= 14 or role in range(200, 341, 10),
                    f"Unknown legacy sensitivity for {name}")
            if not 1 <= role <= 14:
                regions[region] = None
                continue
            p = row["path"]
            volume = row["volume"]
            copy = int(row["copy_number"])
            require(p.endswith(f"/{volume}:{copy}") and p not in paths and row["subsystem"] == ROLES[role]
                    and "\0" not in p and row["channel_kind"] and row["material"],
                    f"Invalid sensitive region mapping for {name}")
            paths.add(p)
            regions[region] = (
                p, row["subsystem"], volume, row["channel_kind"], row["material"], role, copy,
                int(row["channel"]), int(row.get("medium") or -1), int(row.get("material_id") or -1),
            )
    require(paths, "Empty sensitive region map")
    return regions, names


def numeric_writer(root, tree, fields):
    """Own typed scalar addresses; assign and Fill synchronously in C++."""
    types = {"i": "Int_t", "Q": "ULong64_t", "q": "Long64_t", "d": "Double_t"}
    require(fields and all(dtype in types for dtype in fields.values()),
            "Compiled writer requires numeric scalar fields")
    # One class per layout, reused across trees and translate() calls. Names are
    # runtime arguments, never interpolated C++; the file still owns the TTree.
    layout = tuple(fields.values())
    name = "Row_" + "".join(layout)
    namespace = getattr(root, "GraalFlukaBridgeWriter", None)
    if namespace is None or not hasattr(namespace, name):
        members = "\n".join(f"{types[dtype]} b{index} = 0;" for index, dtype in enumerate(layout))
        branches = "\n".join(
            f'tree->Branch(names[{index}].c_str(), &b{index}, (names[{index}]+"/{Tree.LEAF[dtype]}").c_str());'
            for index, dtype in enumerate(layout))
        parameters = ", ".join(f"{types[dtype]} v{index}" for index, dtype in enumerate(layout))
        assignments = "\n".join(f"b{index} = v{index};" for index in range(len(layout)))
        require(root.gInterpreter.Declare(f"""
            #include <TTree.h>
            #include <string>
            #include <vector>
            namespace GraalFlukaBridgeWriter {{
            class {name} {{
                TTree *tree;
                {members}
            public:
                {name}(TTree *target, const std::vector<std::string>& names) : tree(target) {{
                    {branches}
                }}
                Int_t fill({parameters}) {{
                    {assignments}
                    return tree->Fill();
                }}
            }};
            }}
        """), "Could not compile ROOT scalar writer")
    return getattr(root.GraalFlukaBridgeWriter, name)(tree, list(fields))


class Tree:
    LEAF = {"i": "I", "Q": "l", "q": "L", "d": "D"}

    def __init__(self, root, name, fields, *, compiled=False):
        self.tree = root.TTree(name, name)
        self.fill_error = f"ROOT fill error in {name}"
        self.buffers = []
        self.writer = numeric_writer(root, self.tree, fields) if compiled else None
        if self.writer is not None:
            return
        for field, dtype in fields.items():
            if dtype == "s":
                buffer = root.std.string()
                self.tree.Branch(field, buffer)
            else:
                buffer = array(dtype, [0])
                self.tree.Branch(field, buffer, f"{field}/{self.LEAF[dtype]}")
            self.buffers.append((dtype, buffer))

    def fill(self, *values):
        if self.writer is not None:
            require(self.writer.fill(*values) >= 0, self.fill_error)
            return
        for (dtype, buffer), value in zip(self.buffers, values, strict=True):
            if dtype == "s":
                buffer.assign(value)
            else:
                buffer[0] = value
        require(self.tree.Fill() >= 0, self.fill_error)


def fields(**groups):
    return {key: dtype for dtype, names in groups.items() for key in names.split()}


class ResponseTables:
    def __init__(self, root):
        def book(name, *, compiled=False, **groups):
            return Tree(root, name, fields(**groups), compiled=compiled)

        self.channels = book("channels", s="path detector volume channel_kind material",
                             i="sensitive copy legacy_channel medium material_id")
        self.events = book("events", i="run event aborted", Q="steps hit_steps",
                           d="total_edep_MeV bgo_edep_MeV")
        self.origins = book("origin_map", i="run event ncase", q="origin")
        self.storage = book("storage_events", i="run event", Q="stored_steps bgo_steps")
        self.primaries = book("primaries", i="run event vertex particle pdg",
                              d="vertex_weight particle_weight x_mm y_mm z_mm time_ns px_MeV py_MeV pz_MeV kinetic_MeV")
        self.vertices = book("vertices", i="run event", d="x_mm y_mm z_mm", Q="xy_attempts")
        self.bgo = book("bgo_hits", i="run event crystal", d="edep_MeV first_time_ns")
        self.context = book("cylinder_step_context", i="run event", Q="source_step_entry callback_index passive_epoch")
        self.steps = book("detector_steps", i="run event track parent track_step pre_boundary post_boundary pre_status post_status track_status",
                          s="path", Q="source_step_entry",
                          d="charge_e edep_MeV pre_time_ns post_time_ns pre_x_mm pre_y_mm pre_z_mm post_x_mm post_y_mm post_z_mm")

        self.native_tracks = book("fluka_native_tracks", compiled=True, i="run event track parent particle birth_kind birth_process birth_time_available",
                                  d="birth_x_mm birth_y_mm birth_z_mm birth_time_ns")
        self.native_callbacks = book("fluka_native_callbacks", compiled=True, i="run event track parent kind icode region old_region new_region pre_time_status",
                                     Q="callback_index", d="native_energy_MeV native_weight callback_time_ns pre_time_ns pre_x_mm pre_y_mm pre_z_mm post_x_mm post_y_mm post_z_mm")


def dimensions(values, factor):
    result = tuple(value * factor for value in values)
    require(all(map(math.isfinite, result)), "Nonfinite converted observable")
    return result


def event_rows(iterator, ncase, name):
    """Consume at most one ordered group, leaving the next event untouched."""
    if iterator[0] is None:
        return ()
    key, values = iterator[0]
    require(key >= ncase, f"Duplicate/reordered/orphan {name} case {key}")
    if key != ncase:
        return ()
    return values


def continuous_start(track, pre, post, time, births, endpoints):
    """Infer only a track-local contiguous interval; status 0 means unknown.

    1 is an exact point callback, 2 a matching previous transport endpoint,
    and 3 a matching native birth. Unknown common-schema starts equal the
    callback time for compatibility, and are never asserted to be exact.
    """
    previous = endpoints.get(track)
    if pre != post and previous is not None and previous[0] == pre and previous[1] <= time:
        return previous[1], 2
    birth = births.get(track)
    if (previous is None and pre != post and birth is not None and birth[6] == 1
            and tuple(birth[7:10]) == pre and birth[10] <= time):
        return birth[10], 3
    return time, 0


def translate_events(native, tables, regions, scorer=LEGACY_SCORER):
    source_groups = groupby(rows(native, "Source", SOURCE), key=lambda row: row[0])
    is_v2 = scorer == SCORER
    step_groups = groupby(rows(native, "GraalCallbacks", CALLBACK_V2 if is_v2 else CALLBACK), key=lambda row: row[0])
    track_groups = groupby(rows(native, "GraalTracks", TRACKS), key=lambda row: row[0]) if is_v2 else iter(())
    tracks = [next(track_groups, None)]
    source, step = [next(source_groups, None)], [next(step_groups, None)]
    counts = dict(events=0, aborted=0, attempted_events=0, all_callbacks=0, detector_steps=0,
                  passive_callbacks=0, stored_detector_steps=0, cylinder_context_rows=0)
    if is_v2:
        counts.update(native_tracks=0, lifecycle_callbacks=0, interaction_callbacks=0,
                      continuous_start_known=0, continuous_start_unknown=0, native_callbacks=0)
    origins = set()
    for event, (ncase, origin, closed) in enumerate(rows(native, "GraalLedger", LEDGER)):
        require(ncase == event + 1 and origin >= 0 and origin not in origins, "Invalid event/origin identity")
        origins.add(origin)
        tables.origins.fill(0, event, ncase, origin)
        primaries = event_rows(source, ncase, "source")
        vertex = None
        for index, (_, code, kinetic, momentum, x, y, z, cx, cy, cz, weight) in enumerate(primaries):
            require(code in PDG and weight == 1. and kinetic >= 0 and momentum >= 0,
                    "Unsupported source particle or nonanalog source")
            require(math.isclose(cx*cx + cy*cy + cz*cz, 1., abs_tol=1e-10),
                    "Source direction must be normalized")
            xyz = dimensions((x, y, z), 10.)
            if vertex is None:
                vertex = xyz
                tables.vertices.fill(0, event, *vertex, 0)
            require(xyz == vertex, "Primary vertex differed inside one FLUKA event")
            p = dimensions((momentum * cx, momentum * cy, momentum * cz, kinetic), 1000.)
            tables.primaries.fill(0, event, 0, index, PDG[code], 1., weight, *xyz, 0., *p)
        require(vertex is not None, "Missing FLUKA source primaries")
        source[0] = next(source_groups, None)
        births, endpoints, observed_tracks = {}, {}, set()
        if is_v2:
            for birth in event_rows(tracks, ncase, "track"):
                _, track, parent, particle, birth_kind, process, available, bx, by, bz, bt = birth
                require(track > 0 and 0 <= parent != track and track not in births
                        and (parent == 0 or parent in births), "Invalid native track parent/identity")
                require(birth_kind in (1, 2, 3) and available in (0, 1)
                        and (parent == 0) == (birth_kind == 1) and process == -1,
                        "Invalid native birth availability/process")
                require(all(map(math.isfinite, (bx, by, bz, bt))) and bt >= 0
                        and (available == 1 or bt == 0), "Invalid native birth time")
                births[track] = birth
                tables.native_tracks.fill(0, event, track, parent, particle, birth_kind, process, available,
                                          *dimensions((bx, by, bz), 10.), bt*1e9)
                counts["native_tracks"] += 1
            require(len([b for b in births.values() if b[2] == 0]) == index + 1,
                    "Native primary genealogy count mismatch")
            tracks[0] = next(track_groups, None)
        bgo = {}
        track_steps = defaultdict(int)
        total = bgo_total = 0.
        callbacks = hits = bgo_steps = stored = 0
        callbacks_this_event = event_rows(step, ncase, "callback")
        for callback in callbacks_this_event:
            (_, kind, track, region, _, charge, deposit, x, y, z, xx, yy, zz, time) = callback[:14]
            require(kind in ((1, 2, 3, 4, 5) if is_v2 else (1, 2, 3)) and region > 0 and (kind != 3 or deposit == 0.),
                    "Invalid FLUKA callback code, region or crossing energy")
            if kind == 3:
                require((x, y, z) == (xx, yy, zz), "Crossing coordinates disagree")
            require(deposit >= 0 and time >= 0 and math.isfinite(charge), "Invalid callback observable")
            (energy, ns) = dimensions((deposit * 1000., time * 1e9), 1.)
            xyz = dimensions((x, y, z, xx, yy, zz), 10.)
            parent, pre_ns, timing_status = 0, ns, 0
            callback_index = counts["all_callbacks"]
            if is_v2:
                native_index = counts["native_callbacks"]
                counts["native_callbacks"] += 1
                icode, old_region, new_region, native_energy, weight = callback[14:]
                require(weight == 1., "Unsupported nonanalog native secondary weight")
                require(track in births, "Callback track absent from native genealogy")
                parent = births[track][2]
                require(icode >= 0 and old_region in regions and new_region in regions
                        and math.isfinite(native_energy) and native_energy >= 0,
                        "Invalid native callback provenance")
                require((kind != 3 or (region == new_region and old_region != new_region))
                        and (kind == 3 or old_region == new_region == region), "Invalid native boundary regions")
                require((kind not in (3, 4, 5) or deposit == 0.)
                        and (kind not in (3, 5) or native_energy == 0.)
                        and (kind not in (1, 2) or native_energy == deposit), "Invalid native lifecycle energy")
                point = (x, y, z)
                endpoint = (xx, yy, zz)
                if kind == 1:
                    start, timing_status = continuous_start(track, point, endpoint, time, births if track not in observed_tracks else {}, endpoints)
                    pre_ns = start*1e9
                    counts["continuous_start_known" if timing_status else "continuous_start_unknown"] += 1
                    endpoints[track] = (endpoint, time)
                else:
                    require(point == endpoint, "Native point callback coordinates disagree")
                    timing_status = 1
                    if kind == 3:
                        endpoints[track] = (endpoint, time)
                    elif kind == 4:
                        endpoints.pop(track, None)
                    elif endpoints.get(track) != (endpoint, time):
                        endpoints.pop(track, None)
                observed_tracks.add(track)
                tables.native_callbacks.fill(0, event, track, parent, kind, icode, region, old_region, new_region,
                                             timing_status, native_index, native_energy*1000., weight, ns, pre_ns, *xyz)
                if kind in (4, 5):
                    counts["lifecycle_callbacks" if kind == 4 else "interaction_callbacks"] += 1
                    continue
            counts["all_callbacks"] += 1
            total += energy
            require(region in regions, f"Unmapped native callback region: {region}")
            channel = regions[region]
            callbacks += 1
            if channel is None:
                counts["passive_callbacks"] += 1
                continue
            path, _, _, _, _, role, _, legacy, _, _ = channel
            hits += 1
            source_index = counts["detector_steps"]
            counts["detector_steps"] += 1
            if role == 1:
                bgo_steps += 1
                bgo_total += energy
                if energy > 0.:
                    earlier, first = bgo.get(legacy, (0., ns))
                    bgo[legacy] = (earlier + energy, min(first, ns))
                continue
            require(track > 0, "Absent FLUKA track number on retained detector callback")
            track_steps[track] += 1
            entrance = int(kind == 3)
            tables.steps.fill(0, event, track, parent, track_steps[track], entrance, 0, 1 if entrance else 0, 0, 0,
                              path, source_index, charge, energy, pre_ns, ns, *xyz)
            stored += 1
            if role in CENTRAL:
                tables.context.fill(0, event, source_index, callback_index, counts["passive_callbacks"])
                counts["cylinder_context_rows"] += 1
        if step[0] is not None and step[0][0] == ncase:
            step[0] = next(step_groups, None)
        require(math.isfinite(total), "Nonfinite event sum")
        for crystal, (value, first) in sorted(bgo.items()):
            tables.bgo.fill(0, event, crystal, value, first)
        tables.events.fill(0, event, int(not closed), callbacks, hits, total, bgo_total)
        tables.storage.fill(0, event, stored, bgo_steps)
        counts["attempted_events"] += 1
        counts["events"] += int(closed)
        counts["aborted"] += int(not closed)
        counts["stored_detector_steps"] += stored
    require(None is source[0] is step[0] is tracks[0], "Orphan FLUKA source/callback rows")
    require(counts["attempted_events"] > 0, "Empty event ledger")
    summary = list(rows(native, "RunSummary", {"TotEvents": "int32"}))
    require(summary == [(counts["attempted_events"],)], "FLUKA summary/attempted event count mismatch")
    return counts


def translate(dump, mapping, output, period, *, truth=None, vertex_reference=None):
    """Write a separate native TTree response file and atomically present it."""
    import ROOT

    dump, mapping, output = map(Path, (dump, mapping, output))
    require(not output.exists() and not output.is_symlink(), "Refusing to replace output")
    require(output.suffix == ".root" and output.name != "dump.root", "Expected new .root response filename")
    require((truth is None) == (vertex_reference is None), "Truth and vertex reference must be supplied together")
    inputs = {"dump": dump.resolve(strict=True), "region_map": mapping.resolve(strict=True)}
    if truth is not None:
        inputs.update(truth=Path(truth).resolve(strict=True),
                      vertex_reference=Path(vertex_reference).resolve(strict=True))
        with uproot.open(inputs["vertex_reference"]) as reference:
            reference_summary = json.loads(str(reference["summary"]))
            require(reference_summary.get("period") == period
                    and reference_summary.get("source_mode") == "root_replay"
                    and str(reference["input_source"]) == str(inputs["truth"]),
                    "Geant4 replay vertex reference period or truth disagrees")
    input_hashes = {f"{name}_sha256": sha256(path) for name, path in inputs.items()}
    regions, names = load_map(mapping)
    reference = load_profile('cylinders')
    gustep_sha256 = next(row['sha256'] for row in reference['reference_sources']
                        if row['path'].endswith('/'+GUSTEP))
    with TemporaryDirectory(prefix=f".{output.stem}.", dir=output.parent) as temp:
        partial = Path(temp) / (output.stem + ".partial.root")
        with uproot.open(dump) as native:
            require("RunSummary" in native and "GraalScoring" in native, "Missing native FLUKA completion/scoring metadata")
            scorer = str(native["GraalScoring"])
            require(scorer in (LEGACY_SCORER, SCORER), "Unsupported native FLUKA scoring metadata")
            native_schema = 2 if scorer == SCORER else 1
            require(("GraalTracks" in native) == (native_schema == 2), "Native FLUKA genealogy/schema mismatch")
            native_regions = list(rows(native, "GraalRegions", REGIONS))
            require(len(native_regions) == len(names) and dict(native_regions) == names,
                    "Native FLUKA and mapping region inventory disagree")
            with ROOT.TFile(str(partial), "CREATE", "", 505) as target:
                require(not target.IsZombie(), "Could not open partial response output")
                tables = ResponseTables(ROOT)
                for channel in regions.values():
                    if channel is not None:
                        tables.channels.fill(*channel)
                counts = translate_events(native, tables, regions, scorer)
                metadata = {
                    "summary": counts | {
                        "status": "diagnostic_transport_only" if counts["aborted"] == 0 else "diagnostic_transport_aborted",
                        "output_format": "ROOT_TTree", "hit_schema_version": 3, "storage_mode": "compact",
                        "hit_policy": "compact_response_inputs_v1", "cylinder_context_schema": 1,
                        "period": period, "transport_engine": "FLUKA", "physics_validation": False,
                        "source_mode": "fluka_correlated_replay", "fluka_scoring": scorer,
                    } | input_hashes,
                    "storage_metadata": {
                        "schema_version": 1, "mode": "compact", "bgo": "sum_per_crystal_float64",
                        "source_index": "original_sensitive_step", "response_scope": "current_response_no_step_quenching",
                    },
                    "cylinder_context_metadata": {
                        "schema_version": 1, "scope": "all_central_sensitive_steps", "source_tree": "detector_steps",
                        "source_entry_origin": 0, "callback_origin": 0, "passive_epoch_origin": "0_unknown",
                        "source_index": "original_sensitive_step", "counter_scope": "output_stream_across_tracks_events_runs",
                        "reset_rule": "every_callback_with_sensitivity_outside_1_to_14",
                        "legacy_source": GUSTEP, "legacy_source_sha256": gustep_sha256,
                        "physical_validation": False, "callback_origin_engine": "FLUKA",
                    },
                    "fluka_bridge_metadata": {
                        "schema_version": native_schema, "native_scoring_schema": scorer,
                        "configuration_bundle": reference['configuration_bundle'],
                        "configuration_sources": reference['sources'],
                        "inputs": {name: str(path) for name, path in inputs.items()},
                        "native_units": "cm, GeV, s",
                        "retained_time": "FLUKA callback particle age for both pre and post",
                        "track_parent": "unavailable; zero placeholder",
                        "channel_material": "reference geometry label; missing GEANT3 IDs written as -1",
                        "source_weights": "unit primaries checked; individual secondary weights unavailable",
                        "energy_accounting": "material deposit excludes escape and time kills",
                        "steps": "MGDRAW continuous and ENDRAW physical deposits plus BXDRAW region entries",
                        "passive_policy": "count explicitly mapped passive-region callbacks as reset epochs",
                        "status_policy": "unsupported step and track status values written as zero",
                        "vertices_xy_attempts": "unavailable; zero placeholder",
                    } | input_hashes,
                }
                if native_schema == 2:
                    metadata["fluka_bridge_metadata"].update(
                        track_parent="native_direct_parent",
                        source_weights="unit primaries and native WTRACK callbacks checked",
                        secondary_weights="native WTRACK retained; unit analog callbacks required",
                        birth_species="native for primary/EM; 0 unavailable for STUPRF",
                        retained_time="native callback age; finite-step pre time inferred only from matching track-local endpoint or birth",
                        timing_status={"0": "unknown_start_callback_time_compatibility", "1": "native_point",
                                       "2": "inferred_previous_endpoint", "3": "inferred_native_birth"},
                        birth_process="unavailable; -1 placeholder; birth_kind identifies source/stack hook",
                        native_status="callback kind and ICODE; no general Geant4 status equivalence",
                        native_tables="fluka_native_tracks,fluka_native_callbacks",
                        steps="material MGDRAW/ENDRAW and BXDRAW destination entries; lifecycle/interactions native-only",
                        passive_policy="only material/boundary response callbacks count as reset epochs")
                target.cd()
                for name, record in metadata.items():
                    require(ROOT.TObjString(json.dumps(record, sort_keys=True)).Write(name) > 0,
                            f"Could not persist {name}")
                require(target.Write() > 0 and not target.TestBit(ROOT.TFile.kWriteError),
                        "Could not persist response tables")
                expected_rows = {table.tree.GetName(): int(table.tree.GetEntries())
                                 for table in vars(tables).values()}
        # Finalize checkpoints only after the writer and its live TTrees close.
        # Readers require one complete object per name, not AutoSave headers.
        with ROOT.TFile(str(partial), "UPDATE") as finalized:
            require(not finalized.IsZombie(), "Could not reopen completed response output")
            finalized.Purge(1)
            require(not finalized.TestBit(ROOT.TFile.kWriteError), "Could not purge response checkpoints")
        require(all(sha256(path) == input_hashes[f"{name}_sha256"] for name, path in inputs.items()),
                "FLUKA inputs changed during conversion")
        with uproot.open(partial) as check:
            names = [key.rsplit(";", 1)[0] for key in check.keys(cycle=True)]
            require(len(names) == len(set(names)), "Duplicate response ROOT key/cycle")
            for name, expected in expected_rows.items():
                require(check[name].num_entries == expected, f"Persisted {name} row count mismatch")
        verify_sources(reference)
        os.link(partial, output)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("region_map", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--period", required=True)
    parser.add_argument("--truth", type=Path, help="truth ROOT replayed by the FLUKA source")
    parser.add_argument("--vertex-reference", type=Path, help="Geant4 transport ROOT for the replay vertices")
    args = parser.parse_args()
    print(json.dumps(translate(args.dump, args.region_map, args.output, args.period,
                               truth=args.truth, vertex_reference=args.vertex_reference), sort_keys=True))


if __name__ == "__main__":
    main()
