"""Export the exact replay primaries and recorded period vertices to FLUKA."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import uproot


def _sha256(path, *, md5=None):
    """Compute both truth identities from the same blocks when replay requires MD5."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
            if md5 is not None:
                md5.update(block)
    return digest.hexdigest()


def export(truth_path, transport_path, output, channel):
    primary_count = {"eta_pi0": 5, "3pi0": 7}[channel]
    truth_md5 = hashlib.md5()
    truth_sha256 = _sha256(truth_path, md5=truth_md5)
    with uproot.open(truth_path) as truth, uproot.open(transport_path) as transport:
        if str(transport["input_md5"]) != truth_md5.hexdigest():
            raise ValueError("Transport did not replay this truth file")
        metadata = json.loads(str(truth["metadata"]))
        if (metadata["schema_version"], metadata["units"], metadata["weight_policy"]) != (
            2, "GeV", "unit_unweighted_no_flux_or_cross_section_normalization"
        ):
            raise ValueError("Unsupported truth contract")
        events = truth["events"].arrays(library="np")
        particles = truth["primaries"].arrays(library="np")
        vertices = transport["vertices"].arrays(library="np")
        count = len(events["event"])
        if not count or count != metadata["events"] or not np.all(events["nprimaries"] == primary_count):
            raise ValueError("Unexpected channel multiplicity or event count")
        for index in (events["event"], events["source_entry"], vertices["event"]):
            if not np.array_equal(index, np.arange(count)):
                raise ValueError("Origin/vertex ordering differs")
        if not np.all(vertices["run"] == 0) or not np.all(events["generation_weight"] == 1):
            raise ValueError("Expected run zero and unit weights")
        if len(particles["event"]) != count * primary_count:
            raise ValueError("Unexpected truth primary count")
        if not np.array_equal(particles["event"], np.repeat(np.arange(count), primary_count)):
            raise ValueError("Primary event ordering differs")
        if not np.array_equal(particles["primary_index"], np.tile(np.arange(primary_count), count)):
            raise ValueError("Primary index ordering differs")
        if not np.array_equal(particles["pdg"], np.tile([2212] + [22] * (primary_count - 1), count)):
            raise ValueError("Unexpected particle species")
        positions = np.column_stack([vertices[f"{axis}_mm"] for axis in "xyz"])
        momenta = np.column_stack([particles[f"p{axis}_GeV"] for axis in "xyz"])
        masses = particles["mass_GeV"]
        energies = particles["energy_GeV"]
        if not all(np.isfinite(values).all() for values in (positions, momenta, masses, energies)):
            raise ValueError("Nonfinite vertex or four-vector")
        expected_masses = np.tile([0.938272] + [0] * (primary_count - 1), count)
        if not np.allclose(masses, expected_masses, atol=1e-9, rtol=0):
            raise ValueError("Unexpected primary masses")
        if not np.allclose(np.hypot(np.linalg.norm(momenta, axis=1), masses), energies, atol=1e-9, rtol=0):
            raise ValueError("Four-vector is off shell")
        recorded = transport["primaries"].arrays(library="np")
        if len(recorded["event"]):
            if len(recorded["event"]) != len(particles["event"]):
                raise ValueError("Unexpected Geant4 primary count")
            for key, expected in (("event", particles["event"]), ("particle", particles["primary_index"]),
                                  ("pdg", particles["pdg"]), ("run", 0), ("vertex", 0),
                                  ("vertex_weight", 1), ("particle_weight", 1), ("time_ns", 0)):
                if not np.all(recorded[key] == expected):
                    raise ValueError(f"Geant4 primary replay differs in {key}")
            for axis in "xyz":
                if not np.array_equal(recorded[f"{axis}_mm"], np.repeat(vertices[f"{axis}_mm"], primary_count)):
                    raise ValueError("Geant4 primary vertex differs from vertex ledger")
                if not np.allclose(recorded[f"p{axis}_MeV"], particles[f"p{axis}_GeV"] * 1000, atol=1e-10, rtol=0):
                    raise ValueError("Geant4 primary momentum differs from truth")
            if not np.allclose(recorded["kinetic_MeV"], (energies - masses) * 1000, atol=1e-6, rtol=0):
                raise ValueError("Geant4 primary kinetic energy differs from truth")
    with output.open("x") as stream:
        for origin, (x, y, z) in enumerate(positions / 10):
            stream.write(f"{origin} {primary_count} {x:.17g} {y:.17g} {z:.17g}\n")
            start = origin * primary_count
            for pdg, (px, py, pz) in zip(particles["pdg"][start:start + primary_count],
                                         momenta[start:start + primary_count], strict=True):
                code = {2212: 1, 22: 7}[int(pdg)]
                stream.write(f"{code} {px:.17g} {py:.17g} {pz:.17g}\n")
    transport_sha256 = _sha256(transport_path)
    return {"channel": channel, "origins": count, "primaries": count * primary_count,
            "verified_geant4_primary_rows": len(recorded["event"]),
            "truth_sha256": truth_sha256, "transport_sha256": transport_sha256,
            "vertex_unit": "cm", "momentum_unit": "GeV/c",
            "fluka_kinematic_policy": "preserve momentum; derive kinetic energy using FLUKA particle mass"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel", choices=("eta_pi0", "3pi0"))
    parser.add_argument("truth", type=Path)
    parser.add_argument("transport", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(args.truth, args.transport, args.output, args.channel)))
