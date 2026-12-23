"""Diagnostic four-photon events with a single charged forward track, before PID cuts.

The detector matrix and event observables are kept separate. Neither mass windows
nor recoil alignment determine which technically usable events reach the archive.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import combinations
import json
from pathlib import Path

import awkward as ak
import numpy as np
import uproot

from graal_common.io.filesystem import atomic_output_directory, sha256_file
from graal_common.physics.channels import M_DEUTERON, M_ETA, M_PI0, M_PROTON
from scripts import pid_raw_controls as pid


FEATURES = (*pid.FEATURES["forward"], "rw_present", "Eshow", "Tshow")
BRANCHES = [*pid.BRANCHES, "Eshow", "Tshow"]
ROLES = ("training", "tuning", "calibration", "test")
ALIGNMENT = np.deg2rad(6.)


def flatten(arrays):
    a = pid.flatten(arrays)
    for name in ("Eshow", "Tshow"):
        if not np.array_equal(ak.to_numpy(ak.num(arrays[name])), a["Nshow"]):
            raise ValueError(f"wrong length {name}")
        values = ak.to_numpy(ak.flatten(arrays[name]))
        if values.shape != (a["Nshow"].sum(),) or values.dtype.kind != "f":
            raise ValueError(f"bad branch {name}")
        a[name] = values
    return a


def forward_matrix(a, forward, rows):
    """Keep the original seven columns, followed by the associated RW readout."""
    events = forward["e"][rows]
    track, good = pid.lookup(a["N_traf"], events, a["Index_trf"][rows])
    code = forward["code"][rows]
    if not good.all() or not np.array_equal(a["Iass_trf"][track], code):
        raise ValueError("invalid forward association")
    ref = a["Ind_traf"][track, 2]
    shower, present = pid.lookup(a["Nshow"], events, ref)
    if (not np.array_equal(present, code == 7) or np.any(code[~present] != 6)
            or np.any(ref[~present] != 0)):
        raise ValueError("invalid RW association")
    x = np.zeros((len(rows), len(FEATURES)), np.float32)
    for col, name in enumerate(pid.FEATURES["forward"]):
        x[:, col] = forward[name][rows]
    x[:, 7] = present
    x[present, 8] = a["Eshow"][shower]
    x[present, 9] = a["Tshow"][shower]
    return x


def photon_pairs(photons):
    """Any disjoint pi0-eta pairing, plus the nearest pi0's complementary mass."""
    masses = []
    for i, j in combinations(range(4), 2):
        a, b = photons[:, i], photons[:, j]
        m2 = 2 * (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) - (a * b).sum(axis=1))
        masses.append(np.sqrt(np.maximum(0., m2)))
    masses = np.column_stack(masses)
    # Pairs 01, 02, 03, 12, 13, 23 have complements in reverse order.
    dist = np.abs(masses - M_PI0)
    pi0 = dist < .020
    eta_pi0 = np.any(pi0 & (np.abs(masses[:, ::-1] - M_ETA) < .050), axis=1)
    nearest = np.argmin(dist, axis=1)
    row = np.arange(len(photons))
    other = np.where(pi0[row, nearest], masses[row, 5 - nearest], np.nan)
    return eta_pi0, other


def observables(eg, photons, direction):
    pair = photons.sum(axis=1)
    recoil = -pair
    recoil[:, 2] += eg
    q = np.linalg.norm(recoil, axis=1)
    dot = (recoil * direction).sum(axis=1)
    cosine = np.divide(dot, q, out=np.full_like(q, np.nan), where=q > 0)
    angle = np.arccos(np.clip(cosine, -1., 1.))
    # Respect the strict dot-product gate even at a rounded 6 degree boundary.
    aligned = dot > q * np.cos(ALIGNMENT)
    angle[~aligned & (angle < ALIGNMENT)] = ALIGNMENT
    angle[aligned & (angle >= ALIGNMENT)] = np.nextafter(ALIGNMENT, 0.)
    delta = eg - np.linalg.norm(photons, axis=2).sum(axis=1)
    rp = delta + M_PROTON - np.hypot(q, M_PROTON)
    rd = delta + M_DEUTERON - np.hypot(q, M_DEUTERON)
    eta_pi0, other = photon_pairs(photons)
    return dict(eg=eg, y=np.linalg.norm(pair, axis=1), q=q, angle=angle, rp=rp, rd=rd,
                eta_pi0=eta_pi0, other=other)


