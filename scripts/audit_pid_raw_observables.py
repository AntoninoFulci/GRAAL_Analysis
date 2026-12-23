#!/usr/bin/env python3
"""Inventory h70 responses before PID in the frozen 1998 UV development windows.

Counts are by native detector code. A technically valid association does not
establish species identity, physical uniqueness or signal calibration.
"""
from __future__ import annotations

import argparse
from array import array
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory
from scripts import qualify_pid_labels as owner

q = owner.q
SPLIT = owner.REPO / "config/support/pid_label_split_20261113.json"

# Identity and reference validation belongs to pid_label_qualification.
# Additional scalar arrays may be absent, malformed or contain sentinel values.
SIGNALS = {
    "Nass_3": ("Eclusc_track", "Dedx_track", "T_bar_track", "Ind_bar_track",
               "Thet_centr_track", "Phi_centr_track"),
    "Nbclus": ("Mclus", "Eclus", "Eclusc", "Emax", "Sx1", "Sy1", "Sx2", "Sy2",
               "Ind_bgo", "Ifl"),
    "Nbar": ("Ebar", "Timbar", "Ind_bar"),
    "Nb_traces_cyl": ("Dphi_trace_cyl", "Dz_trace_int", "Dz_trace_ext", "Z_trace_cyl"),
    "Nparf": ("De_trf", "Tof_trf", "Info_wal", "Theta_trf", "Phi_trf"),
    "Nppln2": ("X_pc", "Y_pc", "U_pc", "V_pc"),
    "M_wal": ("Iass_track",),
    "Nshow": ("Eshow", "Tshow", "Xshow", "Yshow", "Tetshow", "Phishow", "Tshpc", "Pshpc"),
}
FIELDS = tuple(dict.fromkeys((*q.IDENTITY_FIELDS, *(k for keys in SIGNALS.values() for k in keys))))


def _column_issues(row):
    for count, names in SIGNALS.items():
        for name in names:
            column = row.get(name)
            if not isinstance(column, list) or len(column) != row.get(count):
                yield name


def _signals(row, audit, invalid):
    """Only call after technical checks, including positive component bounds."""
    values = {}

    def collect(count, index):
        for name in SIGNALS[count]:
            if name not in invalid:
                values[name] = row[name][index]

    refs = audit.raw_refs
    if audit.key.detector == "central":
        collect("Nass_3", audit.key.original_slot)
        if 0 < refs["bgo"] <= row["Nbclus"]:
            collect("Nbclus", refs["bgo"] - 1)
        if refs["barrel"]:
            collect("Nbar", refs["barrel"] - 1)
        if refs["cylinder"]:
            collect("Nb_traces_cyl", refs["cylinder"] - 1)
    else:
        collect("Nparf", audit.key.original_slot)
        if refs["pc"]:
            collect("Nppln2", refs["pc"] - 1)
        if refs["ow"]:
            collect("M_wal", refs["ow"] - 1)
            # Keep original Fortran numbering. In double hits the two
            # time/amplitude pairs need not represent independent planes.
            for i, value in enumerate(row["Wal_par"][refs["ow"] - 1], 1):
                values[f"Wal_par_{i}"] = value
        if refs["rw"]:
            collect("Nshow", refs["rw"] - 1)
    return values


def _summary(samples, total):
    values = np.asarray(samples)
    finite = values[np.isfinite(values)]
    stats = dict(missing=total - len(values), nonfinite=len(values) - len(finite),
                 finite=len(finite), zero=int((finite == 0).sum()), negative=int((finite < 0).sum()))
    if finite.size:
        quantiles = np.percentile(finite, [0, 1, 5, 50, 95, 99, 100])
        stats.update(zip(("min", "p01", "p05", "median", "p95", "p99", "max"), quantiles.tolist()))
        distinct, counts = np.unique(finite, return_counts=True)
        stats.update(mode=float(distinct[counts.argmax()]), mode_count=int(counts.max()))
    return stats


