"""Synthetic tests for the frozen exploratory weak-label trainer."""
from pathlib import Path
import hashlib
import json

import numpy as np
import pytest

from scripts import train_pid_weak as train

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "results_test/pid_end_to_end_20261119/exploratory-protocol-freeze.json"
DIGESTS = {1321: "a" * 64, 1324: "b" * 64, 1325: "c" * 64, 1326: "d" * 64,
           1328: "e" * 64, 1329: "f" * 64}
RUN_ROLE = {1321: "training", 1324: "tuning", 1325: "calibration", 1326: "calibration",
            1328: "test", 1329: "test"}


def _row(run, entry, species, *, region=13, energy=.125, tof=2., slot=0):
    detector = "central" if region in (13, 14) else "forward"
    features = {"dedx": 1., "tof": tof}
    if detector == "central":
        features["energy"] = energy
    return {
        "source_sha256": DIGESTS[run], "run": run, "source_entry": entry,
        "event_number": entry, "detector": detector, "detector_index": slot,
        "detector_type": region, "run_role": RUN_ROLE[run], "weak_role": species,
        "label_status": "provisional_weak_kinematic", "features": features,
        "feature_status": {name: "nan" if value is None else "measured"
                           for name, value in features.items()},
    }


def _rows(*, missing_tof=False):
    rows = []
    for run, n, shift in ((1321, 20, 0), (1324, 5, 0)):
        for index in range(n):
            tof = None if missing_tof else 2.
            rows.append(_row(run, shift + index, "pion", energy=0., tof=tof))
            rows.append(_row(run, shift + index, "proton", energy=.25, tof=tof, slot=1))
    return rows


def test_tuning_class_floor_uses_frozen_training_ranges_and_patterns():
    rows = _rows(missing_tof=True)
    data = train.prepare_detector(rows, "central")
    assert data.regions == [{
        "type_or_association": 13,
        "feature_ranges": {"energy": [0., .25], "dedx": [1., 1.], "tof": None},
        "allowed_missing_features": [["tof"]],
    }]
    assert data.counts["training"] == {"pion": 20, "proton": 20}
    assert data.counts["tuning"] == {"pion": 5, "proton": 5}

    rows[-1]["features"]["tof"] = 2.
    rows[-1]["feature_status"]["tof"] = "measured"
    disabled = train.prepare_detector(rows, "central")
    assert disabled.regions == []
    assert disabled.counts["tuning"] == {"pion": 0, "proton": 0}
    assert disabled.fallback["tuning"] == 10


def test_training_bounds_use_exact_values_and_do_not_allow_infinite_tof():
    rows = _rows()
    rows[1]["features"]["tof"] = None
    rows[1]["feature_status"]["tof"] = "nan"
    extra = _row(1321, 21, "pion", energy=.125, tof=None)
    extra["feature_status"]["tof"] = "infinite"
    rows.append(extra)
    data = train.prepare_detector(rows, "central")
    assert data.regions[0]["allowed_missing_features"] == [[], ["tof"]]
    assert data.regions[0]["feature_ranges"]["tof"] == [2., 2.]
    assert data.fallback["training"] == 1


def test_event_and_detector_define_weights_without_class_balancing():
    data = train.prepare_detector(_rows(), "central")
    assert train.event_weights(data.training) == [.5] * 40
    rows = [_row(1324, 1, "proton"), _row(1324, 1, "pion", slot=1),
            _row(1324, 2, "pion"), _row(1324, 1, "pion", region=6)]
    assert train.event_weights(rows) == [.5, .5, 1., 1.]
    assert train.weighted_log_loss([1, 0], [.8, .4], [.25, .75]) == pytest.approx(
        -(.25 * np.log(.8) + .75 * np.log(.6))
    )


def test_thresholds_use_unweighted_counts_and_exclude_exact_tie():
    labels = ["proton"] * 19 + ["pion"] + ["pion"] * 20 + ["proton"] * 15
    scores = [.85] * 20 + [.20] * 20 + [.5] * 15
    thresholds, diagnostics = train.select_thresholds(labels, scores)
    assert thresholds == {"proton": .5, "pion": .5}
    assert diagnostics["proton"][0]["accepted"] == 20
    assert diagnostics["proton"][0]["agree"] == 19
    assert diagnostics["pion"][0]["accepted"] == 20
    assert diagnostics["pion"][0]["agree"] == 20

    thresholds, _ = train.select_thresholds(labels[:-17] + labels[-15:], scores[:-17] + scores[-15:])
    assert thresholds is None  # Pion coverage falls below 20 even when agreement is perfect.


def test_dataset_reader_rejects_wrong_role_duplicate_and_audit_mismatch(tmp_path):
    rows = [_row(1321, 0, "pion"), _row(1324, 0, "proton")]
    with pytest.raises(ValueError, match="run role"):
        train.validate_rows([dict(rows[0], run_role="test")], _split(), {1321, 1324})
    with pytest.raises(ValueError, match="duplicate candidate"):
        train.validate_rows([rows[0], rows[0]], _split(), {1321, 1324})
    with pytest.raises(ValueError, match="run role"):
        train.validate_rows([_row(1328, 0, "proton")], _split(), {1321, 1324})


