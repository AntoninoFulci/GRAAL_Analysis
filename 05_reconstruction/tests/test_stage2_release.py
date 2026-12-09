"""Owner-approved releases preserve diagnostic bytes and separate policy."""
import importlib
import json
from pathlib import Path
import shutil

import pytest

from bdt_training.training.stage2_optimization import file_hash


ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / 'results_test/stage2-server-20261201/search'
FILES = ('selected-model/model.json', 'selected-model/metadata.json',
         'manifest.json', 'selection.json', 'validation.json',
         'pretest-checks.json', 'metrics.json', 'completion.json')


def _write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


@pytest.fixture(params=['legacy_uv', 'uv', 'vis'])
def release(tmp_path, request):
    profile = 'uv' if request.param == 'legacy_uv' else request.param
    source = SOURCES / profile
    if not source.is_dir():
        pytest.skip(f'retained December 2026 {profile.upper()} diagnostic release is unavailable')
    directory = tmp_path / 'release'
    (directory / 'selected-model').mkdir(parents=True)
    for name in FILES:
        shutil.copyfile(source / name, directory / name)
    metadata = json.loads((directory / 'selected-model/metadata.json').read_text())
    provenance = metadata['provenance']
    promotion = dict(
        schema=1, kind='stage2_runtime_promotion',
        release_id=('stage2-uv-20261201' if request.param == 'legacy_uv'
                    else f'stage2-{profile}-all-20261201'),
        default_profile=profile, energy_range_gev=provenance['energy_range_gev'],
        frozen_stage1_hashes=provenance['frozen_stage1_hashes'],
        stage1_threshold=provenance['stage1_threshold'],
        authorization=('owner_requested_default_2026-12-01' if request.param == 'legacy_uv'
                       else 'owner_requested_all_profiles_default_2026-12-01'),
        files={name: file_hash(directory / name) for name in FILES},
        limitations=['signal_only_proxy_labels', 'test_previously_examined',
                     'pre_H13_H14_central_response'])
    if request.param != 'legacy_uv':
        promotion.update(stage1_policy='compatible_gate_with_recorded_identity',
                         performance_policy='owner_accepts_measured_regression')
        promotion['limitations'].append('benchmark_does_not_validate_other_stage1_gates')
    _write(directory / 'promotion.json', promotion)
    return directory / 'selected-model'


def test_promoted_release_preserves_diagnostic_metadata_and_returns_identities(release):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    model, metadata, identities, promotion = module.load_promoted_bundle(release)
    assert metadata['diagnostic_only'] is True
    assert metadata['provenance']['diagnostic_only'] is True
    assert model.n_features_in_ == len(metadata['feature_schema']['feature_names'])
    spec = module.release_spec(promotion['release_id'])
    assert metadata['config'] == spec['config']
    assert promotion['default_profile'] == spec['profile']
    assert promotion == module.load_promotion(release)
    assert module.DEFAULT_MODEL_DIR == ROOT / 'results/_cache/bdt_models/stage2/uv/selected-model'
    assert {Path(row['path']).name for row in identities} == {
        Path(name).name for name in FILES} | {'promotion.json'}
    assert all(row['sha256'] == file_hash(row['path']) for row in identities)
    metrics = json.loads((release.parent / 'metrics.json').read_text())
    assert metrics['runtime_eligible'] is False
    assert metrics['empirical_eligible'] is (promotion['default_profile'] == 'uv')
    if '-all-' in promotion['release_id']:
        assert promotion['stage1_policy'] == 'compatible_gate_with_recorded_identity'
        assert promotion['performance_policy'] == 'owner_accepts_measured_regression'
        assert module.DEFAULT_MODEL_DIRS[promotion['default_profile']] == (
            ROOT / 'results/_cache/bdt_models/stage2/default-20261201'
            / promotion['default_profile'] / 'selected-model')


def test_raw_diagnostic_bundle_is_not_a_runtime_promotion(release):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    (release.parent / 'promotion.json').unlink()
    with pytest.raises(ValueError, match='promotion'):
        module.load_promoted_bundle(release)


@pytest.mark.parametrize(('field', 'value'), [
    ('default_profile', 'vis'), ('energy_range_gev', [1.1, 1.6]),
    ('stage1_threshold', 0.), ('authorization', 'unspecified'),
    ('release_id', 'different-release'), ('limitations', []),
    ('frozen_stage1_hashes', {}),
])
def test_promotion_cannot_expand_owner_authorization(release, field, value):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    path = release.parent / 'promotion.json'
    promotion = json.loads(path.read_text())
    if field == 'default_profile':
        value = 'uv' if promotion[field] == 'vis' else 'vis'
    promotion[field] = value
    _write(path, promotion)
    with pytest.raises(ValueError):
        module.load_promotion(release)


@pytest.mark.parametrize('name', ['selected-model/model.json', 'metrics.json',
                                 'selection.json', 'pretest-checks.json'])
def test_promotion_rejects_changed_immutable_artifact(release, name):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    with (release.parent / name).open('a') as stream:
        stream.write(' ')
    with pytest.raises(ValueError, match='hash|immutable'):
        module.load_promoted_bundle(release)


@pytest.mark.parametrize('field', ['stage1_policy', 'performance_policy'])
def test_promotion_rejects_unregistered_stage1_or_performance_policy(release, field):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    path = release.parent / 'promotion.json'
    promotion = json.loads(path.read_text())
    promotion[field] = 'unregistered'
    _write(path, promotion)
    with pytest.raises(ValueError, match='policy'):
        module.load_promotion(release)


def test_release_registry_returns_independent_specs():
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    identifier = 'stage2-vis-all-20261201'
    spec = module.release_spec(identifier)
    assert spec['profile'] == 'vis'
    assert spec['config']['feature_set'] == 'mass2'
    spec['config']['n_estimators'] = 1
    spec['files'].clear()
    fresh = module.release_spec(identifier)
    assert fresh['config']['n_estimators'] == 150
    assert set(fresh['files']) == set(FILES)
    with pytest.raises(ValueError, match='release'):
        module.release_spec('unknown')


def test_rehashed_promotion_cannot_substitute_model_configuration(release):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    path = release / 'metadata.json'
    metadata = json.loads(path.read_text())
    metadata['config']['max_depth'] = 3
    _write(path, metadata)
    path = release.parent / 'promotion.json'
    promotion = json.loads(path.read_text())
    promotion['files']['selected-model/metadata.json'] = file_hash(release / 'metadata.json')
    _write(path, promotion)
    with pytest.raises(ValueError, match='hash|immutable'):
        module.load_promoted_bundle(release)


def test_loader_detects_receipt_change_during_model_loading(release, monkeypatch):
    module = importlib.import_module('reconstruction.runtime.stage2_release')
    original = module.search.load_bundle

    def load_then_change_receipt(directory):
        result = original(directory)
        with (Path(directory).parent / 'metrics.json').open('a') as stream:
            stream.write(' ')
        return result

    monkeypatch.setattr(module.search, 'load_bundle', load_then_change_receipt)
    with pytest.raises(ValueError, match='artifacts changed during bundle loading'):
        module.load_promoted_bundle(release)
