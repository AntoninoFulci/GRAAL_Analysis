#!/usr/bin/env python3
"""Build provisional weak charged-PID roles on the frozen development windows."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import sys
import time

STARTED = time.monotonic()
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory
from scripts import qualify_pid_labels as owner

q = owner.q
REPO = owner.REPO
LABEL_STATUS = "provisional_weak_kinematic"
RUNS = (1321, 1324)
CALIBRATION_RUNS = (1325, 1326)
CALIBRATION_WINDOWS = dict(q=[0, 1, 2, 3], entries_per_window=8192, entries_per_run=32768,
                           start="floor(q * N / 4)",
                           gate="frozen labeling rule, features, actual booster and calibration rule")
RESIDUAL_MAX_GEV = .020
GAP_MIN_GEV = .050
TIE_TOLERANCE_GEV = 1.e-12
BUDGET_SECONDS = 300
FEATURES = {
    "central": {"energy": ("Eclusc_track", "GeV"), "dedx": ("Dedx_track", "MeV"),
                "tof": ("T_bar_track", "ns")},
    "forward": {"dedx": ("De_trf", "MeV"), "tof": ("Tof_trf", "ns")},
}
CRITICAL_FEATURES = {"central": ("energy", "dedx"), "forward": ("dedx", "tof")}
FEATURE_FIELDS = tuple(dict.fromkeys((
    "Idrun", "Idevt", "Nass_3", "Nparf", "N_traf", "Itipo_track", "Index_trf", "Iass_trf",
    *(branch for columns in FEATURES.values() for branch, _ in columns.values()),
)))


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _slot(key, event):
    detector, slot = key.get("detector"), key.get("original_slot")
    capacity = {"central": 291, "forward": 90}.get(detector, 0)
    _require(key.get("event") == event and q.integer(slot) and 0 <= slot < capacity,
             "invalid replay candidate key")
    return detector, slot


def _index(rows, key_field, event):
    indexed = {}
    for row in rows:
        key = _slot(row[key_field], event)
        _require(key not in indexed, f"duplicate replay candidate key: {key}")
        indexed[key] = row
    return indexed


def _shared_candidates(audits):
    refs = {}
    for key, audit in audits.items():
        for name, value in {**audit["raw_refs"], "physical_barrel_id": audit.get("physical_barrel_id")}.items():
            if q.integer(value) and value > 0:
                refs.setdefault((key[0], name, value), []).append(key)
    return {key for keys in refs.values() if len(keys) > 1 for key in keys}


def _solution(control, charged, event):
    alternatives = control["alternatives"]
    order = [_slot(key, event) for key in control["candidate_keys"]]
    _require(control["event"] == event and len(order) == 3 and set(order) == charged
             and alternatives.get("charged_multiplicity") == 3,
             "replay exact-three candidate set disagrees with raw topology")
    solution = alternatives["three_direction"]
    reasons = []
    condition = solution.get("condition")
    if not q._finite(condition) or not 0 < condition < q.CONDITION_BOUND:
        reasons.append("ill_conditioned")
    momenta = solution.get("momenta")
    if not isinstance(momenta, list) or len(momenta) != 3 or not all(q._finite(x) and x > 0 for x in momenta):
        reasons.append("nonpositive_or_nonfinite_momenta")
    status = solution.get("status")
    _require(isinstance(status, str) and status, "missing replay three-direction solution status")
    if status != "ok":
        reasons.append(f"solver:{status}")

    residuals = solution.get("residuals")
    assignments = alternatives.get("mass_assignments")
    _require(isinstance(assignments, list) and len(assignments) == 3,
             "missing replay mass assignment alternatives")
    finite = isinstance(residuals, (list, tuple)) and len(residuals) == 3 and all(q._finite(x) for x in residuals)
    for i, assignment in enumerate(assignments):
        pions = [_slot(key, event) for key in assignment["pion_keys"]]
        _require(_slot(assignment["proton_key"], event) == order[i]
                 and len(pions) == 2 and set(pions) == charged - {order[i]}
                 and assignment["signed_residual_gev"] == (residuals[i] if finite else None),
                 "replay mass assignment keys or residuals disagree")
    diagnostics = dict(condition=condition, momenta_gev=momenta, signed_residuals_gev=residuals,
                       solver_status=status, assignments=[
                           dict(proton=dict(detector=detector, detector_index=slot),
                                signed_residual_gev=assignment["signed_residual_gev"])
                           for (detector, slot), assignment in zip(order, assignments)])
    if not finite:
        return None, diagnostics, [*reasons, "undefined_assignment_residuals"]

    ranked = sorted(range(3), key=lambda i: abs(residuals[i]))
    best, second = ranked[:2]
    gap = abs(residuals[second]) - abs(residuals[best])
    _require(q._finite(solution.get("gap")) and math.isclose(solution["gap"], gap, rel_tol=0, abs_tol=TIE_TOLERANCE_GEV),
             "replay assignment gap disagrees with residuals")
    diagnostics.update(best_absolute_residual_gev=abs(residuals[best]), gap_gev=gap)
    if gap <= TIE_TOLERANCE_GEV:
        reasons.append("assignment_tie")
    if abs(residuals[best]) >= RESIDUAL_MAX_GEV:
        reasons.append("best_residual_cut")
    if gap <= GAP_MIN_GEV:
        reasons.append("residual_gap_cut")
    return order[best], diagnostics, reasons


def select_event(record):
    """Apply the frozen historical rule and quarantine unresolved identities."""
    event = record["event"]
    kinematics = record["kinematic_inputs"]
    audits = _index(record["audits"], "key", event)
    objects = _index(kinematics["objects"], "key", event)
    _require(audits.keys() == objects.keys(), "replay audit and topology candidate sets disagree")
    charged = {}
    unresolved = set()
    all_issues = Counter()
    for key, obj in objects.items():
        audit = audits[key]
        all_issues.update(audit["issues"])
        central = key[0] == "central"
        field = "central_type" if central else "forward_association"
        kind = obj["topology"][field]
        if not central:
            association = audit["raw_refs"].get("association")
            if not q.integer(association) or association <= 0 or not q.integer(kind) or not 0 <= kind <= 255:
                unresolved.add(key)
                continue
        if (central and kind in (13, 14)) or (not central and kind != 1):
            charged[key] = kind
            if audit["issues"]:
                unresolved.add(key)

    unresolved.update(charged.keys() & _shared_candidates(audits))
    reasons = []
    if unresolved:
        reasons.append("association_or_reference_unresolved")
    if len(charged) != 3:
        reasons.append("charged_multiplicity_not_three")
    beam = kinematics["beam"]
    taggers = beam["taggers_gev"]
    tagger_valid = (beam["ncstrip"] == 1 and len(taggers) == 1
                    and taggers[0]["status"] == "measured" and q._finite(taggers[0]["value"])
                    and taggers[0]["value"] > 0 and not beam["issues"])
    if not tagger_valid:
        reasons.append("tagger_not_exactly_one_valid")
    event_issues = [reason for reason in record["event_issues"] if reason not in beam["issues"]]
    if event_issues:
        reasons.append("replay_event_audit")
    if not q.integer(event.get("event_number")) or event["event_number"] < 0:
        reasons.append("missing_event_number")

    proximity = []
    for row in record["angular_proximity"]:
        first, second = (_slot(row[key], event) for key in ("first", "second"))
        separation = row["separation_deg"]
        if first in charged and second in charged and first[0] != second[0]:
            _require(q._finite(separation) and 0 <= separation <= 180, "invalid replay angular proximity")
            proximity.append(separation)

    diagnostics = None
    best = None
    if len(charged) == 3 and tagger_valid:
        controls = [row for row in record["controls"] if row["channel"] == "three_charged"]
        _require(len(controls) == 1, "missing or duplicate replay exact-three hypothesis")
        best, diagnostics, failures = _solution(controls[0], set(charged), event)
        reasons.extend(failures)

    candidates = []
    if not reasons:
        signals = _index(record["signals"], "candidate", event)
        _require(signals.keys() == audits.keys() and best in charged,
                 "replay signals and role candidates disagree")
        candidates = [dict(detector=detector, detector_index=slot, detector_type=kind,
                           weak_role="proton" if (detector, slot) == best else "pion",
                           raw_refs=audits[(detector, slot)]["raw_refs"],
                           signal_inventory=signals[(detector, slot)]["signals"])
                      for (detector, slot), kind in charged.items()]
    return dict(status="rejected" if reasons else LABEL_STATUS, reasons=reasons, candidates=candidates,
                charged_multiplicity=len(charged), assignment_diagnostics=diagnostics,
                event_issues=record["event_issues"], candidate_issues=all_issues,
                unresolved_slots=[dict(detector=detector, detector_index=slot)
                                  for detector, slot in sorted(unresolved)],
                cross_detector_proximity_le_1_degree=sum(angle <= 1. for angle in proximity),
                cross_detector_proximity_le_5_degree=sum(angle <= 5. for angle in proximity))


@dataclass
class Replay:
    sha256: str | None
    entries: dict
    decisions: dict
    audit: dict


def _match_role(candidate):
    return f"{candidate['detector']}:{candidate['detector_type']}:{candidate['weak_role']}"


def _collect_records(records, sources, windows, on_selected=None):
    by_run = {source.run: source for source in sources}
    expected = {run: iter(entry for lo, hi in windows[str(run)] for entry in range(lo, hi)) for run in by_run}
    entries = {run: {} for run in by_run}
    decisions = {run: {} for run in by_run}
    counters = {str(run): dict(events=0, proposed_events=0, exact_three_events=0,
                               rejection_reasons=Counter(), candidate_issues=Counter(),
                               event_issues=Counter(), charged_multiplicity=Counter(),
                               roles_by_detector_type=Counter(), cross_detector_proximity_pairs=Counter())
                for run in by_run}
    numbers = {run: Counter() for run in by_run}
    for record, raw in records:
        event = record["event"]
        run = event["run"]
        source = by_run.get(run)
        _require(source is not None and q.integer(run) and record["schema"] == 1
                 and record.get("qualification_performed") is False and record.get("labels_published") is False
                 and event["sha256"] == source.sha256 and record["role"] == source.role,
                 "unapproved replay schema, input identity, or role")
        entry = event["source_entry"]
        _require(q.integer(entry) and entry == next(expected[run], None),
                 f"unexpected or duplicate replay source entry for run {run}: {entry}")
        number = event["event_number"]
        entries[run][entry] = number
        if q.integer(number) and number >= 0:
            numbers[run][number] += 1
        decision = select_event(record)
        audit = counters[str(run)]
        audit["events"] += 1
        audit["charged_multiplicity"][str(decision["charged_multiplicity"])] += 1
        audit["event_issues"].update(decision["event_issues"])
        audit["candidate_issues"].update(decision["candidate_issues"])
        audit["rejection_reasons"].update(decision["reasons"])
        audit["cross_detector_proximity_pairs"]["le_1_degree"] += decision["cross_detector_proximity_le_1_degree"]
        audit["cross_detector_proximity_pairs"]["le_5_degree"] += decision["cross_detector_proximity_le_5_degree"]
        if decision["charged_multiplicity"] == 3:
            audit["exact_three_events"] += 1
            decisions[run][entry] = decision
        if on_selected is not None and decision["status"] == LABEL_STATUS:
            on_selected(event, source.role, decision, raw)
    for run in by_run:
        _require(next(expected[run], None) is None, f"incomplete replay entry coverage for run {run}")
        audit = counters[str(run)]
        reused = {number for number, count in numbers[run].items() if count > 1}
        audit["reused_event_numbers"] = len(reused)
        audit["rows_with_reused_event_numbers"] = sum(numbers[run][number] for number in reused)
        for entry, decision in decisions[run].items():
            decision["event_number_reused"] = entries[run][entry] in reused
            if decision["status"] == LABEL_STATUS:
                audit["proposed_events"] += 1
                audit["roles_by_detector_type"].update(map(_match_role, decision["candidates"]))
        audit["rejected_events"] = audit["events"] - audit["proposed_events"]
        _require(sum(audit["roles_by_detector_type"].values()) == 3 * audit["proposed_events"],
                 "weak-role event and track totals do not close")
    return Replay(None, entries, decisions, counters)


def scan_replay(path, sources, windows, deadline=None):
    """Bind the full denominator and select roles before reading raw feature values."""
    digest = hashlib.sha256()
    before = owner._stat_identity(path)

    def records(stream):
        for raw in stream:
            owner._check_deadline(deadline)
            digest.update(raw)
            yield json.loads(raw), None

    with Path(path).open("rb") as stream:
        replay = _collect_records(records(stream), sources, windows)
    _require(owner._stat_identity(path) == before, "replay file changed during scan")
    replay.sha256 = digest.hexdigest()
    return replay


def _join_type(raw, candidate):
    detector, slot = candidate["detector"], candidate["detector_index"]
    count_field, field = ("Nass_3", "Itipo_track") if detector == "central" else ("Nparf", "Index_trf")
    count, values = raw.get(count_field), raw.get(field)
    _require(q.integer(count) and 0 <= slot < count and isinstance(values, list) and len(values) == count,
             "raw join has invalid detector slot schema")
    if detector == "central":
        return values[slot]
    association = values[slot]
    masks, n = raw.get("Iass_trf"), raw.get("N_traf")
    _require(q.integer(association) and q.integer(n) and 1 <= association <= n
             and isinstance(masks, list) and len(masks) == n
             and association == candidate["raw_refs"]["association"],
             "raw join disagrees with the replay forward association")
    return masks[association - 1]


def join_candidates(event, role, decision, raw):
    """Match original slots and copy numerical signals, preserving their status."""
    _require(raw.get("Idrun") == event["run"] and raw.get("Idevt") == event["event_number"],
             "raw join event differs from replay identity")
    if decision["status"] != LABEL_STATUS:
        return []
    event_key = q.EventKey(**event)
    candidates = decision["candidates"]
    audits = [q.CandidateAudit(q.CandidateKey(event_key, row["detector"], row["detector_index"]),
                                "unused", row["raw_refs"], None, ()) for row in candidates]
    observed = q.signal_inventory(raw, audits)
    joined = []
    for candidate, signals in zip(candidates, observed):
        detector, slot, kind = (candidate[key] for key in ("detector", "detector_index", "detector_type"))
        _require(_join_type(raw, candidate) == kind, "raw join detector type differs from replay")
        _require(signals["signals"] == candidate["signal_inventory"],
                 "raw join disagrees with replay signal inventory")
        values, statuses, zeros = {}, {}, []
        for name, (branch, _) in FEATURES[detector].items():
            status = signals["signals"][name]["status"]
            if status == "nonfinite":
                status = "nan" if math.isnan(raw[branch][slot]) else "infinite"
            statuses[name] = status
            values[name] = float(raw[branch][slot]) if status == "measured" else None
            if status == "measured" and signals["signals"][name]["zero"]:
                zeros.append(name)
        joined.append(dict(source_sha256=event["sha256"], run=event["run"], source_entry=event["source_entry"],
                           event_number=event["event_number"], detector=detector, detector_index=slot,
                           detector_type=kind, run_role=role, weak_role=candidate["weak_role"],
                           label_status=LABEL_STATUS, features=values, feature_status=statuses,
                           measured_zero_features=zeros))
    return joined


def _write_row(stream, row):
    stream.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")


def _update_stratum(strata, row):
    detector = row["detector"]
    stratum = strata.setdefault(_match_role(row), dict(
        rows=0, complete_rows=0, critical_rows=0,
        feature_status={key: Counter() for key in FEATURES[detector]}, measured_zeros=Counter(),
    ))
    stratum["rows"] += 1
    stratum["complete_rows"] += all(value is not None for value in row["features"].values())
    stratum["critical_rows"] += all(row["features"][name] is not None for name in CRITICAL_FEATURES[detector])
    stratum["measured_zeros"].update(row["measured_zero_features"])
    for name, status in row["feature_status"].items():
        stratum["feature_status"][name][status] += 1


def _verify_counts(replay_audit, run, read_events, rows, strata):
    expected = replay_audit[str(run)]
    _require(read_events == expected["events"] and rows == 3 * expected["proposed_events"]
             and {key: value["rows"] for key, value in strata.items()} == expected["roles_by_detector_type"],
             f"replay and feature join do not close for run {run}")


def _read_features(sources, manifest, replay, staging, deadline):
    by_run = {}
    with (staging / "weak_candidates.jsonl").open("x") as candidates, (staging / "label_decisions.jsonl").open("x") as events:
        for source in sources:
            run = source.run
            pilot = manifest["pilot"]
            details = {}
            strata = {}
            written, n_events = 0, 0
            chunks = owner._read_chunks(
                source, pilot["windows"][str(run)], expected_entries=pilot["known_entry_counts"][str(run)],
                requested_fields=FEATURE_FIELDS, chunk_size=pilot["chunk_size"],
                provenance=details, deadline=deadline,
            )
            for start, rows in chunks:
                for entry, raw in enumerate(rows, start):
                    n_events += 1
                    number = raw.get("Idevt")
                    number = number if q.integer(number) and number >= 0 else None
                    _require(entry in replay.entries[run] and replay.entries[run][entry] == number,
                             "raw join event differs from replay entry coverage")
                    decision = replay.decisions[run].get(entry)
                    if decision is None:
                        continue
                    event = dict(sha256=source.sha256, run=run, source_entry=entry, event_number=number)
                    _write_row(events, dict(event=event, **{k: v for k, v in decision.items() if k != "candidates"}))
                    if decision["status"] != LABEL_STATUS:
                        continue
                    for row in join_candidates(event, source.role, decision, raw):
                        written += 1
                        _write_row(candidates, row)
                        _update_stratum(strata, row)
            _verify_counts(replay.audit, run, n_events, written, strata)
            by_run[str(run)] = dict(rows=written, strata=strata, root_read=details)
    return by_run


def _controls_metadata(replay_path, split, manifest, sources, deadline):
    receipts = {}
    for name in ("protocol.json", "audit.json", "execution.json"):
        path = replay_path.with_name(name)
        before = owner._stat_identity(path)
        raw = path.read_bytes()
        _require(owner._stat_identity(path) == before, f"changed pilot replay metadata: {path}")
        receipts[name] = dict(sha256=hashlib.sha256(raw).hexdigest(), data=json.loads(raw), stat=before)
    protocol = receipts["protocol.json"]["data"]
    audit = receipts["audit.json"]["data"]
    execution = receipts["execution.json"]["data"]
    expected = {(source.sha256, source.run, source.role, source.size_bytes) for source in sources}
    actual = {(row["sha256"], row["run"], row["role"], row["size_bytes"]) for row in protocol["inputs"]}
    _require(protocol.get("status") == "declared_before_payload_reads"
             and protocol["manifest_sha256"] == owner._hash_file(split, deadline) and actual == expected
             and protocol["pilot"]["windows"] == manifest["pilot"]["windows"]
             and audit.get("status") == "complete" and audit.get("inputs_unchanged_after_read") is True
             and execution.get("status") == "complete_ready_for_atomic_publication"
             and audit.get("counters") == execution.get("counters")
             and all(row.get("labels_published") is False for row in (protocol, audit, execution)),
             "pilot replay metadata do not bind the completed frozen development replay")
    return receipts


def _study_freeze(path, split, split_hash, manifest):
    raw = path.read_bytes()
    freeze = json.loads(raw)
    evidence = freeze["evidence_sha256"]
    rule = freeze["weak_role_rule"]
    _require(freeze.get("schema") == 1 and freeze.get("id") == "pid-exploratory-protocol-20261119"
             and freeze.get("status") == "frozen_before_exploratory_development_feature_read"
             and freeze.get("role_map") == manifest["role_map"]
             and freeze.get("development_windows") == manifest["pilot"]["windows"]
             and evidence.get(str(split.resolve().relative_to(REPO))) == split_hash
             and all(rule.get(key) == expected for key, expected in dict(
                 abs_best_residual_gev_lt=RESIDUAL_MAX_GEV, absolute_residual_gap_gev_gt=GAP_MIN_GEV,
                 condition_lt=q.CONDITION_BOUND, all_momenta_finite_positive=True,
                 one_valid_tagger=True, raw_charged_directions=3).items()),
             "exploratory study freeze differs from the label rule or frozen development inputs")
    for detector, columns in FEATURES.items():
        model = freeze["model"]["detectors"][detector]
        _require(model.get("features") == list(columns)
                 and model.get("required_branches") == [branch for branch, _ in columns.values()]
                 and model.get("required_finite") == list(CRITICAL_FEATURES[detector])
                 and all(freeze["model"]["units"].get(name) == unit
                         for name, (_, unit) in columns.items()),
                 f"exploratory study freeze differs from the {detector} feature contract")
    return hashlib.sha256(raw).hexdigest(), freeze


def _dataset_protocol(args, sources, windows, split_hash, freeze_sha, deadline):
    return dict(
        schema=1, label_status=LABEL_STATUS, species=["proton", "pion"], pion_charge="unsigned",
        run_roles={str(source.run): source.role for source in sources},
        inputs=[asdict(source) for source in sources], split_sha256=split_hash,
        exploratory_protocol_path=str(args.protocol_freeze.resolve()), exploratory_protocol_sha256=freeze_sha,
        windows=windows, max_runtime_seconds=BUDGET_SECONDS,
        features={detector: {key: dict(branch=branch, unit=unit) for key, (branch, unit) in columns.items()}
                  for detector, columns in FEATURES.items()}, branch_allowlist=FEATURE_FIELDS,
        critical_features=CRITICAL_FEATURES,
        rule=dict(tagger="one valid", charge="exactly three resolved raw charged directions",
                  condition_lt=q.CONDITION_BOUND, positive_finite_momenta=3,
                  best_absolute_residual_lt_gev=RESIDUAL_MAX_GEV, absolute_residual_gap_gt_gev=GAP_MIN_GEV,
                  observed_shared_references="quarantine", physical_uniqueness="unproven",
                  duplicate_raw_key="reject structural error",
                  repeated_event_number="audit only; require exact replay-to-raw Idevt verification"),
        source_sha256={str(path.relative_to(REPO)): owner._hash_file(path, deadline)
                       for path in (Path(__file__).resolve(), Path(owner.__file__).resolve(),
                                    Path(q.__file__).resolve())},
    )


def _write_audit(staging, replay, measurements, protocol, deadline):
    for path, digest in protocol["source_sha256"].items():
        _require(owner._hash_file(REPO / path, deadline) == digest, "extractor source changed during execution")
    owner._write_new(staging / "audit.json", dict(
        schema=1, status="complete", label_status=LABEL_STATUS, replay=replay.audit,
        features=measurements, physical_uniqueness="unproven",
        artifacts={name: owner._hash_file(staging / name, deadline)
                   for name in ("weak_candidates.jsonl", "label_decisions.jsonl", "protocol.json")},
        elapsed_seconds=time.monotonic() - STARTED,
    ))
    owner._check_deadline(deadline)


def _dev_dataset(args, manifest, split_hash, study, freeze_sha, deadline):
    _require(args.replay is not None and args.precalibration_freeze is None,
             "development requires the replay and uses no pre-calibration receipt")
    prepared = owner._prepare_inputs(manifest, args.input)
    sources = [source for source, _ in prepared]
    _require(sorted(source.run for source in sources) == list(RUNS) and len(args.input) == 2,
             "explicitly supply only the two frozen development inputs")
    output = owner._output_path(args.output_dir, args.split, sources)
    replay_path = args.replay.resolve()
    _require(output != replay_path and output not in replay_path.parents,
             "output cannot contain or replace the diagnostic replay")
    replay_stat = owner._stat_identity(replay_path)
    receipts = _controls_metadata(replay_path, args.split, manifest, sources, deadline)
    expected_replay = study["development_replay"]
    metadata_key = str(replay_path.with_name("protocol.json").relative_to(REPO))
    _require(owner._resolve(expected_replay["path"]) == replay_path and expected_replay["bytes"] == replay_stat[2]
             and study["evidence_sha256"].get(metadata_key) == receipts["protocol.json"]["sha256"],
             "replay identity or producer protocol differs from the exploratory study freeze")
    protocol = _dataset_protocol(args, sources, manifest["pilot"]["windows"], split_hash, freeze_sha, deadline)
    protocol.update(replay_metadata_sha256={name: item["sha256"] for name, item in receipts.items()})
    with atomic_output_directory(output, overwrite=False) as staging:
        replay = scan_replay(replay_path, sources, manifest["pilot"]["windows"], deadline)
        _require(replay.sha256 == expected_replay["sha256"] and
                 sum(row["events"] for row in replay.audit.values()) == expected_replay["records"] ==
                 receipts["audit.json"]["data"]["counters"]["events"],
                 "replay digest or event totals differ from the frozen producer receipt")
        owner._write_new(staging / "protocol.json", dict(protocol, replay_path=str(replay_path), replay_sha256=replay.sha256))
        print(json.dumps(dict(stage="weak_roles_before_feature_read",
                              runs={run: dict(events=data["events"], proposed_events=data["proposed_events"],
                                              roles_by_detector_type=data["roles_by_detector_type"])
                                    for run, data in replay.audit.items()})), flush=True)
        sources = owner.authorize_inputs(manifest, args.input, deadline=deadline)
        measured = _read_features(sources, manifest, replay, staging, deadline)
        owner.assert_inputs_unchanged(sources)
        _require(owner._stat_identity(replay_path) == replay_stat and owner._hash_file(args.split, deadline) == split_hash
                 and owner._hash_file(args.protocol_freeze, deadline) == freeze_sha
                 and all(owner._stat_identity(replay_path.with_name(name)) == item["stat"]
                         for name, item in receipts.items()),
                 "frozen replay or split changed during feature extraction")
        _write_audit(staging, replay, measured, protocol, deadline)


def _verify_precalibration_gate(path, study, study_sha, split_sha, extractor_sha, deadline):
    path = path.resolve()
    _require(path.suffix == ".json", "pre-calibration freeze must be a JSON receipt")
    raw = path.read_bytes()
    receipt = json.loads(raw)
    _require(receipt.get("schema") == 1 and receipt.get("status") == "frozen_before_calibration_payload_read"
             and receipt.get("exploratory_protocol_sha256") == study_sha
             and receipt.get("split_sha256") == split_sha and receipt.get("extractor_sha256") == extractor_sha
             and receipt.get("calibration_runs") == list(CALIBRATION_RUNS)
             and receipt.get("calibration_windows") == study["calibration_windows"] == CALIBRATION_WINDOWS,
             "pre-calibration freeze disagrees with input roles, feature protocol, or sampling")
    declared = receipt["training_receipt"]
    training = owner._resolve(declared["path"])
    _require(training.name == "training.json", "pre-calibration freeze must name the training receipt")
    raw_training = training.read_bytes()
    _require(hashlib.sha256(raw_training).hexdigest() == declared["sha256"],
             "trained receipt SHA-256 differs from pre-calibration freeze")
    record = json.loads(raw_training)
    _require(record.get("schema") == 1 and record.get("status") == "pre_calibration"
             and record.get("protocol_sha256") == study_sha and record.get("split_sha256") == split_sha
             and record.get("detectors", {}).keys() == FEATURES.keys(),
             "trained receipt does not match the frozen calibration study")
    hashes = {path: hashlib.sha256(raw).hexdigest(), training: declared["sha256"]}
    for detector, detail in record["detectors"].items():
        status = detail.get("status")
        _require(status in {"trained", "data_period"}, f"invalid trained {detector} model status")
        if status == "trained":
            model = (training.parent / detector / "model.ubj").resolve()
            _require(model.suffix == ".ubj" and owner._hash_file(model, deadline) == detail["model_sha256"],
                     f"trained {detector} model SHA-256 differs from its receipt")
            hashes[model] = detail["model_sha256"]
    _require(len(hashes) > 2, "pre-calibration freeze has no trained model")
    return hashes


def _calibration_sources(manifest, paths, deadline):
    """Authorize exactly the two canonical calibration identities before hashing."""
    items = {item["run"]: item for item in manifest["inputs"]
             if item["run"] in CALIBRATION_RUNS and item["role"] == "calibration"}
    canonical = {run: owner._lexical_path(item["canonical_path"]) for run, item in items.items()}
    _require(sorted(canonical) == list(CALIBRATION_RUNS) and len(paths) == 2
             and {owner._lexical_path(path) for path in paths} == set(canonical.values()),
             "explicitly supply only the two canonical calibration inputs")
    sources, stats = [], {}
    for run in CALIBRATION_RUNS:
        path, item = canonical[run], items[run]
        owner._check_deadline(deadline)
        _require(path == path.resolve(), f"calibration input must be the frozen canonical path: {path}")
        owner._check_filename_run(path, run)
        before = owner._stat_identity(path)
        _require(before[2] == item["size_bytes"] and owner._hash_file(path, deadline) == item["sha256"]
                 and owner._stat_identity(path) == before, f"calibration input changed or differs from frozen SHA: {path}")
        sources.append(owner.InputIdentity(item["sha256"], str(path), (), run, "calibration",
                                           item["size_bytes"], item["prior_pid_use"]))
        stats[path] = before
    return sources, stats


def _calibration_windows(entries):
    size = CALIBRATION_WINDOWS["entries_per_window"]
    windows = [[q_index * entries // 4, q_index * entries // 4 + size] for q_index in CALIBRATION_WINDOWS["q"]]
    owner._validate_ranges(windows, entries, 1024)
    return windows


def _calibration_records(sources, trees, windows, details, stats, deadline):
    import awkward as ak

    for source in sources:
        run = source.run
        tree = trees[run]
        path = Path(source.canonical_path)
        fields = details[str(run)]["branches"]
        for start, stop in windows[str(run)]:
            for begin in range(start, stop, 1024):
                owner._check_deadline(deadline)
                _require(owner._stat_identity(path) == stats[path], "calibration input changed during read")
                end = min(begin + 1024, stop)
                rows = ak.to_list(tree.arrays(fields, entry_start=begin, entry_stop=end, library="ak"))
                _require(len(rows) == end - begin and all(row.get("Idrun") == run for row in rows),
                         "calibration read does not match certified run or range")
                details[str(run)]["completed_ranges"].append([begin, end])
                for raw, record in zip(rows, owner.diagnostic_records(source, [(begin, rows)], deadline=deadline)):
                    record["controls"] = [control for control in record["controls"] if control.channel == "three_charged"]
                    yield owner.json_value(record), raw


def _calibration_dataset(args, manifest, split_hash, study, freeze_sha, deadline):
    _require(args.precalibration_freeze is not None and args.replay is None,
             "calibration requires the frozen trained-model receipt and uses no replay")
    extractor_sha = owner._hash_file(Path(__file__), deadline)
    frozen = _verify_precalibration_gate(args.precalibration_freeze, study, freeze_sha, split_hash,
                                         extractor_sha, deadline)
    sources, stats = _calibration_sources(manifest, args.input, deadline)
    output = owner._output_path(args.output_dir, args.split, sources)
    _require(not any(output == path or output in path.parents for path in frozen),
             "output cannot contain any pre-calibration input artifacts")
    with atomic_output_directory(output, overwrite=False) as staging, ExitStack() as stack:
        trees, windows, details = {}, {}, {}
        for source in sources:
            path = Path(source.canonical_path)
            _require(owner._stat_identity(path) == stats[path], "calibration input changed before ROOT read")
            root = stack.enter_context(owner._open_root(path))
            tree = root["h70"]
            branches = list(q.CONTROL_FIELDS)
            missing = [item for item in branches if item not in tree]
            _require(not missing, f"calibration input missing frozen branches: {missing}")
            run = str(source.run)
            trees[source.run] = tree
            windows[run] = _calibration_windows(tree.num_entries)
            details[run] = dict(entries=tree.num_entries, root_uuid=str(root.file.uuid),
                                branches=branches, branch_types={item: tree[item].typename for item in branches},
                                missing_branches=missing, completed_ranges=[])
        protocol = _dataset_protocol(args, sources, windows, split_hash, freeze_sha, deadline)
        protocol.update(phase="calibration", branch_allowlist=list(q.CONTROL_FIELDS),
                        training_sha256=next(value for key, value in frozen.items() if key.name == "training.json"),
                        pre_calibration_artifacts={str(key): value for key, value in frozen.items()},
                        actual_entry_counts={run: data["entries"] for run, data in details.items()})
        owner._write_new(staging / "protocol.json", protocol)
        measured = {str(source.run): dict(rows=0, strata={}, root_read=details[str(source.run)]) for source in sources}
        with (staging / "weak_candidates.jsonl").open("x") as candidates:
            def publish(event, role, decision, raw):
                stats_for_run = measured[str(event["run"])]
                for row in join_candidates(event, role, decision, raw):
                    _write_row(candidates, row)
                    _update_stratum(stats_for_run["strata"], row)
                    stats_for_run["rows"] += 1

            records = _calibration_records(sources, trees, windows, details, stats, deadline)
            replay = _collect_records(records, sources, windows, on_selected=publish)
        with (staging / "label_decisions.jsonl").open("x") as events:
            for source in sources:
                run = source.run
                for entry, record in replay.decisions[run].items():
                    event = dict(sha256=source.sha256, run=run, source_entry=entry,
                                 event_number=replay.entries[run][entry])
                    _write_row(events, dict(event=event, **{key: value for key, value in record.items() if key != "candidates"}))
                summary = measured[str(run)]
                entries = sum(stop - start for start, stop in details[str(run)]["completed_ranges"])
                _verify_counts(replay.audit, run, entries, summary["rows"], summary["strata"])
        _require(all(owner._stat_identity(path) == before for path, before in stats.items())
                 and all(owner._hash_file(path, deadline) == text for path, text in frozen.items())
                 and owner._hash_file(args.split, deadline) == split_hash
                 and owner._hash_file(args.protocol_freeze, deadline) == freeze_sha,
                 "calibration source or freeze artifacts changed during extraction")
        _write_audit(staging, replay, measured, protocol, deadline)


def run(args):
    deadline = STARTED + BUDGET_SECONDS
    manifest = owner.load_split(args.split)
    split_hash = owner._hash_file(args.split, deadline)
    freeze_sha, study = _study_freeze(args.protocol_freeze, args.split, split_hash, manifest)
    task = _calibration_dataset if args.phase == "calibration" else _dev_dataset
    task(args, manifest, split_hash, study, freeze_sha, deadline)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", type=Path, required=True)
    parser.add_argument("--phase", choices=("development", "calibration"), default="development")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--precalibration-freeze", type=Path)
    parser.add_argument("--protocol-freeze", type=Path, required=True)
    parser.add_argument("--input", type=Path, action="append", required=True,
                        help="explicit frozen raw path, once for each approved run in this phase")
    parser.add_argument("--output-dir", type=Path, required=True)
    try:
        run(parser.parse_args(argv))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"build_pid_weak_dataset: {error}\n")


if __name__ == "__main__":
    main()
