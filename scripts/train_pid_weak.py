#!/usr/bin/env python3
"""Train and calibrate the frozen exploratory charged-PID study from verified weak roles."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory


FEATURES = {"central": ("energy", "dedx", "tof"), "forward": ("dedx", "tof")}
REQUIRED = {"central": ("energy", "dedx"), "forward": ("dedx", "tof")}
REGIONS = {"central": (13, 14), "forward": (6, 7)}
UNITS = {"energy": "GeV", "dedx": "MeV", "tof": "ns"}
ROLE_MAP = {1321: "training", 1324: "tuning", 1325: "calibration", 1326: "calibration",
            1328: "test", 1329: "test", 1322: "excluded"}
CLASSES = {"pion": 0, "proton": 1}
LABEL_STATUS = "provisional_weak_kinematic"
XGB_VERSION = "3.2.0"
GRID = {"depth": [2, 3], "rounds": [64, 128], "eta": .05, "seed": 20261119,
        "subsample": 1, "colsample_bytree": 1, "lambda": 1, "min_child_weight": 1,
        "nthread": 1, "device": "cpu"}
THRESHOLDS = (.5, .6, .7, .8, .9, .95)
SPLIT_PATH = "config/support/pid_label_split_20261113.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


class Inputs:
    """Bind the bytes parsed by the trainer to the bytes present at publication."""

    def __init__(self):
        self.hashes = {}

    def read(self, path, expected=None):
        path = Path(path).absolute()
        payload = path.read_bytes()
        actual = digest(payload)
        require(expected is None or actual == expected, f"SHA-256 mismatch: {path}")
        require(self.hashes.setdefault(path, actual) == actual, f"input changed: {path}")
        return payload

    def json(self, path, expected=None):
        return json.loads(self.read(path, expected))

    def verify(self):
        for path, expected in self.hashes.items():
            require(digest(path.read_bytes()) == expected, f"input changed: {path}")


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_rows(rows, split, expected_runs):
    split_by_run = {row["run"]: row for row in split["inputs"]}
    require(len(split_by_run) == len(split["inputs"]), "duplicate run in frozen split")
    seen = set()
    for row in rows:
        run, detector = row["run"], row["detector"]
        source, entry, slot = (row[key] for key in ("source_sha256", "source_entry", "detector_index"))
        require(type(run) is int and run in expected_runs and run in split_by_run
                and row["run_role"] == split_by_run[run]["role"] == ROLE_MAP[run],
                "unexpected candidate run role")
        require(source == split_by_run[run]["sha256"] and type(entry) is int and entry >= 0
                and type(slot) is int and slot >= 0, "candidate raw identity differs from the frozen split")
        key = (source, run, entry, detector, slot)
        require(key not in seen, "duplicate candidate identity")
        seen.add(key)
        require(detector in FEATURES and type(row["detector_type"]) is int
                and row["label_status"] == LABEL_STATUS and row["weak_role"] in CLASSES,
                "invalid detector or weak candidate role")
        features, statuses = row["features"], row["feature_status"]
        require(features.keys() == statuses.keys() == set(FEATURES[detector]), "incompatible candidate feature schema")
        for name, value in features.items():
            require(((statuses[name] == "measured") and _finite(value))
                    or (statuses[name] in {"nan", "infinite", "absent", "nonfinite", "invalid",
                                         "invalid_shape"} and value is None),
                    f"inconsistent candidate feature and status for {name}")


def _valid_measurements(row):
    detector, features, statuses = row["detector"], row["features"], row["feature_status"]
    return (all(_finite(features[name]) for name in REQUIRED[detector])
            and all(_finite(features[name]) or statuses[name] == "nan" for name in FEATURES[detector]))


def _missing(row):
    return tuple(name for name in FEATURES[row["detector"]] if row["features"][name] is None)


def _region(rows, code, detector):
    values = {name: [row["features"][name] for row in rows if row["features"][name] is not None]
              for name in FEATURES[detector]}
    return {"type_or_association": code,
            "feature_ranges": {name: [min(items), max(items)] if items else None
                               for name, items in values.items()},
            "allowed_missing_features": [list(pattern) for pattern in sorted({_missing(row) for row in rows})]}


def _covered(row, region):
    if (row["detector_type"] != region["type_or_association"] or not _valid_measurements(row)
            or list(_missing(row)) not in region["allowed_missing_features"]):
        return False
    return all(bounds is not None and bounds[0] <= value <= bounds[1]
               for name, value in row["features"].items() if value is not None
               for bounds in (region["feature_ranges"][name],))


def _counts(rows):
    counts = Counter(row["weak_role"] for row in rows)
    return {species: counts[species] for species in CLASSES}


@dataclass(frozen=True)
class DetectorData:
    regions: list
    training: list
    tuning: list
    counts: dict
    fallback: dict
    support: dict


def prepare_detector(rows, detector):
    """Define region bounds from training, then require covered tuning support."""
    detector_rows = [row for row in rows if row["detector"] == detector]
    measured = [row for row in detector_rows if _valid_measurements(row)]
    regions, support = [], {}
    for code in REGIONS[detector]:
        train = [row for row in measured if row["run_role"] == "training" and row["detector_type"] == code]
        region = _region(train, code, detector)
        tune = [row for row in measured if row["run_role"] == "tuning" and _covered(row, region)]
        train_counts, tune_counts = _counts(train), _counts(tune)
        enabled = min(train_counts.values()) >= 20 and min(tune_counts.values()) >= 5
        support[str(code)] = dict(training=train_counts, tuning_inside_training_domain=tune_counts,
                                  enabled=enabled, training_domain=region)
        if enabled:
            regions.append(region)
    by_code = {region["type_or_association"]: region for region in regions}
    covered = [row for row in measured if row["detector_type"] in by_code
               and _covered(row, by_code[row["detector_type"]])]
    grouped = {role: [row for row in covered if row["run_role"] == role] for role in ("training", "tuning")}
    fallback = Counter(row["run_role"] for row in detector_rows)
    return DetectorData(regions, grouped["training"], grouped["tuning"],
                        {role: _counts(group) for role, group in grouped.items()},
                        {role: fallback[role] - len(group) for role, group in grouped.items()}, support)


def event_weights(rows):
    events = [(row["source_sha256"], row["run"], row["source_entry"], row["detector"]) for row in rows]
    multiplicity = Counter(events)
    return [1 / multiplicity[event] for event in events]


def weighted_log_loss(labels, scores, weights):
    require(len(labels) == len(scores) == len(weights) and bool(len(labels)), "empty or mismatched tuning arrays")
    require(all(_finite(float(score)) and 0 <= score <= 1 for score in scores), "invalid tuning probabilities")
    target = [float(score) if label else 1 - float(score) for label, score in zip(labels, scores)]
    if 0. in target:
        return math.inf
    return math.fsum(-weight * math.log(value) for weight, value in zip(weights, target)) / math.fsum(weights)


def _matrix(rows, detector):
    return np.array([[row["features"][name] for name in FEATURES[detector]] for row in rows], dtype=np.float32)


def _xgboost():
    import xgboost

    require(xgboost.__version__ == XGB_VERSION, f"requires XGBoost {XGB_VERSION}")
    return xgboost


def fit_detector(data, detector):
    xgb = _xgboost()
    weights = event_weights(data.training)
    y_train = [CLASSES[row["weak_role"]] for row in data.training]
    fit = xgb.DMatrix(_matrix(data.training, detector), label=y_train, weight=weights,
                      feature_names=list(FEATURES[detector]), nthread=1)
    y_tune = [CLASSES[row["weak_role"]] for row in data.tuning]
    tune = _matrix(data.tuning, detector)
    tune_weights = event_weights(data.tuning)
    params = {key: value for key, value in GRID.items() if key not in {"depth", "rounds"}}
    attempts = []
    for rounds in GRID["rounds"]:
        for depth in GRID["depth"]:
            booster = xgb.train(dict(params, objective="binary:logistic", booster="gbtree",
                                     max_depth=depth), fit, num_boost_round=rounds)
            scores = booster.inplace_predict(tune, iteration_range=(0, rounds), strict_shape=True)
            require(scores.shape == (len(tune), 1), "unexpected tuning prediction shape")
            loss = weighted_log_loss(y_tune, scores[:, 0], tune_weights)
            attempts.append(((loss, rounds, depth), booster))
    selected, model = min(attempts, key=lambda item: item[0])
    require(math.isfinite(selected[0]), "all tuning losses are infinite")

    def metric(key):
        loss, rounds, depth = key
        return dict(loss=loss if math.isfinite(loss) else None, rounds=rounds, depth=depth)

    return model, [metric(key) for key, _ in attempts], metric(selected)


def select_thresholds(labels, scores):
    """Calibrate operating points against weak roles with unweighted descriptive counts."""
    require(len(labels) == len(scores) and all(label in CLASSES for label in labels)
            and all(_finite(float(score)) and 0 <= score <= 1 for score in scores),
            "invalid calibration labels or probabilities")
    thresholds, diagnostics = {}, {}
    for species in ("proton", "pion"):
        diagnostics[species] = []
        for threshold in THRESHOLDS:
            accepted = [label for label, score in zip(labels, scores)
                        if score != .5 and (float(score) if species == "proton" else 1 - float(score)) >= threshold]
            agree = accepted.count(species)
            eligible = len(accepted) >= 20 and 10 * agree >= 9 * len(accepted)
            diagnostics[species].append(dict(threshold=threshold, accepted=len(accepted), agree=agree,
                                             agreement=agree / len(accepted) if accepted else None,
                                             eligible=eligible))
            if eligible:
                thresholds.setdefault(species, threshold)
    return (thresholds if thresholds.keys() == CLASSES.keys() else None), diagnostics


def _metadata(args, inputs):
    protocol = inputs.json(args.protocol, args.protocol_sha256)
    model = protocol["model"]
    calibration = protocol["calibration_decision"]
    require(protocol["status"] == "frozen_before_exploratory_development_feature_read"
            and model["grid"] == GRID and model["version"] == XGB_VERSION and model["transform"] == "identity"
            and protocol["role_map"] == {str(run): role for run, role in ROLE_MAP.items()}
            and model["classes"] == CLASSES and model["objective"] == "binary:logistic"
            and model["class_balancing"] is False and model["tie_break"] == ["loss", "rounds", "depth"]
            and model["support"]["min_training_roles_per_class_region"] == 20
            and model["support"]["min_tuning_roles_per_class_region"] == 5
            and all(model["detectors"][name]["features"] == list(FEATURES[name])
                    and model["detectors"][name]["required_finite"] == list(REQUIRED[name])
                    and model["detectors"][name]["regions"] == list(REGIONS[name]) for name in FEATURES)
            and tuple(calibration["threshold_grid"]) == THRESHOLDS and calibration["min_accepted_roles"] == 20
            and calibration["min_weak_role_agreement"] == .90 and calibration["proton_score_tie_fallback"] == .5
            and calibration["inclusive_threshold"] is True and calibration["both_species_required"] is True,
            "incompatible frozen exploratory protocol")
    split_sha = protocol["evidence_sha256"][SPLIT_PATH]
    split_bytes = inputs.read(args.split, split_sha)
    return protocol, json.loads(split_bytes), split_sha, split_bytes


def _read_dataset(args, inputs, protocol, split, split_sha, runs):
    base = args.dataset_dir
    audit = inputs.json(base / "audit.json", args.dataset_audit_sha256)
    metadata = inputs.json(base / "protocol.json", audit["artifacts"]["protocol.json"])
    require(audit["status"] == "complete" and metadata["label_status"] == LABEL_STATUS
            and metadata.get("split_sha256") == split_sha
            and metadata.get("exploratory_protocol_sha256") == args.protocol_sha256
            and metadata["run_roles"] == {str(run): ROLE_MAP[run] for run in runs}
            and set(audit["features"]) == set(metadata["run_roles"])
            and metadata["rule"]["best_absolute_residual_lt_gev"] == .02
            and metadata["rule"]["absolute_residual_gap_gt_gev"] == .05,
            "dataset protocol differs from frozen roles or weak-label rule")
    if set(runs) == {1321, 1324}:
        expected_windows = protocol["development_windows"]
        require(metadata.get("replay_sha256") == protocol["development_replay"]["sha256"],
                "development dataset does not bind the frozen replay")
    else:
        require(metadata.get("training_sha256") == args.training_sha256,
                "calibration dataset does not bind the frozen training receipt")
        expected_windows = {}
        for run in runs:
            details = audit["features"][str(run)]["root_read"]
            count = details["entries"]
            require(type(count) is int and count >= 32768, "calibration run has insufficient raw entries")
            expected_windows[str(run)] = [[q * count // 4, q * count // 4 + 8192] for q in range(4)]
    require(metadata["windows"] == expected_windows, "dataset windows differ from frozen sampling")
    payload = inputs.read(base / "weak_candidates.jsonl", audit["artifacts"]["weak_candidates.jsonl"])
    rows = [json.loads(line) for line in payload.splitlines()]
    validate_rows(rows, split, set(runs))
    sizes = Counter(row["run"] for row in rows)
    require(all(sizes[run] == audit["features"][str(run)]["rows"] for run in runs),
            "candidate rows disagree with dataset audit")
    for row in rows:
        require(any(first <= row["source_entry"] < last for first, last in expected_windows[str(row["run"])]),
                "candidate source entry is outside frozen windows")
    return rows, digest(payload)


def _write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def _development(args, inputs, protocol, split, split_sha, output):
    rows, data_sha = _read_dataset(args, inputs, protocol, split, split_sha, (1321, 1324))
    prepared = {detector: prepare_detector(rows, detector) for detector in FEATURES}
    detectors = {}
    for detector, data in prepared.items():
        result = dict(status="qualified_domain" if data.regions else "data_period", regions=data.regions, counts=data.counts,
                      fallback=data.fallback, support=data.support)
        if args.mode == "train" and data.regions:
            booster, grid, selected = fit_detector(data, detector)
            (output / detector).mkdir()
            model = output / detector / "model.ubj"
            booster.save_model(model)
            result.update(status="trained", model_sha256=digest(model.read_bytes()), grid=grid, selected=selected)
        detectors[detector] = result
    return dict(schema=1, status="pre_calibration" if args.mode == "train" else "pretraining_support",
                study_kind="exploratory_weak_kinematic",
                protocol_sha256=args.protocol_sha256, split_sha256=split_sha,
                dataset_audit_sha256=args.dataset_audit_sha256, candidates_sha256=data_sha,
                detectors=detectors)


def _load_training(args, inputs, split_sha):
    training = inputs.json(args.training_dir / "training.json", args.training_sha256)
    require(training["schema"] == 1 and training["status"] == "pre_calibration"
            and training["protocol_sha256"] == args.protocol_sha256 and training["split_sha256"] == split_sha
            and training["detectors"].keys() == FEATURES.keys(), "incompatible frozen training receipt")
    booster_bytes = {}
    for detector, result in training["detectors"].items():
        require(result["status"] in {"trained", "data_period"}, "invalid detector training status")
        if result["status"] == "trained":
            booster_bytes[detector] = inputs.read(args.training_dir / detector / "model.ubj", result["model_sha256"])
    return training, booster_bytes


def _bundle(detector, result, thresholds, split, split_sha, args):
    names = FEATURES[detector]
    return dict(
        schema=1, detector=detector,
        model=dict(name=f"weak_role_{detector}", version="1", file="model.ubj", sha256=result["model_sha256"],
                   objective="binary:logistic", class_map={"0": "pion", "1": "proton"}),
        runtime=dict(name="xgboost_c_api", version=XGB_VERSION,
                     config=dict(device="cpu", nthread=1, iteration_begin=0,
                                 iteration_end=result["selected"]["rounds"], prediction="probability")),
        features=[dict(name=name, unit=UNITS[name], transform="identity", missingness="native_nan") for name in names],
        domain=dict(acquisitions=["1998_uv"], runs=[1328, 1329], regions=result["regions"]),
        decision=dict(rule="exclusive_thresholds_else_data_period", thresholds=thresholds, fallback="data_period"),
        controls=dict(id="three_direction_p_piplus_piminus_weak_roles", study_kind="exploratory_weak_kinematic",
                      label_status=LABEL_STATUS, max_abs_residual_gev=.02, min_assignment_gap_gev=.05,
                      protocol_sha256=args.protocol_sha256, training_sha256=args.training_sha256,
                      calibration_audit_sha256=args.dataset_audit_sha256),
        splits=dict(id=split["id"], file="split.json", sha256=split_sha),
        input_identity=dict(id="graal_measured_h70_pid_v1"),
    )


def _calibrate(args, inputs, protocol, split, split_sha, split_bytes, output):
    training, booster_bytes = _load_training(args, inputs, split_sha)
    require(booster_bytes, "no trained detector has coverage for calibration")
    rows, data_sha = _read_dataset(args, inputs, protocol, split, split_sha, (1325, 1326))
    xgb = _xgboost()
    detectors = {detector: {"status": "data_period", "reason": "training_domain_unavailable"}
                 for detector in FEATURES}
    for detector, model_bytes in booster_bytes.items():
        result = training["detectors"][detector]
        detector_rows = [row for row in rows if row["detector"] == detector]
        regions = {region["type_or_association"]: region for region in result["regions"]}
        covered = [row for row in detector_rows if row["detector_type"] in regions
                   and _covered(row, regions[row["detector_type"]])]
        booster = xgb.Booster()
        booster.load_model(bytearray(model_bytes))
        booster.set_param({"device": "cpu", "nthread": 1})
        rounds = result["selected"]["rounds"]
        require(booster.feature_names == list(FEATURES[detector])
                and booster.num_boosted_rounds() == rounds, "booster feature order or iteration range differs")
        scores = (booster.inplace_predict(_matrix(covered, detector), iteration_range=(0, rounds), strict_shape=True)
                  if covered else np.empty((0, 1)))
        require(scores.shape == (len(covered), 1), "unexpected calibration prediction shape")
        labels = [row["weak_role"] for row in covered]
        thresholds, diagnostics = select_thresholds(labels, scores[:, 0])
        by_cell = defaultdict(list)
        for row, score in zip(covered, scores[:, 0]):
            by_cell[(row["run"], row["detector_type"])].append((row["weak_role"], score))
        cells = []
        for (run, code), pairs in sorted(by_cell.items()):
            cell_labels, cell_scores = zip(*pairs)
            _, detail = select_thresholds(cell_labels, cell_scores)
            cells.append(dict(run=run, type_or_association=code, roles=len(pairs), diagnostics=detail))
        detector_receipt = dict(status="ml" if thresholds else "data_period", thresholds=thresholds,
                                coverage=_counts(covered), fallback=len(detector_rows) - len(covered),
                                exact_score_ties=int(np.count_nonzero(scores == .5)), diagnostics=diagnostics,
                                calibration_by_run_region=cells)
        detectors[detector] = detector_receipt
        if thresholds is None:
            detector_receipt["reason"] = "one_or_both_species_lack_calibration_support"
            continue
        directory = output / detector
        directory.mkdir()
        (directory / "model.ubj").write_bytes(model_bytes)
        (directory / "split.json").write_bytes(split_bytes)
        _write_json(directory / "bundle.json", _bundle(detector, result, thresholds, split, split_sha, args))
        detector_receipt["bundle_sha256"] = digest((directory / "bundle.json").read_bytes())
    receipt = dict(schema=1, status="calibration_complete", study_kind="exploratory_weak_kinematic",
                   protocol_sha256=args.protocol_sha256, split_sha256=split_sha,
                   training_sha256=args.training_sha256, candidates_sha256=data_sha,
                   dataset_audit_sha256=args.dataset_audit_sha256, detectors=detectors,
                   eligible_ml_arm=any(row["status"] == "ml" for row in detectors.values()),
                   interpretation="descriptive weak-role agreement with correlated candidates")
    return receipt


def run(args):
    inputs = Inputs()
    inputs.read(Path(__file__))
    protocol, split, split_sha, split_bytes = _metadata(args, inputs)
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        if args.mode == "calibrate":
            receipt = _calibrate(args, inputs, protocol, split, split_sha, split_bytes, output)
        else:
            receipt = _development(args, inputs, protocol, split, split_sha, output)
        receipt["input_sha256"] = {str(path): expected for path, expected in inputs.hashes.items()}
        receipt_name = {"train": "training.json", "audit": "support.json", "calibrate": "calibration.json"}
        _write_json(output / receipt_name[args.mode], receipt)
        inputs.verify()
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("audit", "train", "calibrate"):
        phase = modes.add_parser(name)
        for option in ("protocol", "split", "dataset-dir", "output-dir"):
            phase.add_argument(f"--{option}", type=Path, required=True)
        for option in ("protocol-sha256", "dataset-audit-sha256"):
            phase.add_argument(f"--{option}", required=True)
        if name == "calibrate":
            phase.add_argument("--training-dir", type=Path, required=True)
            phase.add_argument("--training-sha256", required=True)
    try:
        args = parser.parse_args(argv)
        run(args)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"train_pid_weak: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
