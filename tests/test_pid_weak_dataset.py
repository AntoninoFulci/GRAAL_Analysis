"""Weak-role selection and feature joins use synthetic records only."""
import json
import math

import pytest

from scripts import qualify_pid_labels as owner

DIGEST = "a" * 64
SOURCE = owner.InputIdentity(DIGEST, "/synthetic/run1321.root", (), 1321, "training", 0, "fixture")
DATA = dict(
    Idrun=1321, Idevt=9, Nass_3=2, Nparf=1, N_traf=1, Itipo_track=[13, 14],
    Index_trf=[1], Iass_trf=[7], Eclusc_track=[0., 0.23], Dedx_track=[3., 8.],
    T_bar_track=[float("nan"), 2.4], De_trf=[4.], Tof_trf=[-0.],
)


def _fixture(entry=7, number=9, residuals=(.019, .10, -.11), data=DATA):
    event = dict(sha256=DIGEST, run=1321, source_entry=entry, event_number=number)
    raw = [("central", 0, 13, {"bgo": 1, "barrel": 1, "cylinder": 0}),
           ("central", 1, 14, {"bgo": 2, "barrel": 2, "cylinder": 1}),
           ("forward", 0, 7, {"association": 1})]
    audits, objects, keys, signals = [], [], [], []
    for detector, slot, kind, refs in raw:
        key = dict(event=event, detector=detector, original_slot=slot)
        keys.append(key)
        audits.append(dict(key=key, raw_refs=refs, issues=[],
                           direction_source="forward" if detector == "forward" else "bgo",
                           physical_barrel_id=None, physical_uniqueness="unproven"))
        objects.append(dict(key=key, topology={"central_type": kind if detector == "central" else None,
                                               "forward_association": kind if detector == "forward" else None},
                            direction=[0., 0., 1.]))
    audits_q = [owner.q.CandidateAudit(
        owner.q.CandidateKey(owner.q.EventKey(**event), audit["key"]["detector"], audit["key"]["original_slot"]),
        audit["direction_source"], audit["raw_refs"], None, ()) for audit in audits]
    signals = owner.json_value(owner.q.signal_inventory(data, audits_q))
    order = sorted(range(3), key=lambda slot: abs(residuals[slot]))
    solution = dict(condition=10., momenta=[.3, .4, .5], residuals=residuals, status="ok",
                    ranking=[[i] for i in order],
                    gap=abs(residuals[order[1]]) - abs(residuals[order[0]]))
    assignments = [dict(proton_key=key, pion_keys=[other for other in keys if other != key],
                        signed_residual_gev=residuals[index]) for index, key in enumerate(keys)]
    return dict(
        schema=1, event=event, role="training", event_issues=[], audits=audits,
        controls=[dict(event=event, channel="three_charged", candidate_keys=keys, issues=[],
                       alternatives=dict(three_direction=solution, mass_assignments=assignments,
                                         charged_multiplicity=3))],
        signals=signals, kinematic_inputs=dict(
            beam=dict(ncstrip=1, taggers_gev=[{"value": 1.1, "status": "measured"}], issues=[]),
            objects=objects),
        angular_proximity=[dict(first=keys[0], second=keys[2], separation_deg=.5)],
        qualification_performed=False, labels_published=False,
    )


def test_exact_three_assigns_one_weak_proton_and_two_pions_with_raw_signals():
    from scripts import build_pid_weak_dataset as weak

    record = _fixture()
    decision = weak.select_event(record)
    assert decision["status"] == "provisional_weak_kinematic"
    assert decision["cross_detector_proximity_le_1_degree"] == 1
    rows = weak.join_candidates(record["event"], "training", decision, DATA)
    assert [(row["detector"], row["detector_index"], row["weak_role"]) for row in rows] == [
        ("central", 0, "proton"), ("central", 1, "pion"), ("forward", 0, "pion")]
    assert rows[0]["features"] == {"energy": 0., "dedx": 3., "tof": None}
    assert rows[0]["feature_status"] == {"energy": "measured", "dedx": "measured", "tof": "nan"}
    assert rows[0]["measured_zero_features"] == ["energy"]
    assert rows[2]["features"] == {"dedx": 4., "tof": -0.}
    assert rows[2]["measured_zero_features"] == ["tof"]
    assert all(row["label_status"] == "provisional_weak_kinematic" for row in rows)
    assert all((row["source_sha256"], row["run"], row["source_entry"]) == (DIGEST, 1321, 7) for row in rows)


