"""Generated-origin invariants for the exploratory transport comparison."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def audit():
    path = Path(__file__).resolve().parents[1] / 'efficiency.py'
    spec = importlib.util.spec_from_file_location('fluka_efficiency', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture():
    # Source entries and ledger rows deliberately differ from generated IDs.
    truth = dict(event=np.array([10, 20, 30, 40, 50, 60]),
                 source_entry=np.array([11, 25, 31, 48, 52, 69]),
                 energy_GeV=np.array([1.10, 1.15, 1.25, 1.35, 1.50, 1.55]),
                 generation_weight=np.ones(6))
    ledger = dict(event=np.array([30, 10, 60, 20, 50, 40]),
                  source_entry=np.array([31, 11, 69, 25, 52, 48]),
                  h70_entry=np.array([-1, 2, 0, -1, 1, -1]),
                  central_available=np.array([0, 1, 1, 1, 1, 0]),
                  forward_available=np.ones(6, dtype=int),
                  tagger_available=np.ones(6, dtype=int),
                  trigger_accepted=np.array([1, 1, 1, 0, 1, -1]),
                  reason_bits=np.array([1, 0, 0, 16, 0, 9]),
                  weight_available=np.ones(6, dtype=int), generation_weight=np.ones(6))
    def selected(entries):
        return dict(RawSourceFile=np.array(['/bound/h70.root'] * len(entries)),
                    RawSourceEntry=np.array(entries, dtype=int))
    stages = dict(h80=selected([2, 0, 1]), h85=selected([2, 1]), reco=selected([1, 2]))
    return truth, ledger, stages, np.array([1.60, 1.20])


def analyze(audit, values=None):
    return audit.analyze_arm(*(fixture() if values is None else values), h70_path='/bound/h70.root')


def test_zero_hit_rejection_and_unavailable_keep_full_denominator(audit):
    arm = analyze(audit)
    row = arm['totals']['reco']
    assert (row['generated'], row['pass'], row['rejected'], row['unavailable']) == (6, 2, 2, 2)
    assert row['pass_generated'] == pytest.approx(1 / 3)
    assert row['pass_known'] == .5
    assert row['missing_response_bounds'] == pytest.approx([1 / 3, 2 / 3])
    assert row['sumw'] == {'generated': 6., 'pass': 2., 'rejected': 2., 'unavailable': 2.}
    assert row['sumw2'] == row['sumw']


def test_join_uses_explicit_h70_map_and_raw_energy_order(audit):
    arm = analyze(audit)
    assert arm['origins']['reco_pass'] == [True, False, False, False, True, False]
    assert arm['origins']['reco_energy_GeV'] == [1.2, None, None, None, 1.6, None]
    assert arm['availability']['states'] == {'pass': 3, 'trigger_rejected': 1,
                                           'trigger_unknown': 1, 'detector_unavailable': 1}
    assert arm['availability']['reason_combinations'] == {'0': 3, '1': 1, '9': 1, '16': 1}


def test_migration_columns_close_including_outside_and_unknown(audit):
    values = fixture()
    values[3][0] = np.nan
    arm = analyze(audit, values)
    m = arm['migration']
    # Rows: four reco bins, below, above, unknown, known rejection, unavailable.
    assert np.asarray(m['counts']).sum(axis=0).tolist() == [2, 1, 1, 1, 0, 1]
    assert m['counts'][1][0] == 1  # 1.10 true -> 1.20 reco belongs to second bin.
    assert m['counts'][6][3] == 1  # unknown reco energy remains a passed origin.
    assert m['counts'][7][0] == 1  # known trigger rejection, no hit needed.
    assert m['counts'][7][5] == 1  # true above range, known downstream failure.
    assert m['counts'][8][1:3] == [1, 1]
    assert m['column_closure'] == [1., 1., 1., 1., None, 1.]


def test_last_edge_and_empty_bins_are_not_silently_zero(audit):
    arm = analyze(audit)
    assert arm['energy_bins'][3]['stages']['reco']['generated'] == 1
    assert arm['outside_truth']['above']['stages']['reco']['generated'] == 1
    empty = audit.estimate(np.array([], dtype=bool), np.array([], dtype=bool), np.array([]))
    assert empty['pass_generated'] is None
    assert empty['wilson_generated'] is None
    assert empty['missing_response_bounds'] is None
    assert empty['status'] == 'empty'


@pytest.mark.parametrize('fault', ['candidate_duplicate', 'orphan', 'wrong_file', 'non_subset',
                                  'origin_mismatch', 'missing_origin', 'reason_mismatch',
                                  'nonunit_weight', 'missing_weight'])
def test_ambiguous_or_unbound_inputs_invalidate_audit(audit, fault):
    truth, ledger, stages, energy = fixture()
    if fault == 'candidate_duplicate':
        stages['reco']['RawSourceEntry'][1] = 1
    elif fault == 'orphan':
        stages['reco']['RawSourceEntry'][1] = 99
    elif fault == 'wrong_file':
        stages['reco']['RawSourceFile'] = np.array(['/foreign/h70.root'] * 2)
    elif fault == 'non_subset':
        stages['h85']['RawSourceEntry'][0] = 0
    elif fault == 'origin_mismatch':
        ledger['event'][0] = 20
    elif fault == 'missing_origin':
        ledger['source_entry'][0] = 999
    elif fault == 'reason_mismatch':
        ledger['reason_bits'][0] = 0
    elif fault == 'nonunit_weight':
        truth['generation_weight'][0] = 2.
    elif fault == 'missing_weight':
        ledger['weight_available'][0] = 0
    with pytest.raises(ValueError):
        analyze(audit, (truth, ledger, stages, energy))


def test_known_false_trigger_remains_known_despite_other_missing_domains(audit):
    truth, ledger, stages, energy = fixture()
    ledger['central_available'][3] = 0
    ledger['reason_bits'][3] = 17
    arm = analyze(audit, (truth, ledger, stages, energy))
    assert arm['totals']['reco']['rejected'] == 2
    assert arm['totals']['reco']['unavailable'] == 2
    assert arm['availability']['unavailable_marginals']['central'] == 3


def test_wilson_reference_and_pairing_preserve_identical_arm_correlation(audit):
    assert audit.wilson(5, 10) == pytest.approx([.236593090512564, .763406909487436])
    left = analyze(audit)
    result = audit.paired_difference(left, left, seed=123, replicates=300)
    assert result['overall']['difference'] == 0.
    assert result['overall']['bootstrap_interval'] == [0., 0.]
    assert result['overall']['joint_availability'] == {'both_known': 4, 'fluka_only_known': 0,
                                                     'geant4_only_known': 0, 'both_unavailable': 2}


def test_pairing_rejects_different_generated_cohorts(audit):
    left, right = analyze(audit), analyze(audit)
    right['origins']['source_entry'][0] = 999
    with pytest.raises(ValueError, match='paired'):
        audit.paired_difference(left, right, seed=1, replicates=100)


@pytest.mark.parametrize('fault', ['schema', 'algorithm', 'input', 'written', 'loss_closure', 'negative'])
def test_reconstruction_provenance_failures_cannot_become_inefficiency(audit, fault):
    meta = dict(schema=2, selection_algorithm='pairing_missing_mass',
                counts_by_run_state=[dict(run=1321, polarization=0, input=4, written=2,
                                          chi_square=1, missing_mass=1, raw_input=6,
                                          skipped_no_tagger=0)])
    if fault == 'schema':
        meta['schema'] = True
    elif fault == 'algorithm':
        meta['selection_algorithm'] = 'fit'
    elif fault in ('input', 'written'):
        meta['counts_by_run_state'][0][fault] += 1
    elif fault == 'loss_closure':
        meta['counts_by_run_state'][0]['missing_mass'] = 0
    else:
        meta['counts_by_run_state'][0]['chi_square'] = -1
    with pytest.raises(ValueError):
        audit.validate_reco_metadata(meta, input_rows=4, written_rows=2)


def test_reconstruction_cause_counters_close_without_counting_raw_input_twice(audit):
    meta = dict(schema=2, selection_algorithm='pairing_missing_mass',
                counts_by_run_state=[dict(run=1321, polarization=0, input=4, written=2,
                                          chi_square=1, missing_mass=1, raw_input=6,
                                          skipped_no_tagger=0)])
    assert audit.validate_reco_metadata(meta, input_rows=4, written_rows=2) == {
        'input': 4, 'written': 2, 'chi_square': 1, 'missing_mass': 1, 'raw_input': 6,
        'skipped_no_tagger': 0}


def test_zero_yield_counter_is_valid_without_fabricated_written_key(audit):
    meta = dict(schema=2, selection_algorithm='pairing_missing_mass',
                counts_by_run_state=[dict(run=1321, polarization=0, input=3, chi_square=3)])
    result = audit.validate_reco_metadata(meta, input_rows=3, written_rows=0)
    assert result['input'] == 3


def test_report_publication_is_closed_and_refuses_overwrite(audit, tmp_path):
    import json
    import re
    arm = analyze(audit)
    product = dict(schema=1, diagnostic_only=True, arms=dict(fluka=arm, geant4=arm),
                   paired_difference=audit.paired_difference(arm, arm, seed=123, replicates=100))
    output = tmp_path / 'figures'
    audit.publish_report(product, output)
    saved = json.loads((output / 'audit.json').read_text())
    assert saved['arms']['fluka']['totals']['reco']['generated'] == 6
    assert saved['arms']['fluka']['migration']['column_closure'] == [1., 1., 1., 1., None, 1.]
    for relative in re.findall(r'(?:href|src)="([^"]+)"', (output / 'index.html').read_text()):
        assert (output / relative).is_file()
    with pytest.raises(FileExistsError):
        audit.publish_report(product, output)


@pytest.mark.parametrize('fault', ['failed', 'missing_stage', 'wrong_trigger', 'wrong_source'])
def test_response_receipt_must_certify_complete_diagnostic_chain(audit, fault):
    stages = 'beam digitize cylinders newplan tagger central forward trigger h70 preanalysis selection reconstruction'.split()
    receipt = dict(status='passed', stages={s: dict(status='passed') for s in stages},
                   acquisition_period='1998_uv', acquisition_run=1321,
                   response_source_run=1321, trigger_profile='either', seeds={'digitize': 1729})
    if fault == 'failed':
        receipt['status'] = 'failed'
    elif fault == 'missing_stage':
        receipt['stages'].pop('reconstruction')
    elif fault == 'wrong_trigger':
        receipt['trigger_profile'] = 'bgo'
    else:
        receipt['response_source_run'] = 999
    with pytest.raises(ValueError):
        audit.validate_response_receipt(receipt)


def test_ambiguous_root_metadata_cycles_are_rejected(audit, tmp_path):
    import uproot
    path = tmp_path / 'ambiguous.root'
    with uproot.recreate(path) as root:
        root['metadata'] = '{"schema": 1}'
        root['metadata'] = '{"schema": 2}'
    with pytest.raises(ValueError, match='cycles'):
        audit._metadata(path)


@pytest.mark.parametrize('fault', ['source_changed', 'model_changed', 'extra_input'])
def test_complete_reconstruction_lineage_is_hash_bound(audit, tmp_path, fault):
    import hashlib
    paths = {name: tmp_path / name for name in ('h85.root', 'reconstruct.py', 'bdt.json', 'other.root')}
    for name, path in paths.items():
        path.write_text(name)
    def identity(path):
        return dict(path=str(path), size=path.stat().st_size,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    meta = dict(inputs=[identity(paths['h85.root'])], source_files=[identity(paths['reconstruct.py'])],
                model_inputs=[identity(paths['bdt.json'])])
    digest = meta['inputs'][0]['sha256']
    if fault == 'source_changed':
        paths['reconstruct.py'].write_text('altered producer')
    elif fault == 'model_changed':
        paths['bdt.json'].write_text('altered model')
    else:
        meta['inputs'].append(identity(paths['other.root']))
    with pytest.raises(ValueError):
        audit.verify_reconstruction_lineage(meta, paths['h85.root'], digest, {})


def test_paired_outcomes_preserve_unavailable_combinations(audit):
    left, right = analyze(audit), analyze(audit)
    right['origins']['reco_pass'][0] = False
    right['origins']['unavailable'][0] = True
    result = audit.paired_difference(left, right, seed=1, replicates=100)['overall']
    assert result['paired_outcomes']['labels'] == ['pass', 'known_rejection', 'unavailable']
    # Rows FLUKA, columns Geant4: the extra origin is pass/unknown, not pass/fail.
    assert result['paired_outcomes']['counts'] == [[1, 0, 1], [0, 2, 0], [0, 0, 2]]