def _split():
    return {"id": "synthetic-split", "inputs": [
        {"run": run, "sha256": digest, "role": RUN_ROLE[run]} for run, digest in DIGESTS.items()]}


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset(directory, rows, split_sha, roles, protocol, protocol_sha, training_sha=None):
    directory.mkdir()
    candidates = directory / "weak_candidates.jsonl"
    candidates.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows))
    candidate_sha = hashlib.sha256(candidates.read_bytes()).hexdigest()
    windows = ({str(run): protocol["development_windows"][str(run)] for run in roles}
               if set(roles) == {1321, 1324}
               else {str(run): [[i * 20000, i * 20000 + 8192] for i in range(4)] for run in roles})
    protocol_sha = _json(directory / "protocol.json", {
        "schema": 1, "label_status": "provisional_weak_kinematic", "split_sha256": split_sha,
        "exploratory_protocol_sha256": protocol_sha,
        "replay_sha256": protocol["development_replay"]["sha256"],
        "training_sha256": training_sha,
        "run_roles": {str(run): RUN_ROLE[run] for run in roles}, "windows": windows,
        "rule": {"best_absolute_residual_lt_gev": .02, "absolute_residual_gap_gt_gev": .05},
    })
    return _json(directory / "audit.json", {
        "status": "complete", "artifacts": {
            "weak_candidates.jsonl": candidate_sha, "protocol.json": protocol_sha},
        "features": {str(run): {"rows": sum(row["run"] == run for row in rows),
                               "root_read": {"entries": 80000}} for run in roles},
    })


def test_synthetic_cli_fit_records_grid_and_blocks_calibration_without_freeze(tmp_path):
    split = tmp_path / "split.json"
    split_sha = _json(split, _split())
    protocol = json.loads(PROTOCOL.read_text())
    protocol["evidence_sha256"] = {"config/support/pid_label_split_20261113.json": split_sha}
    protocol_path = tmp_path / "protocol.json"
    protocol_sha = _json(protocol_path, protocol)
    data = tmp_path / "dataset"
    audit_sha = _dataset(data, _rows(), split_sha, (1321, 1324), protocol, protocol_sha)
    trained = tmp_path / "trained"
    shared = ["--protocol", str(protocol_path), "--protocol-sha256", protocol_sha, "--split", str(split)]
    audit_output = tmp_path / "audit"
    assert train.main(["audit", *shared, "--dataset-dir", str(data),
                       "--dataset-audit-sha256", audit_sha, "--output-dir", str(audit_output)]) == 0
    assert list(audit_output.iterdir()) == [audit_output / "support.json"]
    assert train.main(["train", *shared, "--dataset-dir", str(data),
                       "--dataset-audit-sha256", audit_sha, "--output-dir", str(trained)]) == 0
    receipt = json.loads((trained / "training.json").read_text())
    central = receipt["detectors"]["central"]
    assert len(central["grid"]) == 4
    assert central["selected"] == min(central["grid"], key=lambda row: (row["loss"], row["rounds"], row["depth"]))
    assert central["counts"] == {"training": {"proton": 20, "pion": 20},
                                 "tuning": {"proton": 5, "pion": 5}}
    assert (trained / "central" / "model.ubj").is_file()
    assert receipt["detectors"]["forward"]["status"] == "data_period"
    assert list(trained.rglob("bundle.json")) == []
    with pytest.raises(SystemExit, match="1"):
        train.main(["calibrate", *shared, "--training-dir", str(trained), "--training-sha256", "9" * 64,
                    "--dataset-dir", str(tmp_path / "unreadable"), "--dataset-audit-sha256", "0" * 64,
                    "--output-dir", str(tmp_path / "bundles")])
    assert not (tmp_path / "bundles").exists()

    calibrated = tmp_path / "calibration-input"
    cal_rows = [_row(run, entry, species, energy=energy, slot=slot)
                for run in (1325, 1326) for entry in range(10)
                for species, energy, slot in (("pion", 0., 0), ("proton", .25, 1))]
    trained_sha = hashlib.sha256((trained / "training.json").read_bytes()).hexdigest()
    cal_sha = _dataset(calibrated, cal_rows, split_sha, (1325, 1326), protocol, protocol_sha, trained_sha)
    bundles = tmp_path / "bundles"
    assert train.main(["calibrate", *shared, "--training-dir", str(trained),
                       "--training-sha256", trained_sha, "--dataset-dir", str(calibrated),
                       "--dataset-audit-sha256", cal_sha, "--output-dir", str(bundles)]) == 0
    central = json.loads((bundles / "central" / "bundle.json").read_text())
    assert central["decision"]["thresholds"] == {"pion": .5, "proton": .5}
    assert central["domain"]["runs"] == [1328, 1329]
    assert central["controls"]["label_status"] == "provisional_weak_kinematic"
    assert central["splits"]["sha256"] == hashlib.sha256(
        (bundles / "central" / "split.json").read_bytes()).hexdigest()
    assert (bundles / "central" / "model.ubj").read_bytes() == (trained / "central" / "model.ubj").read_bytes()