@pytest.mark.parametrize("value,status", [
    (float("nan"), "nan"), (float("inf"), "infinite"), (-float("inf"), "infinite"),
    (0., "measured"), (-0., "measured"),
])
def test_join_refines_nonfinite_status_after_legacy_inventory_match(value, status):
    from scripts import build_pid_weak_dataset as weak

    data = dict(DATA, T_bar_track=[value, 2.4])
    record = _fixture(data=data)
    legacy_status = record["signals"][0]["signals"]["tof"]["status"]
    assert legacy_status == ("measured" if math.isfinite(value) else "nonfinite")
    candidate = weak.join_candidates(record["event"], "training", weak.select_event(record), data)[0]
    assert candidate["feature_status"]["tof"] == status
    if status == "measured":
        assert candidate["features"]["tof"] == 0.
        assert math.copysign(1., candidate["features"]["tof"]) == math.copysign(1., value)
        assert "tof" in candidate["measured_zero_features"]
    else:
        assert candidate["features"]["tof"] is None
        assert "tof" not in candidate["measured_zero_features"]


@pytest.mark.parametrize("residuals,reason", [
    ((.020, .10, .12), "best_residual_cut"),
    ((0., .050, -.1), "residual_gap_cut"),
    ((.01, -.01, .11), "assignment_tie"),
    ((.11, .01, -.01), "assignment_tie"),
])
def test_historical_kinematic_thresholds_are_strict(residuals, reason):
    from scripts import build_pid_weak_dataset as weak

    result = weak.select_event(_fixture(residuals=residuals))
    assert result["status"] == "rejected"
    assert reason in result["reasons"]


@pytest.mark.parametrize("defect,reason", [
    ("condition", "ill_conditioned"),
    ("momentum", "nonpositive_or_nonfinite_momenta"),
    ("shared", "association_or_reference_unresolved"),
    ("zero_index", "association_or_reference_unresolved"),
    ("extra_track", "charged_multiplicity_not_three"),
    ("tagger", "tagger_not_exactly_one_valid"),
])
def test_unresolved_or_extra_candidates_do_not_receive_roles(defect, reason):
    from scripts import build_pid_weak_dataset as weak

    record = _fixture()
    solution = record["controls"][0]["alternatives"]["three_direction"]
    if defect == "condition":
        solution["condition"] = 1e6
    elif defect == "momentum":
        solution["momenta"][1] = 0.
    elif defect == "shared":
        record["audits"][0]["issues"] = ["shared_reference:barrel"]
    elif defect == "zero_index":
        record["audits"][2]["raw_refs"]["association"] = 0
        record["kinematic_inputs"]["objects"][2]["topology"]["forward_association"] = None
    elif defect == "extra_track":
        audit = dict(record["audits"][2])
        audit["key"] = dict(audit["key"], original_slot=1)
        record["audits"].append(audit)
        record["kinematic_inputs"]["objects"].append(dict(record["kinematic_inputs"]["objects"][2],
                                                          key=audit["key"]))
    else:
        record["kinematic_inputs"]["beam"]["ncstrip"] = 2
    result = weak.select_event(record)
    assert result["status"] == "rejected"
    assert reason in result["reasons"]
    assert not result["candidates"]


@pytest.mark.parametrize("field,value", [
    ("Idevt", 10), ("Itipo_track", [14, 14]), ("Index_trf", [0]), ("Eclusc_track", [1., .23]),
])
def test_feature_join_refuses_changed_raw_identity_topology_or_zero_flags(field, value):
    from scripts import build_pid_weak_dataset as weak

    record = _fixture()
    with pytest.raises(ValueError, match="raw join|signal inventory"):
        weak.join_candidates(record["event"], "training", weak.select_event(record), dict(DATA, **{field: value}))


def test_replay_requires_every_entry_in_order_and_audits_reused_event_numbers(tmp_path):
    from scripts import build_pid_weak_dataset as weak

    path = tmp_path / "candidate_hypotheses.jsonl"
    def write(entries):
        path.write_text("".join(json.dumps(_fixture(entry=entry)) + "\n" for entry in entries))
    write((7, 8))
    result = weak.scan_replay(path, [SOURCE], {"1321": [[7, 9]]})
    assert result.audit["1321"]["events"] == 2
    assert result.audit["1321"]["proposed_events"] == 2
    assert result.audit["1321"]["reused_event_numbers"] == 1
    assert result.audit["1321"]["rows_with_reused_event_numbers"] == 2
    assert result.decisions[1321][7]["event_number_reused"] is True
    write((7, 7))
    with pytest.raises(ValueError, match="replay source entry"):
        weak.scan_replay(path, [SOURCE], {"1321": [[7, 9]]})
    write((7,))
    with pytest.raises(ValueError, match="incomplete replay"):
        weak.scan_replay(path, [SOURCE], {"1321": [[7, 9]]})


