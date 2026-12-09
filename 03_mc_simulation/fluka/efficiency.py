"""Diagnostic, unit-weight efficiency audit of matched generated origins.

This tool never changes Stage 08 estimators. Availability bounds are identification
bounds, not confidence intervals. A known false trigger proves rejection even if
another detector domain is unavailable; otherwise missing information stays unknown.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import NormalDist

import numpy as np

ENERGY_EDGES = np.array([1.10, 1.20, 1.30, 1.40, 1.50])
STAGES = ('h70', 'h80', 'h85', 'reco')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def wilson(passed, total, confidence=.95):
    """Two-sided binomial Wilson interval; empty denominators are not estimates."""
    if total == 0:
        return None
    require(0 <= passed <= total, 'Invalid binomial counts')
    z = NormalDist().inv_cdf((1 + confidence) / 2)
    p = passed / total
    center = (p + z*z/(2*total)) / (1 + z*z/total)
    half = z*np.sqrt(p*(1-p)/total + z*z/(4*total*total)) / (1 + z*z/total)
    return [max(0., float(center-half)), min(1., float(center+half))]


def estimate(passed, unavailable, weights):
    """Estimate one cumulative stage without counting unknown responses as losses."""
    passed, unavailable, weights = map(np.asarray, (passed, unavailable, weights))
    require(passed.shape == unavailable.shape == weights.shape, 'Stage column length mismatch')
    require(np.all(weights == 1.), 'Only unit-unweighted inference is supported')
    require(not np.any(passed & unavailable), 'Passing and unavailable sets overlap')
    masks = dict(generated=np.ones(len(weights), dtype=bool), pass_=passed,
                 rejected=~(passed | unavailable), unavailable=unavailable)
    masks['pass'] = masks.pop('pass_')
    counts = {key: int(np.count_nonzero(mask)) for key, mask in masks.items()}
    n, p, u = counts['generated'], counts['pass'], counts['unavailable']
    known = n-u
    return dict(**counts, known=known,
                sumw={k: float(weights[m].sum()) for k, m in masks.items()},
                sumw2={k: float(np.square(weights[m]).sum()) for k, m in masks.items()},
                pass_generated=p/n if n else None, pass_known=p/known if known else None,
                missing_response_bounds=[p/n, (p+u)/n] if n else None,
                wilson_generated=wilson(p, n), wilson_known=wilson(p, known),
                status='empty' if n == 0 else ('low_statistics' if n < 30 or p < 10 else 'estimable'))


def energy_index(values):
    """Four approved bins followed by below and above; include exact final edge."""
    values = np.asarray(values, dtype=float)
    require(np.all(np.isfinite(values)), 'Truth energy must be finite')
    result = np.searchsorted(ENERGY_EDGES, values, side='right')-1
    result[values == ENERGY_EDGES[-1]] = 3
    result[values < ENERGY_EDGES[0]] = 4
    result[values > ENERGY_EDGES[-1]] = 5
    return result.astype(int)


def _columns(table, names, size=None):
    result = {key: np.asarray(table[key]) for key in names}
    if size is None:
        size = len(next(iter(result.values())))
    require(all(v.ndim == 1 and len(v) == size for v in result.values()), 'Column length mismatch')
    return result


def _integers(values, label):
    require(np.issubdtype(values.dtype, np.integer), f'{label} must be integral')


def analyze_arm(truth, ledger, selected, reco_energy, *, h70_path):
    """Join truth→h70→h80→h85→raw reconstruction; fail closed on ambiguity.

    Tables may arrive in different orders. Canonical output follows truth rows;
    source_entry is an original-generator entry, never an implicit row offset.
    Duplicate candidates require an explicit selection contract and are unsupported.
    """
    truth = _columns(truth, ('event', 'source_entry', 'energy_GeV', 'generation_weight'))
    n = len(truth['event'])
    for key in ('event', 'source_entry'):
        _integers(truth[key], key)
        require(len(np.unique(truth[key])) == n, f'Duplicate truth {key}')
    require(np.all(truth['source_entry'] >= 0), 'Negative generator origin')
    require(np.all(truth['generation_weight'] == 1.), 'Only unit-unweighted inference is supported')
    bins = energy_index(truth['energy_GeV'])
    fields = ('event', 'source_entry', 'h70_entry', 'central_available', 'forward_available',
              'tagger_available', 'trigger_accepted', 'reason_bits', 'weight_available', 'generation_weight')
    led = _columns(ledger, fields, n)
    for key in fields[:-1]:
        _integers(led[key], key)
    require(len(np.unique(led['source_entry'])) == n
            and set(led['source_entry']) == set(truth['source_entry']), 'Ledger origin bijection mismatch')
    by_source = {int(source): i for i, source in enumerate(led['source_entry'])}
    order = np.array([by_source[int(source)] for source in truth['source_entry']], dtype=int)
    led = {key: value[order] for key, value in led.items()}
    require(np.array_equal(led['event'], truth['event']), 'Ledger event/origin mismatch')
    require(np.all(led['weight_available'] == 1) and np.all(led['generation_weight'] == 1.),
            'Unit generation weight unavailable or nonunit')
    reason = np.zeros(n, dtype=np.int64)
    for domain, bit in (('central', 1), ('forward', 2), ('tagger', 4)):
        flag = led[domain+'_available']
        require(np.all(np.isin(flag, [0, 1])), f'Invalid {domain} availability')
        reason |= (flag == 0).astype(int)*bit
    trigger = led['trigger_accepted']
    require(np.all(np.isin(trigger, [-1, 0, 1])), 'Invalid ternary trigger')
    reason |= (trigger == -1).astype(int)*8 | (trigger == 0).astype(int)*16
    require(np.array_equal(reason, led['reason_bits']), 'h70 reason bits/availability mismatch')
    eligible = reason == 0
    require(np.array_equal(led['h70_entry'] >= 0, eligible), 'h70 rows/availability mismatch')
    require(np.all(led['h70_entry'][~eligible] == -1), 'Invalid absent h70 entry')
    h70_ids = led['h70_entry'][eligible]
    require(np.array_equal(np.sort(h70_ids), np.arange(eligible.sum())), 'h70 entry bijection mismatch')
    inverse = {int(entry): i for i, entry in enumerate(led['h70_entry']) if entry >= 0}
    unavailable = (trigger != 0) & ~eligible
    passes = {'h70': eligible}
    origin_rows = {}
    for stage in ('h80', 'h85', 'reco'):
        tab = _columns(selected[stage], ('RawSourceFile', 'RawSourceEntry'))
        entries = tab['RawSourceEntry']
        _integers(entries, stage+' source entries')
        require(not len(entries) or set(map(str, tab['RawSourceFile'])) == {str(h70_path)},
                stage+' selected source mismatch')
        require(len(np.unique(entries)) == len(entries), stage+' duplicate candidates unsupported')
        require(all(int(entry) in inverse for entry in entries), stage+' orphan source entry')
        rows = np.array([inverse[int(entry)] for entry in entries], dtype=int)
        mask = np.zeros(n, dtype=bool)
        mask[rows] = True
        require(np.all(~mask | passes[STAGES[STAGES.index(stage)-1]]), stage+' is not a subset of prior stage')
        passes[stage], origin_rows[stage] = mask, rows
    reco_energy = np.asarray(reco_energy, dtype=float)
    require(reco_energy.shape == origin_rows['reco'].shape, 'Reconstructed energy length mismatch')
    energies = np.full(n, np.nan)
    energies[origin_rows['reco']] = reco_energy
    weights = truth['generation_weight']

    def stage_estimates(mask):
        return {stage: estimate(passed[mask], unavailable[mask], weights[mask]) for stage, passed in passes.items()}

    states = np.where(trigger == 0, 'trigger_rejected', np.where(trigger == -1, 'trigger_unknown',
                      np.where(eligible, 'pass', 'detector_unavailable')))
    energy_labels = ['[1.10,1.20)', '[1.20,1.30)', '[1.30,1.40)', '[1.40,1.50]', 'below', 'above']
    # All generated origins occupy exactly one migration/loss row.
    migration_rows = np.full(n, 8, dtype=int)
    migration_rows[~unavailable] = 7
    finite_reco = passes['reco'] & np.isfinite(energies)
    migration_rows[passes['reco'] & ~np.isfinite(energies)] = 6
    migration_rows[finite_reco] = energy_index(energies[finite_reco])
    counts = np.zeros((9, 6), dtype=int)
    np.add.at(counts, (migration_rows, bins), 1)
    totals = np.bincount(bins, minlength=6)
    require(np.array_equal(counts.sum(axis=0), totals), 'Migration column closure failed')
    normalized = [[float(counts[r, b]/totals[b]) if totals[b] else None for b in range(6)] for r in range(9)]
    return dict(totals=stage_estimates(np.ones(n, dtype=bool)),
                energy_bins=[dict(index=b, low_GeV=float(ENERGY_EDGES[b]), high_GeV=float(ENERGY_EDGES[b+1]),
                                  upper_inclusive=b == 3, stages=stage_estimates(bins == b)) for b in range(4)],
                outside_truth={name: dict(stages=stage_estimates(bins == b)) for b, name in [(4, 'below'), (5, 'above')]},
                availability=dict(states=dict(sorted(Counter(map(str, states)).items())),
                                  reason_combinations={str(k): int(v) for k, v in sorted(Counter(map(int, reason)).items())},
                                  unavailable_marginals={domain: int(np.count_nonzero(led[domain+'_available'] == 0))
                                                         for domain in ('central', 'forward', 'tagger')},
                                  trigger_counts={str(k): int(np.count_nonzero(trigger == k)) for k in (-1, 0, 1)}),
                origins=dict(source_entry=truth['source_entry'].tolist(), event=truth['event'].tolist(),
                             energy_GeV=truth['energy_GeV'].tolist(), generation_weight=weights.tolist(),
                             reason_bits=reason.tolist(), availability_state=states.tolist(),
                             unavailable=unavailable.tolist(), h70_entry=led['h70_entry'].tolist(),
                             **{stage+'_pass': passed.tolist() for stage, passed in passes.items()},
                             reco_energy_GeV=[float(e) if np.isfinite(e) else None for e in energies]),
                migration=dict(orientation='rows=reconstructed energy or loss; columns=generated truth energy',
                               row_labels=energy_labels+['reco_energy_unknown', 'known_rejection', 'unavailable'],
                               column_labels=energy_labels, counts=counts.tolist(),
                               sumw=counts.astype(float).tolist(), sumw2=counts.astype(float).tolist(),
                               generated=totals.tolist(), normalized=normalized,
                               column_closure=[1. if total else None for total in totals]))


def paired_difference(fluka, geant4, *, seed, replicates=10000):
    """Resample matched generated origins, conditional on each fixed truth bin."""
    a, b = fluka['origins'], geant4['origins']
    for key in ('source_entry', 'event', 'energy_GeV', 'generation_weight'):
        require(a[key] == b[key], 'Different paired generated cohorts: '+key)
    require(replicates >= 100, 'At least 100 bootstrap replicates required')
    rng = np.random.default_rng(seed)
    pa, pb = (np.asarray(x['reco_pass'], dtype=bool) for x in (a, b))
    ua, ub = (np.asarray(x['unavailable'], dtype=bool) for x in (a, b))
    bins = energy_index(a['energy_GeV'])

    def one(mask):
        x, y, u, v = pa[mask], pb[mask], ua[mask], ub[mask]
        n = len(x)
        outcomes = np.zeros((3, 3), dtype=int)
        np.add.at(outcomes, (np.where(u, 2, np.where(x, 0, 1)), np.where(v, 2, np.where(y, 0, 1))), 1)
        joint = dict(both_known=int((~u & ~v).sum()), fluka_only_known=int((~u & v).sum()),
                     geant4_only_known=int((u & ~v).sum()), both_unavailable=int((u & v).sum()))
        result = dict(generated=n, joint_availability=joint, difference=None, bootstrap_interval=None,
                      missing_response_difference_bounds=None,
                      paired_outcomes=dict(labels=['pass', 'known_rejection', 'unavailable'],
                                           orientation='rows=FLUKA; columns=Geant4', counts=outcomes.tolist()))
        if n:
            delta = x.astype(float)-y.astype(float)
            # Bounded batches prevent O(replicates*N) peak storage.
            samples = np.concatenate([delta[rng.integers(n, size=(min(256, replicates-start), n))].mean(axis=1)
                                      for start in range(0, replicates, 256)])
            result.update(difference=float(delta.mean()),
                          bootstrap_interval=np.quantile(samples, [.025, .975]).tolist(),
                          missing_response_difference_bounds=[float((x.sum()-y.sum()-v.sum())/n),
                                                              float((x.sum()+u.sum()-y.sum())/n)])
        return result

    return dict(method='paired generated-origin percentile bootstrap; pass/generated difference',
                confidence=.95, seed=int(seed), replicates=int(replicates),
                availability_policy='Unknown responses are separate; difference concerns observed diagnostic passes only.',
                overall=one(np.ones(len(pa), dtype=bool)), energy_bins=[one(bins == i) for i in range(4)])


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _metadata(path, key='metadata'):
    import uproot
    with uproot.open(path) as root:
        _validate_cycles(root, path)
        obj = root[key]
        return json.loads(obj.member('fTitle') if obj.classname == 'TNamed' else str(obj))


def _validate_cycles(root, path):
    keys = root.keys(cycle=True, recursive=False)
    require(len({key.rsplit(';', 1)[0] for key in keys}) == len(keys), f'Duplicate ROOT cycles: {path}')


def _arrays(path, tree, fields=None):
    import uproot
    with uproot.open(path) as root:
        _validate_cycles(root, path)
        return root[tree].arrays(fields, library='np')


def validate_reco_metadata(meta, *, input_rows, written_rows):
    """Validate schema 2 and mutually exclusive recorded reconstruction losses."""
    require(type(meta.get('schema')) is int and meta['schema'] == 2
            and meta.get('selection_algorithm') == 'pairing_missing_mass',
            'Raw reconstruction requires schema 2 / pairing_missing_mass')
    rows = meta.get('counts_by_run_state')
    require(isinstance(rows, list), 'Missing reconstruction run-state counts')
    states = set()
    totals = Counter()
    loss_fields = {'outside_energy', 'not_one_proton', 'fewer_than_four_photons', 'bdt_gate',
                   'chi_square', 'impossible_energy', 'missing_mass'}
    nonloss_fields = {'input', 'written', 'raw_input', 'skipped_no_tagger'}
    for row in rows:
        require(isinstance(row, dict) and {'run', 'polarization', 'input'} <= row.keys(),
                'Incomplete reconstruction counters')
        state = (row['run'], row['polarization'])
        require(state not in states, 'Duplicate reconstruction run state')
        states.add(state)
        counts = {key: value for key, value in row.items() if key not in ('run', 'polarization')}
        require(set(counts) <= loss_fields | nonloss_fields, 'Unknown reconstruction rejection category')
        require(all(type(value) is int and value >= 0 for value in counts.values()), 'Invalid reconstruction count')
        require(counts['input'] == counts.get('written', 0) + sum(counts.get(key, 0) for key in loss_fields),
                'Reconstruction loss counters do not close')
        totals.update(counts)
    require(totals['input'] == input_rows and totals['written'] == written_rows,
            'Reconstruction input/output counters mismatch actual rows')
    return dict(totals)


def _has_input(meta, path, digest):
    return any(row.get('path') == str(path) and row.get('sha256') == digest for row in meta.get('inputs', []))


def validate_response_receipt(receipt):
    stages = 'beam digitize cylinders newplan tagger central forward trigger h70 preanalysis selection reconstruction'.split()
    require(receipt.get('status') == 'passed' and all(receipt.get('stages', {}).get(stage, {}).get('status') == 'passed'
                                                   for stage in stages), 'Incomplete or failed response chain receipt')
    require(receipt.get('acquisition_period') == '1998_uv' and receipt.get('acquisition_run') == 1321
            and receipt.get('response_source_run') == 1321 and receipt.get('trigger_profile') == 'either',
            'Response receipt configuration mismatch')
    require(isinstance(receipt.get('seeds'), dict) and bool(receipt['seeds']), 'Missing response seeds')


def verify_reconstruction_lineage(meta, expected_input, expected_hash, watched):
    """Verify the entire declared producer/model lineage and single h85 input."""
    expected_input = Path(expected_input).resolve(strict=True)
    inputs = meta.get('inputs')
    require(isinstance(inputs, list) and len(inputs) == 1 and _has_input(meta, expected_input, expected_hash),
            'Reconstruction requires exactly the declared h85 input')
    verified = {}
    for field in ('inputs', 'source_files', 'model_inputs'):
        records = meta.get(field)
        require(isinstance(records, list) and (bool(records) or field == 'model_inputs'),
                'Incomplete reconstruction lineage: '+field)
        identities = {}
        for row in records:
            require(isinstance(row, dict) and isinstance(row.get('path'), str) and Path(row['path']).is_absolute(),
                    'Invalid reconstruction lineage path')
            path = Path(row['path']).resolve(strict=True)
            require(str(path) == row['path'] and path not in identities, 'Ambiguous reconstruction lineage path')
            digest = sha256(path)
            require(row.get('sha256') == digest and row.get('size') == path.stat().st_size,
                    'Reconstruction lineage SHA256/size mismatch: '+str(path))
            identities[path] = digest
            watched[path] = digest
        verified[field] = {str(path): digest for path, digest in identities.items()}
    return verified


def load_arm(paths, *, period='1998_uv', run=1321):
    """Read only after verifying native binding and all persisted hash links.

    Reuse beam_ledger's explicitly versioned native contracts; unlike the old
    response_audit this does not assume every engine has compact hit schema 3.
    """
    import uproot
    from mc_simulation.geant4 import beam_ledger

    roles = {'truth', 'transport', 'beam', 'h70', 'h70_ledger', 'h70_provenance', 'h80', 'h85', 'reco', 'receipt'}
    require(set(paths) == roles, 'Exact truth/transport/response/reconstruction path set required')
    paths = {key: Path(value).resolve(strict=True) for key, value in paths.items()}
    watched = {path: sha256(path) for path in paths.values()}
    hashes = {role: watched[path] for role, path in paths.items()}
    receipt = json.loads(paths['receipt'].read_text())
    validate_response_receipt(receipt)
    for path, digest in receipt.get('sha256', {}).items():
        beam_ledger._watch(path, digest, watched)
    require(all(receipt.get('sha256', {}).get(str(paths[role])) == hashes[role] for role in ('truth', 'transport')),
            'Response receipt truth/transport hash mismatch')
    require(all(receipt.get('outputs_sha256', {}).get(str(paths[role])) == hashes[role]
                for role in ('beam', 'h70', 'h70_ledger', 'h80', 'h85', 'reco')), 'Response receipt output hash mismatch')
    truth, identity, native = beam_ledger._binding(paths['transport'], paths['truth'], watched)
    beam = _metadata(paths['beam'])
    require(beam.get('source_identity') == identity and beam.get('truth_path') == str(paths['truth'])
            and beam.get('truth_sha256') == hashes['truth']
            and beam.get('transport_path') == str(paths['transport'])
            and beam.get('transport_sha256') == hashes['transport'], 'Beam/native/truth hash binding mismatch')
    n = len(truth['event'])
    require(beam.get('events') == beam.get('exported_events') == n
            and beam.get('source_events') == identity.get('source_events'), 'Beam denominator mismatch')
    bl = _arrays(paths['beam'], 'beam_events')
    for key in ('event', 'source_entry', 'energy_GeV', 'generation_weight'):
        require(np.array_equal(bl[key], truth[key]), 'Beam/truth values mismatch: '+key)
    hm, hp = (_metadata(paths[role]) for role in ('h70_ledger', 'h70_provenance'))
    cfg = hp['configuration']
    require(cfg == hm, 'h70 ledger/provenance configuration mismatch')
    require(cfg.get('period') == period and cfg.get('acquisition_run') == run
            and cfg.get('response_source', {}).get('run') == 1321
            and cfg.get('response_source', {}).get('period') == '1998_uv', 'Response acquisition/source mismatch')
    require(cfg.get('generation_ledger_sha256') == hashes['beam']
            and cfg.get('generation_provenance') == beam, 'h70 generation provenance mismatch')
    for path, digest in hp.get('input_sha256', {}).items():
        beam_ledger._watch(path, digest, watched)
    require(hp.get('input_sha256', {}).get(str(paths['beam'])) == hashes['beam']
            and hp.get('input_sha256', {}).get(str(paths['transport'])) == hashes['transport'],
            'h70 input SHA256 mismatch')
    for role in ('h70', 'h70_ledger'):
        relative = str(paths[role].relative_to(paths['h70_provenance'].parent))
        require(hp.get('output_sha256', {}).get(relative) == hashes[role], 'h70 output SHA256 mismatch: '+role)
    ledger = _arrays(paths['h70_ledger'], 'h70_events')
    selected = {stage: _arrays(paths[stage], stage, ['RawSourceFile', 'RawSourceEntry']) for stage in ('h80', 'h85')}
    pre = {stage: _metadata(paths[stage], 'preanalysis_provenance') for stage in ('h80', 'h85')}
    for stage, pp in pre.items():
        require(_has_input(pp, paths['h70'], hashes['h70']), stage+' preanalysis source hash mismatch')
        for domain, name in [('central', 'legacy_mc_etadeu_bgo'), ('forward', 'legacy_mc_etadeu_ow')]:
            require(pp.get(domain+'_pid_policy', {}).get('name') == name, stage+' PID policy mismatch')
    require(pre['h80'] == pre['h85'], 'Selection did not preserve preanalysis provenance')
    n_h70 = int(np.count_nonzero(ledger['h70_entry'] >= 0))
    n_h80 = len(selected['h80']['RawSourceEntry'])
    require(len(_arrays(paths['h70'], 'h70', ['Idrun'])['Idrun']) == n_h70, 'h70 ledger/ROOT row mismatch')
    pre_counts = pre['h80'].get('counts', [])
    require(sum(row.get('input', -1) for row in pre_counts) == n_h70
            and sum(row.get('written', -1) for row in pre_counts) == n_h80
            and sum(row.get('skipped_no_tagger', -1) for row in pre_counts) == n_h70-n_h80,
            'Preanalysis tagger counters do not close')
    reco_meta = _metadata(paths['reco'], 'reconstruction_provenance')
    reco_lineage = verify_reconstruction_lineage(reco_meta, paths['h85'], hashes['h85'], watched)
    tree_name = reco_meta.get('output_tree')
    require(tree_name == 'reco_eta_pi0_chi2', 'Diagnostic audit requires the raw chi2 reconstruction tree')
    with uproot.open(paths['reco']) as root:
        _validate_cycles(root, paths['reco'])
        tree = root[tree_name]
        forbidden = {'eta_fit', 'pi0_fit', 'proton_fit', 'fit_chi2', 'fit_ndf', 'fit_converged'}
        require(not forbidden.intersection(tree.keys()), 'Fitted reconstruction forbidden')
        selected['reco'] = tree.arrays(['RawSourceFile', 'RawSourceEntry'], library='np')
        energy = np.asarray(tree['beam'].array(library='ak')['fE'], dtype=float)
    reco_counts = validate_reco_metadata(reco_meta, input_rows=len(selected['h85']['RawSourceEntry']), written_rows=len(energy))
    result = analyze_arm(truth, ledger, selected, energy, h70_path=str(paths['h70']))
    result['provenance'] = dict(inputs={role: dict(path=str(path), sha256=hashes[role]) for role, path in paths.items()},
                                original_generator_sha256=identity['source_sha256'], canonical_identity='original_generator_SHA256:source_entry',
                                native_summary=native, reconstruction_counts=reco_counts,
                                reconstruction_selection=reco_meta['selection'], preanalysis_counts=pre_counts,
                                response_configuration=cfg)
    result['provenance']['response_receipt'] = receipt
    result['provenance']['reconstruction_lineage'] = reco_lineage
    # Include every transitive native/response input checked by shared validators.
    result['provenance']['verified_transitive_inputs'] = {str(path): digest for path, digest in watched.items()}
    beam_ledger._stable(watched)
    return result


QUALIFICATION = (
    'Exploratory UV 1998 gamma p → eta pi0 p, measured-response source run 1321, '
    'diagnostic trigger either. These are diagnostic transport/response/reconstruction '
    'efficiencies, not production instrumental efficiencies or cross sections. '
    'Equal response seeds do not establish paired detector noise. '
    'Generated origins, including zero-hit events, define every denominator. '
    'Known false trigger decisions prove rejection even with other missing domains; '
    'all other unavailable responses remain separate. Missing-response bounds are '
    'identification bounds, not confidence intervals. Wilson intervals are 95% unit-weight '
    'binomial descriptions; the difference uses paired-origin percentile bootstrap. '
    'Empty bins are not estimable. Low statistics means N < 30 or fewer than 10 passes; '
    'no bins are merged. No measured-data efficiency, physical weights, Stage 08 '
    'correction, or fitted four-vectors enter this audit.'
)


def _render_plots(product, directory):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    colors = dict(fluka='#b34424', geant4='#1c6a9a')
    labels = dict(fluka='FLUKA', geant4='Geant4')
    centers = (ENERGY_EDGES[:-1]+ENERGY_EDGES[1:])/2
    fig, ax = plt.subplots(figsize=(9, 6), layout='constrained')
    for offset, (name, arm) in zip((-.006, .006), product['arms'].items()):
        rows = [row['stages']['reco'] for row in arm['energy_bins']]
        valid = np.array([row['generated'] > 0 for row in rows])
        y = np.array([row['pass_generated'] if row['generated'] else np.nan for row in rows])
        intervals = np.array([row['wilson_generated'] or [np.nan, np.nan] for row in rows])
        ax.errorbar(centers[valid]+offset, y[valid],
                    yerr=np.array([y-intervals[:, 0], intervals[:, 1]-y])[:, valid],
                    fmt='o-', capsize=4, color=colors[name], label=labels[name]+' pass/generated, 95% Wilson')
        bounds = np.array([row['missing_response_bounds'] or [np.nan, np.nan] for row in rows])
        ax.vlines(centers+offset, bounds[:, 0], bounds[:, 1], colors=colors[name], linewidth=9, alpha=.18)
        for x, row in zip(centers+offset, rows):
            if row['generated']:
                ax.annotate(f"{row['pass']}/{row['generated']} (U={row['unavailable']})", (x, row['pass_generated']),
                            xytext=(0, 15 if name == 'fluka' else -23), textcoords='offset points',
                            ha='center', fontsize=8, color=colors[name])
    ax.set(xlabel='Generated photon energy [GeV]', ylabel='Diagnostic reconstruction pass / generated',
           title='Matched origins · raw schema 2 reconstruction · diagnostic trigger either',
           xlim=(1.09, 1.51), ylim=(0., 1.02), xticks=ENERGY_EDGES)
    ax.grid(alpha=.2)
    ax.legend(fontsize=9, loc='upper left')
    fig.savefig(directory/'efficiency.png', dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5), layout='constrained')
    diff = product['paired_difference']
    rows = diff['energy_bins']
    y = np.array([row['difference'] if row['difference'] is not None else np.nan for row in rows])
    intervals = np.array([row['bootstrap_interval'] or [np.nan, np.nan] for row in rows])
    # Percentile intervals need not contain the point estimate: draw endpoints directly.
    ax.vlines(centers, intervals[:, 0], intervals[:, 1], color='#693d8f', linewidth=2)
    ax.plot(centers, y, 'o', color='#693d8f', label='Paired-origin difference with 95% bootstrap interval')
    for x, row in zip(centers, rows):
        if row['generated']:
            low, high = row['missing_response_difference_bounds']
            ax.vlines(x, low, high, color='#693d8f', linewidth=12, alpha=.15)
            ax.annotate(f"N={row['generated']}", (x, row['difference']), xytext=(0, 14),
                        textcoords='offset points', ha='center', fontsize=9)
    ax.axhline(0, color='black', linewidth=.8)
    ax.set(xlabel='Generated photon energy [GeV]', ylabel='FLUKA − Geant4 pass/generated',
           title=f"Diagnostic paired comparison · seed {diff['seed']} · {diff['replicates']} replicates",
           xlim=(1.09, 1.51), xticks=ENERGY_EDGES)
    ax.grid(alpha=.2)
    ax.legend(fontsize=9)
    fig.savefig(directory/'difference.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(14, 7), layout='constrained', sharey=True)
    for ax, (name, arm) in zip(axes, product['arms'].items()):
        migration = arm['migration']
        matrix = np.array([[np.nan if x is None else x for x in row] for row in migration['normalized']])
        image = ax.imshow(matrix, vmin=0, vmax=1, cmap='Blues', aspect='auto')
        ax.set_xticks(range(6), migration['column_labels'], rotation=35, ha='right', fontsize=9)
        ax.set_yticks(range(9), migration['row_labels'], fontsize=9)
        ax.set(xlabel='Generated photon energy [GeV]', title=labels[name]+' · column fractions (counts)')
        for r in range(9):
            for c in range(6):
                value = matrix[r, c]
                text = f'{value:.3f}\n({migration["counts"][r][c]})' if np.isfinite(value) else 'N=0'
                ax.text(c, r, text, ha='center', va='center', fontsize=8,
                        color='white' if np.isfinite(value) and value > .55 else 'black')
    axes[0].set_ylabel('Raw reco energy [GeV] or mutually exclusive loss')
    fig.colorbar(image, ax=axes, shrink=.75, label='Count / generated truth column')
    fig.suptitle('Truth → reconstructed energy, with complete loss accounting · exact last edge included')
    fig.savefig(directory/'migration.png', dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout='constrained', sharey=True)
    for ax, (name, arm) in zip(axes, product['arms'].items()):
        bottom = np.zeros(4)
        for key, color in [('pass', colors[name]), ('rejected', '#bfc5cb'), ('unavailable', '#e8bb58')]:
            values = np.array([arm['totals'][stage][key] for stage in STAGES])
            ax.bar(STAGES, values, bottom=bottom, color=color, label=key)
            for i, value in enumerate(values):
                if value:
                    ax.text(i, bottom[i]+value/2, str(value), ha='center', va='center', fontsize=9)
            bottom += values
        ax.set(title=labels[name]+' cumulative per-origin cutflow', xlabel='Stage')
    axes[0].set_ylabel('Generated origins (counts)')
    axes[1].legend(loc='upper right')
    fig.savefig(directory/'cutflow.png', dpi=160)
    plt.close(fig)


def publish_report(product, output):
    """Atomically publish JSON, PNG figures and linked HTML/Markdown indexes."""
    from graal_common.io.filesystem import atomic_output_directory
    output = Path(output)
    with atomic_output_directory(output, overwrite=False) as staging:
        (staging/'audit.json').write_text(json.dumps(product, indent=2, allow_nan=False)+'\n')
        _render_plots(product, staging)
        lines = ['# Diagnostic FLUKA–Geant4 efficiencies', '', QUALIFICATION, '',
                 '| Engine | Stage | Generated | Pass | Known rejected | Unavailable | Pass/N | Pass/known |',
                 '|---|---|---:|---:|---:|---:|---:|---:|']
        for name, arm in product['arms'].items():
            for stage in STAGES:
                row = arm['totals'][stage]
                ratio = lambda value: 'not estimable' if value is None else f'{value:.4f}'
                lines.append(f"| {name} | {stage} | {row['generated']} | {row['pass']} | {row['rejected']} | "
                             f"{row['unavailable']} | {ratio(row['pass_generated'])} | {ratio(row['pass_known'])} |")
        difference = product['paired_difference']['overall']
        lines += ['', f"Paired FLUKA−Geant4 observed-pass difference: {difference['difference']}; "
                  f"95% bootstrap interval {difference['bootstrap_interval']}. "
                  f"Identification bounds with unavailable responses: {difference['missing_response_difference_bounds']}.", '',
                  'Energy bins: [1.10,1.20), [1.20,1.30), [1.30,1.40), [1.40,1.50] GeV. '
                  'Truth and reconstructed under/overflow are retained. Migration columns include generated below/above range; '
                  'rows include reco below/above range, unknown reco energy, known rejection and unavailable response. '
                  'Every nonempty column closes to one. Sumw and sumw2 equal counts under the enforced unit-weight policy.', '',
                  'Per-origin stage membership and h70 reason bits are in the JSON. Reconstruction rejection causes '
                  'are certified aggregate run-state counters; the individual chi-square/missing-mass cause is not persisted '
                  'per rejected origin and is not invented here.', '', '[Machine-readable audit](audit.json)', '']
        for image, caption in [('efficiency', 'Efficiency and 95% Wilson intervals; translucent bars show missing-response bounds'),
                               ('difference', 'Paired difference and bootstrap; translucent bars show identification bounds'),
                               ('migration', 'Truth-to-reco migration and loss closure'), ('cutflow', 'Per-origin cutflow')]:
            lines += [f'![{caption}]({image}.png)', '']
        (staging/'index.md').write_text('\n'.join(lines))
        import html
        table = '<table><tr><th>Engine</th><th>Generated</th><th>Reco pass</th><th>Known reject</th><th>Unavailable</th></tr>'
        for name, arm in product['arms'].items():
            row = arm['totals']['reco']
            table += '<tr><td>'+html.escape(name)+'</td>'+''.join(f'<td>{row[key]}</td>' for key in ('generated', 'pass', 'rejected', 'unavailable'))+'</tr>'
        table += '</table>'
        images = ''.join(f'<h2>{caption}</h2><img src="{name}.png" alt="{caption}">' for name, caption in
                         [('efficiency', 'Diagnostic efficiency'), ('difference', 'Paired difference'),
                          ('migration', 'Energy migration and losses'), ('cutflow', 'Cutflow')])
        (staging/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<title>Diagnostic FLUKA–Geant4 efficiencies</title><style>body{font:16px system-ui;max-width:1450px;margin:32px auto;padding:0 20px;color:#20252b}'
            'img{width:100%;height:auto}td,th{padding:8px;border:1px solid #ccc}table{border-collapse:collapse}</style>'
            '<h1>Diagnostic FLUKA–Geant4 efficiencies</h1><p>'+html.escape(QUALIFICATION)+'</p>'+table+
            '<p><a href="audit.json">Machine-readable audit</a> · <a href="index.md">Detailed Markdown report</a></p>'+images+'</html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True, help='Explicit per-arm input paths and bootstrap seed')
    parser.add_argument('--output', type=Path, required=True, help='New results_test directory; refuses overwrite')
    args = parser.parse_args()
    config_path = args.config.resolve(strict=True)
    config_hash = sha256(config_path)
    config = json.loads(config_path.read_text())
    output = args.output.resolve()
    repo = Path(__file__).resolve().parents[2]
    require(output.is_relative_to(repo/'results_test'), 'Diagnostic output must live under results_test')
    require(set(config['arms']) == {'fluka', 'geant4'}, 'Exactly FLUKA and Geant4 inputs required')
    arms = {name: load_arm(config['arms'][name]) for name in ('fluka', 'geant4')}
    require(arms['fluka']['provenance']['original_generator_sha256'] == arms['geant4']['provenance']['original_generator_sha256'],
            'Different original generator hashes in paired comparison')
    for key in ('seeds', 'trigger_profile', 'response_source_run', 'acquisition_period', 'acquisition_run'):
        require(arms['fluka']['provenance']['response_receipt'][key] == arms['geant4']['provenance']['response_receipt'][key],
                'Matched-arm response setting mismatch: '+key)
    require(arms['fluka']['provenance']['reconstruction_selection'] == arms['geant4']['provenance']['reconstruction_selection'],
            'Matched-arm reconstruction selection mismatch')
    for role in ('source_files', 'model_inputs'):
        require(arms['fluka']['provenance']['reconstruction_lineage'][role] == arms['geant4']['provenance']['reconstruction_lineage'][role],
                'Matched-arm reconstruction lineage mismatch: '+role)
    difference = paired_difference(arms['fluka'], arms['geant4'], seed=config['bootstrap_seed'],
                                   replicates=config.get('bootstrap_replicates', 10000))
    product = dict(schema=1, diagnostic_only=True, physics_validation=False, qualification=QUALIFICATION,
                   energy_edges_GeV=ENERGY_EDGES.tolist(), last_edge_included=True,
                   interval_method='95% binomial Wilson; denominators explicit at every stage',
                   configuration=dict(path=str(config_path), sha256=config_hash),
                   source=dict(path=str(Path(__file__).resolve()), sha256=sha256(__file__)),
                   arms=arms, paired_difference=difference)
    for arm in arms.values():
        for path, digest in arm['provenance']['verified_transitive_inputs'].items():
            require(sha256(path) == digest, 'Input changed before audit publication: '+path)
    require(sha256(config_path) == config_hash, 'Configuration changed during evaluation')
    publish_report(product, output)
    print(json.dumps(dict(output=str(output), reconstructed={name: arm['totals']['reco']['pass'] for name, arm in arms.items()},
                          paired_difference=difference['overall']), indent=2))


if __name__ == '__main__':
    main()
