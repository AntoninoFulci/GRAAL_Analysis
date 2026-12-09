"""Immutable owner-approved promotions of December 2026 diagnostic models.

The original bundle and scientific receipts retain their diagnostic flags.
Separate, byte-bound promotions record the requested runtime policy without
claiming that a frozen benchmark validates a different Stage-1 gate.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from bdt_training.training import stage2_search as search
from reconstruction.runtime.provenance import file_identities


DEFAULT_MODEL_DIR = (Path(__file__).resolve().parents[2]
                     / 'results/_cache/bdt_models/stage2/uv/selected-model')
DEFAULT_MODEL_DIRS = {
    profile: (Path(__file__).resolve().parents[2]
              / 'results/_cache/bdt_models/stage2/default-20261201'
              / profile / 'selected-model') for profile in ('uv', 'vis')
}
# Original public constants remain aliases for the historical UV-only release.
RELEASE_ID = 'stage2-uv-20261201'
AUTHORIZATION = 'owner_requested_default_2026-12-01'
RELEASE_CONFIG = dict(feature_set='geometry23', objective='ranker', n_estimators=600,
                      max_depth=4, learning_rate=.03, min_child_weight=1.,
                      subsample=.8, colsample_bytree=.8, reg_lambda=20.,
                      reg_alpha=0., gamma=0.)
LIMITATIONS = ['signal_only_proxy_labels', 'test_previously_examined',
               'pre_H13_H14_central_response']
STAGE1_HASHES = {
    'bdt_stage1.json': '086d2f4cc128530fca7299d43a11c2be5e242000056ab9be1c4e571c35cae4d1',
    'stage1_provenance.json': 'f0ab74128ed80be785864df24966c9df26ee239dce069a929444fcb86932cc0d',
    'stage1_threshold.txt': '1be7abaf410bc5729527abe79a26528eae150c93e634d5b7d0459aad79629a6d',
}
STAGE1_THRESHOLD = 0.54678391959799
ENERGY_RANGE_GEV = (1.1, 1.5)
RELEASE_FILES = {
    'selected-model/model.json': '2f879b5cda3ffc439f58e1832e6abd493154f305bb5c072a373a57100c5a7d52',
    'selected-model/metadata.json': '933414e42aeffc1cbe73ca57d8aa60df82d97f09a865558a5bf893a04f7f7df9',
    'manifest.json': '017195e5a54d72a57dee9dee617806e702345774a52a1cf1379eedefde06eb46',
    'selection.json': '42f8b4049efe5bd509e4b4fe8607197c8db4d606036561589469e8a05098e7dc',
    'validation.json': 'c351fdf06f14dba263df2b45de59f21dc1448ec09426a39b7e1b2b570dc75980',
    'pretest-checks.json': 'abbc684eac9dfd14a80b601743f4d7c6cbb9dd0ad8821bd118a3809a5989d2a9',
    'metrics.json': 'd07c42b8a1929c87ffd93905e6ea28c4bad101a1c9a950725968eb7cb85f4e28',
    'completion.json': 'b300277d9febe821197e5522abae04cf8d763d6a8b67e6e18f189081acc11576',
}
RECEIPTS = tuple(name for name in RELEASE_FILES if '/' not in name)

_VIS_FILES = {
    'selected-model/model.json': '55c062f1caea68f762ec60057e2af572547d4ae09f51e3bf2fb63f2ac5d8bc90',
    'selected-model/metadata.json': 'c4e38432e64f365e260c76a9db7fc0bc8d289a80eda97d84ab84c8adf3550976',
    'manifest.json': '16f3ddec5616d0690825a7daca8e59905c83835018525ff490a42e965a351f69',
    'selection.json': '2c2c10c57f9b01383a5d00132e7850b28ede72f324c0e32cec8282c883838b49',
    'validation.json': '97446b89ae94e041e80abdc14ae5e5543083d0a2a1fea3969e08305962d89dc0',
    'pretest-checks.json': '4d1d07b47fc2c9e07365b5639f86fa47866e398e8ff80205c4709a8b4268bc50',
    'metrics.json': '20621ec5c0dcaa8ea5e2bcb5b15cb7db1fe8f53e2d2dccc6ef05927e2d534703',
    'completion.json': 'df492a4d8675df6f9518fcf263159d3115dc0820f002efbf9076aaf11d91c799',
}
_RELEASE_SPECS = {
    RELEASE_ID: dict(
        release_id=RELEASE_ID, profile='uv', config=RELEASE_CONFIG,
        energy_range_gev=list(ENERGY_RANGE_GEV), frozen_stage1_hashes=STAGE1_HASHES,
        stage1_threshold=STAGE1_THRESHOLD, authorization=AUTHORIZATION,
        stage1_policy='frozen_reference_gate', performance_policy='empirical_nonregression',
        files=RELEASE_FILES, limitations=LIMITATIONS),
}
_RELEASE_SPECS['stage2-uv-all-20261201'] = dict(
    _RELEASE_SPECS[RELEASE_ID], release_id='stage2-uv-all-20261201',
    authorization='owner_requested_all_profiles_default_2026-12-01',
    stage1_policy='compatible_gate_with_recorded_identity',
    performance_policy='owner_accepts_measured_regression',
    limitations=LIMITATIONS + ['benchmark_does_not_validate_other_stage1_gates'])
_RELEASE_SPECS['stage2-vis-all-20261201'] = dict(
    _RELEASE_SPECS['stage2-uv-all-20261201'], release_id='stage2-vis-all-20261201',
    profile='vis', energy_range_gev=[.9313, 1.1], stage1_threshold=.3596482412060302,
    config=dict(feature_set='mass2', objective='classifier', n_estimators=150,
                max_depth=2, learning_rate=.03, min_child_weight=1., subsample=1.,
                colsample_bytree=1., reg_lambda=20., reg_alpha=.5, gamma=0.),
    frozen_stage1_hashes={
        'bdt_stage1.json': '76029736d2964b07bc54d2b71f80118a6fd7702aef672218f7bdd7f65dea2081',
        'stage1_provenance.json': 'ca42390b8faf38c696c18397a4c03d29e8926ae12f21bfabe2384f7ad215dbe7',
        'stage1_threshold.txt': 'ebf7286053431e807963a4183526e942bb759fab73b9176b07f5f9c4fae64f0e',
    }, files=_VIS_FILES)
# Do not let mutations of backwards-compatible public dicts alter the registry.
_RELEASE_SPECS = deepcopy(_RELEASE_SPECS)


def _require(condition, reason):
    if not condition:
        raise ValueError(f'Stage-2 promotion: {reason}')


def release_spec(release_id):
    """Return an independent copy of one registered release and its policy."""
    _require(isinstance(release_id, str) and release_id in _RELEASE_SPECS,
             'unsupported release identifier')
    return deepcopy(_RELEASE_SPECS[release_id])


def _paths(directory):
    directory = Path(directory)
    _require(directory.name == 'selected-model', 'expected selected-model directory')
    return [directory.parent / name for name in RELEASE_FILES] + [directory.parent / 'promotion.json']


def load_promotion(directory):
    """Require the exact owner authorization and unchanged release artifacts."""
    directory = Path(directory)
    try:
        paths = _paths(directory)
        before = file_identities(paths)
        promotion = json.loads((directory.parent / 'promotion.json').read_text())
        _require(isinstance(promotion, dict), 'malformed declaration')
        spec = release_spec(promotion.get('release_id'))
        _require(type(promotion.get('schema')) is int and promotion['schema'] == 1
                 and promotion.get('kind') == 'stage2_runtime_promotion'
                 and promotion.get('authorization') == spec['authorization'],
                 'unsupported release or missing owner authorization')
        _require(promotion.get('default_profile') == spec['profile']
                 and promotion.get('energy_range_gev') == spec['energy_range_gev']
                 and promotion.get('frozen_stage1_hashes') == spec['frozen_stage1_hashes']
                 and type(promotion.get('stage1_threshold')) in (int, float)
                 and promotion['stage1_threshold'] == spec['stage1_threshold'],
                 'owner-approved profile, energy or Stage-1 binding mismatch')
        policies = ('stage1_policy', 'performance_policy')
        _require((all(key not in promotion for key in policies) if spec['release_id'] == RELEASE_ID
                  else all(promotion.get(key) == spec[key] for key in policies)),
                 'registered Stage-1 or performance policy mismatch')
        _require(promotion.get('limitations') == spec['limitations'], 'scientific limitations must be retained')
        _require(promotion.get('files') == spec['files'], 'immutable release hashes differ')
        actual = {Path(row['path']): row['sha256'] for row in before}
        _require(all(actual[(directory.parent / name).resolve()] == digest
                     for name, digest in spec['files'].items()), 'immutable artifact hash mismatch')
        _require(before == file_identities(paths), 'artifacts changed during promotion loading')
        return promotion
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(f'Stage-2 promotion: missing or malformed declaration/artifacts: {error}') from error


def _validate_receipts(model, metadata, records, promotion):
    manifest, selection, validation, pretest, metrics, completion = (records[name] for name in RECEIPTS)
    provenance = metadata['provenance']
    hashes = promotion['files']
    config = search.SearchConfig(**metadata['config'])
    spec = release_spec(promotion['release_id'])
    _require(metadata['config'] == spec['config'], 'unsupported released configuration')
    _require(provenance['frozen_search'] == manifest
             and provenance['selection'] == selection
             and selection['finalists'] == validation, 'embedded search receipts differ')
    _require(manifest['schema'] == 1 and manifest['kind'] == 'stage2_staged_search'
             and manifest['diagnostic_only'] is True and manifest['test_previously_examined'] is True
             and provenance['diagnostic_only'] is True and provenance['test_previously_examined'] is True,
             'original diagnostic limitations changed')
    _require(all(provenance[key] == value for key, value in manifest['identity'].items()),
             'frozen input identity mismatch')
    _require(provenance['profile'] == promotion['default_profile']
             and provenance['energy_range_gev'] == promotion['energy_range_gev']
             and provenance['frozen_stage1_hashes'] == promotion['frozen_stage1_hashes']
             and provenance['stage1_threshold'] == promotion['stage1_threshold'],
             'model and promotion binding mismatch')
    # Selection stores the canonical-JSON digest; later receipts store file-byte digests.
    _require(selection['manifest_sha256'] == search.json_hash(manifest)
             and provenance['manifest_sha256'] == hashes['manifest.json']
             and provenance['selection_sha256'] == hashes['selection.json'],
             'manifest or selection hash mismatch')
    _require(selection['test_predictions_started'] is False
             and selection['retrained_on_validation'] is False
             and selection['policy'] == manifest['selection_policy'] == search.POLICY,
             'selection-before-test contract changed')
    expected = {(row['family'], row['objective']) for row in manifest['grid']}
    _require(len(validation) == len(expected)
             and {(row['config']['feature_set'], row['config']['objective'])
                  for row in validation} == expected
             and all(type(row['validation_n']) is int and row['validation_n'] > 0
                     and type(row['validation_correct']) is int
                     and 0 <= row['validation_correct'] <= row['validation_n'] for row in validation)
             and len({row['validation_n'] for row in validation}) == 1,
             'incomplete or malformed validation finalists')
    _require(selection['selected'] == search._select(validation, 'validation_correct')
             and selection['selected']['config'] == metadata['config'], 'selected configuration mismatch')
    settings = metadata['estimator_settings']
    _require(settings == search.estimator_settings(config, settings['n_jobs'])
             and json.loads(model.get_booster().attr('stage2_search_settings')) == settings,
             'saved estimator settings mismatch')
    _require(manifest['feature_schemas'][config.feature_set] == metadata['feature_schema'],
             'frozen feature schema mismatch')
    _require(pretest['selection_sha256'] == hashes['selection.json']
             and type(pretest['repeat_threads']) is int and pretest['repeat_threads'] > 0
             and type(pretest['max_abs_score_difference']) in (int, float)
             and pretest['max_abs_score_difference'] == 0.
             and pretest['saved_model_roundtrip_exact'] is True,
             'pretest repeat or saved-model roundtrip failed')
    _require(metrics['diagnostic_only'] is True and metrics['runtime_eligible'] is False
             and metrics['test_previously_examined'] is True,
             'original eligibility limitations changed')
    _require(metrics['selected_config'] == metadata['config']
             and metrics['selected_model_sha256'] == metadata['model_sha256']
             and metrics['feature_schema_sha256'] == metadata['feature_schema_sha256']
             and metrics['manifest_sha256'] == hashes['manifest.json']
             and metrics['selection_sha256'] == hashes['selection.json'],
             'metrics model or receipt binding mismatch')
    _require(all(metrics[key] == provenance[key] for key in (
        'profile', 'frozen_stage1_hashes', 'dataset_sha256', 'split_sha256', 'label_policy')),
        'metrics frozen input identity mismatch')
    _require(type(metrics['repeat_max_abs_score_difference']) in (int, float)
             and metrics['repeat_max_abs_score_difference'] == 0.
             and metrics['saved_model_roundtrip_exact'] is True,
             'metrics repeat or roundtrip failed')
    _require(completion == dict(manifest_sha256=hashes['manifest.json'],
                               selection_sha256=hashes['selection.json'],
                               metrics_sha256=hashes['metrics.json'],
                               predictions_sha256=metrics['predictions_sha256']),
             'completion receipt mismatch')


def load_promoted_bundle(directory):
    """Load one released search bundle and capture all nine immutable identities.

    The reconstruction adapter still validates empirical counts and the actual
    Stage-1 gate. Historical frozen-v2 loading remains a separate contract.
    """
    directory = Path(directory)
    try:
        paths = _paths(directory)
        identities = file_identities(paths)
        promotion = load_promotion(directory)
        model, metadata = search.load_bundle(directory)
        records = {name: json.loads((directory.parent / name).read_text()) for name in RECEIPTS}
        _validate_receipts(model, metadata, records, promotion)
        _require(identities == file_identities(paths), 'artifacts changed during bundle loading')
        return model, metadata, identities, promotion
    except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError) as error:
        raise ValueError(f'Stage-2 promotion: missing or malformed bundle/receipts: {error}') from error