def test_replay_metadata_matches_completed_pilot_publication_contract(tmp_path):
    from scripts import build_pid_weak_dataset as weak

    split = tmp_path / "split.json"
    split.write_text("{}")
    counters = {"events": 1}
    manifest = {"pilot": {"windows": {"1321": [[7, 8]]}}}
    metadata = {
        "protocol.json": {
            "status": "declared_before_payload_reads", "labels_published": False,
            "manifest_sha256": owner._hash_file(split), "pilot": manifest["pilot"],
            "inputs": [{"sha256": DIGEST, "run": 1321, "role": "training", "size_bytes": 0}],
        },
        "audit.json": {"status": "complete", "inputs_unchanged_after_read": True,
                       "labels_published": False, "counters": counters},
        "execution.json": {"status": "complete_ready_for_atomic_publication",
                            "labels_published": False, "counters": counters},
    }
    for name, record in metadata.items():
        (tmp_path / name).write_text(json.dumps(record))
    replay = tmp_path / "candidate_hypotheses.jsonl"
    assert set(weak._controls_metadata(replay, split, manifest, [SOURCE], None)) == metadata.keys()
    metadata["execution.json"]["counters"] = {"events": 0}
    (tmp_path / "execution.json").write_text(json.dumps(metadata["execution.json"]))
    with pytest.raises(ValueError, match="pilot replay metadata"):
        weak._controls_metadata(replay, split, manifest, [SOURCE], None)


CAL_WINDOWS = dict(q=[0, 1, 2, 3], entries_per_window=8192, entries_per_run=32768,
                   start="floor(q * N / 4)", gate="frozen labeling rule, features, actual booster and calibration rule")


@pytest.mark.parametrize("defect", [None, "model_bytes", "training_bytes", "split", "window", "both_disabled"])
def test_precalibration_gate_binds_actual_trained_model_bytes(tmp_path, defect):
    from scripts import build_pid_weak_dataset as weak

    study_sha, split_sha, extractor_sha = ("a" * 64, "b" * 64, "c" * 64)
    central = tmp_path / "central"
    central.mkdir()
    model = central / "model.ubj"
    model.write_bytes(b"synthetic booster")
    training = tmp_path / "training.json"
    detectors = {"central": {"status": "trained", "model_sha256": owner._hash_file(model)},
                 "forward": {"status": "data_period"}}
    if defect == "both_disabled":
        detectors["central"] = {"status": "data_period"}
    training.write_text(json.dumps(dict(schema=1, status="pre_calibration", protocol_sha256=study_sha,
                                       split_sha256=split_sha, detectors=detectors)))
    gate = tmp_path / "freeze.json"
    fields = dict(schema=1, status="frozen_before_calibration_payload_read",
                  exploratory_protocol_sha256=study_sha, split_sha256=split_sha, extractor_sha256=extractor_sha,
                  calibration_runs=[1325, 1326], calibration_windows=CAL_WINDOWS,
                  training_receipt={"path": str(training), "sha256": owner._hash_file(training)})
    if defect == "model_bytes":
        model.write_bytes(b"substituted booster")
    if defect == "training_bytes":
        training.write_text(training.read_text() + "\n")
    if defect == "split":
        fields["split_sha256"] = "d" * 64
    if defect == "window":
        fields["calibration_windows"] = dict(CAL_WINDOWS, entries_per_window=8191)
    gate.write_text(json.dumps(fields))

    def verify():
        return weak._verify_precalibration_gate(gate, {"calibration_windows": CAL_WINDOWS},
                                                study_sha, split_sha, extractor_sha, None)

    if defect is None:
        hashes = verify()
        assert hashes[gate] == owner._hash_file(gate)
        assert hashes[training] == owner._hash_file(training)
        assert hashes[model] == owner._hash_file(model)
    else:
        with pytest.raises(ValueError, match="calibration|pre-calibration|trained"):
            verify()


