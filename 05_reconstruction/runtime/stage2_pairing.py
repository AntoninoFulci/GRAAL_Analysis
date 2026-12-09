"""Candidate ranking after a provenance-bound Stage-1 gate.

Eligibility is the predeclared point-count comparison on signal-only proxy
labels. Owner-approved deployment can accept measured regression and a
compatible different gate; neither implies new performance validation.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import numpy as np

from bdt_training.training import stage2_diagnostic, stage2_optimization as opt
from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.channels import ETA_PI0_HYP, M_PROTON
from graal_common.physics.energy_binning import EnergyBinning
from graal_common.physics.pairing import chi2_per_pairing, pair_masses, pairings
from graal_common.stage1.artifacts import Stage1Provenance
from graal_common.stage1.features import FEATURE_NAMES_S1
from reconstruction.runtime.provenance import file_identities, stage1_domain
from reconstruction.runtime.stage1_gate import Stage1Gate


ALGORITHM = 'stage2_candidate_bdt'
ELIGIBILITY_POLICY = 'at least chi2 correct count on qualified primary and common nominal test'
SELECTION_POLICY = 'max correct count; fewer trees, lower depth, fewer features, classifier first'
STAGE1_FILES = ('bdt_stage1.json', 'stage1_provenance.json', 'stage1_threshold.txt')
RECEIPTS = ('frozen-inputs.json', 'selection.json', 'validation.json',
            'pretest-checks.json', 'metrics.json')


def default_stage2_model_dir(stage1_model_dir=None, *, profile='uv', repo_root=None):
    """Keep named bundles in the same checkout even when code is wheel-installed."""
    from reconstruction.runtime.stage2_release import DEFAULT_MODEL_DIRS
    _require(profile in DEFAULT_MODEL_DIRS, 'explicit UV/VIS profile required')
    relative = Path('stage2/default-20261201') / profile / 'selected-model'
    if stage1_model_dir is not None:
        stage1 = Path(stage1_model_dir).absolute()
        if stage1.name in ('uv', 'vis') and stage1.parent.parent.name == 'bdt_models':
            return stage1.parent.parent / relative
    if repo_root is not None:
        return Path(repo_root) / 'results/_cache/bdt_models' / relative
    return DEFAULT_MODEL_DIRS[profile]


def resolve_stage2_model_dir(method='auto', directory=None, *, profile, energy_range_gev,
                            stage1_model_dir=None, stage1_hashes=None,
                            channel='eta_pi0', partner_mass=M_PROTON, repo_root=None):
    """Select the profile default; auto is a compatibility alias for stage2.

    Loading checks domain and actual Stage-1 compatibility. Neither alias
    silently substitutes chi2 when the requested deployment is invalid.
    """
    _require(method in ('auto', 'chi2', 'stage2'), 'unknown pairing method')
    if method == 'chi2':
        _require(directory is None, 'chi2 pairing conflicts with a Stage-2 model directory')
        return None
    if directory is not None:
        return Path(directory)
    from reconstruction.runtime.stage2_release import load_promotion
    _require(channel == 'eta_pi0' and partner_mass == M_PROTON,
             'Stage-2 default requires eta_pi0 and a proton target')
    requested = _bounds(energy_range_gev, profile)
    default_directory = default_stage2_model_dir(stage1_model_dir, profile=profile, repo_root=repo_root)
    promotion = load_promotion(default_directory)
    low, high = promotion['energy_range_gev']
    _require(low <= requested[0] < requested[1] <= high, 'requested energy exceeds Stage-2 domain')
    return default_directory


def _require(condition, reason):
    if not condition:
        raise ValueError(f'Stage-2: {reason}')


def _digest(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


def _bounds(value, profile):
    _require(isinstance(value, (list, tuple)) and len(value) == 2
             and all(type(v) in (int, float) and np.isfinite(v) for v in value),
             'explicit bounded energy domain required')
    return EnergyBinning(value).validate_profile(get_beam_profile(profile)).energy_range_gev


def _counts(record, *, allow_regression=False):
    keys = ('n', 'both_correct', 'both_wrong', 'recovered', 'spoiled')
    _require(isinstance(record, dict) and all(type(record.get(k)) is int
             and record[k] >= 0 for k in keys), 'malformed eligibility counts')
    n = record['n']
    _require(n > 0 and sum(record[k] for k in keys[1:]) == n, 'inconsistent eligibility counts')
    for name, expected in (
            ('chi2_accuracy', (record['both_correct'] + record['spoiled']) / n),
            ('bdt_accuracy', (record['both_correct'] + record['recovered']) / n),
            ('gain', (record['recovered'] - record['spoiled']) / n)):
        value = record.get(name)
        _require(type(value) in (int, float) and np.isfinite(value)
                 and np.isclose(value, expected, rtol=0, atol=1e-12),
                 'eligibility accuracy/count mismatch')
    _require(allow_regression or record['recovered'] >= record['spoiled'], 'empirically ineligible pairing model')


def _validate_receipts(metadata, records, hashes):
    provenance = metadata['provenance']
    frozen, selection, validation, pretest, metrics = (records[name] for name in RECEIPTS)
    _require(provenance['experimental_only'] is True and provenance['test_previously_examined'] is True,
             'experimental/pre-examined-test limitations required')
    _require(provenance['frozen_inputs_sha256'] == hashes['frozen-inputs.json']
             and provenance['selection_sha256'] == hashes['selection.json'], 'frozen receipt hash mismatch')
    for key in ('profile', 'energy_range_gev', 'stage1_threshold', 'frozen_stage1_hashes',
                'dataset_sha256', 'split_sha256', 'origin_split_sha256', 'input_sha256',
                'input_directory', 'label_policy'):
        _require(provenance[key] == frozen[key], f'frozen binding mismatch: {key}')
    for key in ('dataset_sha256', 'split_sha256', 'origin_split_sha256'):
        _require(_digest(frozen[key]), f'invalid frozen {key}')
    _require(isinstance(frozen['label_policy'], str) and frozen['label_policy'].strip(), 'label policy missing')
    _require(isinstance(frozen['input_sha256'], dict)
             and set(frozen['input_sha256']) == {'predictions.npz', 'metrics.json'}
             and all(_digest(v) for v in frozen['input_sha256'].values()), 'invalid benchmark identities')
    _require(frozen['grid'] == [c.to_dict() for c in opt.GRID]
             and frozen['feature_schemas'] == {f: opt.feature_schema(f) for f in opt.FEATURE_SCHEMAS},
             'frozen grid/schema mismatch')
    _require(selection['test_predictions_started'] is False and selection['retrained_on_validation'] is False
             and selection['selection_policy'] == SELECTION_POLICY
             and selection['validation_table_sha256'] == hashes['validation.json'], 'invalid selection receipt')
    _require(isinstance(validation, list) and len(validation) == len(opt.GRID)
             and {opt.json_hash(row['config']) for row in validation}
             == {opt.json_hash(c.to_dict()) for c in opt.GRID}, 'incomplete validation grid')
    _require(all(type(row['validation_n']) is int and type(row['validation_correct']) is int
                 and 0 <= row['validation_correct'] <= row['validation_n']
                 and row['validation_n'] > 0 for row in validation)
             and len({row['validation_n'] for row in validation}) == 1, 'invalid validation counts')
    _require(selection['selected'] == opt.select_validation(validation)
             and selection['selected']['config'] == metadata['config'], 'selected configuration mismatch')
    _require(pretest['selection_sha256'] == hashes['selection.json']
             and type(pretest['repeat_threads']) is int and pretest['repeat_threads'] > 0
             and type(pretest['max_abs_score_difference']) in (int, float)
             and pretest['max_abs_score_difference'] == 0.
             and pretest['saved_model_roundtrip_exact'] is True, 'pretest repeat/roundtrip receipt failed')
    _validate_eligibility(metadata, metrics)


def _validate_eligibility(metadata, metrics, *, allow_regression=False):
    """Validate evidence, retaining measured regression when explicitly authorized."""
    frozen = metadata['provenance']
    _require(metrics['selected_config'] == metadata['config']
             and metrics['selected_model_sha256'] == metadata['model_sha256']
             and metrics['feature_schema_sha256'] == metadata['feature_schema_sha256'],
             'eligibility receipt model mismatch')
    for key in ('profile', 'frozen_stage1_hashes', 'dataset_sha256', 'split_sha256', 'label_policy'):
        _require(metrics[key] == frozen[key], f'eligibility binding mismatch: {key}')
    _require(metrics['eligibility_policy'] == ELIGIBILITY_POLICY
             and metrics['test_previously_examined'] is True
             and type(metrics['empirical_eligible']) is bool
             and type(metrics['repeat_max_abs_score_difference']) in (int, float)
             and metrics['repeat_max_abs_score_difference'] == 0.
             and metrics['saved_model_roundtrip_exact'] is True, 'ineligible or malformed eligibility receipt')
    _counts(metrics['primary'], allow_regression=allow_regression)
    nominal = metrics['selection']
    _counts(nominal['qualified_common'], allow_regression=allow_regression)
    empirical = all(record['recovered'] >= record['spoiled']
                    for record in (metrics['primary'], nominal['qualified_common']))
    _require(metrics['empirical_eligible'] == empirical, 'empirical eligibility/count mismatch')
    _require(all(nominal['qualified_common'][key] <= metrics['primary'][key]
                 for key in ('n', 'both_correct', 'both_wrong', 'recovered', 'spoiled')),
             'common nominal counts are not a subset of primary counts')
    keys = ('test_stage1', 'chi2_selected', 'bdt_selected', 'both', 'gained', 'lost')
    _require(all(type(nominal[k]) is int and nominal[k] >= 0 for k in keys)
             and nominal['chi2_selected'] == nominal['both'] + nominal['lost']
             and nominal['bdt_selected'] == nominal['both'] + nominal['gained']
             and nominal['both'] + nominal['lost'] + nominal['gained'] <= nominal['test_stage1']
             and nominal['qualified_common']['n'] <= nominal['both']
             and metrics['primary']['n'] <= nominal['test_stage1'], 'inconsistent nominal selection counts')


class Stage2Pairing:
    """One loaded model and captured identities; no artifact reads at inference."""

    def __init__(self, model, metadata, identities, stage1_identities, promotion=None, *, gate=None):
        self.model = model
        self.promoted = promotion is not None
        if self.promoted:
            from bdt_training.training import stage2_search, stage2_cluster_features
            from reconstruction.runtime import stage2_release
            self.config = stage2_search.SearchConfig(**metadata['config'])
            self._build_features = stage2_cluster_features.build_features
            self._predict_scores = stage2_search.predict_scores
        else:
            self.config = opt.ModelConfig(**metadata['config'])
            self._build_features = opt.build_features
            self._predict_scores = opt.predict_scores
        provenance = metadata['provenance']
        self.energy_range_gev = tuple(provenance['energy_range_gev'])
        self.stage1_inputs = deepcopy(stage1_identities)
        self.source_files = file_identities([stage2_diagnostic.__file__, opt.__file__])
        if self.promoted:
            self.source_files.extend(file_identities([
                stage2_search.__file__, stage2_cluster_features.__file__, stage2_release.__file__]))
        hashes = {Path(row['path']).name: row['sha256'] for row in identities}
        self.pairing_identity = dict(algorithm=ALGORITHM, model_sha256=hashes['model.json'],
                                     metadata_sha256=hashes['metadata.json'])
        self.provenance = dict(stage2_model_inputs=deepcopy(identities), stage2_domain=dict(
            **self.pairing_identity, channel='eta_pi0', hypothesis='eta_pi0',
            beam_profile=provenance['profile'], energy_range_gev=list(self.energy_range_gev),
            frozen_stage1_hashes=deepcopy(provenance['frozen_stage1_hashes']),
            stage1_threshold=provenance['stage1_threshold'], config=metadata['config'],
            feature_schema_sha256=metadata['feature_schema_sha256'],
            photons='exactly_four_after_stage1', tie_policy='lowest_maintained_candidate_index',
            experimental_only=True, signal_only=True, test_previously_examined=True,
            label_policy=provenance['label_policy'], eligibility_policy=ELIGIBILITY_POLICY))
        if self.promoted:
            self.provenance['stage2_domain']['release'] = dict(
                id=promotion['release_id'], promotion_sha256=hashes['promotion.json'],
                authorization=promotion['authorization'])
            if promotion.get('stage1_policy') == 'compatible_gate_with_recorded_identity':
                actual_hashes = {Path(row['path']).name: row['sha256'] for row in stage1_identities}
                reference_match = (actual_hashes == provenance['frozen_stage1_hashes']
                                   and gate.threshold == provenance['stage1_threshold'])
                self.provenance['stage2_domain'].update(
                    stage1_policy=promotion['stage1_policy'],
                    performance_policy=promotion['performance_policy'],
                    actual_stage1_hashes=actual_hashes, actual_stage1_threshold=gate.threshold,
                    stage1_reference_match=reference_match,
                    performance_domain='reference_gate' if reference_match else 'unmeasured_gate_transfer')

    def choose_many(self, photons, protons, beam_energy):
        """Choose each argmax and return its physical chi2, with deterministic ties."""
        photons, protons, beam_energy = (np.asarray(a, dtype=float) for a in (photons, protons, beam_energy))
        n = len(photons)
        _require(photons.shape == (n, 4, 4) and protons.shape == (n, 4)
                 and beam_energy.shape == (n,), 'inference requires exactly four photons and aligned inputs')
        _require(all(np.isfinite(a).all() for a in (photons, protons, beam_energy)), 'nonfinite inference inputs')
        low, high = self.energy_range_gev
        _require(((beam_energy >= low) & (beam_energy <= high)).all(), 'inference outside Stage-2 energy domain')
        if not n:
            return []
        features = self._build_features(photons, protons, beam_energy, self.config.feature_set)
        scores = self._predict_scores(self.model, features, self.config)
        _require(scores.shape == (n, 6) and np.isfinite(scores).all(), 'invalid candidate scores')
        chosen = scores.argmax(axis=1)
        physical = chi2_per_pairing(pair_masses(photons), ETA_PI0_HYP)
        _require(np.isfinite(physical).all(), 'nonfinite candidate chi2')
        candidates = pairings(ETA_PI0_HYP)
        return [(candidates[index], float(physical[row, index])) for row, index in enumerate(chosen)]


def load_stage2_pairing(directory, *, stage1_model_dir, gate, profile, energy_range_gev):
    """Fail closed before reconstruction output creation; bind the actual gate."""
    _require(profile in ('uv', 'vis'), 'explicit UV/VIS profile required')
    _require(stage1_model_dir is not None and type(gate) is Stage1Gate,
             'a bound Stage1Gate and Stage-1 model directory are required')
    directory, stage1_model_dir = Path(directory), Path(stage1_model_dir)
    try:
        header = json.loads((directory/'metadata.json').read_text())
        promotion = None
        if header.get('kind') == 'stage2_cluster_search_diagnostic':
            from reconstruction.runtime.stage2_release import load_promoted_bundle
            model, metadata, identities, promotion = load_promoted_bundle(directory)
            _validate_eligibility(metadata, json.loads((directory.parent/'metrics.json').read_text()),
                                  allow_regression=promotion.get('performance_policy') == 'owner_accepts_measured_regression')
            paths = [Path(row['path']) for row in identities]
        else:
            paths = [directory/'model.json', directory/'metadata.json'] + [directory.parent/n for n in RECEIPTS]
            identities = file_identities(paths)
            hashes = {Path(row['path']).name: row['sha256'] for row in identities}
            records = {name: json.loads((directory.parent/name).read_text()) for name in RECEIPTS}
            model, metadata = opt.load_bundle(directory)
            _validate_receipts(metadata, records, hashes)
        model.get_booster().set_param({'nthread': 1})
        binding = metadata['provenance']
        _require(binding['profile'] == profile, 'model/profile mismatch')
        domain = _bounds(binding['energy_range_gev'], profile)
        requested = _bounds(energy_range_gev, profile)
        _require(domain[0] <= requested[0] < requested[1] <= domain[1], 'requested energy exceeds Stage-2 domain')
        stage1_paths = [stage1_model_dir / name for name in STAGE1_FILES]
        stage1_inputs = file_identities(stage1_paths)
        transfer_allowed = (promotion is not None
                            and promotion.get('stage1_policy') == 'compatible_gate_with_recorded_identity')
        _require(transfer_allowed or {Path(row['path']).name: row['sha256'] for row in stage1_inputs}
                 == binding['frozen_stage1_hashes'], 'frozen Stage-1 artifact mismatch')
        stage1_provenance = Stage1Provenance.from_json((stage1_model_dir/'stage1_provenance.json').read_text())
        _require(stage1_provenance.feature_names == tuple(FEATURE_NAMES_S1), 'Stage-1 feature order mismatch')
        bound_gate = Stage1Gate.load(stage1_model_dir)
        for candidate in (gate, bound_gate):
            _require(candidate.energy_range_gev is not None or candidate.supported_profiles is not None,
                     'explicit bounded Stage-1 domain required')
            candidate.check_hypothesis(ETA_PI0_HYP)
            candidate.check_profile(get_beam_profile(profile), energy_range_gev=domain)
            _require(candidate.signal_channel == 'eta_pi0'
                     and np.isfinite(candidate.threshold) and 0 <= candidate.threshold <= 1
                     and (transfer_allowed or candidate.threshold == binding['stage1_threshold']),
                     'actual Stage-1 threshold/channel mismatch')
        _require(gate.threshold == bound_gate.threshold
                 and json.dumps(stage1_domain(gate), sort_keys=True) == json.dumps(stage1_domain(bound_gate), sort_keys=True)
                 and gate.model.get_booster().save_raw(raw_format='json')
                 == bound_gate.model.get_booster().save_raw(raw_format='json'), 'actual Stage-1 gate/model/domain mismatch')
        _require(identities == file_identities(paths) and stage1_inputs == file_identities(stage1_paths),
                 'artifacts changed during loading')
        return Stage2Pairing(model, metadata, identities, stage1_inputs, promotion, gate=gate)
    except (KeyError, TypeError, AttributeError, OSError, json.JSONDecodeError) as error:
        raise ValueError(f'Stage-2: missing or malformed bundle/receipts: {error}') from error
