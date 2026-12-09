#!/usr/bin/env python3
"""Freeze completed-model PID deployments and spool bounded raw-h70 score batches.

This is an inference adapter, not the weak-label extractor: it visits every charged
candidate the native Stage 01 adapter visits, regardless of event multiplicity.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import evaluate_pid_full as evaluation

full, extended, old, require = evaluation.full, evaluation.extended, evaluation.old, evaluation.require
RUNTIME = 'python_batch_score_replay'
MAGIC = b'GRAALPR1'
HEADER = struct.Struct('<8sIIQ32s32s32s')
RECORD = struct.Struct('<qiii5fdB')
RAW_NAMES = ('energy', 'dedx', 'tof', 'theta', 'phi')
UNITS = {'energy': 'GeV', 'dedx': 'MeV', 'tof': 'ns'}
ROUTES = ('ml_proton', 'ml_pion', 'fallback_unsupported_domain',
          'fallback_ambiguous_score', 'fallback_invalid_signal')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(path):
    return extended._hash_file(Path(path))


def _cohort(value):
    require(value.get('schema') == 1 and isinstance(value.get('inputs'), list) and value['inputs'],
            'inference cohort requires nonempty explicit inputs')
    keys, digests, runs, paths = set(), set(), set(), set()
    rows = []
    for row in value['inputs']:
        require(isinstance(row, dict) and set(row) in (
            {'acquisition', 'run', 'sha256'}, {'acquisition', 'run', 'sha256', 'path'})
            and isinstance(row.get('acquisition'), str) and re.fullmatch(r'[A-Za-z0-9_]+', row['acquisition'])
            and type(row.get('run')) is int and 0 < row['run'] <= 2**31 - 1
            and extended._sha(row.get('sha256')), 'invalid inference source identity')
        key = (row['acquisition'], row['sha256']); run = (row['acquisition'], row['run'])
        require(key not in keys and row['sha256'] not in digests and run not in runs,
                'duplicate inference source or acquisition/run')
        if 'path' in row:
            require(isinstance(row['path'], str) and Path(row['path']).is_absolute()
                    and row['path'] not in paths, 'invalid or duplicate inference source path')
            paths.add(row['path'])
        keys.add(key); digests.add(row['sha256']); runs.add(run); rows.append(dict(row))
    return rows


def _sources(inputs):
    root = Path(__file__).resolve().parents[1]
    paths = {Path(__file__).resolve(), root / '01_pre_analysis/PidScoreReplay.h',
             root / '01_pre_analysis/PidBoundary.h', *full._source_paths()}
    return {str(p): evaluation._track(inputs, p) for p in sorted(paths)}


def _build(args):
    inputs = full.StreamInputs()
    declaration = evaluation._declaration(inputs, args.evaluation_declaration, args.evaluation_declaration_sha256)
    calibration = evaluation._calibration(inputs, SimpleNamespace(calibration=args.calibration,
        calibration_sha256=args.calibration_sha256, declaration_sha256=args.evaluation_declaration_sha256), declaration)
    # Bind the actual evaluator and heldout control provenance as well as its aggregate.
    calibrated_cells = {}
    for identity in calibration['parts']:
        part = evaluation._bound(inputs, identity['path'], identity['sha256'])
        require(part.get('role') == 'calibration' and part.get('status') == 'complete'
                and part.get('declaration_sha256') == args.evaluation_declaration_sha256
                and not calibrated_cells.keys() & part['cells'].keys(), 'calibration parts differ')
        calibrated_cells.update(part['cells'])
        for p, h in part['source_sha256'].items():
            evaluation._track(inputs, p, h)
    require(calibrated_cells == calibration['cells'], 'calibration aggregate differs from its parts')
    evaluation._track(inputs, calibration['heldout']['path'], calibration['heldout']['sha256'])
    cohort = _cohort(evaluation._bound(inputs, args.inference_cohort, args.inference_cohort_sha256))
    require(args.family in extended.FAMILIES, 'inactive PID model family')
    require(math.isfinite(args.fraction) and 0 < args.fraction <= 1, 'invalid model fraction')
    require(args.operating_point in ('primary', 'uncalibrated_argmax_sensitivity'), 'unknown operating point')
    fraction = format(args.fraction, '.12g')
    policies = {d: getattr(args, f'{d}_pid_policy') for d in old.FEATURES}
    require(set(policies.values()) <= {'ml', 'data_period'} and 'ml' in policies.values(),
            'explicit ml/data_period detector policies required, with at least one active detector')
    known_runs = {s['source_sha256']: s['run'] for s in declaration['training_sources']}
    for row in cohort:
        require(known_runs.get(row['sha256'], row['run']) == row['run'], 'inference/training source run conflict')
        known_hashes = {s['source_sha256'] for s in declaration['training_sources'] if s['run'] == row['run']}
        require(not known_hashes or row['sha256'] in known_hashes, 'inference source conflicts with training run')
    detectors = {}
    for detector, requested in policies.items():
        key = '/'.join((args.family, detector, fraction))
        require(key in declaration['cells'], f'model cell not declared: {key}')
        training, cell = declaration['cells'][key], calibration['cells'][key]
        if requested == 'data_period':
            detectors[detector] = dict(policy='data_period', cell=key,
                                      training_status=training['status'], reason=training.get('reason', 'explicit_historical_policy'))
            continue
        require(training['status'] == 'complete',
                f'{detector} model is not estimable; explicitly declare data_period')
        if args.operating_point == 'primary':
            require(cell.get('status') == 'complete' and cell['primary_eligible'] is True and cell.get('thresholds') is not None,
                    f'{detector} primary calibration gate failed; primary deployment forbidden')
            thresholds = cell['thresholds']
        else:
            require(declaration['sensitivity'] == evaluation.SENSITIVITY, 'sensitivity was not predeclared')
            require(cell.get('status') in ('complete', 'not_estimable'), 'incomplete calibration decision')
            thresholds = evaluation.SENSITIVITY['thresholds']
        artifact = training['artifact']
        evaluation._track(inputs, artifact['path'], artifact['sha256'])
        require(extended._versions([args.family]) == training['training_runtime'],
                'prediction runtime differs from frozen training runtime')
        policy = dict(name='ml', model=dict(name=args.family, version='completed_training_v1', **artifact),
            runtime=dict(name=RUNTIME, version='1', config=dict(family=args.family,
                         versions=training['training_runtime'], batch_candidates=full.BATCH,
                         estimator_threads=1, device='cpu')),
            features=[dict(name=n, unit=UNITS[n], transform='frozen_model_preprocessing', missingness='finite_required')
                      for n in old.FEATURES[detector]],
            decision=dict(rule='exclusive_thresholds_else_data_period', thresholds=thresholds, fallback='data_period',
                          exact_half='data_period'),
            domain=dict(regions=declaration['domains'][detector], acquisitions=sorted({r['acquisition'] for r in cohort}),
                        runs=sorted({r['run'] for r in cohort})),
            controls=dict(id='completed_pid_replay_v1', study_kind='exploratory_weak_kinematic',
                label_status=old.LABEL_STATUS, operating_point_kind=args.operating_point,
                calibration_gate_passed=cell['primary_eligible'],
                primary_calibration_receipt_sha256=args.calibration_sha256,
                diagnostic_protocol_sha256=args.evaluation_declaration_sha256),
            splits=dict(id='completed_training_receipt_v1', training_receipt=training['training_receipt'],
                        prepared=declaration['prepared'], training_sources=declaration['training_sources']),
            input_identity=dict(id='graal_measured_h70_pid_v1', features='raw_pre_cut', units=UNITS),
            inference_cohort=dict(path=str(args.inference_cohort.resolve()), sha256=args.inference_cohort_sha256))
        detectors[detector] = dict(cell=key, training=training, policy=policy)
    result = dict(schema=1, status='frozen_before_replay', kind='completed_pid_score_replay', family=args.family,
        fraction=fraction, operating_point=args.operating_point, detector_policies=policies, detectors=detectors,
        evaluation_declaration=dict(path=str(args.evaluation_declaration.resolve()), sha256=args.evaluation_declaration_sha256),
        calibration=dict(path=str(args.calibration.resolve()), sha256=args.calibration_sha256),
        inference_cohort=dict(path=str(args.inference_cohort.resolve()), sha256=args.inference_cohort_sha256),
        inference_inputs=cohort, source_sha256=_sources(inputs),
        evaluation_seen_before=declaration['evaluation_seen_before'], label_status=old.LABEL_STATUS)
    result['input_sha256'] = {str(p): h for p, h in inputs.hashes.items()}
    inputs.verify()
    return result


def load_deployment(path, expected_sha256):
    path = Path(path).resolve()
    inputs = full.StreamInputs()
    record = evaluation._bound(inputs, path, expected_sha256)
    require(record.get('schema') == 1 and record.get('status') == 'frozen_before_replay'
            and record.get('kind') == 'completed_pid_score_replay', 'invalid replay declaration')
    for p, h in record['input_sha256'].items():
        evaluation._track(inputs, p, h)
    args = dict(family=record['family'], fraction=float(record['fraction']), operating_point=record['operating_point'])
    for field in ('evaluation_declaration', 'calibration', 'inference_cohort'):
        args[field] = Path(record[field]['path']); args[f'{field}_sha256'] = record[field]['sha256']
    args.update({f'{d}_pid_policy': p for d, p in record['detector_policies'].items()})
    require(_build(SimpleNamespace(**args)) == record, 'replay declaration differs from authenticated controls')
    inputs.verify()
    return record


def validate_inputs(deployment, groups, source_digests):
    expected = {(r['acquisition'], r['sha256']): r for r in deployment['inference_inputs']}
    actual = [(name, source_digests[str(path)]) for name, paths in groups.items() for path in paths]
    require(len(actual) == len(set(actual)) and set(actual) == set(expected),
            'replay inference cohort must exactly match selected sources')
    for name, paths in groups.items():
        for path in paths:
            row = expected[name, source_digests[str(path)]]
            require('path' not in row or Path(row['path']).resolve() == path.resolve(),
                    'inference source path differs')


def route(score, status, thresholds):
    if status:
        require(status in (1, 3), 'unknown replay disposition')
        return 'fallback_unsupported_domain' if status == 1 else 'fallback_invalid_signal'
    require(math.isfinite(score) and 0 <= score <= 1, 'invalid replay probability')
    proton, pion = score >= thresholds['proton'], 1 - score >= thresholds['pion']
    return ('fallback_ambiguous_score' if score == .5 or proton == pion
            else 'ml_proton' if proton else 'ml_pion')


def disposition(row, detector, policy):
    region = next((r for r in policy['domain']['regions'] if r['type_or_association'] == row[3]), None)
    if region is None:
        return 1
    raw = dict(zip(RAW_NAMES, row[4:]))
    if any(not math.isfinite(raw[n]) for n in old.FEATURES[detector]):
        return 3
    for name in old.FEATURES[detector]:
        bounds = region['feature_ranges'][name]
        if bounds is None or not bounds[0] <= raw[name] <= bounds[1]:
            return 1
    return 0


def _schema(tree, detectors):
    fields = {'Idrun': ('uint32_t', None), 'Ncstrip': ('int32_t', None),
              'Nass_3': ('int32_t', None), 'Nparf': ('int32_t', None), 'N_traf': ('int32_t', None),
              'Nparf_strange': ('uint8_t', None), 'Itipo_track': ('int32_t[]', 'Nass_3'),
              'Index_trf': ('uint8_t[]', 'Nparf'), 'Iass_trf': ('uint8_t[]', 'N_traf')}
    if 'central' in detectors:
        fields.update({n: ('float[]', 'Nass_3') for n in
            ('Eclusc_track', 'Dedx_track', 'T_bar_track', 'Thet_centr_track', 'Phi_centr_track')})
    if 'forward' in detectors:
        fields.update({n: ('float[]', 'Nparf') for n in ('De_trf', 'Tof_trf', 'Theta_trf', 'Phi_trf')})
    for name, (typename, count) in fields.items():
        require(name in tree and tree[name].typename == typename, f'incompatible raw replay branch: {name}')
        leaves = tree[name].member('fLeaves')
        require(len(leaves) == 1, f'incompatible raw replay leaves: {name}')
        leaf = leaves[0]; counter = leaf.member('fLeafCount')
        require(leaf.member('fLen') == 1 and (counter.member('fName') if counter else None) == count,
                f'incompatible raw replay branch count: {name}')
    return list(fields)


def candidate_blocks(source, detectors, *, batch_entries=256, expected_run=None):
    """Original slots and file-local entries in native callback order per detector."""
    import uproot
    require(type(batch_entries) is int and 0 < batch_entries <= 4096, 'invalid raw replay batch bound')
    with uproot.open(source) as file:
        require('h70' in file and file['h70'].num_entries > 0, 'missing or empty replay h70')
        tree = file['h70']; names = _schema(tree, detectors); offset = 0
        for block in tree.iterate(names, step_size=batch_entries, library='ak'):
            result = {d: [] for d in detectors}
            for local in range(len(block)):
                event = block[local]; taggers = int(event['Ncstrip']); run = int(event['Idrun'])
                require(0 < run <= 2**31 - 1, 'raw run outside adapter identity range')
                require(expected_run is None or run == expected_run,
                        'inference cohort run differs from raw source')
                require(0 <= taggers <= 128, 'raw tagger count outside native capacity')
                if taggers == 0:
                    continue
                nc, nf, na = (int(event[n]) for n in ('Nass_3', 'Nparf', 'N_traf'))
                require(0 <= nc <= 291 and 0 <= nf <= 90 and 0 <= na <= 90,
                        'raw track count outside native capacity')
                for name in names:
                    if name in ('Itipo_track', 'Eclusc_track', 'Dedx_track', 'T_bar_track', 'Thet_centr_track', 'Phi_centr_track'):
                        require(len(event[name]) == nc, f'raw central length differs: {name}')
                    elif name in ('Index_trf', 'De_trf', 'Tof_trf', 'Theta_trf', 'Phi_trf'):
                        require(len(event[name]) == nf, f'raw forward length differs: {name}')
                    elif name == 'Iass_trf':
                        require(len(event[name]) == na, 'raw association length differs')
                entry = offset + local
                if 'central' in detectors:
                    for slot in range(nc):
                        kind = int(event['Itipo_track'][slot])
                        if kind in (13, 14):
                            values = [float(event[n][slot]) for n in
                                ('Eclusc_track', 'Dedx_track', 'T_bar_track', 'Thet_centr_track', 'Phi_centr_track')]
                            result['central'].append((entry, run, slot, kind, *values))
                # The native association lookup precedes its run exclusion.
                for slot in range(nf):
                    raw = int(event['Index_trf'][slot]); association = 0 if raw == 0 else raw - 1
                    require(association < na, 'Index_trf lookup outside Iass_trf')
                    kind = int(event['Iass_trf'][association])
                    if 'forward' in detectors and kind != 1 and not 4577 < run < 4606:
                        values = [float(event[n][slot]) for n in ('De_trf', 'Tof_trf', 'Theta_trf', 'Phi_trf')]
                        result['forward'].append((entry, run, slot, kind, float('nan'), *values))
            yield result
            offset += len(block)


def score_source(source, scratch, deployment, deployment_sha256, policies, source_sha256, source_run):
    """Bounded per-source binary spools; no re-export or per-track Python callback."""
    source, scratch = Path(source), Path(scratch)
    require(digest(source) == source_sha256, 'raw source SHA-256 differs before replay')
    active = {d: item for d, item in deployment['detectors'].items() if item['policy'] != 'data_period'}
    models, streams, hashes, counts, routes = {}, {}, {}, Counter(), {d: Counter() for d in active}
    try:
        for detector, item in active.items():
            training = item['training']; artifact = training['artifact']
            require(digest(artifact['path']) == artifact['sha256'], 'model SHA-256 differs before scoring')
            require(extended._versions([deployment['family']]) == training['training_runtime'], 'scorer runtime changed')
            models[detector] = extended._load_model(deployment['family'], Path(artifact['path']))
            streams[detector] = (scratch / f'{detector}.pid-replay').open('w+b')
            streams[detector].write(b'\0' * HEADER.size); hashes[detector] = hashlib.sha256()
        for block in candidate_blocks(source, tuple(active), expected_run=source_run):
            for detector, rows in block.items():
                for start in range(0, len(rows), full.BATCH):
                    batch = rows[start:start + full.BATCH]
                    require(all(row[1] == source_run for row in batch), 'inference cohort run differs from raw source')
                    statuses = [disposition(row, detector, policies[detector]) for row in batch]
                    supported = [i for i, status in enumerate(statuses) if status == 0]
                    scores = np.full(len(batch), np.nan, dtype=np.float64)
                    if supported:
                        values = np.asarray([[dict(zip(RAW_NAMES, batch[i][4:]))[n] for n in old.FEATURES[detector]]
                                             for i in supported], dtype=np.float32)
                        scores[supported] = full._probabilities(models[detector], deployment['family'], values)
                    for row, score, status in zip(batch, scores, statuses):
                        encoded = RECORD.pack(*row, float(score), status)
                        streams[detector].write(encoded); hashes[detector].update(encoded); counts[detector] += 1
                        routes[detector][row[1], row[3], route(float(score), status, policies[detector]['decision']['thresholds'])] += 1
        require(digest(source) == source_sha256, 'raw source changed during replay scoring')
        receipts = {}
        for detector, item in active.items():
            require(digest(item['training']['artifact']['path']) == item['training']['artifact']['sha256'],
                    'model changed during replay scoring')
            stream = streams[detector]
            stream.seek(0); stream.write(HEADER.pack(MAGIC, 1, RECORD.size, counts[detector],
                bytes.fromhex(source_sha256), bytes.fromhex(deployment_sha256), hashes[detector].digest()))
            stream.flush()
            receipt = dict(schema=1, detector=detector, source=str(source), source_sha256=source_sha256,
                deployment_sha256=deployment_sha256, model_sha256=item['training']['artifact']['sha256'],
                records=counts[detector], data_sha256=hashes[detector].hexdigest(),
                spool_sha256=digest(stream.name), record_bytes=RECORD.size, raw_features=list(RAW_NAMES),
                raw_units=['GeV', 'MeV', 'ns', 'deg', 'deg'],
                route_counts=[dict(run=run, type_or_association=kind,
                    candidates=sum(routes[detector][run, kind, route_name] for route_name in ROUTES),
                    **{n: routes[detector][run, kind, n] for n in ROUTES})
                    for run, kind in sorted({(k[0], k[1]) for k in routes[detector]})])
            receipts[detector] = dict(payload=receipt, sha256=hashlib.sha256(canonical(receipt)).hexdigest())
        return receipts
    finally:
        for stream in streams.values():
            stream.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest='command', required=True).add_parser('declare')
    for field in ('evaluation-declaration', 'calibration', 'inference-cohort'):
        command.add_argument(f'--{field}', type=Path, required=True)
        command.add_argument(f'--{field}-sha256', required=True)
    command.add_argument('--family', choices=extended.FAMILIES, required=True)
    command.add_argument('--fraction', type=float, default=1.)
    command.add_argument('--operating-point', choices=('primary', 'uncalibrated_argmax_sensitivity'), required=True)
    for detector in old.FEATURES:
        command.add_argument(f'--{detector}-pid-policy', choices=('ml', 'data_period'), required=True)
    command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    require(not args.output.exists(), 'deployment output already exists')
    result = _build(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(result, indent=2, allow_nan=False) + '\n')
    return result


if __name__ == '__main__':
    main()
