"""Frozen full-receipt evaluation identity, role and calibration boundaries."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from scripts import benchmark_pid_full as full
from scripts import evaluate_pid_full as evaluation


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + '\n')


def test_streamed_thresholds_match_historical_rule_including_ties():
    labels = np.array([0] * 30 + [1] * 30 + [0, 1])
    scores = np.array([.1] * 30 + [.9] * 30 + [.5, .5])
    expected = full.old.select_thresholds(['proton' if y else 'pion' for y in labels], scores)
    assert evaluation.select_thresholds(labels, scores) == expected


def test_streamed_thresholds_keep_both_species_failure_explicit():
    thresholds, detail = evaluation.select_thresholds(np.ones(40, dtype=np.int64), np.full(40, .9))
    assert thresholds is None
    assert detail['pion'][0]['accepted'] == 0


def campaign(tmp_path):
    """Use actual full preparation/training; only raw ROOT extraction is synthetic."""
    sources, cohort_sources, datasets = [], [], []
    domains = {d: [dict(type_or_association=13 if d == 'central' else 6,
                      feature_ranges={f: [0., 5.] for f in names}, allowed_missing_features=[[]])]
               for d, names in full.old.FEATURES.items()}
    for i, role in enumerate(('training', 'tuning', 'calibration', 'test')):
        run = 7100 + i; digest = str(run).zfill(64)
        source = dict(run=run, path=str(tmp_path / f'{run}.root'), period='uv', role=role,
                      size_bytes=1, mtime_ns=1, entries=50)
        cohort_sources.append(source)
        sources.append(dict(run=run, source_sha256=digest, acquisition='uv', role=role))
        rows = []
        for entry in range(50):
            for detector in full.old.FEATURES:
                for slot in (0, 1):
                    features = dict(dedx=.2 + entry % 2, tof=2. + entry % 2)
                    if detector == 'central':
                        features['energy'] = .2 + .5 * (entry % 2)
                    rows.append(dict(run=run, source_sha256=digest, source_entry=entry,
                        detector=detector, detector_type=13 if detector == 'central' else 6,
                        detector_index=slot, run_role=role, weak_role='proton' if entry % 2 else 'pion',
                        acquisition='uv', label_status=full.old.LABEL_STATUS, features=features,
                        feature_status={f: 'measured' for f in features}))
        payload = tmp_path / role / 'run' / 'weak_candidates.jsonl'
        payload.parent.mkdir(parents=True)
        payload.write_text(''.join(json.dumps(r) + '\n' for r in rows))
        datasets.append(dict(path=str(payload), sha256=sha(payload), role=role))
        if role in ('calibration', 'test'):
            decisions = payload.with_name('label_decisions.jsonl'); decisions.write_text('')
            write(payload.with_name('audit.json'), dict(schema=1, status='complete', label_status=full.old.LABEL_STATUS,
                full_coverage=True, explicit_entry_stop=None, run=run, run_role=role, acquisition='uv',
                schema_contract='full-entry-h70-weak-candidates-v1', input_stat_unchanged=True,
                input_digest_verified_before_read=True,
                source_path=source['path'], full_entries=50, processed_entries=50, source_size_bytes=1,
                source_mtime_ns=1, source_sha256=digest, source_record=source, candidate_rows=len(rows),
                extractor_sources_sha256={str(Path(full.__file__).resolve()): sha(full.__file__)},
                artifacts={'weak_candidates.jsonl': sha(payload), 'label_decisions.jsonl': sha(decisions)}))
    cohort = tmp_path / 'cohort.json'
    write(cohort, dict(schema=1, evaluation_seen_before=True, sources=cohort_sources))
    manifest = tmp_path / 'manifest.json'
    write(manifest, dict(schema=1, id='evaluation-test', label_status=full.old.LABEL_STATUS,
        evaluation_seen_before=True, sources=sources[:2], datasets=datasets[:2], domains=domains,
        deferred_evaluation_cohort=dict(path=str(cohort), sha256=sha(cohort), roles=['calibration', 'test'], payload_read=False)))
    prepared = tmp_path / 'prepared'
    full.main(['prepare', '--manifest', str(manifest), '--output-dir', str(prepared)])
    trained = tmp_path / 'trained'
    full.main(['run', '--prepared-dir', str(prepared), '--prepared-sha256', sha(prepared / 'prepared.json'),
               '--family', 'logistic_regression', '--fractions', '1', '--output-dir', str(trained)])
    return dict(prepared=prepared, cohort=cohort, receipt=trained / 'training.json', root=tmp_path)


def declaration(c, output='declaration'):
    dest = c['root'] / output
    result = evaluation.main(['declare', '--prepared-dir', str(c['prepared']), '--prepared-sha256', sha(c['prepared'] / 'prepared.json'),
        '--cohort', str(c['cohort']), '--cohort-sha256', sha(c['cohort']),
        '--extractor-source', str(Path(full.__file__).resolve()), sha(full.__file__),
        '--training-receipt', str(c['receipt']), sha(c['receipt']), '--output-dir', str(dest)])
    return dest / 'declaration.json', result


def heldout(c, dec, role='calibration', output=None, calibration=None):
    output = c['root'] / (output or f'{role}-heldout')
    result = evaluation.main(['prepare', '--declaration', str(dec), '--declaration-sha256', sha(dec),
        '--role', role, '--extractions-dir', str(c['root'] / role), '--output-dir', str(output),
        *(['--calibration', str(calibration), '--calibration-sha256', sha(calibration)] if calibration else [])])
    return output, result


def evaluated(c, dec, cache, output='evaluation', extra=()):
    dest = c['root'] / output
    result = evaluation.main(['evaluate', '--declaration', str(dec), '--declaration-sha256', sha(dec),
        '--heldout-dir', str(cache), '--heldout-sha256', sha(cache / 'heldout.json'), '--output-dir', str(dest), *extra])
    return dest / 'evaluation.json', result


def aggregate(c, dec, parts, role='calibration'):
    dest = c['root'] / f'{role}-aggregate'
    args = ['aggregate', '--declaration', str(dec), '--declaration-sha256', sha(dec), '--role', role,
            '--output-dir', str(dest)]
    for part in parts:
        args += ['--evaluation', str(part), sha(part)]
    return dest / 'evaluation.json', evaluation.main(args)


def test_declaration_never_opens_heldout_and_retains_partial_receipt(tmp_path, monkeypatch):
    c = campaign(tmp_path)
    receipt = json.loads(c['receipt'].read_text())
    central = receipt['detectors']['central']['fractions']['1']
    central.update(status='not_estimable', reason='no_finite_tuning_loss'); central.pop('artifact')
    receipt.update(status='partial', model_coverage=dict(requested=2, complete=1, not_estimable=1))
    write(c['receipt'], receipt)
    original = Path.open
    forbidden = {tmp_path / role / 'run' / name for role in ('calibration', 'test')
                 for name in ('audit.json', 'weak_candidates.jsonl', 'label_decisions.jsonl')}
    def guard(path, *args, **kwargs):
        assert path not in forbidden, f'heldout opened during declaration: {path}'
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', guard)
    dec, result = declaration(c)
    assert result['cells']['logistic_regression/central/1']['status'] == 'not_estimable'
    assert result['cells']['logistic_regression/forward/1']['status'] == 'complete'


def test_calibration_and_test_keep_all_candidates_and_frozen_thresholds(tmp_path, monkeypatch):
    c = campaign(tmp_path); dec, _ = declaration(c); cache, prepared = heldout(c, dec)
    for d in full.old.FEATURES:
        r = prepared['detectors'][d]['population']
        assert r['candidates'] == 100
        np.testing.assert_array_equal(np.load(cache / r['weights']), np.full(100, .5))
    part, result = evaluated(c, dec, cache)
    frozen, _ = aggregate(c, dec, [part])
    test_cache, _ = heldout(c, dec, 'test', calibration=frozen)
    def forbidden(*args):
        raise AssertionError('test cannot recalibrate')
    monkeypatch.setattr(evaluation, 'select_thresholds', forbidden)
    _, tested = evaluated(c, dec, test_cache, 'test-evaluation',
                          ('--calibration', str(frozen), '--calibration-sha256', sha(frozen)))
    for key, cell in result['cells'].items():
        assert cell['metrics']['candidates'] == 100
        assert cell['metrics']['event_weight'] == 50
        assert tested['cells'][key]['thresholds'] == cell['thresholds']
        assert cell['strata']


@pytest.mark.parametrize('defect', ['candidate_duplicate', 'role', 'acquisition', 'source', 'entry', 'partial', 'missing'])
def test_preparation_fails_closed_and_rolls_back(tmp_path, defect):
    c = campaign(tmp_path); dec, _ = declaration(c)
    payload = tmp_path / 'calibration/run/weak_candidates.jsonl'
    audit_path = payload.with_name('audit.json'); audit = json.loads(audit_path.read_text())
    rows = [json.loads(l) for l in payload.read_text().splitlines()]
    if defect == 'candidate_duplicate': rows.append(rows[0])
    elif defect == 'role': rows[0]['run_role'] = 'test'
    elif defect == 'acquisition': rows[0]['acquisition'] = 'vis'
    elif defect == 'source': rows[0]['source_sha256'] = 'f' * 64
    elif defect == 'entry': rows[0]['source_entry'] = 9999
    elif defect == 'partial': audit['full_coverage'] = False
    elif defect == 'missing': audit_path.unlink()
    payload.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    audit['artifacts']['weak_candidates.jsonl'] = sha(payload); audit['candidate_rows'] = len(rows)
    if defect != 'missing': write(audit_path, audit)
    with pytest.raises(ValueError): heldout(c, dec)
    assert not (tmp_path / 'calibration-heldout').exists()
    assert not list(tmp_path.glob('.calibration-heldout.*'))


@pytest.mark.parametrize('defect', ['receipt', 'artifact', 'prepared', 'declaration', 'heldout'])
def test_hash_tampering_fails_closed(tmp_path, defect):
    c = campaign(tmp_path); dec, data = declaration(c); cache, prepared = heldout(c, dec)
    paths = dict(receipt=c['receipt'], artifact=Path(data['cells']['logistic_regression/central/1']['artifact']['path']),
                 prepared=c['prepared'] / 'prepared.json', declaration=dec,
                 heldout=cache / prepared['detectors']['central']['population']['X'])
    with paths[defect].open('ab') as stream: stream.write(b' ')
    with pytest.raises(ValueError): evaluated(c, dec, cache)


def test_test_requires_aggregate_calibration_and_matching_sha(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c)
    with pytest.raises(ValueError, match='test requires'): heldout(c, dec, 'test')
    cal_cache, _ = heldout(c, dec); part, _ = evaluated(c, dec, cal_cache, 'calibration-evaluation')
    with pytest.raises(ValueError, match='complete aggregate'):
        heldout(c, dec, 'test', calibration=part)
    frozen, _ = aggregate(c, dec, [part])
    cache, _ = heldout(c, dec, 'test', calibration=frozen)
    with pytest.raises(ValueError, match='test requires'): evaluated(c, dec, cache)
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        evaluated(c, dec, cache, extra=('--calibration', str(frozen), '--calibration-sha256', '0' * 64))


def test_zero_covered_population_is_explicit(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c)
    payload = tmp_path / 'calibration/run/weak_candidates.jsonl'
    rows = [json.loads(l) for l in payload.read_text().splitlines()]
    for row in rows:
        row['features']['dedx'] = 999.
    payload.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    audit = json.loads(payload.with_name('audit.json').read_text()); audit['artifacts']['weak_candidates.jsonl'] = sha(payload)
    write(payload.with_name('audit.json'), audit)
    cache, _ = heldout(c, dec); _, result = evaluated(c, dec, cache)
    assert all(v['reason'] == 'zero_covered_candidates' for v in result['cells'].values())


def test_parallel_parts_require_exact_cell_union(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c); cache, _ = heldout(c, dec)
    a, _ = evaluated(c, dec, cache, 'a', ('--cell', 'logistic_regression/central/1'))
    with pytest.raises(ValueError, match='exactly all'): aggregate(c, dec, [a])
    b, _ = evaluated(c, dec, cache, 'b', ('--cell', 'logistic_regression/forward/1'))
    _, result = aggregate(c, dec, [a, b])
    assert len(result['cells']) == 2


def test_execution_views_must_preserve_exact_original_metadata(tmp_path):
    c = campaign(tmp_path)
    original_path = c['prepared'] / 'prepared.json'; parent = json.loads(original_path.read_text())
    view = tmp_path / 'view'; view.mkdir()
    for relative in parent['files']:
        dest = view / relative; dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(c['prepared'] / relative)
    partition = dict(detector='central', parent=str(original_path), parent_sha256=sha(original_path))
    view_record = dict(parent, detectors={'central': parent['detectors']['central']}, execution_partition=partition)
    write(view / 'prepared.json', view_record)
    receipt = json.loads(c['receipt'].read_text()); receipt['detectors'].pop('forward')
    receipt['protocol']['prepared_sha256'] = sha(view / 'prepared.json')
    receipt['input_sha256'] = dict(parent['source_sha256'], **{str(view / p): h for p, h in parent['files'].items()})
    receipt['input_sha256'][str(view / 'prepared.json')] = sha(view / 'prepared.json')
    receipt['model_coverage'] = dict(requested=1, complete=1, not_estimable=0)
    write(c['receipt'], receipt)
    _, declared = declaration(c)
    assert set(declared['cells']) == {'logistic_regression/central/1'}
    view_record['seed'] += 1
    write(view / 'prepared.json', view_record)
    receipt['protocol']['prepared_sha256'] = sha(view / 'prepared.json')
    receipt['input_sha256'][str(view / 'prepared.json')] = sha(view / 'prepared.json')
    write(c['receipt'], receipt)
    with pytest.raises(ValueError, match='changes original'): declaration(c, 'bad-declaration')


def test_calibration_failure_does_not_remove_frozen_argmax_sensitivity(tmp_path, monkeypatch):
    c = campaign(tmp_path); dec, declared = declaration(c); cache, _ = heldout(c, dec)
    assert declared['sensitivity']['primary_gate_rescue'] is False
    monkeypatch.setattr(full, '_probabilities', lambda model, family, X: np.full(len(X), .5))
    _, result = evaluated(c, dec, cache)
    for cell in result['cells'].values():
        assert cell['primary_eligible'] is False
        assert cell['calibration_status'] == 'failed'
        assert cell['thresholds'] is None
        assert cell['metrics']['exact_score_ties'] == 100
        assert all(v['accepted'] == 0 for v in cell['uncalibrated_argmax_sensitivity'].values())


@pytest.mark.parametrize('bad', [np.nan, np.inf, -.1, 1.1])
def test_invalid_scores_never_publish_an_evaluation(tmp_path, monkeypatch, bad):
    c = campaign(tmp_path); dec, _ = declaration(c); cache, _ = heldout(c, dec)
    monkeypatch.setattr(full, '_probabilities', lambda model, family, X: np.full(len(X), bad))
    with pytest.raises(ValueError, match='invalid metric arrays'): evaluated(c, dec, cache)
    assert not (tmp_path / 'evaluation').exists()
    assert not list(tmp_path.glob('.evaluation.*'))


def test_infinite_loss_is_explicit_and_never_clipped(tmp_path, monkeypatch):
    c = campaign(tmp_path); dec, _ = declaration(c); cache, _ = heldout(c, dec)
    monkeypatch.setattr(full, '_probabilities', lambda model, family, X: np.ones(len(X)))
    _, result = evaluated(c, dec, cache)
    assert all(v['metrics']['weighted_log_loss'] == {'status': 'infinite', 'value': None}
               for v in result['cells'].values())


def test_extractor_source_map_is_frozen_before_payload_read(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c)
    audit_path = tmp_path / 'calibration/run/audit.json'; audit = json.loads(audit_path.read_text())
    audit['extractor_sources_sha256'] = {}
    write(audit_path, audit)
    with pytest.raises(ValueError, match='extractor sources differ'): heldout(c, dec)


def test_heldout_raw_identity_cannot_overlap_training(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c)
    path = tmp_path / 'calibration/run/audit.json'; audit = json.loads(path.read_text())
    audit['source_sha256'] = str(7100).zfill(64)
    write(path, audit)
    with pytest.raises(ValueError, match='multiple runs'): heldout(c, dec)


def test_receipt_cannot_smuggle_heldout_payload_into_declaration_inputs(tmp_path, monkeypatch):
    c = campaign(tmp_path); receipt = json.loads(c['receipt'].read_text())
    payload = tmp_path / 'test/run/weak_candidates.jsonl'
    receipt['input_sha256'][str(payload)] = sha(payload); write(c['receipt'], receipt)
    original = Path.open
    def guard(path, *args, **kwargs):
        assert path != payload, 'declaration opened heldout payload from untrusted receipt inventory'
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', guard)
    with pytest.raises(ValueError, match='input inventory differs'): declaration(c)


@pytest.mark.parametrize('size', [19, 20, 21, 1000])
def test_threshold_integer_eligibility_matches_original_at_boundaries(size):
    rng = np.random.default_rng(size)
    labels = rng.integers(0, 2, size * 2)
    scores = rng.choice([0., .05, .1, .2, .4, .5, .6, .7, .8, .9, .95, 1.], size * 2)
    expected = full.old.select_thresholds(['proton' if y else 'pion' for y in labels], scores)
    assert evaluation.select_thresholds(labels, scores) == expected


def test_model_artifact_must_remain_inside_receipt_directory(tmp_path):
    c = campaign(tmp_path)
    receipt = json.loads(c['receipt'].read_text())
    receipt['detectors']['central']['fractions']['1']['artifact']['path'] = '../outside.joblib'
    write(c['receipt'], receipt)
    with pytest.raises(ValueError, match='escapes declared directory'): declaration(c)


def test_heldout_array_reference_requires_declared_hash(tmp_path):
    c = campaign(tmp_path); dec, _ = declaration(c); cache, prepared = heldout(c, dec)
    prepared['detectors']['central']['population']['X'] = '../outside.npy'
    write(cache / 'heldout.json', prepared)
    with pytest.raises(ValueError, match='lacks hash'): evaluated(c, dec, cache)