def test_calibration_quarter_windows_and_explicit_role_gate(monkeypatch, tmp_path):
    from scripts import build_pid_weak_dataset as weak

    assert weak._calibration_windows(40003) == [[0, 8192], [10000, 18192],
                                                 [20001, 28193], [30002, 38194]]
    with pytest.raises(ValueError, match="window|range"):
        weak._calibration_windows(30000)
    a, b, protected = [tmp_path / f"run{run}.root" for run in (1325, 1326, 1328)]
    a.write_bytes(b"a")
    b.write_bytes(b"b")
    manifest = {"inputs": [
        dict(run=run, role=role, canonical_path=str(path), size_bytes=1,
             sha256=owner._hash_file(path) if role == "calibration" else "d" * 64,
             prior_pid_use="synthetic fixture")
        for run, role, path in ((1325, "calibration", a), (1326, "calibration", b), (1328, "test", protected))
    ]}
    sources, _ = weak._calibration_sources(manifest, [a, b], None)
    assert [(source.run, source.role) for source in sources] == [(1325, "calibration"), (1326, "calibration")]

    def prohibited_hash(*args, **kwargs):
        raise AssertionError("rejected cohort must precede any raw payload hash")

    monkeypatch.setattr(owner, "_hash_file", prohibited_hash)
    with pytest.raises(ValueError, match="calibration inputs"):
        weak._calibration_sources(manifest, [a, protected], None)


def test_calibration_chunks_use_existing_solver_and_weak_feature_join(tmp_path):
    import awkward as ak
    import numpy as np
    from scripts import build_pid_weak_dataset as weak

    raw_path = tmp_path / "run1325.root"
    raw_path.write_bytes(b"synthetic source")
    source = owner.InputIdentity(DIGEST, str(raw_path), (), 1325, "calibration", 16, "synthetic fixture")
    row = {key: value for count, (_, fields) in owner.q.DOMAIN_SCHEMA.items()
           for key, value in [(count, 0), *((field, []) for field in fields)]}
    # Boost a closed centre-of-mass triangle onto the lab beam axis.
    cm = np.array([[.3, 0., 0.], [-.1, .25, 0.], [-.2, -.25, 0.]])
    energy = np.sqrt((cm * cm).sum(axis=1) + np.array([.9382720813, .13957039, .13957039]) ** 2)
    total = energy.sum()
    beam = (total ** 2 - .9382720813 ** 2) / (2 * .9382720813)
    cm[:, 2] = energy * beam / total
    theta = np.degrees(np.arccos(cm[:, 2] / np.linalg.norm(cm, axis=1)))
    phi = np.degrees(np.arctan2(cm[:, 1], cm[:, 0])) % 360
    row.update(Idrun=1325, Idevt=3, Ncstrip=1, Eg_tag_strip=[beam],
               Nass_3=3, Itipo_track=[13, 13, 13], Iass_3=[[1, 1, 0], [2, 2, 0], [3, 3, 0]],
               I_bar_track=[1, 2, 3], Thet_centr_track=theta.tolist(), Phi_centr_track=phi.tolist(),
               Nbclus=3, Mclus=[1, 1, 1], Tetclus=theta.tolist(), Phiclus=phi.tolist(),
               Nbar=3, Ibar=[1, 2, 3], Eclusc_track=[.3, 0., .2], Dedx_track=[4., 5., 6.],
               T_bar_track=[float("nan"), 50., 42.], De_trf=[], Tof_trf=[])

    class ColumnSource:
        def arrays(self, fields, **kwargs):
            assert kwargs["entry_start"] == 7 and kwargs["entry_stop"] == 8
            return ak.Array([{key: row[key] for key in fields}])

    root_read = {"1325": {"branches": list(owner.q.CONTROL_FIELDS), "completed_ranges": []}}
    records = weak._calibration_records([source], {1325: ColumnSource()}, {"1325": [[7, 8]]},
                                        root_read, {raw_path: owner._stat_identity(raw_path)}, None)
    rows = []

    def collect(event, role, decision, raw):
        rows.extend(weak.join_candidates(event, role, decision, raw))

    replay = weak._collect_records(records, [source], {"1325": [[7, 8]]}, on_selected=collect)
    assert replay.audit["1325"]["proposed_events"] == 1
    assert root_read["1325"]["completed_ranges"] == [[7, 8]]
    assert [row["weak_role"] for row in rows] == ["proton", "pion", "pion"]
    assert all(row["run_role"] == "calibration" and row["source_entry"] == 7 for row in rows)
    assert rows[0]["features"]["tof"] is None
    assert rows[0]["feature_status"]["tof"] == "nan"
    assert rows[1]["measured_zero_features"] == ["energy"]