def chunk(a, record, first, counts):
    run = record["run"]
    if not np.all(a["Idrun"] == run):
        raise ValueError("embedded run mismatch")
    c, f = pid.tracks(a)
    n = len(a["Idrun"])

    def count(track, mask):
        return np.bincount(track["e"][mask], minlength=n)

    gamma = c["code"] == 11
    use = (a["Idevt"] >= 0) & (a["Ncstrip"] == 1) & (count(c, c["charged"]) == 0)
    use &= (a["Nparf"] == 1) & (count(f, f["charged"]) == 1) & (count(c, gamma) == 4)
    g = pid.ordered(c["e"], gamma & use[c["e"]]).reshape(-1, 4)
    ch = pid.ordered(f["e"], use[f["e"]])
    idx = f["e"][ch]
    if not np.all(c["e"][g] == idx[:, None]):
        raise ValueError("photon and recoil events differ")
    eg = a["Eg_tag_strip"][pid.offsets(a["Ncstrip"])[idx]].astype(float)
    ca, fa = pid.angles(c)[g], pid.angles(f)[ch]
    angles = np.concatenate((ca, fa[:, None, :]), axis=1)
    energy = c["energy"][g].astype(float)
    values = np.column_stack((eg, f["tof"][ch], f["dedx"][ch], energy))
    valid = (c["valid"][g].all(axis=1) & f["valid"][ch] & np.isfinite(angles).all(axis=(1, 2))
             & ((angles[:, :, 0] > 0) & (angles[:, :, 0] < np.pi)
                & (angles[:, :, 1] >= 0) & (angles[:, :, 1] <= 2 * np.pi)).all(axis=1)
             & np.isfinite(values).all(axis=1) & (values > 0).all(axis=1))
    counts["topology"] += len(ch)
    counts["invalid"] += int((~valid).sum())
    ch, idx, eg, ca, fa, energy = [v[valid] for v in (ch, idx, eg, ca, fa, energy)]
    x = forward_matrix(a, f, ch)
    finite = np.isfinite(x).all(axis=1)
    counts["nonfinite_x"] += int((~finite).sum())
    photons = pid.q._units_from_radians(ca) * energy[:, :, None]
    obs = observables(eg, photons, pid.q._units_from_radians(fa))
    primary = (obs["angle"] < ALIGNMENT) & obs["eta_pi0"]
    counts["primary"] += int(primary.sum())
    counts["nonfinite_x_primary"] += int((primary & ~finite).sum())
    counts["undefined_angle"] += int((obs["q"] == 0).sum())
    ref = pid.reference_masks(record["period"], "forward", run, f["code"][ch],
                              dedx=f["dedx"][ch], tof=f["tof"][ch])
    data = dict(entry=idx + first, slot=f["slot"][ch], X=x, theta=fa[:, 0], **obs,
                **{k: ref[k] for k in ("proton", "pion", "deuteron", "unknown")})
    return {k: v[finite] for k, v in data.items()}


def validate(records, role):
    """Reject mixed roles and unknown or excluded acquisitions before reading data."""
    if role not in ROLES or not isinstance(records, list) or not records:
        raise ValueError("expected a nonempty manifest for one role")
    catalog = list(csv.DictReader((pid.SUPPORT / "run_manifest.csv").read_text().splitlines()))
    excluded = json.loads((pid.SUPPORT / "run_quality_exclusions.json").read_text())["excluded_runs"]
    blocked = {item["run"] for item in excluded}
    seen = set()
    for record in records:
        run = record["run"]
        if (type(run) is not int or run <= 0 or run in blocked or run in seen
                or record["role"] != role or record["target"] not in ("P", "D")
                or record["period"] == "2005_d1"):
            raise ValueError(f"excluded, duplicate or wrong role for run {run}")
        path = f'{record["period"]}/run{run}.root'
        hits = [v for v in catalog if v["source_file"] == path and v["source_period"] == record["period"]
                and int(v["run_number"]) == run and v["target"] == record["target"]]
        if len(hits) != 1:
            raise ValueError(f"acquisition mismatch for run {run}")
        seen.add(run)


def extract(job):
    record, raw, stage = job
    run = record["run"]
    source = raw / record["period"] / f"run{run}.root"
    digest = sha256_file(source)
    if record.get("source_sha256", digest) != digest:
        raise ValueError(f"wrong input digest {source}")
    parts, first, counts = [], 0, Counter()
    with uproot.open(source) as handle:
        tree = handle["h70"]
        for arrays in tree.iterate(BRANCHES, step_size=50000, library="ak", how=dict):
            a = flatten(arrays)
            parts.append(chunk(a, record, first, counts))
            first += len(a["Idrun"])
        if first != tree.num_entries or not first:
            raise ValueError(f"empty or partial run {run}")
    if sha256_file(source) != digest:
        raise ValueError(f"changed input {source}")
    data = {k: np.concatenate([part[k] for part in parts]) for k in parts[0]}
    n = len(data["entry"])
    if (np.any(np.diff(data["entry"]) <= 0) or not np.isfinite(data["X"]).all()
            or data["X"].shape != (n, len(FEATURES)) or any(len(v) != n for v in data.values())
            or n + counts["invalid"] + counts["nonfinite_x"] != counts["topology"]):
        raise ValueError(f"bad candidate data {run}")
    path = stage / f"{run}.npz"
    with path.open("xb") as file:
        np.savez_compressed(file, **data)
    return dict(run=run, period=record["period"], role=record["role"], target=record["target"],
                entries=first, count=n, source_sha256=digest, sha256=sha256_file(path), **counts)


def run(manifest, role, raw, output, workers):
    records = json.loads(manifest.read_text())
    validate(records, role)
    if workers < 1:
        raise ValueError("positive worker count required")
    receipt = output / f"{role}.jsonl"
    if receipt.exists():
        raise FileExistsError(receipt)
    with atomic_output_directory(output / role, overwrite=False) as stage:
        jobs = [(r, raw, stage) for r in records]
        with ProcessPoolExecutor(max_workers=min(len(jobs), workers)) as pool:
            results = list(pool.map(extract, jobs))
        if len({r["source_sha256"] for r in results}) != len(records):
            raise ValueError("duplicate source")
    with receipt.open("x") as stream:
        for result in results:
            stream.write(json.dumps(result, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--role", choices=ROLES, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, required=True)
    args = parser.parse_args()
    run(args.manifest, args.role, args.raw, args.output, args.workers)
