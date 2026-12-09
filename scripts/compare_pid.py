#!/usr/bin/env python3
"""Compare charged PID selections on a common acquisition using saved Stage 08 fits."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import ROOT

from calibration.run_manifest import validate_manifest
from calibration.run_quality import load_run_quality
from graal_common.io.filesystem import atomic_output_directory
from graal_common.io.raw_tracks import has_raw_tracks
from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.channels import M_PROTON
from observable_extraction.calibration.flux_v2 import load_exposures
from observable_extraction.comparison import bootstrap_comparison
from observable_extraction.core.binning import PAIR_NAMES, PHI_EDGES_RAD, pair_mass_edges, phi_bin_divisor
from observable_extraction.core.energy_audit import energy_bin_inventory
from observable_extraction.core.gate_comparison import (
    align_points, difference_errors, grid_key, phi_retention, point_map, selected_cutflow,
)
from observable_extraction.core.kinematics import project_all_pairs
from observable_extraction.core.models import SIGMA_FLUX_POLICY
from observable_extraction.core.periods import exposure_summary, partition_runs, selection_audit
from observable_extraction.io.reconstructed_events import (
    EventArrays, read_comparison_sample, read_run_universe, select_sigma_events,
)
from observable_extraction.io.root_input import read_output_contract, read_output_points
from observable_extraction.io.root_output import ordered_point_keys
from observable_extraction.plotting.comparison import write_comparison_pdf
from observable_extraction.samples import SAMPLES
from reconstruction.runtime.provenance import (
    file_identities, input_pid_policies, input_run_states, validate_energy_domain,
)
from scripts.run_preanalysis import PID_ROUTE_COUNTS

ARMS = ("cuts", "ml")
DETECTORS = ("central", "forward")
TREE = SAMPLES["raw"].tree
ESTIMATORS = ("ratio", "likelihood")
MASS_WINDOWS = {"eta": (0.30, 0.80), "pi0": (0.05, 0.25)}
MASS_SCOPE = "After common χ² pairing and missing-mass cuts. Mass targets sculpt both peaks."
STAGE02_LIMIT = "Stage 02 does not record the preselection configuration in h85."
ARGMAX_KIND = "uncalibrated_argmax_sensitivity"
ARGMAX_CAPTION = "Exploratory weak-kinematic PID. Uncalibrated argmax hybrid. Primary calibration gate failed."
ARGMAX_CONTROL_FIELDS = (
    "operating_point_kind", "calibration_gate_passed",
    "primary_calibration_receipt_sha256", "diagnostic_protocol_sha256",
)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _identities(rows, description):
    _require(isinstance(rows, list) and rows, f"missing {description}")
    records = {}
    for row in rows:
        _require(isinstance(row, dict) and isinstance(row.get("path"), str)
                 and Path(row["path"]).is_absolute() and type(row.get("size")) is int
                 and row["size"] >= 0 and _sha(row.get("sha256")), f"malformed {description}")
        path = Path(row["path"])
        _require(path not in records, f"duplicate path in {description}: {path}")
        records[path] = {key: row[key] for key in ("path", "size", "sha256")}
    return records


class InputSnapshot:
    """Hash consumed products, leaving historical producer-only records detached."""

    def __init__(self):
        self.identities = {}

    def track(self, path):
        path = Path(path).absolute()
        if path not in self.identities:
            self.identities[path] = file_identities([path])[0]
        return self.identities[path]

    def verify(self):
        for path, before in self.identities.items():
            if file_identities([path])[0] != before:
                raise RuntimeError(f"comparison input changed during execution: {path}")


@contextmanager
def _root(path):
    source = ROOT.TFile.Open(str(path), "READ")
    if not source or source.IsZombie():
        raise ValueError(f"cannot open ROOT input: {path}")
    try:
        yield source
    finally:
        source.Close()


def _named_json(source, name):
    record = source.Get(name)
    _require(record and record.InheritsFrom("TNamed"), f"missing metadata {name}: {source.GetName()}")
    return json.loads(record.GetTitle())


def _state_rows(rows, description):
    result = {}
    for row in rows:
        run, state = row.get("run"), row.get("polarization")
        _require(type(run) is int and run > 0 and type(state) is int and (run, state) not in result,
                 f"invalid or duplicate run/state in {description}")
        result[(run, state)] = row
    return result


def _count(value):
    return type(value) is int and value >= 0


def _acquisition_ledger(record, states):
    """Use per-file provenance, including discarded zero-tagger raw rows."""
    inputs = _identities(record.get("inputs"), "raw cohort identities")
    by_digest = {identity["sha256"]: identity for identity in inputs.values()}
    _require(len(by_digest) == len(inputs), "duplicate raw cohort h70 digest in input inventory")
    counts = record.get("counts")
    _require(isinstance(counts, list) and len(counts) == len(inputs), "missing raw cohort source counts")
    observed = {}
    paths = {}
    totals = Counter()
    skipped = Counter()
    for row in counts:
        # TChain records the staged name. A differing canonical name needs
        # the producer's recorded digest, independent of today's filesystem.
        path = Path(row["source"])
        _require(path not in paths, f"duplicate raw cohort source path {path}")
        declared = row.get("source_sha256")
        identity = inputs.get(path)
        if identity is None and _sha(declared):
            identity = by_digest.get(declared)
        _require(path.is_absolute() and identity is not None
                 and (declared is None or declared == identity["sha256"]),
                 f"unbound raw cohort source {path}")
        digest = identity["sha256"]
        _require(digest not in observed, f"duplicate raw cohort h70 digest {digest}")
        by_state = _state_rows(row["input_run_states"], "raw cohort source")
        raw_count, skipped_count, written = (row[key] for key in ("input", "skipped_no_tagger", "written"))
        _require(_count(raw_count) and _count(skipped_count) and _count(written)
                 and raw_count == skipped_count + written, f"raw cohort source counters do not close: {path}")
        for key, state in by_state.items():
            n, lost = state["input"], state["skipped_no_tagger"]
            _require(_count(n) and _count(lost) and lost <= n, f"invalid raw cohort state: {path} {key}")
            totals[key] += n
            skipped[key] += lost
        _require(sum(state["input"] for state in by_state.values()) == raw_count
                 and sum(state["skipped_no_tagger"] for state in by_state.values()) == skipped_count,
                 f"raw cohort per-file state counts do not close: {path}")
        observed[digest] = (identity["size"], raw_count, by_state)
        paths[path] = digest
        paths[Path(identity["path"])] = digest
    _require(set(totals) == set(states) and all(
        (totals[key], skipped[key]) == (row["input"], row["skipped_no_tagger"]) for key, row in states.items()),
        "raw cohort aggregate counts disagree with source ledger")
    return observed, paths


def _validate_ml_descriptor(policy, detector):
    """Check the ordered raw-feature and model contract from PidBoundary.h."""
    message = f"incomplete frozen {detector} ML PID descriptor"
    objects = ("model", "runtime", "decision", "domain", "controls", "splits", "input_identity")
    _require(all(isinstance(policy.get(key), dict) and policy[key] for key in objects)
             and policy.get("input_kind", "data") == "data", message)

    def text(record, key):
        value = record.get(key)
        return isinstance(value, str) and bool(value)

    for field in ("model", "runtime"):
        _require(all(text(policy[field], key) for key in ("name", "version")), message)
    _require(text(policy["model"], "sha256")
             and re.fullmatch(r"[0-9a-fA-F]{64}", policy["model"]["sha256"])
             and isinstance(policy["runtime"].get("config"), dict)
             and all(text(policy[field], "id") for field in ("controls", "splits", "input_identity")),
             message)
    decision = policy["decision"]
    thresholds = decision.get("thresholds")
    _require(text(decision, "rule") and isinstance(thresholds, dict), message)
    for species in ("proton", "pion"):
        value = thresholds.get(species)
        _require(type(value) in (int, float) and abs(value) <= sys.float_info.max, message)
    allowed_features = {"energy": "GeV", "dedx": "MeV", "tof": "ns", "theta": "deg", "phi": "deg"}
    features = policy.get("features")
    _require(isinstance(features, list) and features, message)
    seen = set()
    for feature in features:
        _require(isinstance(feature, dict) and all(
            text(feature, key) for key in ("name", "unit", "transform", "missingness")), message)
        name = feature["name"]
        _require(name not in seen and allowed_features.get(name) == feature["unit"], message)
        seen.add(name)


def _validate_policies(name, policies, metadata, identity):
    for detector, policy in policies.items():
        expected = {"path": identity["path"], "sha256": identity["sha256"],
                    "available": True, "policy": policy}
        _require(policy and metadata.get(f"{detector}_pid_policies") == [expected],
                 f"{name}: {detector} PID policy is not bound to h85")
        if policy["name"] == "data_period":
            _require(policy.get("input_kind") == "data" and _sha(policy.get("source_sha256")),
                     f"{name}: {detector} PID does not declare measured period cuts")
            continue
        _require(name == "ml" and policy["name"] == "ml",
                 f"{name}: incompatible {detector} PID policy")
        _validate_ml_descriptor(policy, detector)
    if name == "ml":
        _require(any(policy["name"] == "ml" for policy in policies.values()),
                 "ml arm does not declare ML PID on either detector")


def _pid_operating_point(policies):
    active = {detector: policy for detector, policy in policies.items() if policy["name"] == "ml"}
    replay = {d: p for d, p in active.items() if p['runtime']['name'] == 'python_batch_score_replay'}
    if replay:
        _require(replay.keys() == active.keys(), 'mixed native-bundle and generic replay policies')
        first = next(iter(replay.values()))
        kind = first['controls'].get('operating_point_kind')
        declaration = first.get('replay_declaration')
        _require(kind in ('primary', ARGMAX_KIND) and isinstance(declaration, dict)
                 and _sha(declaration.get('sha256')), 'missing frozen replay declaration')
        gates = {}
        for detector, policy in replay.items():
            control, decision = policy['controls'], policy['decision']
            gates[detector] = control.get('calibration_gate_passed')
            _require(policy.get('replay_declaration') == declaration
                     and control.get('operating_point_kind') == kind and type(gates[detector]) is bool
                     and control.get('study_kind') == 'exploratory_weak_kinematic'
                     and control.get('label_status') == 'provisional_weak_kinematic'
                     and _sha(control.get('primary_calibration_receipt_sha256'))
                     and _sha(control.get('diagnostic_protocol_sha256'))
                     and decision.get('rule') == 'exclusive_thresholds_else_data_period'
                     and decision.get('fallback') == 'data_period'
                     and ((kind == 'primary' and gates[detector] is True)
                          or (kind == ARGMAX_KIND and decision['thresholds'] == {'proton': .5, 'pion': .5})),
                     f'incomplete or conflicting replay operating point for {detector}')
        caption = ('Exploratory weak-kinematic PID. Primary calibrated thresholds; active detector gates passed.'
                   if kind == 'primary' else 'Exploratory weak-kinematic PID. Predeclared uncalibrated argmax hybrid; calibration gates recorded per detector.')
        return dict(operating_point_kind=kind, replay_declaration=declaration,
                    calibration_gate_passed=gates, active_ml_detectors=sorted(active),
                    score_replay=True, caption=caption)
    controls = [policy["controls"] for policy in active.values()]
    if not any(set(ARGMAX_CONTROL_FIELDS) & record.keys() for record in controls):
        weak_declarations = [(record.get("study_kind"), record.get("label_status")) for record in controls]
        if any(kind == "exploratory_weak_kinematic" or label == "provisional_weak_kinematic"
               for kind, label in weak_declarations):
            _require(all(item == weak_declarations[0] for item in weak_declarations),
                     "conflicting weak PID declarations across ML detectors")
        return None

    fields = ("study_kind", "label_status", *ARGMAX_CONTROL_FIELDS)
    declaration = {key: controls[0].get(key) for key in fields}
    for detector, policy in active.items():
        record = policy["controls"]
        _require(all(key in record and record[key] == declaration[key] for key in fields)
                 and record["study_kind"] == "exploratory_weak_kinematic"
                 and record["label_status"] == "provisional_weak_kinematic"
                 and record["operating_point_kind"] == ARGMAX_KIND
                 and record["calibration_gate_passed"] is False
                 and _sha(record["primary_calibration_receipt_sha256"])
                 and _sha(record["diagnostic_protocol_sha256"]),
                 f"incomplete or conflicting argmax operating point for {detector}")
        decision = policy["decision"]
        _require(decision.get("thresholds") == {"proton": .5, "pion": .5}
                 and decision.get("rule") == "exclusive_thresholds_else_data_period"
                 and decision.get("fallback") == "data_period", f"incompatible argmax decision for {detector}")
    return dict(declaration, active_ml_detectors=sorted(active), caption=ARGMAX_CAPTION)


def _pid_replay_provenance(acquisition, policies, raw_sources):
    """Authenticate the embedded frozen document and per-source spool receipts.

    Producer artifacts may live on a different host. Their exact frozen control
    bytes travel in the SHA-bound h80/h85 provenance; no model is loaded here.
    """
    active = {d: p for d, p in policies.items() if p['name'] == 'ml'
              and p['runtime']['name'] == 'python_batch_score_replay'}
    if not active:
        return
    identity = acquisition.get('pid_replay_declaration')
    _require(isinstance(identity, dict) and isinstance(identity.get('document'), str)
             and _sha(identity.get('sha256'))
             and hashlib.sha256(identity['document'].encode()).hexdigest() == identity['sha256'],
             'missing or altered embedded replay declaration')
    deployment = json.loads(identity['document'])
    _require(deployment.get('schema') == 1 and deployment.get('kind') == 'completed_pid_score_replay'
             and deployment.get('status') == 'frozen_before_replay', 'invalid embedded replay declaration')
    expected_identity = {k: identity[k] for k in ('path', 'sha256')}
    expected_active = {d for d, p in deployment['detector_policies'].items() if p == 'ml'}
    _require(set(active) == expected_active, 'replay detector policies differ from declaration')
    for detector, policy in active.items():
        declared = deployment['detectors'][detector]['policy']
        expected = dict(declared, replay_declaration=expected_identity, requested='ml',
                        algorithm='python_batch_score_replay', precedence='exclusive_model_decision_or_data_period')
        # Stage 01 binds the concrete source/cut inventory after adapter construction.
        expected['source_sha256'] = policy.get('source_sha256')
        if detector == 'forward':
            expected['central_pid_policy'] = policies['central']['name']
        _require(policy == expected and _sha(policy.get('source_sha256')),
                 f'{detector} replay policy differs from frozen declaration')
    cohort = {(r['acquisition'], r['sha256']): r['run'] for r in deployment['inference_inputs']}
    for source in acquisition['counts']:
        path = Path(source['source']); digest = raw_sources[path]
        source_acquisition = acquisition['acquisition']
        _require((source_acquisition, digest) in cohort, 'replay source not authorized by inference cohort')
        receipts = source.get('pid_replay_receipts')
        _require(isinstance(receipts, dict) and set(receipts) == set(active), 'missing replay receipts')
        for detector, signed in receipts.items():
            payload = signed.get('payload')
            _require(isinstance(payload, dict) and _sha(signed.get('sha256'))
                     and hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                                   allow_nan=False).encode()).hexdigest() == signed['sha256'],
                     'altered replay receipt')
            _require(payload.get('schema') == 1 and payload.get('detector') == detector
                     and payload.get('source') == str(path) and payload.get('source_sha256') == digest
                     and payload.get('deployment_sha256') == identity['sha256']
                     and payload.get('model_sha256') == active[detector]['model']['sha256']
                     and payload.get('record_bytes') == 49
                     and payload.get('raw_features') == ['energy', 'dedx', 'tof', 'theta', 'phi']
                     and payload.get('raw_units') == ['GeV', 'MeV', 'ns', 'deg', 'deg']
                     and _sha(payload.get('data_sha256')) and _sha(payload.get('spool_sha256'))
                     and _count(payload.get('records')) and isinstance(payload.get('route_counts'), list),
                     'incompatible replay receipt identity/schema')
            rows = payload['route_counts']
            expected_rows = [{k: v for k, v in row.items() if k != 'detector'}
                             for row in source['pid_candidate_counts'] if row['detector'] == detector]
            key = lambda row: (row['run'], row['type_or_association'])
            _require(sorted(rows, key=key) == sorted(expected_rows, key=key)
                     and payload['records'] == sum(row['candidates'] for row in rows)
                     and all(row['run'] == cohort[source_acquisition, digest] for row in rows),
                     'replay receipt/native candidate route counts differ')


def _candidate_routing(acquisition, policies, raw_sources, *, required=False):
    """Validate h80 candidate routing in the already SHA-bound source ledger."""
    scope = "Stage 01 adapter-visited charged candidates before h85 selection"
    active = {detector for detector, policy in policies.items() if policy["name"] == "ml"}
    sources = acquisition["counts"]
    field = "pid_candidate_counts"
    if not active:
        _require(all(field not in source or source[field] == [] for source in sources),
                 "candidate route counts on an arm without active ML PID")
        return dict(status="historical_only", scope=scope)
    if not required and all(field not in source for source in sources):
        return dict(status="not_recorded", scope=scope)

    totals = ("candidates", *PID_ROUTE_COUNTS)
    expected_fields = {"detector", "run", "type_or_association", *totals}
    by_detector = {detector: Counter(dict.fromkeys(totals, 0)) for detector in sorted(active)}
    by_detector_type = {}
    by_source = []
    for source in sources:
        path = Path(source["source"])
        rows = source.get(field)
        _require(path in raw_sources and isinstance(rows, list), f"missing candidate route counts for {path}")
        eligible_runs = {row["run"] for row in source["input_run_states"]
                         if row["input"] > row["skipped_no_tagger"]}
        seen = set()
        for row in rows:
            _require(isinstance(row, dict) and row.keys() == expected_fields,
                     f"invalid candidate route fields for {path}")
            detector, run, region = (row[key] for key in ("detector", "run", "type_or_association"))
            _require(isinstance(detector, str) and detector in active
                     and type(run) is int and run in eligible_runs and type(region) is int
                     and all(_count(row[key]) for key in totals) and row["candidates"] > 0
                     and row["candidates"] == sum(row[key] for key in PID_ROUTE_COUNTS),
                     f"invalid candidate route ownership or count closure for {path}")
            key = (detector, run, region)
            _require(key not in seen, f"duplicate candidate route for {path}: {key}")
            seen.add(key)
            values = {name: row[name] for name in totals}
            by_detector[detector].update(values)
            by_detector_type.setdefault((detector, region), Counter()).update(values)
        by_source.append(dict(source=str(path), source_sha256=raw_sources[path], counts=rows))
    return dict(
        status="recorded", scope=scope, by_detector=by_detector, by_source=by_source,
        by_detector_type=[dict(detector=detector, type_or_association=region, **counts)
                          for (detector, region), counts in sorted(by_detector_type.items())],
    )


def _root_tree(source, name):
    tree = source.Get(name)
    _require(tree and tree.InheritsFrom("TTree"), f"missing {name} tree: {source.GetName()}")
    return tree


def _read_event_keys(tree, ledger, paths, events=None):
    """Read raw keys in persisted entry order and verify meson pairs in reco."""
    _require(has_raw_tracks(tree), "fresh raw event identity branches are required")
    names = ("RawSourceFile", "RawSourceEntry", "RunNumber", "Polarization")
    if events is not None:
        names += ("Xstrip", "eta_gamma1", "eta_gamma2", "pi0_gamma1", "pi0_gamma2")
        _require(tree.GetEntries() == len(events) and not tree.GetBranch("bdt_score"),
                 "reconstruction must be raw-only and use the certified tree entry order")
    tree.SetBranchStatus("*", 0)
    for name in names:
        _require(tree.GetBranch(name), f"missing {name} branch")
        tree.SetBranchStatus(f"{name}*", 1)

    index = {}
    counts = Counter()
    source_states = Counter()
    for entry, row in enumerate(tree):
        path = Path(str(row.RawSourceFile))
        digest = paths.get(path)
        raw_entry = int(row.RawSourceEntry)
        state = (int(row.RunNumber), int(row.Polarization))
        _require(digest in ledger, f"unknown raw event file: {path}")
        _, raw_count, by_state = ledger[digest]
        _require(0 <= raw_entry < raw_count and state in by_state,
                 f"raw event entry or run/state outside source ledger: {path} {raw_entry} {state}")
        key = (digest, raw_entry)
        _require(key not in index, f"duplicate raw event key: {key}")
        index[key] = (entry, state)
        counts[state] += 1
        source_states[(digest, state)] += 1
        if events is not None:
            # Match the Stage 08 reader's truncation of the stored float.
            strip = float(row.Xstrip)
            _require(state == (events.run_number[entry], events.polarization[entry])
                     and np.isfinite(strip) and int(strip) == events.xstrip[entry],
                     f"invalid run/state/strip at reconstruction row {entry}")
            for meson in MASS_WINDOWS:
                pair = getattr(row, f"{meson}_gamma1") + getattr(row, f"{meson}_gamma2")
                vector = [pair.Px(), pair.Py(), pair.Pz(), pair.E()]
                _require(np.allclose(vector, getattr(events, meson)[entry], atol=1e-12, rtol=0),
                         f"{meson} four-vector disagrees with photon pair at row {entry}")
    for (digest, state), observed in source_states.items():
        source = ledger[digest][2][state]
        _require(observed <= source["input"] - source["skipped_no_tagger"],
                 f"too many surviving raw events for source {digest} run/state {state}")
    return index, counts


def _meson_masses(events):
    masses = {}
    for meson in MASS_WINDOWS:
        vectors = getattr(events, meson)
        mass2 = vectors[:, 3] ** 2 - np.sum(vectors[:, :3] ** 2, axis=1)
        _require(np.isfinite(mass2).all() and np.all(mass2 >= 0), f"invalid {meson} invariant mass")
        mass = np.sqrt(mass2)
        stored = getattr(events, f"{meson}_mass_gev")
        tolerance = np.spacing(mass.astype(np.float32))
        _require(np.isfinite(stored).all() and np.all(np.abs(mass - stored) <= tolerance),
                 f"stored {meson} mass disagrees with raw meson vector")
        masses[meson] = mass
    return masses


@dataclass
class Arm:
    reco: Path
    events: EventArrays
    reconstruction: dict
    acquisition: dict
    policies: dict
    ledger: dict
    runs: set
    cutflow: list
    event_keys: dict
    masses: dict
    pid_operating_point: dict | None
    pid_candidate_routing: dict


def _read_arm(name, path, snapshot):
    snapshot.track(path)
    events, reco = read_comparison_sample(path, TREE)
    runs, cutflow = read_run_universe(path)
    _require(reco.get("beam_profile") in ("uv", "vis"),
             f"{name}: reconstruction requires an explicit uv/vis beam profile")
    _require(reco.get("channel") == "eta_pi0" and reco.get("input_tree") == "h85"
             and reco.get("output_tree") == TREE
             and reco.get("model_inputs") == [] and reco.get("bdt_domain") is None
             and reco.get("raw_track_metadata", {}).get("available") is True,
             f"{name}: incompatible reconstruction selection")
    approved = dict(chi2_cut=10., chi2_resolution_relative=.08, partner_mass_gev=M_PROTON,
                    missing_mass_window_gev=.06, photons="first_four_of_at_least_four",
                    protons="exactly_one", bdt_threshold=None)
    selection = reco.get("selection", {})
    _require(all(key in selection and selection[key] == value for key, value in approved.items()),
             f"{name}: reconstruction selection differs from the pairing/missing-mass baseline")
    recorded = _identities(reco.get("inputs"), "h85 input identity")
    _require(len(recorded) == 1, f"{name}: comparison requires one h85 input")
    selected, identity = next(iter(recorded.items()))
    _require(snapshot.track(selected) == identity, f"{name}: SHA-bound h85 input identity differs")

    with _root(selected) as source:
        acquisition = _named_json(source, "preanalysis_provenance")
        _require(acquisition.get("schema") == 1 and acquisition.get("tagger_policy") == "discard_zero"
                 and _sha(acquisition.get("source_sha256")), f"{name}: unsupported Stage 01 producer provenance")
        states = _state_rows(input_run_states(source), "raw cohort acquisition")
        policies = input_pid_policies(source)
        _validate_policies(name, policies, reco, identity)
        ledger, paths = _acquisition_ledger(acquisition, states)
        operating_point = _pid_operating_point(policies)
        routing = _candidate_routing(acquisition, policies, paths, required=operating_point is not None)
        _pid_replay_provenance(acquisition, policies, paths)
        h85_keys, h85_counts = _read_event_keys(_root_tree(source, "h85"), ledger, paths)
    with _root(path) as source:
        event_keys, written = _read_event_keys(_root_tree(source, TREE), ledger, paths, events)
    for key, (_, state) in event_keys.items():
        _require(key in h85_keys and h85_keys[key][1] == state,
                 f"{name}: reconstructed raw event does not belong to its SHA-bound h85 run/state")
    run_states = _state_rows(cutflow, "reconstruction cutflow")
    _require(set(run_states) == set(states)
             and not set(h85_counts) - set(states) and not set(written) - set(states),
             f"{name}: reconstruction cutflow lost or added acquisition states")
    for key, row in run_states.items():
        state = states[key]
        _require(_count(row.get("raw_input")) and _count(row.get("skipped_no_tagger"))
                 and (row["raw_input"], row["skipped_no_tagger"]) ==
                 (state["input"], state["skipped_no_tagger"])
                 and _count(row.get("written", 0))
                 and (row["input"], row.get("written", 0)) == (h85_counts[key], written[key]),
                 f"{name}: reconstruction and h85 input/written counts do not close for {key}")
    _require(all(np.isfinite(getattr(events, field)).all() for field in ("beam", "proton"))
             and np.all(events.n_photons_input == 4),
             f"{name}: nonfinite reconstruction vectors or incompatible photon multiplicity")
    return Arm(path, events, reco, acquisition, policies, ledger, runs, cutflow, event_keys,
               _meson_masses(events), operating_point, routing)


def _common_cohort(cuts, ml):
    _require(cuts.reconstruction["beam_profile"] == ml.reconstruction["beam_profile"],
             "reconstruction beam profiles differ between arms")
    for field in ("acquisition", "tagger_policy"):
        _require(cuts.acquisition.get(field) == ml.acquisition.get(field),
                 f"raw cohort {field} differs between arms")
    _require(cuts.runs == ml.runs and cuts.ledger == ml.ledger, "raw cohort identity or source counts differ")
    _require(cuts.acquisition["source_sha256"] == ml.acquisition["source_sha256"],
             "Stage 01 common source fingerprint differs between arms")
    _require(cuts.reconstruction["selection"] == ml.reconstruction["selection"],
             "reconstruction selection differs between arms")
    _require(_identities(cuts.reconstruction.get("source_files"), "reconstruction source files")
             == _identities(ml.reconstruction.get("source_files"), "reconstruction source files"),
             "reconstruction source identities differ between arms")
    for detector in DETECTORS:
        if ml.policies[detector]["name"] == "data_period":
            ignored = {"requested", "central_pid_policy"}
            cuts_policy, ml_policy = ({key: value for key, value in arm.policies[detector].items()
                                       if key not in ignored} for arm in (cuts, ml))
            _require(cuts_policy == ml_policy,
                     f"unchanged {detector} measured PID differs between arms")
    return cuts.acquisition.get("acquisition"), cuts.runs


def _cohort_scope(arms, runs):
    """Accept declared roles only with a source-digest and run binding."""
    coverage = {}
    allowed_roles = {"training", "tuning", "calibration", "test"}
    for detector, policy in arms["ml"].policies.items():
        if policy["name"] != "ml":
            continue
        split = policy["splits"]
        rows = split.get("inputs")
        if not isinstance(rows, list):
            continue
        matched = {}
        for digest, (_, _, states) in arms["ml"].ledger.items():
            records = [row for row in rows if isinstance(row, dict) and row.get("sha256") == digest]
            source_runs = {run for run, _ in states}
            if len(records) != 1 or source_runs != {records[0].get("run")}:
                break
            run, role = records[0]["run"], records[0].get("role")
            if not isinstance(role, str) or role not in allowed_roles or matched.get(run, role) != role:
                break
            matched[run] = role
        else:
            if matched.keys() == runs:
                coverage[detector] = matched
    ml_detectors = {detector for detector, policy in arms["ml"].policies.items() if policy["name"] == "ml"}
    scope = "observed_runs"
    if coverage and coverage.keys() == ml_detectors:
        reference = next(iter(coverage.values()))
        if all(matched == reference for matched in coverage.values()):
            roles = set(reference.values())
            scope = ("declared_held_out" if roles == {"test"} else
                     "declared_development" if "test" not in roles else "declared_mixed")
    return dict(run_ids=sorted(runs), scope=scope, roles_by_detector=coverage, blind_status="unverified")


def _grid_contract(path, has_points, profile):
    contract = read_output_contract(path)
    _require(contract.profile == profile and contract.explicit_energy_grid and not contract.best_binning
             and contract.azimuth_policy == "pair_sum"
             and contract.candle is None and contract.phi_edges_rad == tuple(PHI_EDGES_RAD)
             and contract.phi_bin_divisor == phi_bin_divisor(PHI_EDGES_RAD)
             and (contract.flux_policy == SIGMA_FLUX_POLICY or (not has_points and contract.flux_policy is None)),
             f"unsupported Stage 08 extraction grid or policy: {path}")
    with _root(path) as source:
        for pair in PAIR_NAMES:
            edges = source.Get(f"binning/{pair}_mass_edges")
            _require(edges and hasattr(edges, "GetNrows")
                     and tuple(float(edges[i]) for i in range(edges.GetNrows())) == tuple(pair_mass_edges(pair)),
                     f"incompatible Stage 08 {pair} mass grid")
        return (contract.energy_edges_gev, _named_json(source, "extraction_metadata"),
                _named_json(source, "covariance/point_keys"), source.Get("provenance").GetTitle())


def _point_bins(points, edges, selected, energy_bins):
    saved = point_map(points)
    counts = {}
    if points:
        projections = project_all_pairs(selected.proton, selected.eta, selected.pi0)
        for pair, (masses, _) in projections.items():
            mass_edges = pair_mass_edges(pair)
            counts[pair] = tuple(np.histogram2d(
                selected.beam_energy_gev[selected.polarization == state],
                masses[selected.polarization == state], bins=(edges, mass_edges),
            )[0] for state in (1, 2))
    for item in points:
        point = item.point
        mass_edges = pair_mass_edges(point.pair)
        _require(item.sample == "raw" and item.estimator in ESTIMATORS and point.diagnostics.converged
                 and item.uncertainty_kind == "conditional_statistical"
                 and item.phi_bins == (12 if item.estimator == "ratio" else 0)
                 and item.background_fraction == 0. and point.sigma == item.sigma_uncorrected
                 and 0 <= point.energy_bin < len(edges) - 1 and 0 <= point.mass_bin < len(mass_edges) - 1
                 and (point.energy_low_gev, point.energy_high_gev) == edges[point.energy_bin:point.energy_bin + 2]
                 and (point.mass_low_gev, point.mass_high_gev) ==
                 tuple(mass_edges[point.mass_bin:point.mass_bin + 2]),
                 "incompatible saved Stage 08 nominal fit or exact bin edges")
        _require(point.stat_low > 0 or point.stat_high > 0,
                 "Stage 08 nominal fit conditional uncertainty is missing")
        observed = tuple(state[point.energy_bin, point.mass_bin] for state in counts[point.pair])
        _require(min(observed) > 0 and (item.count_vertical, item.count_horizontal) == observed,
                 f"Stage 08 nominal fit event counts disagree for {point.pair}, "
                 f"energy bin {point.energy_bin}, mass bin {point.mass_bin}")
        exposure = energy_bins[point.energy_bin]["exposure"]
        expected = (exposure["vertical"], exposure["horizontal"],
                    exposure["polarization_vertical"] or 0., exposure["polarization_horizontal"] or 0.)
        saved_exposure = (item.flux_vertical, item.flux_horizontal,
                          item.polarization_vertical, item.polarization_horizontal)
        _require(np.allclose(saved_exposure, expected, rtol=1e-12, atol=1e-12),
                 f"Stage 08 nominal fit exposure disagrees for energy bin {point.energy_bin}")
    return [dict(sample="raw", estimator=estimator, pair=pair, energy_bin=e, mass_bin=m,
                 status="estimable" if grid_key(estimator, pair, e, m) in saved else "not_estimable")
            for estimator in ESTIMATORS for pair in PAIR_NAMES
            for e in range(len(edges) - 1) for m in range(10)]


def _binding(options, field, expected):
    value = options.get(field)
    _require(isinstance(value, str) and Path(value).resolve() == Path(expected).resolve(),
             f"Stage 08 extraction input identity disagrees with command option {field}")


def _validate_extraction(args, arm, directory, period, runs, exposures, flux_audit, selected, snapshot):
    profile = arm.reconstruction["beam_profile"]
    path = directory / "beam_asymmetry.root"
    index_path = directory / "periods/index.json"
    snapshot.track(path)
    snapshot.track(index_path)
    index = json.loads(index_path.read_text())
    points = read_output_points(path)
    edges, embedded, root_keys, provenance = _grid_contract(path, bool(points), profile)
    aggregate = index.get("aggregate")
    options = index.get("command_options", {})
    quality = flux_audit["_run_quality"]
    _require(aggregate == embedded and index.get("schema_version") == 1
             and index.get("profile") == profile and index.get("flux_policy") == SIGMA_FLUX_POLICY
             and index.get("run_quality") == quality
             and all(index.get(key) == embedded.get(key) for key in (
                 "command_options", "universe_source", "source_files", "source_revision", "versions"))
             and index.get("inputs") == embedded.get("input_identities"),
             "Stage 08 period index disagrees with embedded extraction metadata")

    _require(all(options.get(key) == value for key, value in dict(
                 nominal_sample="raw", estimator="both", profile=profile, phi_bins=12, mass_bins=10,
                 by_period=True, best_binning=False, candle_gaussian=False, candle_mass_half_width=None,
                 candle_comparison_replicas=0, sideband=None, signal_mc=None,
                 bootstrap_replicas=0, bootstrap_diagnostics_replicas=0).items()),
             "Stage 08 options require raw-only nominal fits, both estimators and fixed binning")
    _require(options.get("azimuth_policy", "pair_sum") == "pair_sum",
             "Stage 08 options require the original pair_sum azimuth policy")
    if options.get("energy_edges") is not None:
        _require(options["energy_edges"] == list(edges), "Stage 08 command energy edges differ")
    if options.get("energy_config") is not None:
        # The saved physical edges are authoritative. Stage 08 does not bind
        # config bytes, which may have moved after extraction.
        _require(isinstance(options["energy_config"], str), "invalid Stage 08 energy configuration path")
    validate_energy_domain(arm.reconstruction, profile, (edges[0], edges[-1]), requires_bdt=False)
    for field, expected in dict(raw=arm.reco, flux_file=args.flux_file,
                                run_manifest=args.run_manifest, run_quality=args.run_quality).items():
        _binding(options, field, expected)
    identities = [snapshot.track(item) for item in (arm.reco, args.flux_file, args.run_manifest, args.run_quality)]
    universe = options.get("run_universe_manifest")
    if index.get("universe_source") == "explicit_manifest":
        _require(isinstance(universe, str), "Stage 08 explicit run universe path is missing")
        identities.append(snapshot.track(universe))
        canonical = {item.run_number: item for item in validate_manifest(args.run_manifest)}
        inclusive = validate_manifest(Path(universe))
        _require({item.run_number for item in inclusive} == runs
                 and all(canonical[item.run_number] == item for item in inclusive),
                 "Stage 08 explicit run universe differs from canonical acquisition")
    else:
        _require(index.get("universe_source") == "reconstruction_cutflow" and universe is None,
                 "unsupported Stage 08 inclusive run universe source")
    _require(_identities(index.get("inputs"), "extraction input identity")
             == {Path(item["path"]): item for item in identities},
             "Stage 08 extraction input identity differs from supplied reconstruction, flux or policy")

    lines = provenance.splitlines()
    _require("period=pooled" in lines and "phi_bin_correction=ratio_only_rounded" in lines
             and (not points or all(entry in lines for entry in (
                 "sample=raw", "estimator=both", "background=uncorrected", "POL1=vertical",
                 "POL2=horizontal", "BREM=independent-control"))),
             "incompatible Stage 08 nominal fit provenance")
    _require(embedded.get("exposure_strata") == [vars(value) for _, value in sorted(exposures.items())],
             "Stage 08 exposure strata differ from the common measured mapping")
    energy_range = (edges[0], edges[-1])
    audit = selection_audit(arm.events, exposures, energy_range, run_quality=quality)
    _require(len(selected) == audit["selected"], "polarized exposure selection does not close")
    energy_bins = energy_bin_inventory({"raw": arm.events}, exposures, edges, points, run_quality=quality)
    exposed = sorted({run for run, _ in exposures})
    expected = dict(
        period="pooled", run_universe=sorted(runs), exposed_runs=exposed,
        missing_exposure_runs=sorted(runs - set(exposed)), run_quality=quality,
        reconstruction_cutflow={"raw": arm.cutflow}, samples={"raw": audit},
        exposure=exposure_summary(exposures), estimable_points=len(points),
        status="estimable" if points else "not_estimable", energy_edges_gev=list(edges),
        bins=_point_bins(points, edges, selected, energy_bins),
        energy_bins=energy_bins,
        flux_audit={str(run): flux_audit[str(run)] for run in sorted(runs)},
    )
    for field, expected_value in expected.items():
        _require(embedded.get(field) == expected_value, f"Stage 08 {field} disagrees with reconstruction/exposure")
    _require(embedded.get("brem_control") == dict(exposure=expected["exposure"], selection=audit),
             "Stage 08 BREM control audit differs")
    campaign = options.get("output_dir")
    _require(isinstance(campaign, str) and campaign, "Stage 08 campaign declaration missing")
    campaign = str(Path(campaign).resolve())
    context = dict(campaign=campaign, profile=profile, period="pooled", selection="pairing_missing_mass",
                   azimuth_policy="pair_sum")
    _require(root_keys == embedded.get("point_keys") == ordered_point_keys(points, context),
             "Stage 08 pooled nominal point keys disagree")
    failed = embedded.get("failed_fit_keys")
    diagnostics = embedded.get("failed_fit_diagnostics")
    _require(isinstance(failed, list) and isinstance(diagnostics, list) and len(failed) == len(diagnostics),
             "Stage 08 failed fit keys and diagnostics disagree")
    bin_keys = {(row["estimator"], row["pair"], row["energy_bin"], row["mass_bin"])
                for row in expected["bins"] if row["status"] == "not_estimable"}
    for key, diagnostic in zip(failed, diagnostics):
        coordinates = (key["estimator"], key["pair"], key["energy_bin"], key["mass_bin"])
        _require(coordinates in bin_keys and key == dict(
            context, sample="raw", estimator=coordinates[0], pair=coordinates[1],
            energy_bin=coordinates[2], mass_bin=coordinates[3])
            and diagnostic.get("converged") is False, "invalid Stage 08 failed nominal fit key")
        bin_keys.remove(coordinates)
    period_rows = [row for row in index["periods"] if row.get("status") != "not_available"]
    _require(period_rows == [{**embedded, "period": period, "root": f"{period}/beam_asymmetry.root",
                             "point_keys": [dict(key, period=period) for key in root_keys],
                             "failed_fit_keys": [dict(key, period=period) for key in failed]}],
             "Stage 08 named period inventory differs from the single measured acquisition")
    closure = index.get("closure", {})
    _require(closure.get("selected_counts") == {"raw": audit["selected"]}
             and all(closure.get(field) is True for field in
                     ("same_estimable_bins", "same_event_counts", "same_exposure_strata")),
             "Stage 08 pooled selection closure disagrees")
    return edges, points, audit, embedded


def _pol_mask(events, exposures, edges, quality):
    low, high = edges[0], edges[-1]
    excluded = {row["run"] for row in quality["excluded_runs"]}
    candidates = (np.isin(events.polarization, (1, 2)) & (events.beam_energy_gev >= low)
                  & (events.beam_energy_gev <= high) & ~np.isin(events.run_number, sorted(excluded)))
    keys = [(int(run), int(strip)) for run, strip in zip(events.run_number, events.xstrip)]
    has_pair = np.asarray([key in exposures for key in keys], dtype=bool)
    missing = Counter(key for key, absent in zip(keys, candidates & ~has_pair) if absent)
    return candidates & has_pair, missing


def _overlap(arms, masks):
    cuts, ml = (arms[name] for name in ARMS)
    keys_a, keys_b = ({key: index for key, (index, _) in arm.event_keys.items() if masks[name][index]}
                      for name, arm in arms.items())
    common = keys_a.keys() & keys_b.keys()
    ia = np.asarray([keys_a[key] for key in common], dtype=int)
    ib = np.asarray([keys_b[key] for key in common], dtype=int)
    for field in ("eta", "pi0", "beam", "run_number", "xstrip", "polarization"):
        _require(np.array_equal(getattr(cuts.events, field)[ia], getattr(ml.events, field)[ib]),
                 f"common raw events differ in neutral or beam reconstruction ({field})")
    differences = np.any(cuts.events.proton[ia] != ml.events.proton[ib], axis=1)
    return dict(common=len(common), cuts_only=len(keys_a) - len(common), ml_only=len(keys_b) - len(common),
                differing_proton_vectors=int(differences.sum()))


def _mass_histograms(arms, masks):
    histograms = {}
    for name, arm in arms.items():
        histograms[name] = {}
        for meson, (low, high) in MASS_WINDOWS.items():
            masses = arm.masses[meson][masks[name]]
            edges = np.linspace(low, high, 101)
            # ROOT histogram conventions put the upper edge in overflow.
            counts = np.histogram(masses[masses < high], bins=edges)[0]
            histograms[name][meson] = dict(
                edges_gev=edges.tolist(), counts=counts.tolist(), events=len(masses),
                underflow=int(np.count_nonzero(masses < low)), overflow=int(np.count_nonzero(masses >= high)),
            )
    return histograms


def _write_mass_pdf(path, histograms, arms, scopes):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    labels = {"eta": "η", "pi0": "π⁰"}
    study = arms["ml"].pid_operating_point
    with PdfPages(path) as pdf:
        for scope, hist in histograms.items():
            figure, axes = plt.subplots(2, 2, figsize=(10, 8), layout="constrained")
            title = ("All reconstructed events" if scope == "reconstructed"
                     else "Events with a measured POL1/POL2 exposure pair")
            lines = [title, MASS_SCOPE, STAGE02_LIMIT]
            if study is not None:
                lines.insert(0, study["caption"])
            figure.suptitle("\n".join(lines))
            for axis, meson in zip(axes[0], MASS_WINDOWS):
                for name in ARMS:
                    item = hist[name][meson]
                    axis.stairs(item["counts"], item["edges_gev"],
                                label=f"{name} (N={item['events']:,})")
                axis.set(xlabel=f"M({labels[meson]}) [GeV]", ylabel="Events per bin")
                axis.legend(frameon=False)
            planes = []
            edges = [hist["cuts"][meson]["edges_gev"] for meson in MASS_WINDOWS]
            for name in ARMS:
                eta, pi0 = (arms[name].masses[meson][scopes[scope][name]] for meson in MASS_WINDOWS)
                keep = (eta < edges[0][-1]) & (pi0 < edges[1][-1])
                planes.append(np.histogram2d(eta[keep], pi0[keep], bins=edges)[0].T)
            vmax = max(1., *(plane.max() for plane in planes))
            for axis, name, plane in zip(axes[1], ARMS, planes):
                image = axis.pcolormesh(*edges, plane, vmin=0., vmax=vmax)
                axis.set(title=name, xlabel="M(η) [GeV]", ylabel="M(π⁰) [GeV]")
            figure.colorbar(image, ax=axes[1], label="Events per bin")
            pdf.savefig(figure)
            plt.close(figure)


def _annotate_sigma_figure(figure, caption=None):
    footer = .07 if caption else .04
    figure.get_layout_engine().set(rect=(0., footer, 1., 1. - footer))
    figure.text(.5, .018, STAGE02_LIMIT, ha="center", fontsize=8)
    if caption:
        figure.text(.5, .043, caption, ha="center", fontsize=8, fontweight="bold")


def _annotate_argmax_sigma_figure(figure):
    _annotate_sigma_figure(figure, ARGMAX_CAPTION)


def _annotate_replay_primary_sigma_figure(figure):
    _annotate_sigma_figure(figure, 'Exploratory weak-kinematic PID. Primary calibrated thresholds; active detector gates passed.')


def _annotate_replay_argmax_sigma_figure(figure):
    _annotate_sigma_figure(figure, 'Exploratory weak-kinematic PID. Predeclared uncalibrated argmax; detector calibration gates recorded.')


def _write_sigma_pdf(path, report):
    import matplotlib

    # Reuse the shared layout while reserving space for this comparison's caveat.
    hook = "_annotate_argmax_sigma_figure" if report["pid_operating_point"] else "_annotate_sigma_figure"
    point = report['pid_operating_point']
    if point and point.get('score_replay'):
        hook = '_annotate_replay_primary_sigma_figure' if point['operating_point_kind'] == 'primary' else '_annotate_replay_argmax_sigma_figure'
    with matplotlib.rc_context({"figure.hooks": [f"{__name__}:{hook}"]}):
        write_comparison_pdf(path, report)


def _diagnostic(args, samples, exposures, period, edges, rows):
    runs = sorted({run for run, _ in exposures})
    zero_yield = {name: sorted(set(runs) - set(map(int, events.run_number)))
                  for name, events in samples.items()}
    info = dict(requested_replicas=args.replicas, replicas=0, seed=args.seed, exposed_runs=len(runs),
                zero_event_runs=zero_yield, effective_runs=None, rank=None,
                support="low_support_run_sensitivity" if len(runs) <= 2 else "run_sensitivity",
                difference_covariance=None)
    keys = [row["key"] for row in rows if row["status"] == "both_estimable"]
    if args.replicas == 0:
        return dict(info, status="disabled"), None
    if len(runs) < 2:
        return dict(info, status="insufficient_exposed_runs"), None
    if not keys:
        return dict(info, status="no_common_estimable_bins"), None
    diagnostic, values, columns, draws = bootstrap_comparison(
        samples, exposures, dict.fromkeys(runs, period), keys, edges, args.replicas, args.seed,
        sample_names=ARMS,
    )
    return dict(info, **diagnostic, replica_columns=list(columns)), dict(
        values=values, keys=np.asarray(columns, dtype=str), run_draws=np.asarray(draws, dtype=np.int64))


def run(args):
    if args.output_dir.exists():
        raise FileExistsError(f"choose a new comparison output directory: {args.output_dir}")
    _require(type(args.replicas) is int and (args.replicas == 0 or args.replicas >= 2)
             and type(args.seed) is int and args.seed >= 0, "replicas must be 0 or at least 2 and seed nonnegative")
    snapshot = InputSnapshot()
    snapshot.track(Path(__file__))
    for path in (args.flux_file, args.run_manifest, args.run_quality):
        snapshot.track(path)
    arms = {name: _read_arm(name, getattr(args, f"{name}_reco"), snapshot) for name in ARMS}
    period, runs = _common_cohort(*arms.values())
    profile = get_beam_profile(arms["cuts"].reconstruction["beam_profile"])
    groups = partition_runs(validate_manifest(args.run_manifest), runs,
                            target=profile.target, beam_type=profile.beam_type)
    _require(groups == {period: sorted(runs)}, "recorded raw acquisition differs from canonical manifest period")
    quality = load_run_quality(args.run_quality)
    _require(not runs.intersection(row["run"] for row in quality["excluded_runs"]),
             "raw cohort contains a run excluded by the frozen run-quality policy")
    directories = {name: getattr(args, f"{name}_asymmetry_dir") for name in ARMS}
    edges_by_arm = {}
    for name, directory in directories.items():
        path = directory / "beam_asymmetry.root"
        snapshot.track(path)
        edges_by_arm[name] = read_output_contract(path).energy_edges_gev
    edges = edges_by_arm["cuts"]
    _require(edges == edges_by_arm["ml"], "Stage 08 explicit extraction energy grids differ")
    energy_range = (edges[0], edges[-1])
    flux_audit = {}
    exposures = load_exposures(args.flux_file, manifest_path=args.run_manifest, run_numbers=runs,
                              polarization_model=profile.polarization, target=profile.target,
                              beam_type=profile.beam_type, energy_range=energy_range,
                              allow_empty=True, audit=flux_audit, run_quality=quality)
    masks, missing, samples = {}, {}, {}
    for name, arm in arms.items():
        masks[name], missing[name] = _pol_mask(arm.events, exposures, edges, quality)
        samples[name] = select_sigma_events(arm.events, exposures, energy_range=energy_range,
                                            drop_missing=True, run_quality=quality)
        _require(int(masks[name].sum()) == len(samples[name]),
                 f"{name}: polarized exposure selection does not close")
    missing_pairs = [dict(run=run, strip=strip, **{name: missing[name][(run, strip)] for name in ARMS})
                     for run, strip in sorted(set().union(*(counts.keys() for counts in missing.values())))]
    scopes = {"reconstructed": {name: np.ones(len(arm.events), dtype=bool) for name, arm in arms.items()},
              "paired_pol": masks}
    overlap = {scope: _overlap(arms, selection) for scope, selection in scopes.items()}
    results = {name: _validate_extraction(args, arm, directories[name], period, runs, exposures,
                                          flux_audit, samples[name], snapshot) for name, arm in arms.items()}
    _require(_identities(results["cuts"][3].get("source_files"), "Stage 08 source files")
             == _identities(results["ml"][3].get("source_files"), "Stage 08 source files"),
             "Stage 08 extraction source identities differ between arms")
    audit = {name: result[2] for name, result in results.items()}
    mass_histograms = {scope: _mass_histograms(arms, selection) for scope, selection in scopes.items()}

    rows = align_points(results["cuts"][1], results["ml"][1], edges, sample_names=ARMS)
    for name, (_, _, _, metadata) in results.items():
        failures = {grid_key(key["estimator"], key["pair"], key["energy_bin"], key["mass_bin"]): diagnostic
                    for key, diagnostic in zip(metadata["failed_fit_keys"], metadata["failed_fit_diagnostics"])}
        for row in rows:
            row[f"{name}_fit_failure"] = failures.get(row["key"])
    diagnostic, replicas = _diagnostic(args, samples, exposures, period, edges, rows)
    errors = difference_errors(diagnostic)
    for row in rows:
        row["delta_run_error"] = float(errors[row["key"]]) if row["key"] in errors else None

    exposed_runs = sorted({run for run, _ in exposures})
    cutflow = selected_cutflow(samples["cuts"], samples["ml"], exposures, dict.fromkeys(runs, period),
                                edges, sample_names=ARMS)
    for row in cutflow:
        row["count_delta"] = row["ml"] - row["cuts"]
        del row["removed"], row["retention"]
    coverage = dict(Counter(row["status"] for row in rows))
    operating_point = arms["ml"].pid_operating_point
    delta = "Uncalibrated argmax hybrid minus historical period cuts" if operating_point else "ML minus cuts"
    if operating_point and operating_point.get('score_replay') and operating_point['operating_point_kind'] == 'primary':
        delta = 'Primary calibrated PID hybrid minus historical period cuts'
    report = dict(
        schema=1, profile=profile.name, period=period, sample_names=ARMS,
        input_identities=list(snapshot.identities.values()),
        cohort=_cohort_scope(arms, runs), options={"replicas": args.replicas, "seed": args.seed},
        energy_edges_gev=list(edges), phi_edges_rad=PHI_EDGES_RAD.tolist(),
        ratio_phi_bin_divisor=phi_bin_divisor(PHI_EDGES_RAD), likelihood_phi_bin_divisor=None,
        delta_definition=delta, mass_scope=MASS_SCOPE, mass_histograms=mass_histograms,
        pid_operating_point=operating_point,
        pid_candidate_routing={name: arm.pid_candidate_routing for name, arm in arms.items()},
        provenance={name: dict(reconstruction=arm.reconstruction, acquisition=arm.acquisition,
                               extraction=results[name][3], pid_policies=arm.policies)
                    for name, arm in arms.items()},
        selection_audit=audit, overlap=overlap, run_energy_state_yields=cutflow,
        stage02_preselection=dict(status="configuration_unverified", reason=STAGE02_LIMIT),
        pair_phi_counts=phi_retention(samples, edges), flux_audit=flux_audit, missing_pol_pairs=missing_pairs,
        exposure=exposure_summary(exposures), exposed_runs=exposed_runs,
        zero_yield_runs=diagnostic["zero_event_runs"], bootstrap=diagnostic,
        rows=rows, coverage=coverage,
        coverage_note=("No estimable Σ bins in either arm." if coverage == {"neither_estimable": len(rows)} else None),
        uncertainty="Per-arm errors are conditional. Delta covariance uses only complete paired run draws.",
        final_inference="suspended",
    )
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        _write_mass_pdf(output / "mass_comparison.pdf", mass_histograms, arms, scopes)
        if report["coverage_note"] is None:
            _write_sigma_pdf(output / "sigma_comparison.pdf", report)
        if replicas is not None:
            np.savez_compressed(output / "paired_replicas.npz", **replicas)
        (output / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        snapshot.verify()
    return report


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    for arm in ARMS:
        parser.add_argument(f"--{arm}-reco", type=Path, required=True)
        parser.add_argument(f"--{arm}-asymmetry-dir", type=Path, required=True)
    for field in ("flux-file", "run-manifest", "run-quality", "output-dir"):
        parser.add_argument(f"--{field}", type=Path, required=True)
    parser.add_argument("--replicas", type=int, default=0, help="paired run diagnostic, disabled by default")
    parser.add_argument("--seed", type=int, default=1208)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"compare_pid: {error}\n")
    print(f"Saved PID comparison to {args.output_dir}")


if __name__ == "__main__":
    main()
