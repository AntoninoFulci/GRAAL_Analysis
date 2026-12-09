#!/usr/bin/env python3
"""Inspect bounded raw-track samples without assigning a physics interpretation."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import awkward as ak
import uproot

FIELDS = ("Nass_3", "Itipo_track", "Nparf", "Nparf_strange", "N_traf",
          "Index_trf", "Iass_trf")


# Raw Candidate mapping and units are declared in 01_pre_analysis/PidBoundary.h.
PID_SIGNALS = {
    "central": {"energy": ("Eclusc_track", "GeV"), "dedx": ("Dedx_track", "MeV"),
                "tof": ("T_bar_track", "ns"), "theta": ("Thet_centr_track", "deg"),
                "phi": ("Phi_centr_track", "deg")},
    "forward": {"dedx": ("De_trf", "MeV"), "tof": ("Tof_trf", "ns"),
                "theta": ("Theta_trf", "deg"), "phi": ("Phi_trf", "deg")},
}


def pid_inventory(tree, entries):
    """Aggregate raw slots, including neutral/excluded slots, without applying PID."""
    names = {"Idrun", "Nass_3", "Nparf", "N_traf", "Itipo_track", "Index_trf", "Iass_trf"}
    names.update(branch for signals in PID_SIGNALS.values() for branch, _ in signals.values())
    present = sorted(names.intersection(tree.keys()))
    stop = min(entries, tree.num_entries)
    data = ak.to_list(tree.arrays(present, entry_stop=stop, library="ak"))
    result = {"entry_start": 0, "entry_stop": stop, "scope": "raw_detector_slots_before_pid",
              "missing_branches": sorted(names - set(present)),
              "schema": {name: tree[name].typename for name in present}, "runs": {}}
    runs = Counter()
    for detector, signals in PID_SIGNALS.items():
        count_name, capacity = ("Nass_3", 291) if detector == "central" else ("Nparf", 90)
        info = {"signals": {}, "type_or_association": {}, "by_run": {},
                "invalid_counts": 0, "invalid_associations": 0,
                "count_length_mismatches": {}}
        result[detector] = info
        for feature, (branch, unit) in signals.items():
            info["signals"][feature] = {"branch": branch, "unit": unit, "present": branch in present,
                "finite": 0, "nonfinite": 0, "zero": 0, "count_length_mismatches": 0,
                "incompatible_values": 0}
        labels = Counter()
        by_run = {}
        for row in data:
            run = str(row.get("Idrun", "absent"))
            if detector == "central":
                runs[run] += 1
            count = row.get(count_name)
            valid_count = isinstance(count, int) and 0 <= count <= capacity
            info["invalid_counts"] += int(not valid_count)
            limit = count if valid_count else 0
            # Every array is bounded independently, so mismatches cannot cause lookup overreads.
            for name in (["Itipo_track"] if detector == "central" else ["Index_trf", "Iass_trf"]):
                if name in row:
                    expected = row.get("N_traf") if name == "Iass_trf" else count
                    mismatch = not isinstance(row[name], list) or len(row[name]) != expected
                    info["count_length_mismatches"][name] = info["count_length_mismatches"].get(name, 0) + int(mismatch)
            for feature, (branch, _) in signals.items():
                stats = info["signals"][feature]
                if branch not in row:
                    continue
                values = row[branch]
                stats["count_length_mismatches"] += int(not isinstance(values, list) or len(values) != count)
                if not isinstance(values, list):
                    stats["incompatible_values"] += 1
                    continue
                for value in values[:limit]:
                    if not isinstance(value, (int, float)):
                        stats["incompatible_values"] += 1
                    elif math.isfinite(value):
                        stats["finite"] += 1
                        stats["zero"] += int(value == 0)
                    else:
                        stats["nonfinite"] += 1
            values = row.get("Itipo_track" if detector == "central" else "Index_trf", [])
            if not isinstance(values, list):
                values = []
            for value in values[:limit]:
                if detector == "forward":
                    associations = row.get("Iass_trf", [])
                    n_assoc = row.get("N_traf")
                    # Match LegacyAssociationIndex, including its preserved zero lookup.
                    index = max(0, value - 1) if isinstance(value, int) and value >= 0 else -1
                    if (not isinstance(n_assoc, int) or not 0 <= n_assoc <= 90 or
                            not isinstance(associations, list) or not 0 <= index < min(n_assoc, len(associations))):
                        info["invalid_associations"] += 1
                        continue
                    value = associations[index]
                labels[str(value)] += 1
                by_run.setdefault(run, Counter())[str(value)] += 1
        info["type_or_association"] = dict(sorted(labels.items()))
        info["by_run"] = {run: dict(sorted(values.items())) for run, values in sorted(by_run.items())}
    result["runs"] = dict(sorted(runs.items()))
    return result


def audit(path: Path, entries: int = 10000, *, sha256: bool = False, pid_signals: bool = False) -> dict:
    if entries < 1:
        raise ValueError("entries must be positive")
    path = Path(path).resolve()
    stat = path.stat()
    result = {"path": str(path), "size_bytes": stat.st_size,
              "mtime_ns": stat.st_mtime_ns, "trees": {}}
    if sha256:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        result["sha256"] = digest.hexdigest()
    with uproot.open(path) as f:
        result["root_uuid"] = str(f.file.uuid)
        for name in ("h70", "h80", "h85", "reco"):
            if name not in f:
                continue
            tree = f[name]
            present = [n for n in FIELDS if n in tree]
            info = {"entries": tree.num_entries, "schema": {},
                    "missing": sorted(set(FIELDS) - set(present))}
            result["trees"][name] = info
            for n in present:
                branch = tree[n]
                leaves = []
                for leaf in branch.member("fLeaves"):
                    count = leaf.member("fLeafCount")
                    leaves.append({"name": leaf.member("fName"),
                                   "count_leaf": count.member("fName") if count else None,
                                   "static_length": leaf.member("fLen")})
                info["schema"][n] = {"typename": branch.typename, "leaves": leaves}
            if pid_signals and name == "h70":
                info["pid_signals"] = pid_inventory(tree, entries)
            if not present:
                continue
            stop = min(entries, tree.num_entries)
            data = tree.arrays(present, entry_stop=stop, library="ak")
            info["sample"] = {"entry_start": 0, "entry_stop": stop, "values": {}}
            for n in present:
                counts = Counter(ak.to_list(ak.flatten(data[n], axis=None)))
                info["sample"]["values"][n] = {str(k): v for k, v in sorted(counts.items())}
            if set(FIELDS) <= set(present):
                info["sample"].update(
                    nonzero_strange_events=int(ak.sum(data.Nparf_strange != 0)),
                    zero_forward_indices=int(ak.sum(data.Index_trf == 0)),
                    out_of_bounds_nonzero_indices=int(ak.sum((data.Index_trf != 0) & (data.Index_trf > data.N_traf))),
                    count_length_mismatches={
                        branch: int(ak.sum(ak.num(data[branch]) != data[count]))
                        for count, branch in (("Nass_3", "Itipo_track"), ("Nparf", "Index_trf"), ("N_traf", "Iass_trf"))
                    },
                    capacity_violations={
                        count: int(ak.sum((data[count] < 0) | (data[count] > limit)))
                        for count, limit in (("Nass_3", 291), ("Nparf", 90), ("N_traf", 90))
                    },
                )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--entries", type=int, default=10000)
    parser.add_argument("--pid-signals", action="store_true", help="aggregate bounded h70 Candidate raw signals")
    parser.add_argument("--sha256", action="store_true", help="hash whole inputs (expensive for campaign files)")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    payload = {"schema": 1, "command": sys.argv, "cut": "disabled_pending_definition",
               "versions": {"python": sys.version, "uproot": uproot.__version__, "awkward": ak.__version__},
               "files": [audit(p, args.entries, sha256=args.sha256, pid_signals=args.pid_signals) for p in args.inputs]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(payload, stream, indent=2)
        stream.write("\n")
    print(args.output)


if __name__ == "__main__":
    main()
