#!/usr/bin/env python3
"""Frozen completed-receipt PID evaluation with disk-backed heldout populations.

Declare before extraction; prepare calibration, evaluate and aggregate its decisions,
then prepare/evaluate test against the SHA-bound aggregate. Labels remain weak roles.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import benchmark_pid_full as full
from graal_common.io.filesystem import atomic_output_directory

extended, old, require = full.extended, full.old, full.require
ROLES = ('calibration', 'test')
POLICY = dict(threshold_grid=list(old.THRESHOLDS), min_accepted=20, min_agreement=.9,
              eligibility_counts='unweighted', both_species_required=True, exact_half='abstain',
              weighting='reciprocal_covered_event_detector_multiplicity')
SENSITIVITY = dict(operating_point_kind='uncalibrated_argmax_sensitivity',
                   thresholds={'pion': .5, 'proton': .5}, exact_half='data_period',
                   out_of_coverage_policy='data_period', primary_gate_rescue=False)


def _bound(inputs, path, digest):
    require(extended._sha(digest), 'explicit SHA-256 required')
    return inputs.json(Path(path).resolve(), digest)


def _confined(directory, relative):
    path = (directory / relative).resolve()
    require(path.is_relative_to(directory.resolve()) and path != directory.resolve(),
            'artifact escapes declared directory')
    return path


def _track(inputs, path, digest=None):
    """Hash each canonical path once per phase; final verify closes mutation races."""
    path = Path(path).resolve()
    if path in inputs.hashes:
        require(digest is None or inputs.hashes[path] == digest, f'conflicting SHA-256: {path}')
        return inputs.hashes[path]
    return inputs.track(path, digest)


def _files(inputs, directory, files):
    require(isinstance(files, dict) and bool(files), 'missing artifact hashes')
    for relative, digest in files.items():
        require(extended._sha(digest), 'invalid artifact hash')
        _track(inputs, _confined(directory, relative), digest)


def _sources(inputs):
    return {str(p): _track(inputs, p) for p in sorted({Path(__file__).resolve(), *full._source_paths()})}


def _extractor_sources(inputs, explicit):
    if explicit:
        return {str(Path(p).resolve()): _track(inputs, p, h) for p, h in explicit}
    root = Path(__file__).resolve().parents[1]
    paths = [root / 'scripts' / name for name in
             ('build_pid_full_dataset.py', 'build_pid_weak_dataset.py', 'qualify_pid_labels.py')]
    paths.append(root / '01_pre_analysis/pid_label_qualification.py')
    return {str(p): _track(inputs, p) for p in paths}


def _cohort(cohort):
    require(cohort.get('schema') == 1 and isinstance(cohort.get('sources'), list)
            and type(cohort.get('evaluation_seen_before')) is bool, 'invalid frozen cohort')
    seen_runs, seen_paths = set(), set()
    for row in cohort['sources']:
        require(type(row.get('run')) is int and row['run'] > 0 and row.get('role') in extended.ROLES
                and isinstance(row.get('period'), str) and row['period']
                and isinstance(row.get('path'), str) and Path(row['path']).is_absolute()
                and type(row.get('entries')) is int and row['entries'] >= 0
                and type(row.get('size_bytes')) is int and row['size_bytes'] >= 0
                and type(row.get('mtime_ns')) is int, 'invalid cohort source')
        require(row['run'] not in seen_runs and row['path'] not in seen_paths, 'duplicate cohort source')
        seen_runs.add(row['run']); seen_paths.add(row['path'])
    require(set(ROLES) <= {s['role'] for s in cohort['sources']}, 'cohort lacks heldout roles')
    return cohort


def _prepared(inputs, path, digest):
    record = _bound(inputs, path, digest)
    require(record.get('schema') == 1 and record.get('status') == 'complete'
            and record.get('label_status') == old.LABEL_STATUS and record.get('rules') == extended.RULES,
            'incompatible original prepared cache')
    _files(inputs, Path(path).resolve().parent, record['files'])
    for source, expected in record['source_sha256'].items():
        _track(inputs, source, expected)
    return record


def _view(inputs, path, digest, parent_path, parent_digest, prepared):
    if Path(path).resolve() == parent_path:
        require(digest == parent_digest, 'training prepared identity differs')
        return prepared
    view = _bound(inputs, path, digest)
    partition = view.get('execution_partition', {})
    require(Path(partition.get('parent', '')).resolve() == parent_path
            and partition.get('parent_sha256') == parent_digest
            and partition.get('detector') in prepared['detectors'], 'unbound prepared execution view')
    expected = dict(prepared, detectors={partition['detector']: prepared['detectors'][partition['detector']]})
    expected['execution_partition'] = partition
    require(view == expected, 'execution view changes original prepared contract')
    view_directory = Path(path).resolve().parent
    for relative, expected_hash in view['files'].items():
        require(not Path(relative).is_absolute() and '..' not in Path(relative).parts,
                'view artifact escapes cache directory')
        target = (view_directory / relative).resolve()
        original = _confined(parent_path.parent, relative)
        require(target == original or target.is_relative_to(view_directory),
                'view artifact points outside original prepared cache')
        _track(inputs, target, expected_hash)
    return view


def declare(args):
    inputs = full.StreamInputs()
    parent_path = args.prepared_dir.resolve() / 'prepared.json'
    prepared = _prepared(inputs, parent_path, args.prepared_sha256)
    cohort = _cohort(_bound(inputs, args.cohort, args.cohort_sha256))
    deferred = prepared['manifest_data'].get('deferred_evaluation_cohort', {})
    require(deferred.get('sha256') == args.cohort_sha256
            and deferred.get('payload_read') is False
            and prepared['evaluation_seen_before'] == cohort['evaluation_seen_before'],
            'original prepared cohort or exposure differs')
    by_run = {s['run']: s for s in cohort['sources']}
    for source in prepared['manifest_data']['sources']:
        row = by_run.get(source['run'], {})
        require((source['role'], source['acquisition']) == (row.get('role'), row.get('period')),
                'training source role differs from original cohort')
    cells, receipts = {}, []
    for receipt_path, digest in args.training_receipt:
        receipt_path = Path(receipt_path).resolve()
        receipt = _bound(inputs, receipt_path, digest)
        require(receipt.get('schema') == 1 and receipt.get('status') in ('complete', 'partial'),
                'training receipt is incomplete')
        protocol = receipt['protocol']; family = protocol['family']
        require(family in extended.FAMILIES and protocol['rules'] == extended.RULES
                and protocol['label_status'] == old.LABEL_STATUS
                and protocol['source_sha256'] == prepared['source_sha256']
                and protocol['evaluation_seen_before'] == prepared['evaluation_seen_before'],
                'incompatible training provenance')
        view_paths = [(p, h) for p, h in receipt['input_sha256'].items()
                      if Path(p).name == 'prepared.json' and h == protocol['prepared_sha256']]
        require(len(view_paths) == 1, 'receipt requires exactly one bound prepared view')
        view = _view(inputs, *view_paths[0], parent_path, args.prepared_sha256, prepared)
        view_directory = Path(view_paths[0][0]).resolve().parent
        expected_inputs = {Path(p).resolve(): h for p, h in prepared['source_sha256'].items()}
        expected_inputs.update({(view_directory / p).resolve(): h for p, h in view['files'].items()})
        expected_inputs[Path(view_paths[0][0]).resolve()] = view_paths[0][1]
        require({Path(p).resolve(): h for p, h in receipt['input_sha256'].items()} == expected_inputs,
                'training receipt input inventory differs from prepared view')
        require(receipt['detectors'].keys() == view['detectors'].keys(), 'receipt detector/view mismatch')
        complete = 0
        for detector, data in receipt['detectors'].items():
            require(data['feature_order'] == list(old.FEATURES[detector])
                    and set(data['fractions']) == {format(f, '.12g') for f in protocol['fractions']},
                    'receipt fraction/feature contract differs')
            for fraction, cell in data['fractions'].items():
                key = '/'.join((family, detector, fraction))
                require(key not in cells and cell.get('status') in ('complete', 'not_estimable'),
                        'duplicate or invalid training cell')
                count = math.floor(view['detectors'][detector]['training']['candidates'] * float(fraction))
                require(cell.get('training_candidates') == count and cell.get('training_weight') == float(count)
                        and extended._sha(cell.get('training_candidate_identities_sha256')),
                        'training cell disagrees with prepared fraction')
                record = dict(cell, family=family, detector=detector, fraction=fraction,
                              training_runtime=protocol['versions'],
                              training_receipt=dict(path=str(receipt_path), sha256=digest))
                if cell['status'] == 'complete':
                    artifact = cell['artifact']
                    path = _confined(receipt_path.parent, artifact['path'])
                    _track(inputs, path, artifact['sha256'])
                    record['artifact'] = dict(path=str(path), sha256=artifact['sha256'])
                    complete += 1
                else:
                    require(bool(cell.get('reason')), 'non-estimable cell requires reason')
                cells[key] = record
        require(receipt['model_coverage'] == dict(requested=sum(len(d['fractions']) for d in receipt['detectors'].values()),
                    complete=complete, not_estimable=sum(len(d['fractions']) for d in receipt['detectors'].values()) - complete),
                'training coverage counts disagree')
        receipts.append(dict(path=str(receipt_path), sha256=digest, status=receipt['status']))
        # Authenticate historical source/cache/runtime declarations as recorded,
        # while separately binding this intentionally newer evaluator's sources.
        for path, expected in receipt['input_sha256'].items():
            _track(inputs, path, expected)
    require(bool(cells), 'no declared training cells')
    source_hashes = _sources(inputs)
    result = dict(schema=1, status='frozen_before_heldout_payload_read', label_status=old.LABEL_STATUS,
        policy=POLICY, sensitivity=SENSITIVITY,
        extractor_sources_sha256=_extractor_sources(inputs, args.extractor_source),
        prepared=dict(path=str(parent_path), sha256=args.prepared_sha256),
        cohort=dict(path=str(args.cohort.resolve()), sha256=args.cohort_sha256), cohort_data=cohort,
        domains=prepared['domains'], training_sources=prepared['manifest_data']['sources'],
        training_source_sha256=prepared['source_sha256'],
        evaluation_seen_before=prepared['evaluation_seen_before'],
        evaluation_visibility_basis=cohort.get('evaluation_visibility_basis', extended.VISIBILITY_BASIS),
        training_receipts=receipts, cells=cells, source_sha256=source_hashes,
        input_sha256={str(p): h for p, h in inputs.hashes.items()})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        extended._json(output / 'declaration.json', result)
        inputs.verify()
    return result


def _declaration(inputs, path, digest):
    record = _bound(inputs, path, digest)
    require(record.get('schema') == 1 and record.get('status') == 'frozen_before_heldout_payload_read'
            and record.get('policy') == POLICY and record.get('sensitivity') == SENSITIVITY,
            'incompatible evaluation declaration')
    # Training numeric arrays were authenticated by declaration. Prediction does
    # not consume them: revalidate control/source provenance here and authenticate
    # only each selected model artifact immediately before loading it.
    for field in ('prepared', 'cohort'):
        _track(inputs, record[field]['path'], record[field]['sha256'])
    for receipt in record['training_receipts']:
        _track(inputs, receipt['path'], receipt['sha256'])
    for field in ('source_sha256', 'training_source_sha256', 'extractor_sources_sha256'):
        for p, expected in record[field].items():
            _track(inputs, p, expected)
    return record


def _scan(connection, inputs, declaration, role, directory, calibration=None):
    expected = {s['run']: s for s in declaration['cohort_data']['sources'] if s['role'] == role}
    raw_digests = {s['source_sha256'] for s in declaration['training_sources']}
    if calibration:
        population = _bound(inputs, calibration['heldout']['path'], calibration['heldout']['sha256'])
        require(population.get('role') == 'calibration' and
                population.get('declaration_sha256') == calibration['declaration_sha256'],
                'calibration heldout provenance differs')
        raw_digests.update(s['source_sha256'] for s in population['sources'])
    observed, sources, audits = set(), [], []
    sql = 'INSERT INTO candidates VALUES (' + ','.join('?' for _ in range(17)) + ')'
    total = 0
    for path in sorted(directory.rglob('audit.json')):
        # Every audit under this explicit role root must belong to this population.
        audit = inputs.json(path)
        row = expected.get(audit.get('run'))
        require(row is not None and audit['run'] not in observed, 'unexpected or duplicate extracted source')
        require(audit.get('schema') == 1 and audit.get('status') == 'complete'
                and audit.get('label_status') == old.LABEL_STATUS and audit.get('full_coverage') is True
                and audit.get('schema_contract') == 'full-entry-h70-weak-candidates-v1'
                and audit.get('input_stat_unchanged') is True
                and audit.get('input_digest_verified_before_read') is True
                and audit.get('explicit_entry_stop') is None and audit.get('run_role') == role
                and audit.get('acquisition') == row['period'] and audit.get('source_path') == row['path']
                and audit.get('full_entries') == audit.get('processed_entries') == row['entries']
                and audit.get('source_size_bytes') == row['size_bytes']
                and audit.get('source_mtime_ns') == row['mtime_ns']
                and extended._sha(audit.get('source_sha256'))
                and audit.get('source_record') == row, 'extraction source/role/full-coverage mismatch')
        require(audit['source_sha256'] not in raw_digests, 'raw source digest appears in multiple runs')
        raw_digests.add(audit['source_sha256'])
        require(audit.get('extractor_sources_sha256') == declaration['extractor_sources_sha256'],
                'extractor sources differ from pre-extraction declaration')
        for p, digest in audit['extractor_sources_sha256'].items():
            _track(inputs, p, digest)
        source = dict(run=row['run'], role=role, acquisition=row['period'], source_sha256=audit['source_sha256'],
                      source_index=len(sources))
        source_map = {(row['run'], source['source_sha256']): source}
        sources.append(source); observed.add(row['run'])
        local_count = 0
        payload = _confined(path.parent, 'weak_candidates.jsonl')
        for candidate in inputs.rows(payload, audit['artifacts']['weak_candidates.jsonl']):
            _, covered, reason, values = full._validate_row(candidate, source_map, role, declaration['domains'])
            require(candidate['source_entry'] < row['entries'], 'candidate entry outside raw source')
            values += [None] * (3 - len(values))
            try:
                connection.execute(sql, (total, source['source_index'], row['run'], candidate['source_entry'],
                    candidate['detector'], candidate['detector_index'], candidate['detector_type'],
                    old.CLASSES[candidate['weak_role']], role, row['period'], '', '', int(covered), reason, *values))
            except sqlite3.IntegrityError as exc:
                raise ValueError('duplicate candidate identity across extracted shards') from exc
            total += 1; local_count += 1
            if total % full.BATCH == 0:
                connection.commit()
        require(local_count == audit['candidate_rows'], 'extraction candidate count disagrees')
        # Decision artifacts are authenticated by streaming hashing, not materialized.
        for relative, digest in audit['artifacts'].items():
            if relative != 'weak_candidates.jsonl':
                _track(inputs, _confined(path.parent, relative), digest)
        audits.append(dict(path=str(path.resolve()), sha256=inputs.hashes[path.resolve()]))
        connection.commit()
    require(observed == set(expected), 'extracted source inventory does not exactly cover heldout cohort')
    connection.execute('CREATE INDEX heldout_groups ON candidates(detector,covered,source_index,run,entry)')
    return sources, audits


def _calibration(inputs, args, declaration):
    require(args.calibration is not None and args.calibration_sha256 is not None,
            'test requires SHA-bound frozen calibration result')
    record = _bound(inputs, args.calibration, args.calibration_sha256)
    require(record.get('role') == 'calibration' and record.get('status') == 'complete'
            and record.get('aggregate') is True and record.get('declaration_sha256') == args.declaration_sha256
            and record.get('policy') == POLICY and record.get('sensitivity') == SENSITIVITY
            and set(record['cells']) == set(declaration['cells']),
            'test calibration must be complete aggregate for same declaration')
    for key, cell in record['cells'].items():
        require(cell.get('artifact') == declaration['cells'][key].get('artifact'),
                'calibration model identity differs')
        thresholds = cell.get('thresholds')
        require(thresholds is None or (isinstance(thresholds, dict) and thresholds.keys() == old.CLASSES.keys()
                and all(v in old.THRESHOLDS for v in thresholds.values())), 'invalid frozen thresholds')
        require(cell.get('primary_eligible') == (thresholds is not None), 'calibration gate differs from thresholds')
    return record


def _write_split(connection, output, detector, role, count, sources):
    # Full's tuning writer already implements precisely the covered event/detector weight.
    connection.execute('UPDATE candidates SET role=\'tuning\' WHERE role=?', (role,))
    result = full._write_split(connection, output, detector, 'tuning', count, sources)
    connection.execute('UPDATE candidates SET role=? WHERE role=\'tuning\'', (role,))
    return result


def prepare(args):
    inputs = full.StreamInputs()
    declaration = _declaration(inputs, args.declaration, args.declaration_sha256)
    calibration = _calibration(inputs, args, declaration) if args.role == 'test' else None
    if args.role == 'calibration':
        require(args.calibration is None and args.calibration_sha256 is None, 'calibration input only applies to test')
    result = dict(schema=1, status='complete', role=args.role, declaration_sha256=args.declaration_sha256,
                  policy=POLICY, label_status=old.LABEL_STATUS, detectors={},
                  calibration=dict(path=str(args.calibration.resolve()), sha256=args.calibration_sha256) if calibration else None)
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        database = output / 'candidate-index.sqlite'; connection = full._database(database)
        try:
            sources, audits = _scan(connection, inputs, declaration, args.role,
                                    args.extractions_dir.resolve(), calibration)
            result.update(sources=sources, extraction_audits=audits)
            for detector in old.FEATURES:
                count = connection.execute('SELECT COUNT(*) FROM candidates WHERE detector=? AND covered=1', (detector,)).fetchone()[0]
                coverage = [dict(r) for r in connection.execute('''SELECT run,acquisition,region AS type_or_association,
                    label,reason,COUNT(*) AS candidates FROM candidates WHERE detector=?
                    GROUP BY run,acquisition,region,label,reason ORDER BY run,region,label,reason''', (detector,))]
                result['detectors'][detector] = dict(feature_order=list(old.FEATURES[detector]), coverage=coverage,
                    population=_write_split(connection, output, detector, args.role, count, sources))
            with (output / 'candidate_inventory.jsonl').open('w') as stream:
                for r in connection.execute('SELECT * FROM candidates ORDER BY ordinal'):
                    stream.write(json.dumps(dict(candidate_id=full._identity(r, sources), role=args.role,
                        acquisition=r['acquisition'], detector_type=r['region'], covered=bool(r['covered']),
                        coverage_reason=r['reason']), separators=(',', ':')) + '\n')
        finally:
            connection.close()
        database.unlink()
        result['files'] = {str(p.relative_to(output)): extended._hash_file(p) for p in sorted(output.rglob('*')) if p.is_file()}
        result['source_inventory_sha256'] = old.digest(json.dumps(sources, sort_keys=True, separators=(',', ':')).encode())
        result['candidate_inventory_sha256'] = result['files']['candidate_inventory.jsonl']
        result['input_sha256'] = {str(p): h for p, h in inputs.hashes.items()}
        extended._json(output / 'heldout.json', result)
        inputs.verify()
    return result


def select_thresholds(labels, scores):
    """The historical unweighted integer eligibility rule in bounded storage."""
    require(labels.shape == scores.shape and np.isin(labels, [0, 1]).all()
            and np.isfinite(scores).all() and ((scores >= 0) & (scores <= 1)).all(), 'invalid calibration arrays')
    diagnostics, thresholds = {}, {}
    for species, label in (('proton', 1), ('pion', 0)):
        diagnostics[species] = []
        for threshold in old.THRESHOLDS:
            count, agree = 0, 0
            for first in range(0, len(scores), full.BATCH):
                s, y = scores[first:first + full.BATCH], labels[first:first + full.BATCH]
                accepted = (s != .5) & ((s if label else 1 - s) >= threshold)
                count += int(np.count_nonzero(accepted)); agree += int(np.count_nonzero(accepted & (y == label)))
            eligible = count >= 20 and 10 * agree >= 9 * count
            diagnostics[species].append(dict(threshold=threshold, accepted=count, agree=agree,
                agreement=agree / count if count else None, eligible=eligible))
            if eligible:
                thresholds.setdefault(species, threshold)
    return (thresholds if thresholds.keys() == old.CLASSES.keys() else None), diagnostics


def _operating(labels, scores, weights, thresholds):
    result = {}
    for species, threshold in (thresholds or {}).items():
        count, agree, accepted_weight, agreement_weight = 0, 0, 0., 0.
        label = old.CLASSES[species]
        for first in range(0, len(scores), full.BATCH):
            s, y, w = scores[first:first + full.BATCH], labels[first:first + full.BATCH], weights[first:first + full.BATCH]
            mask = (s != .5) & ((s if label else 1 - s) >= threshold)
            match = mask & (y == label)
            count += int(np.count_nonzero(mask)); agree += int(np.count_nonzero(match))
            accepted_weight += float(w[mask].sum()); agreement_weight += float(w[match].sum())
        result[species] = dict(threshold=threshold, accepted=count, agree=agree,
            agreement=agree / count if count else None, accepted_event_weight=accepted_weight,
            weighted_agreement=agreement_weight / accepted_weight if accepted_weight else None)
    return result


def _strata(directory, record, labels, scores, weights):
    # Constant-size sums per observed run/acquisition/region; never retain candidate rows.
    groups = defaultdict(lambda: dict(candidates=0, event_weight=0., decided_weight=0., correct_weight=0., ties=0))
    with (directory / record['ids']).open() as stream:
        observed = 0
        for index, line in enumerate(stream):
            row = json.loads(line); identity = row['candidate_id']
            for kind, value in (('run', identity[1]), ('acquisition', row['acquisition']), ('region', row['detector_type'])):
                cell = groups[kind, value]; w = float(weights[index]); p = float(scores[index])
                cell['candidates'] += 1; cell['event_weight'] += w
                cell['ties'] += int(p == .5)
                if p != .5:
                    cell['decided_weight'] += w; cell['correct_weight'] += w * ((p > .5) == bool(labels[index]))
            observed += 1
    require(observed == len(labels), 'heldout identity count disagrees')
    return [dict(stratum=k, value=v, **data) for (k, v), data in sorted(groups.items(), key=lambda p: str(p[0]))]


def evaluate(args):
    inputs = full.StreamInputs()
    declaration = _declaration(inputs, args.declaration, args.declaration_sha256)
    directory = args.heldout_dir.resolve()
    heldout = _bound(inputs, directory / 'heldout.json', args.heldout_sha256)
    require(heldout.get('schema') == 1 and heldout.get('status') == 'complete'
            and heldout.get('role') in ROLES and heldout.get('declaration_sha256') == args.declaration_sha256
            and heldout.get('policy') == POLICY, 'incompatible heldout cache')
    _files(inputs, directory, heldout['files'])
    require(heldout.get('label_status') == old.LABEL_STATUS
            and heldout['detectors'].keys() == old.FEATURES.keys()
            and heldout.get('candidate_inventory_sha256') == heldout['files'].get('candidate_inventory.jsonl')
            and heldout.get('source_inventory_sha256') == old.digest(
                json.dumps(heldout['sources'], sort_keys=True, separators=(',', ':')).encode()),
            'heldout population or inventory contract differs')
    for detector, data in heldout['detectors'].items():
        require(data.get('feature_order') == list(old.FEATURES[detector]), 'heldout feature order differs')
        population = data['population']
        require(type(population.get('candidates')) is int and population['candidates'] >= 0
                and extended._sha(population.get('candidate_identities_sha256')),
                'invalid heldout population identity')
        for name in ('X', 'y', 'weights', 'ids'):
            require(population[name] in heldout['files'], 'heldout array or identity file lacks hash')
            _confined(directory, population[name])
    for audit in heldout['extraction_audits']:
        _track(inputs, audit['path'], audit['sha256'])
    role = heldout['role']; calibration = None
    if role == 'test':
        calibration = _calibration(inputs, args, declaration)
        require(heldout.get('calibration', {}).get('sha256') == args.calibration_sha256,
                'test population was prepared against different calibration')
    else:
        require(args.calibration is None and args.calibration_sha256 is None, 'calibration input only applies to test')
    keys = args.cell or sorted(declaration['cells'])
    require(len(keys) == len(set(keys)) and set(keys) <= set(declaration['cells']), 'unknown or duplicate evaluation cell')
    result = dict(schema=1, status='complete', aggregate=False, role=role, policy=POLICY,
        sensitivity=SENSITIVITY, declaration_sha256=args.declaration_sha256, heldout_sha256=args.heldout_sha256,
        heldout=dict(path=str(directory / 'heldout.json'), sha256=args.heldout_sha256),
        calibration=dict(path=str(args.calibration.resolve()), sha256=args.calibration_sha256) if calibration else None,
        label_status=old.LABEL_STATUS, evaluation_seen_before=declaration['evaluation_seen_before'],
        evaluation_visibility_basis=declaration['evaluation_visibility_basis'], cells={})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        for key in keys:
            training = declaration['cells'][key]; detector = training['detector']
            cell = dict(training_status=training['status'], artifact=training.get('artifact'))
            result['cells'][key] = cell
            if training['status'] != 'complete':
                cell.update(status='not_estimable', reason=training['reason'], primary_eligible=False); continue
            data = heldout['detectors'][detector]; record = data['population']
            cell['coverage'] = data['coverage']
            if record['candidates'] == 0:
                cell.update(status='not_estimable', reason='zero_covered_candidates', thresholds=None,
                            primary_eligible=False); continue
            arrays = full._arrays(directory, record, len(old.FEATURES[detector])); X, y, weights = arrays
            score_path = output / '.scores.npy'; scores = None
            try:
                _track(inputs, training['artifact']['path'], training['artifact']['sha256'])
                require(extended._versions([training['family']]) == training['training_runtime'],
                        'prediction runtime differs from frozen training runtime')
                model = extended._load_model(training['family'], Path(training['artifact']['path']))
                scores = full._score(model, training['family'], X, score_path)
                cell['metrics'] = full.array_metrics(y, scores, weights, record['candidate_identities_sha256'])
                if role == 'calibration':
                    thresholds, diagnostics = select_thresholds(y, scores)
                    cell['threshold_diagnostics'] = diagnostics
                else:
                    frozen = calibration['cells'][key]
                    require(frozen.get('artifact') == cell['artifact'], 'calibration model identity differs')
                    thresholds = frozen.get('thresholds')
                cell.update(status='complete', calibration_status='passed' if thresholds else 'failed', thresholds=thresholds,
                            primary_eligible=thresholds is not None,
                            operating_points=_operating(y, scores, weights, thresholds),
                            uncalibrated_argmax_sensitivity=_operating(y, scores, weights, SENSITIVITY['thresholds']),
                            strata=_strata(directory, record, y, scores, weights))
                if thresholds is None:
                    cell['calibration_failure_reason'] = 'both_species_threshold_eligibility_not_met'
            finally:
                if scores is not None:
                    scores._mmap.close()
                score_path.unlink(missing_ok=True)
                for a in arrays:
                    a._mmap.close()
        result['source_sha256'] = _sources(inputs)
        result['input_sha256'] = {str(p): h for p, h in inputs.hashes.items()}
        extended._json(output / 'evaluation.json', result)
        inputs.verify()
    return result


def aggregate(args):
    inputs = full.StreamInputs()
    declaration = _declaration(inputs, args.declaration, args.declaration_sha256)
    cells, parts, heldout_hash, heldout, calibration = {}, [], None, None, None
    for path, digest in args.evaluation:
        part = _bound(inputs, path, digest)
        require(part.get('schema') == 1 and part.get('status') == 'complete'
                and part.get('role') == args.role and part.get('policy') == POLICY
                and part.get('declaration_sha256') == args.declaration_sha256,
                'incompatible evaluation part')
        if heldout_hash is None:
            heldout_hash, heldout, calibration = part['heldout_sha256'], part['heldout'], part['calibration']
        require(part['heldout_sha256'] == heldout_hash and part['heldout'] == heldout and part['calibration'] == calibration,
                'evaluation parts mix heldout or calibration identities')
        require(not cells.keys() & part['cells'].keys(), 'duplicate aggregate evaluation cells')
        for p, h in part['input_sha256'].items():
            _track(inputs, p, h)
        cells.update(part['cells']); parts.append(dict(path=str(Path(path).resolve()), sha256=digest))
    require(set(cells) == set(declaration['cells']), 'aggregate must contain exactly all declared cells')
    result = dict(schema=1, status='complete', aggregate=True, role=args.role, policy=POLICY,
        sensitivity=SENSITIVITY, declaration_sha256=args.declaration_sha256, heldout_sha256=heldout_hash,
        heldout=heldout, calibration=calibration,
        cells=cells, parts=parts, label_status=old.LABEL_STATUS,
        evaluation_seen_before=declaration['evaluation_seen_before'],
        evaluation_visibility_basis=declaration['evaluation_visibility_basis'],
        input_sha256={str(p): h for p, h in inputs.hashes.items()})
    with atomic_output_directory(args.output_dir, overwrite=False) as output:
        extended._json(output / 'evaluation.json', result); inputs.verify()
    return result


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    declaration = commands.add_parser('declare')
    declaration.add_argument('--prepared-dir', type=Path, required=True)
    declaration.add_argument('--prepared-sha256', required=True)
    declaration.add_argument('--cohort', type=Path, required=True)
    declaration.add_argument('--cohort-sha256', required=True)
    declaration.add_argument('--training-receipt', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
    declaration.add_argument('--extractor-source', nargs=2, action='append', metavar=('PATH', 'SHA256'),
                             help='explicit frozen extractor source map; default is current four extractor sources')
    for mode in ('prepare', 'evaluate', 'aggregate'):
        command = commands.add_parser(mode)
        command.add_argument('--declaration', type=Path, required=True)
        command.add_argument('--declaration-sha256', required=True)
        if mode in ('prepare', 'aggregate'):
            command.add_argument('--role', choices=ROLES, required=True)
        if mode == 'prepare':
            command.add_argument('--extractions-dir', type=Path, required=True)
        if mode in ('prepare', 'evaluate'):
            command.add_argument('--calibration', type=Path)
            command.add_argument('--calibration-sha256')
        if mode == 'evaluate':
            command.add_argument('--heldout-dir', type=Path, required=True)
            command.add_argument('--heldout-sha256', required=True)
            command.add_argument('--cell', action='append')
        if mode == 'aggregate':
            command.add_argument('--evaluation', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
    for command in commands.choices.values():
        command.add_argument('--output-dir', type=Path, required=True)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return {'declare': declare, 'prepare': prepare, 'evaluate': evaluate, 'aggregate': aggregate}[args.mode](args)


if __name__ == '__main__':
    main()