def inventory(source, chunks):
    """Summarize every slot. Only join validated candidates to component rows."""
    groups = {}
    samples = defaultdict(lambda: defaultdict(lambda: array("d")))
    column_issues = Counter()
    event_issues = Counter()
    events = 0
    for begin, rows in chunks:
        for entry, row in enumerate(rows, begin):
            events += 1
            audits = q.audit_event(row, source, entry)
            if not audits:
                event_issues.update(q.event_issues(row, source, entry))
            invalid = set(_column_issues(row))
            column_issues.update(invalid)
            for audit in audits:
                central = audit.key.detector == "central"
                code = (q._at(row, "Itipo_track", audit.key.original_slot)
                        if central else q._association(row, audit))
                key = f"{audit.key.detector}/{code if q.integer(code) else 'unknown'}"
                group = groups.setdefault(key, dict(slots=0, joined=0, issues=Counter(),
                                                    checks=Counter()))
                group["slots"] += 1
                if not audit.technical_valid:
                    group["issues"].update(audit.issues)
                    continue
                refs = audit.raw_refs
                if central and refs["bgo"] > row["Nbclus"]:
                    # SP clusters carry a separate schema and no Emax or shape moments.
                    group["issues"]["sp_cluster"] += 1
                    continue
                if not central:
                    # ana_wal.F uses a three-bit PC, OW, RW association code.
                    mask = sum(bit for name, bit in (("pc", 4), ("ow", 2), ("rw", 1)) if refs[name])
                    if code != mask or not mask:
                        group["issues"]["component_mask_mismatch"] += 1
                        continue
                group["joined"] += 1
                values = _signals(row, audit, invalid)
                for name, value in values.items():
                    if not isinstance(value, (int, float)) or isinstance(value, bool):
                        group["issues"][f"nonnumeric:{name}"] += 1
                    else:
                        samples[key][name].append(value)
                for left, right in (("Eclusc_track", "Eclusc"), ("T_bar_track", "Timbar"),
                                    ("Wal_par_3", "Wal_par_7"), ("Wal_par_4", "Wal_par_8")):
                    if q._finite(values.get(left)) and q._finite(values.get(right)):
                        group["checks"][f"{left}_vs_{right}"] += 1
                        group["checks"][f"{left}_equals_{right}"] += int(values[left] == values[right])
                if refs.get("ow"):
                    # wall_clus.F defines code 10 as W1 only. Its absent W2
                    # time and amplitude can both decode to a positive number.
                    status = values.get("Iass_track")
                    checks = group["checks"]
                    checks["ow_w1_w2"] += int(status == 0)
                    checks["ow_reabsorbed_w1"] += int(status == -2)
                    checks["ow_w1_only"] += int(status == 10)
                    checks["ow_w1_only_equal_positive_w2"] += int(
                        status == 10 and values["Wal_par_5"] == values["Wal_par_6"] > 0)

    for key, group in groups.items():
        group["signals"] = {name: _summary(series, group["joined"])
                            for name, series in samples[key].items()}
    return dict(events=events, groups=groups, missing_or_malformed_column_events=column_issues,
                empty_event_issues=event_issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    sources = owner.authorize_inputs(owner.load_split(SPLIT), args.inputs)
    report = dict(schema=1, split=SPLIT.name, files=[],
                  scope="All original slots before PID. Signal summaries use technically joined "
                        "slots only and preserve raw sentinel values. No species labels.")
    with atomic_output_directory(args.output_dir, overwrite=False) as staging:
        for source in sources:
            run = str(source.run)
            provenance = dict(run=source.run, role=source.role, sha256=source.sha256)
            chunks = owner._read_chunks(source, q.PILOT_WINDOWS[run],
                                        expected_entries=q.KNOWN_ENTRY_COUNTS[run],
                                        requested_fields=FIELDS, provenance=provenance)
            report["files"].append(dict(provenance=provenance, **inventory(source, chunks)))
        owner.assert_inputs_unchanged(sources)
        (staging / "observables.json").write_text(
            json.dumps(report, allow_nan=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
