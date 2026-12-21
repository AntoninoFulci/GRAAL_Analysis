#!/usr/bin/env python3
"""Build fresh h80 files from h70, with bounded isolated ROOT processes."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from collections import defaultdict
import hashlib
from importlib.metadata import distribution
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graal_common.io.filesystem import atomic_output_directory, sha256_file as _sha256
from graal_common.parallel import available_cpus, thread_environment, validate_workers
from graal_workflow.artifact_manifest import inventory, source_fingerprint

REPO_ROOT = Path(__file__).resolve().parents[1]
FORWARD_PID_POLICIES = ('auto', 'data_period', 'legacy_mc_etadeu_ow', 'ml')
CENTRAL_PID_POLICIES = ('auto', 'data_period', 'legacy_mc_etadeu_bgo', 'ml')
MC_CUT_DIRECTORY = REPO_ROOT / 'data/mc_pid/etadeu_v1'
XGBOOST_PID_VERSION = '3.2.0'
PID_FEATURES = {'central': (('energy', 'GeV'), ('dedx', 'MeV'), ('tof', 'ns')),
                'forward': (('dedx', 'MeV'), ('tof', 'ns'))}
PID_REGIONS = {'central': {13, 14}, 'forward': {6, 7}}
PID_ROUTE_COUNTS = ('ml_proton', 'ml_pion', 'fallback_unsupported_domain',
                    'fallback_ambiguous_score', 'fallback_invalid_signal')


def _require_pid(condition, detail):
    if not condition:
        raise ValueError(f'Invalid frozen ML PID bundle: {detail}')


def _json_object(payload):
    def unique(pairs):
        result = dict(pairs)
        _require_pid(len(result) == len(pairs), 'duplicate JSON key')
        return result

    result = json.loads(payload, object_pairs_hook=unique)
    _require_pid(isinstance(result, dict), 'manifest must be an object')
    return result


def _bundle_bytes(manifest, identity, kind, suffixes):
    name, expected = identity.get('file'), identity.get('sha256')
    _require_pid(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', name)
                 and Path(name).suffix in suffixes, f'invalid {kind} file name')
    path = (manifest.parent / name).resolve()
    _require_pid(path.parent == manifest.parent and path.is_file(), f'missing sibling {kind} file')
    payload = path.read_bytes()
    _require_pid(expected == hashlib.sha256(payload).hexdigest(), f'{kind} SHA-256 mismatch')
    return path, payload


def _xgboost_library():
    package = distribution('xgboost')
    _require_pid(package.version == XGBOOST_PID_VERSION and sys.byteorder == 'little',
                 f'requires little-endian XGBoost {XGBOOST_PID_VERSION}')
    files = [package.locate_file(file).resolve() for file in package.files or ()
             if file.name in {'libxgboost.so', 'libxgboost.dylib'}]
    _require_pid(len(files) == 1 and files[0].is_file(), 'missing or ambiguous XGBoost native library')
    return files[0]


def _finite_number(value):
    return type(value) in (int, float) and abs(value) <= sys.float_info.max and math.isfinite(value)


def _validate_pid_domain(domain, detector, known_runs):
    acquisitions, runs, regions = (domain.get(key) for key in ('acquisitions', 'runs', 'regions'))
    _require_pid(isinstance(acquisitions, list) and acquisitions and all(
        isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_]+', value) for value in acquisitions)
        and len(set(acquisitions)) == len(acquisitions), 'invalid domain acquisitions')
    _require_pid(isinstance(runs, list) and runs and all(type(run) is int and run in known_runs for run in runs)
                 and len(set(runs)) == len(runs), 'domain runs must be unique declared split runs')
    _require_pid(isinstance(regions, list) and regions, 'domain must declare supported regions')
    recorded = set()
    names = {name for name, _ in PID_FEATURES[detector]}
    for row in regions:
        _require_pid(isinstance(row, dict), 'invalid domain region')
        region, ranges, missing = (row.get(key) for key in
                                  ('type_or_association', 'feature_ranges', 'allowed_missing_features'))
        _require_pid(type(region) is int and region in PID_REGIONS[detector] and region not in recorded,
                     'invalid or duplicate central type or forward mask')
        recorded.add(region)
        _require_pid(isinstance(ranges, dict) and set(ranges) == names, 'missing or unknown feature range')
        for name, bounds in ranges.items():
            _require_pid((name == 'tof' and detector == 'central' and bounds is None)
                         or (isinstance(bounds, list) and len(bounds) == 2
                             and all(_finite_number(value) for value in bounds) and bounds[0] <= bounds[1]),
                         'invalid finite feature range')
        patterns = ([['tof']] if ranges['tof'] is None else [[]])
        _require_pid(missing == patterns or (detector == 'central' and ranges['tof'] is not None
                     and missing in ([[], ['tof']], [['tof'], []])), 'invalid observed missingness patterns')


def _load_pid_bundle(manifest, detector):
    manifest = Path(manifest).resolve(strict=True)
    payload = manifest.read_bytes()
    policy = _json_object(payload)
    _require_pid(type(policy.get('schema')) is int and policy['schema'] == 1
                 and policy.get('detector') == detector, 'unsupported schema or detector mismatch')
    sections = ('model', 'runtime', 'decision', 'domain', 'controls', 'splits', 'input_identity')
    _require_pid(all(isinstance(policy.get(key), dict) and policy[key] for key in sections),
                 'policy sections must be nonempty objects')
    model, runtime, decision, domain, controls, splits, input_identity = (policy[key] for key in sections)
    _require_pid(all(isinstance(model.get(key), str) and model[key] for key in ('name', 'version'))
                 and model.get('objective') == 'binary:logistic' and model.get('class_map') == {'0': 'pion', '1': 'proton'},
                 'model must declare binary:logistic with classes pion=0 and proton=1')
    model_path, model_bytes = _bundle_bytes(manifest, model, 'model', {'.json', '.ubj'})
    config = runtime.get('config')
    _require_pid(runtime.get('name') == 'xgboost_c_api' and runtime.get('version') == XGBOOST_PID_VERSION
                 and isinstance(config, dict), 'unsupported XGBoost runtime')
    rounds = config.get('iteration_end')
    _require_pid(type(rounds) is int and 0 < rounds <= 2**31 - 1
                 and type(config.get('nthread')) is int and type(config.get('iteration_begin')) is int
                 and config == {'device': 'cpu', 'nthread': 1, 'iteration_begin': 0,
                                'iteration_end': rounds, 'prediction': 'probability'}, 'unsupported runtime settings')
    expected_features = [dict(name=name, unit=unit, transform='identity', missingness='native_nan')
                         for name, unit in PID_FEATURES[detector]]
    _require_pid(policy.get('features') == expected_features, f'invalid {detector} feature order, units or missingness')
    thresholds = decision.get('thresholds')
    _require_pid(decision.get('rule') == 'exclusive_thresholds_else_data_period' and decision.get('fallback') == 'data_period'
                 and isinstance(thresholds, dict) and set(thresholds) == {'proton', 'pion'}
                 and all(_finite_number(value) and .5 <= value <= 1. for value in thresholds.values()),
                 'invalid exclusive thresholds or historical fallback')
    _require_pid(isinstance(controls.get('id'), str) and controls['id']
                 and controls.get('study_kind') == 'exploratory_weak_kinematic'
                 and controls.get('label_status') == 'provisional_weak_kinematic'
                 and controls.get('max_abs_residual_gev') == .02 and controls.get('min_assignment_gap_gev') == .05
                 and input_identity.get('id') == 'graal_measured_h70_pid_v1', 'unsupported study controls or input identity')
    split_path, split_bytes = _bundle_bytes(manifest, splits, 'split', {'.json'})
    split = _json_object(split_bytes)
    _require_pid(isinstance(splits.get('id'), str) and splits['id'] and split.get('id') == splits['id']
                 and isinstance(split.get('inputs'), list) and split['inputs'], 'invalid split identity')
    split_rows = []
    for row in split['inputs']:
        _require_pid(isinstance(row, dict) and type(row.get('run')) is int and 0 < row['run'] <= 2**31 - 1
                     and row.get('role') in ('training', 'tuning', 'calibration', 'test')
                     and isinstance(row.get('sha256'), str) and re.fullmatch(r'[0-9a-f]{64}', row['sha256']),
                     'invalid frozen split source row')
        split_rows.append({key: row[key] for key in ('run', 'role', 'sha256')})
    by_sha = {row['sha256']: row['run'] for row in split_rows}
    _require_pid(len(by_sha) == len(split_rows), 'duplicate split source digest')
    _validate_pid_domain(domain, detector, set(by_sha.values()))
    library = _xgboost_library()
    adapter = REPO_ROOT / '01_pre_analysis/PidXgboost.h'
    identities = {manifest: hashlib.sha256(payload).hexdigest(), model_path: model['sha256'],
                  split_path: splits['sha256'], library: _sha256(library), adapter: _sha256(adapter)}
    policy.update(name='ml', input_kind='data', bundle=dict(path=str(manifest), sha256=identities[manifest]))
    runtime.update(library=dict(path=str(library), sha256=identities[library]),
                   adapter=dict(path=str(adapter), sha256=identities[adapter]))
    splits.update(path=str(split_path), inputs=split_rows)
    return dict(policy=policy, model_bytes=model_bytes, identities=identities, runs_by_sha=by_sha)


def _load_pid_inference_cohort(manifest, bundles):
    """Authorize explicit inference inputs without changing frozen training provenance."""
    manifest = Path(manifest).resolve(strict=True)
    payload = manifest.read_bytes()
    cohort = _json_object(payload)
    expected = {'schema', 'id', 'study_kind', 'purpose', 'input_identity', 'bundle_sha256', 'inputs'}
    _require_pid(set(cohort) == expected and type(cohort['schema']) is int and cohort['schema'] == 1
                 and isinstance(cohort['id'], str) and bool(cohort['id'])
                 and cohort['study_kind'] == 'exploratory_frozen_model_transfer'
                 and cohort['purpose'] == 'uncalibrated_argmax_sensitivity'
                 and cohort['input_identity'] == 'graal_measured_h70_pid_v1',
                 'invalid inference cohort schema or study scope')
    expected_bundles = {detector: bundle['policy']['bundle']['sha256'] for detector, bundle in bundles.items()}
    _require_pid(bool(bundles) and cohort['bundle_sha256'] == expected_bundles,
                 'inference cohort must bind exactly the active frozen bundle hashes')
    _require_pid(isinstance(cohort['inputs'], list) and bool(cohort['inputs']),
                 'inference cohort inputs must be a nonempty list')
    by_source, digests, run_keys = {}, set(), set()
    for row in cohort['inputs']:
        _require_pid(isinstance(row, dict) and set(row) == {'acquisition', 'run', 'sha256'}
                     and isinstance(row['acquisition'], str)
                     and re.fullmatch(r'[A-Za-z0-9_]+', row['acquisition'])
                     and type(row['run']) is int and 0 < row['run'] <= 2**31 - 1
                     and isinstance(row['sha256'], str) and re.fullmatch(r'[0-9a-f]{64}', row['sha256']),
                     'invalid inference cohort source identity')
        key, run_key = (row['acquisition'], row['sha256']), (row['acquisition'], row['run'])
        _require_pid(row['sha256'] not in digests and run_key not in run_keys,
                     'duplicate inference cohort source digest or acquisition/run')
        for bundle in bundles.values():
            known_run = bundle['runs_by_sha'].get(row['sha256'])
            known_digests = {item['sha256'] for item in bundle['policy']['splits']['inputs']
                             if item['run'] == row['run']}
            _require_pid((known_run is None or known_run == row['run'])
                         and (not known_digests or row['sha256'] in known_digests),
                         'inference cohort source conflicts with the frozen split identity')
        by_source[key] = row['run']
        digests.add(row['sha256'])
        run_keys.add(run_key)
    provenance = dict(cohort, path=str(manifest), sha256=hashlib.sha256(payload).hexdigest(),
                      scope='explicit_frozen_model_transfer')
    return dict(policy=provenance, path=manifest, runs_by_source=by_source)


def _validate_pid_inference_inputs(cohort, groups, source_digests):
    selected = [(name, source_digests[str(path)]) for name, paths in groups.items() for path in paths]
    _require_pid(len(selected) == len(set(selected))
                 and set(selected) == set(cohort['runs_by_source']),
                 'inference cohort must exactly match selected source digests and acquisitions')
    import uproot
    for name, paths in groups.items():
        for path in paths:
            run = cohort['runs_by_source'][name, source_digests[str(path)]]
            with uproot.open(path) as source:
                _require_pid(source['h70'].num_entries > 0,
                             'inference cohort contains an empty h70 source')
                for block in source['h70'].iterate(['Idrun'], step_size='16 MB', library='np'):
                    _require_pid(bool((block['Idrun'] == run).all()),
                                 'inference cohort run differs from the measured h70 source')


def _input_kind(path):
    """Recognize the embedded producer marker, never a run or filename."""
    import uproot
    try:
        with uproot.open(path) as source:
            if 'h70' not in source:
                raise ValueError('missing h70 tree')
            metadata = json.loads(str(source['metadata'])) if 'metadata' in source else {}
            if not isinstance(metadata, dict):
                raise ValueError('metadata must be an object')
    except Exception as error:
        raise ValueError(f'Invalid h70 identity for {path}: {error}') from error
    return 'geant4_mc' if metadata.get('mode') == 'measured_h70_diagnostic' else 'data'


def _resolve_forward_pid(paths, requested):
    kinds = {_input_kind(path) for path in paths}
    if len(kinds) != 1:
        raise ValueError('mixed MC/data h70 inputs within one acquisition')
    kind = kinds.pop()
    if requested == 'ml' and kind != 'data':
        raise ValueError('Frozen hybrid PID requires measured h70')
    if requested == 'legacy_mc_etadeu_ow' and kind != 'geant4_mc':
        raise ValueError('legacy MC forward PID requires the embedded Geant4 h70 marker')
    name = ('legacy_mc_etadeu_ow' if kind == 'geant4_mc' else 'data_period') if requested == 'auto' else requested
    policy = {'name': name, 'requested': requested, 'input_kind': kind,
              'marker': 'metadata.mode=measured_h70_diagnostic' if kind == 'geant4_mc' else None,
              'historical_comparison_override': kind == 'geant4_mc' and requested == 'data_period'}
    if name == 'legacy_mc_etadeu_ow':
        policy.update(algorithm='legacy_binary32_nearest_300', precedence='pion_first',
                      charged_masks=[6, 7],
                      proton_gate='Tof_trf * CLIGHT * 1e-9 > 301.53 cm; existing beta validity retained')
    else:
        policy.update(algorithm='TCutG', precedence='independent_proton_and_pion',
                      charged_mask_rule='Iass_trf != 1; existing period exclusions retained',
                      proton_gate='existing forward beta validity',
                      cut_source_policy='existing run-dependent CutManager mapping')
    return policy


def _resolve_central_pid(paths, requested):
    kinds = {_input_kind(path) for path in paths}
    if len(kinds) != 1:
        raise ValueError('mixed MC/data h70 inputs within one acquisition')
    kind = kinds.pop()
    if requested == 'ml' and kind != 'data':
        raise ValueError('Frozen hybrid PID requires measured h70')
    if requested == 'legacy_mc_etadeu_bgo' and kind != 'geant4_mc':
        raise ValueError('legacy MC central PID requires the embedded Geant4 h70 marker')
    name = ('legacy_mc_etadeu_bgo' if kind == 'geant4_mc' else 'data_period') if requested == 'auto' else requested
    policy = {'name': name, 'requested': requested, 'input_kind': kind,
              'marker': 'metadata.mode=measured_h70_diagnostic' if kind == 'geant4_mc' else None,
              'precedence': 'proton_first', 'charged_types': [13, 14],
              'historical_comparison_override': kind == 'geant4_mc' and requested == 'data_period'}
    if name == 'legacy_mc_etadeu_bgo':
        policy['algorithm'] = 'legacy_binary32_nearest_300'
    else:
        policy.update(algorithm='TCutG', cut_source_policy='existing run-dependent CutManager mapping')
    return policy


def _legacy_pid_sources():
    # Historical algorithm, modern inputs. Source identities embedded in JSON
    # are documentary; the archived originals are never opened at runtime.
    return [MC_CUT_DIRECTORY / name for name in ('proton_ow_sim.json', 'pion_ow_sim.json')]


def _legacy_central_pid_sources():
    return [MC_CUT_DIRECTORY / name for name in ('proton_bgo_sim.json', 'pion_bgo_sim.json')]


def _hybrid_worker_code(models, quote):
    if not models:
        return '', '', 'nullptr', 'nullptr'
    include = f'#include {quote(REPO_ROOT / "01_pre_analysis/PidXgboost.h")}\n'
    library = next(iter(models.values()))['policy']['runtime']['library']['path']
    body = f'graal::pid::XgboostApi runtime({quote(library)});\n'
    pointers = {}
    for detector in ('central', 'forward'):
        pointers[detector] = 'nullptr'
        if detector not in models:
            continue
        model = models[detector]
        policy = quote(json.dumps(model['policy'], allow_nan=False))
        body += (f'graal::pid::XgboostPid {detector}_model(runtime, {quote(model["snapshot"])}, '
                 f'nlohmann::json::parse({policy}), graal::pid::Detector::{detector.title()}, '
                 f'{model["source_run"]});\n'
                 f'const auto {detector}_adapter = {detector}_model.AsAdapter();\n')
        pointers[detector] = f'&{detector}_adapter'
    return include, body, pointers['central'], pointers['forward']


def _effective_pid_policy(policy):
    return dict(policy, requested='ml', algorithm=policy['runtime']['name'],
                precedence='exclusive_model_decision_or_data_period')


def _replay_worker_code(models, receipts, source, source_sha256, declaration_sha256, scratch, quote):
    include = f'#include {quote(REPO_ROOT / "01_pre_analysis/PidScoreReplay.h")}\n'
    body, finish, pointers = '', '', dict(central='nullptr', forward='nullptr')
    for detector, model in models.items():
        policy = quote(json.dumps(model['policy'], allow_nan=False))
        body += (f'graal::pid::ScoreReplayPid {detector}_model({quote(scratch / (detector + ".pid-replay"))}, '
                 f'{quote(source)}, {quote(source_sha256)}, {quote(declaration_sha256)}, '
                 f'{quote(receipts[detector]["payload"]["data_sha256"])}, nlohmann::json::parse({policy}), '
                 f'graal::pid::Detector::{detector.title()}, {model["source_run"]});\n'
                 f'const auto {detector}_adapter = {detector}_model.AsAdapter();\n')
        finish += f'{detector}_model.Finish();\n'
        pointers[detector] = f'&{detector}_adapter'
    return include, body, pointers['central'], pointers['forward'], finish


def _candidate_counts(shard, models, states):
    if not models:
        return []
    record = json.loads(shard['preanalysis_provenance'].member('fTitle'))
    for detector, model in models.items():
        if record.get(f'{detector}_pid_policy') != _effective_pid_policy(model['policy']):
            raise ValueError(f'Shard {detector} PID policy differs from the frozen policy')
    rows = record['pid_candidate_counts']
    runs = {row['run'] for row in states if row['input'] > row['skipped_no_tagger']}
    seen = set()
    if not isinstance(rows, list):
        raise ValueError('Missing shard candidate route counts')
    for row in rows:
        key = (row['detector'], row['run'], row['type_or_association'])
        total = row['candidates']
        if (key in seen or key[0] not in models or key[1] not in runs or type(key[2]) is not int
                or type(total) is not int or total <= 0 or any(
                    type(row[name]) is not int or row[name] < 0 for name in PID_ROUTE_COUNTS)
                or sum(row[name] for name in PID_ROUTE_COUNTS) != total):
            raise ValueError('Invalid shard candidate route counts')
        seen.add(key)
    return rows


def _validate_tagged_states(raw, converted):
    """Each shard preserves h70 order after discarding events without a tagger."""
    import numpy as np

    tagged = raw['Ncstrip'] > 0
    for source, target in (('Idrun', 'RunNumber'), ('Ipol', 'Polarization')):
        if not np.array_equal(raw[source][tagged], converted[target]):
            raise ValueError(f'h80 {target} differs from tagged h70 {source}')


def _convert(task):
    source, target, raw_root, cuts, scratch, forward_pid_policy, central_pid_policy = task[:7]
    models = task[7] if len(task) > 7 else {}
    macro = scratch / 'convert.C'
    macro.parent.mkdir(parents=True)
    quote = lambda value: json.dumps(str(value), ensure_ascii=False)
    replay = task[8] if len(task) > 8 else None
    receipts, finish = None, ''
    if replay:
        from scripts.pid_score_replay import score_source
        receipts = score_source(source, scratch, replay['deployment'], replay['sha256'],
            {d: m['policy'] for d, m in models.items()}, replay['source_sha256'], replay['source_run'])
        include, models_code, central_adapter, forward_adapter, finish = _replay_worker_code(
            models, receipts, source, replay['source_sha256'], replay['sha256'], scratch, quote)
    else:
        include, models_code, central_adapter, forward_adapter = _hybrid_worker_code(models, quote)
    macro.write_text(
        f'#include {quote(REPO_ROOT / "01_pre_analysis/PreAnalysis.C")}\n'
        f'{include}'
        'void convert() { try {\n'
        f'{models_code}'
        f'BuildCutMap({quote(raw_root)}, {quote(cuts)});\n'
        f'PreAnalysis({quote(source)}, {quote(target)}, {quote(forward_pid_policy)}, '
        f'{quote(MC_CUT_DIRECTORY)}, {quote(central_pid_policy)}, {central_adapter}, {forward_adapter});\n'
        f'{finish}'
        '} catch (const std::exception &error) { std::cerr << error.what() << std::endl; gSystem->Exit(1); } }\n'
    )
    log = scratch / 'root.log'
    with log.open('w') as stream:
        result = subprocess.run(['root', '-l', '-b', '-q', str(macro)],
                                env={**os.environ, **thread_environment(1)},
                                stdout=stream, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise RuntimeError(f'Pre-analysis failed for {source}:\n{log.read_text()[-6000:]}')
    import uproot
    try:
        with uproot.open(target) as file:
            written = int(file['h80'].num_entries)
            skipped = int(file['preanalysis_skipped_no_tagger'].member('fVal'))
            converted = file['h80'].arrays(['RunNumber', 'Polarization'], library='np')
        with uproot.open(source) as file:
            inputs = int(file['h70'].num_entries)
            arrays = file['h70'].arrays(['Idrun', 'Ipol', 'Ncstrip'], library='np')
            _validate_tagged_states(arrays, converted)
            import numpy as np
            pairs = np.column_stack((arrays['Idrun'], arrays['Ipol']))
            states = []
            for run, polarization in np.unique(pairs, axis=0):
                mask = (arrays['Idrun'] == run) & (arrays['Ipol'] == polarization)
                states.append({'run': int(run), 'polarization': int(polarization),
                               'input': int(np.count_nonzero(mask)),
                               'skipped_no_tagger': int(np.count_nonzero(mask & (arrays['Ncstrip'] == 0)))})
        if written + skipped != inputs:
            raise ValueError(f'event accounting mismatch: {written}+{skipped}!={inputs}')
        if models:
            with uproot.open(target) as file:
                candidate_counts = _candidate_counts(file, models, states)
            if receipts is not None:
                expected_routes = [dict(detector=detector, **row) for detector, receipt in receipts.items()
                                   for row in receipt['payload']['route_counts']]
                key = lambda row: (row['detector'], row['run'], row['type_or_association'])
                if sorted(candidate_counts, key=key) != sorted(expected_routes, key=key):
                    raise ValueError('Native replay route counts differ from scored candidates')
    except Exception as exc:
        raise RuntimeError(f'Invalid pre-analysis output for {source}: {exc}') from exc
    result = {'source': str(source), 'shard': str(target), 'input': inputs,
              'written': written, 'skipped_no_tagger': skipped, 'input_run_states': states}
    if models:
        result['pid_candidate_counts'] = candidate_counts
    if receipts is not None:
        result['pid_replay_receipts'] = receipts
    return result


def _merge(output, records, provenance):
    import ROOT
    # Previous in-process selectors may leave ROOT's global pool enabled.
    # This writer owns a serial merge; inherited basket flushing is unsafe.
    ROOT.DisableImplicitMT()
    merger = ROOT.TFileMerger(False)
    output_args = (str(output), 'RECREATE')
    if records:
        first = ROOT.TFile.Open(records[0]['shard'], 'READ')
        if not first:
            raise RuntimeError(f'Cannot open {records[0]["shard"]}')
        try:
            if first.IsZombie():
                raise RuntimeError(f'Cannot open {records[0]["shard"]}')
            # ROOT treats default settings 1 and explicit ZLIB 101 as different,
            # causing a full tree rewrite unless the input setting is preserved.
            output_args += (first.GetCompressionSettings(),)
        finally:
            first.Close()
    if not merger.OutputFile(*output_args):
        raise RuntimeError(f'Cannot create {output}')
    try:
        for record in records:
            if not merger.AddFile(record['shard']):
                raise RuntimeError(f'Cannot add {record["shard"]}')
        if not merger.Merge():
            raise RuntimeError(f'Cannot merge {output}')
    finally:
        merger.CloseOutputFile()
    file = ROOT.TFile.Open(str(output), 'UPDATE')
    try:
        tree = file.Get('h80')
        expected = sum(row['written'] for row in records)
        if not tree or tree.GetEntries() != expected:
            raise RuntimeError('Merged h80 event count mismatch')
        skipped = sum(row['skipped_no_tagger'] for row in records)
        ROOT.TParameter('Long64_t')('preanalysis_skipped_no_tagger', skipped).Write('', ROOT.TObject.kOverwrite)
        ROOT.TNamed('preanalysis_provenance', json.dumps(provenance, sort_keys=True)).Write('', ROOT.TObject.kOverwrite)
    finally:
        file.Close()


def run(raw_dir: Path, output_dir: Path, *, cpus: int = 1, cuts_dir: Path | None = None,
        forward_pid_policy: str = 'auto', central_pid_policy: str = 'auto',
        forward_pid_bundle: Path | None = None, central_pid_bundle: Path | None = None,
        pid_inference_cohort: Path | None = None, pid_replay_declaration: Path | None = None,
        pid_replay_declaration_sha256: str | None = None):
    validate_workers(cpus)
    if forward_pid_policy not in FORWARD_PID_POLICIES:
        raise ValueError(f'Unknown forward PID policy: {forward_pid_policy}')
    if central_pid_policy not in CENTRAL_PID_POLICIES:
        raise ValueError(f'Unknown central PID policy: {central_pid_policy}')
    requests = {'central': (central_pid_policy, central_pid_bundle),
                'forward': (forward_pid_policy, forward_pid_bundle)}
    replay = None
    if pid_replay_declaration is not None:
        if any((central_pid_bundle, forward_pid_bundle, pid_inference_cohort)):
            raise ValueError('Replay declaration is exclusive with old PID bundles and inference cohort')
        from scripts.pid_score_replay import load_deployment
        replay = load_deployment(pid_replay_declaration, pid_replay_declaration_sha256)
        if replay['detector_policies'] != {d: p for d, (p, _) in requests.items()}:
            raise ValueError('Detector PID policies must exactly match the frozen replay declaration')
    elif pid_replay_declaration_sha256 is not None:
        raise ValueError('Replay SHA-256 requires a replay declaration')
    bundles = {}
    for detector, (policy, bundle) in requests.items():
        if policy == 'ml' and bundle is None and replay is None:
            raise ValueError(f'{detector} ML PID requires a frozen model bundle')
        if bundle is not None and policy != 'ml':
            raise ValueError(f'{detector} PID bundle requires the ml policy')
        if bundle is not None:
            bundles[detector] = _load_pid_bundle(bundle, detector)
    cohort = _load_pid_inference_cohort(pid_inference_cohort, bundles) if pid_inference_cohort is not None else None
    if cohort:
        for bundle in bundles.values():
            bundle['policy']['inference_cohort'] = cohort['policy']
    raw_dir, output_dir = Path(raw_dir).resolve(), Path(output_dir).absolute()
    cuts = Path(cuts_dir or REPO_ROOT / '01_pre_analysis/cuts').resolve()
    if output_dir.exists():
        raise FileExistsError(f'Use a new h80 output directory: {output_dir}')
    if not cuts.is_dir() or not raw_dir.is_dir():
        raise ValueError('Raw and cut directories must exist')
    groups = {folder.name: sorted(folder.glob('*.root')) for folder in sorted(raw_dir.iterdir()) if folder.is_dir()}
    groups = {name: paths for name, paths in groups.items() if paths}
    if not groups:
        raise ValueError('No h70 files under acquisition subdirectories')
    if shutil.which('root') is None:
        raise RuntimeError('ROOT executable not found')
    alias_targets = {path: path.resolve() for paths in groups.values() for path in paths}
    input_snapshot = inventory(alias_targets.values())
    inputs = [{**item, 'sha256': _sha256(item['path'])} for item in input_snapshot]
    hashes_by_path = {item['path']: item['sha256'] for item in inputs}
    source_digests = {str(path): hashes_by_path[str(target)] for path, target in alias_targets.items()}
    if cohort:
        _validate_pid_inference_inputs(cohort, groups, source_digests)
    if replay:
        from scripts.pid_score_replay import validate_inputs
        validate_inputs(replay, groups, source_digests)
    policies = {name: _resolve_forward_pid(paths, forward_pid_policy) for name, paths in groups.items()}
    central_policies = {name: _resolve_central_pid(paths, central_pid_policy) for name, paths in groups.items()}
    detector_policies = {'central': central_policies, 'forward': policies}
    for detector, bundle in bundles.items():
        for name in groups:
            detector_policies[detector][name] = _effective_pid_policy(bundle['policy'])
    if replay:
        for detector, item in replay['detectors'].items():
            if item['policy'] == 'data_period':
                continue
            for name in groups:
                descriptor = dict(item['policy'], replay_declaration=dict(
                    path=str(Path(pid_replay_declaration).resolve()), sha256=pid_replay_declaration_sha256))
                detector_policies[detector][name] = _effective_pid_policy(descriptor)
    for name, policy in policies.items():
        policy['central_pid_policy'] = central_policies[name]['name']
    common_sources = [REPO_ROOT / '01_pre_analysis' / name for name in
                      ('PreAnalysis.C', 'PreAnalysis.h', 'RawTrackContract.h',
                       'CutManager.h', 'LegacyForwardPid.h', 'PidBoundary.h')]
    common_sources.append(Path(__file__).resolve())
    uses_mc = any(policy['name'] == 'legacy_mc_etadeu_ow' for policy in policies.values())
    legacy_sources = _legacy_pid_sources() if uses_mc else []
    uses_central_mc = any(policy['name'] == 'legacy_mc_etadeu_bgo' for policy in central_policies.values())
    central_sources = _legacy_central_pid_sources() if uses_central_mc else []
    source_paths = list(dict.fromkeys([*common_sources, *sorted(cuts.glob('*.cpp')),
                                      *legacy_sources, *central_sources]))
    sources = inventory(source_paths)
    source_hash = source_fingerprint(Path(item['path']) for item in sources)
    for policy in policies.values():
        policy_sources = [*common_sources, *sorted(cuts.glob('*.cpp'))]
        if policy['name'] == 'legacy_mc_etadeu_ow':
            policy_sources += legacy_sources
            # Capture detailed identities after the authoritative source snapshot;
            # its final recheck rejects edits during this metadata capture too.
            policy['cut_sources'] = [
                {'path': str(path.resolve()), 'sha256': _sha256(path)}
                for path in legacy_sources[:2]]
        policy['source_sha256'] = source_fingerprint(policy_sources)
    for policy in central_policies.values():
        policy_sources = [*common_sources, *sorted(cuts.glob('*.cpp'))]
        if policy['name'] == 'legacy_mc_etadeu_bgo':
            policy_sources += central_sources
            policy['cut_sources'] = [
                {'path': str(path.resolve()), 'sha256': _sha256(path)}
                for path in central_sources[:2]]
        policy['source_sha256'] = source_fingerprint(policy_sources)
    with atomic_output_directory(output_dir, overwrite=False) as staging:
        with tempfile.TemporaryDirectory(prefix='graal-h70-') as temporary:
            scratch = Path(temporary)
            snapshots = {name: scratch / f'{name}.ubj' for name in bundles}
            for detector, bundle in bundles.items():
                snapshots[detector].write_bytes(bundle['model_bytes'])
            tasks, names = [], []
            for name, paths in groups.items():
                for source in paths:
                    index = len(tasks)
                    models = {}
                    replay_task = None
                    for detector, bundle in bundles.items():
                        policy = detector_policies[detector][name]
                        domain = policy['domain']
                        if cohort:
                            source_run = cohort['runs_by_source'][name, source_digests[str(source)]]
                        else:
                            split_run = bundle['runs_by_sha'].get(source_digests[str(source)])
                            source_run = split_run if name in domain['acquisitions'] and split_run in domain['runs'] else 0
                        models[detector] = dict(policy=policy, snapshot=snapshots[detector], source_run=source_run)
                    if replay:
                        source_row = next(row for row in replay['inference_inputs']
                            if row['acquisition'] == name and row['sha256'] == source_digests[str(source)])
                        for detector, item in replay['detectors'].items():
                            if item['policy'] != 'data_period':
                                models[detector] = dict(policy=detector_policies[detector][name], source_run=source_row['run'])
                        replay_task = dict(deployment=replay, sha256=pid_replay_declaration_sha256,
                            source_sha256=source_digests[str(source)], source_run=source_row['run'])
                    task = (source, scratch / f'{index}.root', raw_dir, cuts, scratch / str(index),
                            policies[name]['name'], central_policies[name]['name'])
                    tasks.append((*task, models, replay_task) if replay_task else (*task, models) if models else task)
                    names.append(name)
            scoring_limits, torch_runtime, previous_torch_threads = nullcontext(), None, None
            if replay:
                from threadpoolctl import threadpool_limits
                scoring_limits = threadpool_limits(limits=1)
                if replay['family'] in ('mlp', 'resnet', 'transformer'):
                    import torch as torch_runtime
                    previous_torch_threads = torch_runtime.get_num_threads()
                    torch_runtime.set_num_threads(1)
            try:
                with scoring_limits, ThreadPoolExecutor(max_workers=min(cpus, len(tasks))) as pool:
                    rows = list(pool.map(_convert, tasks))
            finally:
                if torch_runtime is not None:
                    torch_runtime.set_num_threads(previous_torch_threads)
            for row in rows:
                row['source_sha256'] = source_digests[row['source']]
            provenance = {'schema': 1, 'tagger_policy': 'discard_zero', 'cpus': cpus,
                          'inputs': inputs, 'sources': sources, 'source_sha256': source_hash,
                          'forward_pid_policies': policies,
                          'central_pid_policies': central_policies,
                          'counts': [{k: v for k, v in row.items() if k != 'shard'} for row in rows]}
            if replay:
                # Embed the exact small frozen document so downstream comparisons
                # can authenticate producer provenance without server-local models.
                provenance['pid_replay_declaration'] = dict(
                    path=str(Path(pid_replay_declaration).resolve()), sha256=pid_replay_declaration_sha256,
                    document=Path(pid_replay_declaration).read_text())
            for name in groups:
                selected = [row for group, row in zip(names, rows) if group == name]
                by_state = defaultdict(lambda: {'input': 0, 'skipped_no_tagger': 0})
                for record in selected:
                    for state in record['input_run_states']:
                        counts = by_state[(state['run'], state['polarization'])]
                        for key in counts:
                            counts[key] += state[key]
                states = [{'run': run, 'polarization': pol, **counts}
                          for (run, pol), counts in sorted(by_state.items())]
                _merge(staging / f'pre_analisi_{name}.root', selected,
                       {**provenance, 'acquisition': name, 'input_run_states': states,
                        'forward_pid_policy': policies[name], 'central_pid_policy': central_policies[name]})
            if (input_snapshot != inventory(sorted(raw_dir.glob('*/*.root')))
                    or any(path.resolve() != target for path, target in alias_targets.items())
                    or any(_sha256(item['path']) != item['sha256'] for item in inputs)):
                raise RuntimeError('Raw inputs changed during pre-analysis')
            current_sources = list(dict.fromkeys([*common_sources, *sorted(cuts.glob('*.cpp')),
                                                  *legacy_sources, *central_sources]))
            if source_hash != source_fingerprint(current_sources):
                raise RuntimeError('Pre-analysis sources changed during execution')
            for detector, bundle in bundles.items():
                if (any(_sha256(path) != digest for path, digest in bundle['identities'].items())
                        or _sha256(snapshots[detector]) != bundle['policy']['model']['sha256']):
                    raise RuntimeError(f'Frozen {detector} PID bundle or runtime changed during conversion')
            if cohort and _sha256(cohort['path']) != cohort['policy']['sha256']:
                raise RuntimeError('PID inference cohort changed during conversion')
            if replay:
                # Revalidate declaration, runtime, control sources and model bytes after native replay too.
                load_deployment(pid_replay_declaration, pid_replay_declaration_sha256)
            (staging / 'preanalysis_manifest.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(f'h80 complete: {output_dir}; written={sum(r["written"] for r in rows)} skipped_no_tagger={sum(r["skipped_no_tagger"] for r in rows)}')
    return provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--cuts-dir', type=Path)
    parser.add_argument('--cpus', type=int, default=available_cpus())
    parser.add_argument('--forward-pid-policy', choices=FORWARD_PID_POLICIES, default='auto')
    parser.add_argument('--central-pid-policy', choices=CENTRAL_PID_POLICIES, default='auto')
    parser.add_argument('--forward-pid-bundle', type=Path, help='frozen JSON bundle for forward ml PID')
    parser.add_argument('--central-pid-bundle', type=Path, help='frozen JSON bundle for central ml PID')
    parser.add_argument('--pid-inference-cohort', type=Path,
                        help='explicit SHA-bound inference cohort for frozen ML PID transfer')
    parser.add_argument('--pid-replay-declaration', type=Path, help='frozen completed-model score replay declaration')
    parser.add_argument('--pid-replay-declaration-sha256', help='required SHA-256 of replay declaration')
    args = parser.parse_args()
    run(args.raw_dir, args.output_dir, cpus=args.cpus, cuts_dir=args.cuts_dir,
        forward_pid_policy=args.forward_pid_policy, central_pid_policy=args.central_pid_policy,
        forward_pid_bundle=args.forward_pid_bundle, central_pid_bundle=args.central_pid_bundle,
        pid_inference_cohort=args.pid_inference_cohort, pid_replay_declaration=args.pid_replay_declaration,
        pid_replay_declaration_sha256=args.pid_replay_declaration_sha256)


if __name__ == '__main__':
    main()
