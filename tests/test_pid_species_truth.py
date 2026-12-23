"""Primary identity and sensor-membership boundaries for detector-only GPS probes."""
import hashlib
import json

import numpy as np
import pytest

from scripts import audit_pid_species_truth as audit


@pytest.mark.parametrize("pdg", [2212, 211, -211, 1000010020, 2112, 22])
def test_gps_identity_checks_particle_mapping_and_vertex(pdg):
    p = dict(vertex=0, particle=0, pdg=pdg, kinetic_MeV=100.001, x_mm=0, y_mm=0,
             z_mm=0, px_MeV=10, py_MeV=0, pz_MeV=0)
    m = dict(status="mapped", track=4, vertex=0, particle=0)
    t = dict(status="complete", mapped_primary_count=1, primary_count=1)
    settings = dict(pdg=pdg, energy_MeV=100.00096, direction=[1, 0, 0])
    assert audit._primary_track(p, m, t, settings) == 4
    for primary, mapping, truth in [
        (dict(p, pdg=111), m, t), (dict(p, x_mm=2), m, t),
        (dict(p, px_MeV=-10), m, t), (dict(p, kinetic_MeV=200), m, t),
        (p, dict(m, status="unmapped"), t), (p, dict(m, particle=1), t),
        (p, m, dict(t, primary_count=2)), (p, m, dict(t, status="incomplete")),
    ]:
        with pytest.raises(ValueError):
            audit._primary_track(primary, mapping, truth, settings)


def test_multiple_primaries_are_not_silently_collapsed():
    with pytest.raises(ValueError, match="Duplicate"):
        audit._index([dict(run=0, event=1, pdg=k) for k in (211, 2212)], "run", "event")


def test_only_direct_sensor_entries_count(monkeypatch):
    monkeypatch.setattr(audit, "_table", lambda root, name: {
        "events": {(0, 0): dict(aborted=0)},
        "primaries": {(0, 0): dict(pdg=2112)},
        "truth_primary_tracks": {(0, 0): {}},
        "truth_events": {(0, 0): {}},
    }[name])
    monkeypatch.setattr(audit, "_primary_track", lambda *args: 5)

    class Channels:
        def arrays(self):
            return [dict(path="rw", detector="shower", legacy_channel=7)]

    class Steps:
        def iterate(self, *args, **kwargs):
            yield dict(run=np.zeros(3), event=np.zeros(3), track=[5, 6, 5],
                       parent=np.array([0, 5, 0]), pre_boundary=np.array([1, 1, 0]),
                       pdg=[2112, 2212, 2112], path=["rw", "secondary", "not_boundary"])

    source = {"channels": Channels(), "detector_steps": Steps()}
    tracks, sensors = audit._entries(source, {"conditions": [{}]})
    assert tracks == {(0, 0): 5} and sensors == {(0, 0): {("shower", 7)}}
    with pytest.raises(ValueError, match="ledgers"):
        audit._entries(source, {"conditions": [{}], "repeats": 2})


def test_forward_join_uses_exact_sensor_and_handles_missing_plane(monkeypatch):
    tables = {
        "forward_particles": {(0, 1, 0): dict(source_match_index=1, de_MeV=4.0, tof_ns=12.)},
        "forward_matches": {(0, 1, 0): dict(wall=1, shower=1, mask=7)},
        "wall_clusters": {(0, 1, 0): dict(association=10, tof1_ns=10, de1_MeV=4,
                                         tof2_ns=0.01, de2_MeV=0.01)},
        "forward_digits": {(0, 1, 0, 0): dict(channel=3), (0, 1, 2, 0): dict(channel=2)},
        "wall_cluster_members": {(0, 1, 0): [dict(orientation=0, digit_index=0, channel=3)]},
        "shower_cluster_links": {(0, 1, 0): [dict(digit_index=0)]},
    }
    monkeypatch.setattr(audit, "_table", lambda root, name, *cols: tables[name])
    monkeypatch.setattr(audit, "_groups", lambda root, name: tables[name])
    (key, slot, mask, sensors, features), = audit._forward(None)
    assert (key, slot, mask) == ((0, 1), 0, 7)
    assert sensors == {("tof_h", 3), ("shower", 2)}
    assert features["wall_missing"] and features["wall_t2"] == features["wall_a2"] == 0
    tables["forward_digits"][0, 1, 0, 0]["channel"] = 4
    with pytest.raises(ValueError, match="wall membership"):
        list(audit._forward(None))


def test_central_sp_offset_and_missing_shape(monkeypatch):
    cluster = dict(source_cluster=3, multiplicity=1, raw_energy_GeV=.1, maximum_energy_GeV=.09,
                   old_shape_available=0, new_shape_available=0)
    tables = {
        "central_events": {(0, 1): dict(good_bgo=2)},
        "central_associations": {(0, 1, 0): dict(type=11, bgo=3, barrel=0, bgo_energy_GeV=.11)},
        "central_bgo_clusters": {(0, 1, 1, 0): cluster},
        "central_barrel": {},
    }
    monkeypatch.setattr(audit, "_table", lambda root, name, *cols: tables[name])
    monkeypatch.setattr(audit, "_groups", lambda *args: {(0, 1, 2): [dict(channel=11)]})
    (_, _, _, sensors, features), = audit._central(None)
    assert sensors == {("bgo", 11)}
    assert features["Sx1"] is features["Sy2"] is None
    assert features["energy"] == .11 and features["Eclus"] == .1
    cluster["multiplicity"] = 2
    with pytest.raises(ValueError, match="BGO membership"):
        list(audit._central(None))


def test_no_species_from_ambiguous_or_missing_probes():
    match, wrong = dict(crossed_sensors=[("bgo", 2)]), dict(crossed_sensors=[])
    assert audit._outcome(False, []) == "unavailable"
    assert audit._outcome(True, []) == "no_candidate"
    assert audit._outcome(True, [wrong]) == "no_overlap"
    assert audit._outcome(True, [wrong, match]) == "single_overlap"
    assert audit._outcome(True, [match, match]) == "ambiguous"


def test_changed_settings_stop_before_native_open(tmp_path):
    proof = dict(settings_sha256=hashlib.sha256(b"{}").hexdigest())
    (tmp_path / "receipt.json").write_text(json.dumps(proof))
    (tmp_path / "settings.json").write_text('{"repeats":2}')
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        audit.audit(tmp_path)
