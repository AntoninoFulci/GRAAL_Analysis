"""Audit single-primary Geant4 probes before trigger and h70 selection.

The generated particle is known. A sensor crossed by its primary track can
also record secondaries. Count unique channel coincidences, ambiguous probes
and misses separately. Never assign a species from a secondary deposit, a
reconstructed angle, a PID contour or the reaction channel.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

import awkward as ak
import numpy as np
import uproot

from mc_simulation.geant4 import h70


SPECIES = {2212: "proton", 211: "pion", -211: "pion", 2112: "neutron",
           1000010020: "deuteron", 22: "photon"}


def _index(rows, *columns):
    result = {}
    for row in rows:
        key = tuple(row[name] for name in columns)
        if key in result:
            raise ValueError(f"Duplicate {columns} identity {key}")
        result[key] = row
    return result


def _table(root, name, *columns):
    return _index(ak.to_list(root[name].arrays()), "run", "event", *columns)


def _groups(root, name):
    groups = defaultdict(list)
    for row in ak.to_list(root[name].arrays()):
        groups[row["run"], row["event"], row["cluster_index"]].append(row)
    return groups


def _primary_track(primary, mapping, truth, setting):
    if (mapping["status"] != "mapped" or mapping["track"] <= 0
            or any(primary[name] != mapping[name] for name in ("vertex", "particle"))
            or truth["status"] != "complete"
            or truth["mapped_primary_count"] != 1 or truth["primary_count"] != 1):
        raise ValueError("Incomplete primary identity")
    momentum = np.array([primary[f"p{k}_MeV"] for k in "xyz"])
    magnitude = np.linalg.norm(momentum)
    # Geant4 GPS rounds the configured kinetic energy to six significant digits.
    if (not np.isfinite(magnitude) or magnitude == 0
            or any(primary[f"{axis}_mm"] != 0 for axis in "xyz")
            or primary["pdg"] not in SPECIES or primary["pdg"] != setting["pdg"]
            or not math.isclose(primary["kinetic_MeV"], setting["energy_MeV"], rel_tol=5e-6)
            or not np.allclose(momentum / magnitude, setting["direction"], rtol=0, atol=1e-10)):
        raise ValueError("Generated particle disagrees with probe settings")
    return mapping["track"]


def _entries(root, settings):
    events = _table(root, "events")
    primaries = _table(root, "primaries")
    mapped = _table(root, "truth_primary_tracks")
    truth = _table(root, "truth_events")
    conditions = settings["conditions"]
    expected = {(i, j) for i in range(len(conditions)) for j in range(settings.get("repeats", 1))}
    if not expected or any(rows.keys() != expected for rows in (events, primaries, mapped, truth)):
        raise ValueError("Inconsistent single-primary event ledgers")
    if any(row["aborted"] for row in events.values()):
        raise ValueError("Aborted probe")
    tracks = {key: _primary_track(row, mapped[key], truth[key], conditions[key[0]])
              for key, row in primaries.items()}
    channels = _index(ak.to_list(root["channels"].arrays()), "path")
    crossed = defaultdict(set)
    fields = "run event track parent pdg pre_boundary path".split()
    for chunk in root["detector_steps"].iterate(fields, step_size=100_000, library="np"):
        mask = (chunk["parent"] == 0) & (chunk["pre_boundary"] == 1)
        for i in np.flatnonzero(mask):
            key = int(chunk["run"][i]), int(chunk["event"][i])
            if chunk["track"][i] != tracks[key] or chunk["pdg"][i] != primaries[key]["pdg"]:
                raise ValueError("Primary boundary crossing disagrees with transport")
            sensor = channels[(chunk["path"][i],)]
            crossed[key].add((sensor["detector"], sensor["legacy_channel"]))
    return tracks, crossed


def _central(root):
    events = _table(root, "central_events")
    clusters = _table(root, "central_bgo_clusters", "kind", "object_index")
    members = _groups(root, "central_ca_members")
    barrel = _table(root, "central_barrel", "object_index")
    for (run, event, slot), row in _table(root, "central_associations", "association_index").items():
        sensors = set()
        features = {}
        if row["bgo"]:
            good = events[run, event]["good_bgo"]
            sp = row["bgo"] > good
            cluster = clusters[run, event, int(sp), row["bgo"] - 1 - (good if sp else 0)]
            crystals = members[run, event, cluster["source_cluster"] - 1]
            sensors.update(("bgo", c["channel"]) for c in crystals)
            if not sensors or len(sensors) != cluster["multiplicity"]:
                raise ValueError("Incomplete BGO membership")
            features.update(energy=row["bgo_energy_GeV"], Eclus=cluster["raw_energy_GeV"],
                            Mclus=cluster["multiplicity"], Emax=cluster["maximum_energy_GeV"])
            for index, flag in ((1, "old_shape_available"), (2, "new_shape_available")):
                for axis in "xy":
                    field = f"s{axis}{index}"
                    features[field.capitalize()] = cluster[field] if cluster[flag] else None
        if row["barrel"]:
            bar = barrel[run, event, row["barrel"] - 1]
            if row["barrel_channel"] != bar["channel"]:
                raise ValueError("Inconsistent barrel identity")
            sensors.add(("barrel", bar["channel"]))
            features.update(dedx=row["dedx_MeV"], tof=row["barrel_time_ns"], Ebar=bar["energy_MeV"])
        yield (run, event), slot, row["type"], sensors, features


def _forward(root):
    matches = _table(root, "forward_matches", "match_index")
    walls = _table(root, "wall_clusters", "cluster_index")
    members = _groups(root, "wall_cluster_members")
    shower = _groups(root, "shower_cluster_links")
    digits = _table(root, "forward_digits", "detector", "digit_index")
    for (run, event, slot), row in _table(root, "forward_particles", "particle_index").items():
        match = matches[run, event, row["source_match_index"] - 1]
        sensors = set()
        features = dict(dedx=row["de_MeV"], tof=row["tof_ns"])
        if match["wall"]:
            key = run, event, match["wall"] - 1
            wall = walls[key]
            # Iass_track == 10 denotes W1 alone. Mirror the measured PID export.
            missing = wall["association"] == 10
            features.update(wall_t1=wall["tof1_ns"], wall_a1=wall["de1_MeV"],
                            wall_t2=0.0 if missing else wall["tof2_ns"],
                            wall_a2=0.0 if missing else wall["de2_MeV"], wall_missing=missing)
            for member in members[key]:
                axis = member["orientation"]
                digit = digits[run, event, axis, member["digit_index"]]
                if axis not in (0, 1) or digit["channel"] != member["channel"]:
                    raise ValueError("Inconsistent wall membership")
                sensors.add(("tof_h" if axis == 0 else "tof_v", member["channel"]))
        if match["shower"]:
            for member in shower[run, event, match["shower"] - 1]:
                digit = digits[run, event, 2, member["digit_index"]]
                sensors.add(("shower", digit["channel"]))
        yield (run, event), slot, match["mask"], sensors, features


def _outcome(available, candidates):
    if not available:
        return "unavailable"
    if not candidates:
        return "no_candidate"
    count = sum(bool(c["crossed_sensors"]) for c in candidates)
    if count > 1:
        return "ambiguous"
    return "single_overlap" if count else "no_overlap"


def audit(directory):
    """Audit the original immutable native products against their producer receipts."""
    directory = Path(directory).resolve(strict=True)
    receipt = json.loads((directory / "receipt.json").read_text())
    watched = {}
    config = h70._watch(directory / "settings.json", receipt["settings_sha256"], watched)
    settings = json.loads(config.read_text())
    h70._watch(directory / "gps.mac", settings["macro_sha256"], watched)

    def product(name):
        return h70._watch(directory / name, receipt["files"][name], watched)

    transport = product("events/transport.root")
    central = product("central/central/central.root")
    forward = product("forward/forward/forward.root")
    with uproot.open(transport) as root:
        tracks, crossed = _entries(root, settings)
        source = root["events"].arrays(["run", "event"], library="np")
    if len(tracks) != receipt["events"]:
        raise ValueError("Transport count differs from receipt")
    # Reuse the h70 bridge checks without fabricating a tagged beam or a trigger.
    available = {"central": h70._central(central, transport, source, watched, "1998_uv", 1321)[0],
                 "forward": h70._forward(forward, transport, source, watched, 1321)[0]}
    candidates = defaultdict(list)
    for sector, path, reader in (("central", central, _central), ("forward", forward, _forward)):
        with uproot.open(path) as root:
            for key, slot, code, sensors, features in reader(root):
                overlap = sorted(crossed[key] & sensors)
                candidates[key, sector].append(dict(slot=slot, code=code, features=features,
                                                    crossed_sensors=overlap))
    summary = defaultdict(Counter)
    rows = []
    for i, key in enumerate(tracks):
        condition = settings["conditions"][key[0]]
        sector = condition["sector"]
        slots = candidates[key, sector]
        outcome = _outcome(available[sector][i], slots)
        summary[f"{sector}/{condition['pdg']}"][outcome] += 1
        rows.append(dict(run=key[0], event=key[1], primary_track=tracks[key], condition=condition,
                         outcome=outcome, candidates=slots))
    if any(h70.sha256(path) != expected for path, expected in watched.items()):
        raise ValueError("Native inputs changed while reading")
    return dict(transport_sha256=watched[transport], settings_sha256=watched[config],
                central_sha256=watched[central], forward_sha256=watched[forward],
                physical_validation=False, interpretation="Primary sensor overlap only, no PID labels",
                counts=dict(summary), probes=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    json.dump(audit(parser.parse_args().directory), sys.stdout, allow_nan=False)
