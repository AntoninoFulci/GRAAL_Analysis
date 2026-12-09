"""Opt-in runtime contracts using small real saved models and frozen receipts."""
import copy
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from bdt_training.training import stage2_optimization as opt
from graal_common.physics.channels import ETA_PI0_HYP, M_PROTON
from graal_common.physics.pairing import chi2_per_pairing, pair_masses, pairings
from graal_common.stage1.artifacts import Stage1Provenance
from graal_common.stage1.features import FEATURE_NAMES_S1
from reconstruction.runtime.stage1_gate import Stage1Gate


def _write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


@pytest.fixture(params=['classifier', 'ranker'])
def runtime_bundle(tmp_path, request):
    from xgboost import XGBClassifier
    rng = np.random.default_rng(87)
    photons = rng.normal(size=(24, 4, 4))
    photons[..., :3] *= .12
    photons[..., 3] = np.linalg.norm(photons[..., :3], axis=-1)
    proton = np.tile([0, 0, .15, .96], (24, 1))
    energy = np.linspace(1.1, 1.5, 24)
    s1 = tmp_path / 'stage1'
    s1.mkdir()
    model = XGBClassifier(n_estimators=2, n_jobs=1, max_depth=1)
    model.fit(rng.normal(size=(24, 26)), np.arange(24) % 2)
    model.save_model(s1 / 'bdt_stage1.json')
    (s1 / 'stage1_threshold.txt').write_text('0.0\n')
    provenance = Stage1Provenance('eta_pi0', 'eta_pi0', .5, False, 'fixture',
                                 .01, .004, 'fixture', tuple(FEATURE_NAMES_S1),
                                 'uv', 1.1, 1.5)
    (s1 / 'stage1_provenance.json').write_text(provenance.to_json())
    hashes = {p.name: opt.file_hash(p) for p in s1.iterdir()}
    config = opt.ModelConfig('mass2', request.param, 160, 2)
    features = opt.build_features(photons, proton, energy, 'mass2')
    trained = opt.fit_model(features, np.arange(24) % 6, np.zeros(24, int), config)
    directory = tmp_path / 'campaign'
    directory.mkdir()
    frozen = dict(profile='uv', energy_range_gev=[1.1, 1.5], stage1_threshold=0.,
                  frozen_stage1_hashes=hashes, dataset_sha256='a'*64, split_sha256='b'*64,
                  origin_split_sha256='c'*64, input_sha256={'predictions.npz': 'd'*64, 'metrics.json': 'e'*64},
                  input_directory='fixture', label_policy='unique proxy; no certified detector ancestry',
                  grid=[c.to_dict() for c in opt.GRID],
                  feature_schemas={f: opt.feature_schema(f) for f in opt.FEATURE_SCHEMAS})
    _write(directory / 'frozen-inputs.json', frozen)
    rows = [dict(config=c.to_dict(), validation_correct=10 if c == config else 9,
                 validation_n=12) for c in opt.GRID]
    _write(directory / 'validation.json', rows)
    selection = dict(selected=opt.select_validation(rows),
                     validation_table_sha256=opt.file_hash(directory / 'validation.json'),
                     selection_policy='max correct count; fewer trees, lower depth, fewer features, classifier first',
                     test_predictions_started=False, retrained_on_validation=False)
    _write(directory / 'selection.json', selection)
    binding = dict(frozen, frozen_inputs_sha256=opt.file_hash(directory / 'frozen-inputs.json'),
                   selection_sha256=opt.file_hash(directory / 'selection.json'),
                   experimental_only=True, test_previously_examined=True)
    bundle = directory / 'selected-model'
    metadata = opt.save_bundle(trained, config, bundle, binding)
    _write(directory / 'pretest-checks.json', dict(repeat_threads=1, max_abs_score_difference=0.,
           saved_model_roundtrip_exact=True, selection_sha256=binding['selection_sha256']))
    primary = dict(n=12, both_correct=8, both_wrong=1, recovered=2, spoiled=1,
                   chi2_accuracy=9/12, bdt_accuracy=10/12, gain=1/12)
    metrics = dict(profile='uv', selected_config=config.to_dict(), primary=primary,
                   selection=dict(test_stage1=12, chi2_selected=12, bdt_selected=12,
                                  both=12, gained=0, lost=0, qualified_common=primary),
                   empirical_eligible=True,
                   eligibility_policy='at least chi2 correct count on qualified primary and common nominal test',
                   test_previously_examined=True, label_policy=frozen['label_policy'],
                   frozen_stage1_hashes=hashes, dataset_sha256='a'*64, split_sha256='b'*64,
                   selected_model_sha256=metadata['model_sha256'],
                   feature_schema_sha256=metadata['feature_schema_sha256'],
                   repeat_max_abs_score_difference=0., saved_model_roundtrip_exact=True)
    _write(directory / 'metrics.json', metrics)
    return SimpleNamespace(path=bundle, stage1=s1, gate=Stage1Gate.load(s1),
                           photons=photons, proton=proton, energy=energy,
                           config=config, trained=trained)


def _load(fixture, **kwargs):
    module = importlib.import_module('reconstruction.runtime.stage2_pairing')
    options = dict(stage1_model_dir=fixture.stage1, gate=fixture.gate,
                   profile='uv', energy_range_gev=(1.1, 1.5))
    options.update(kwargs)
    return module.load_stage2_pairing(fixture.path, **options)


def test_saved_model_choices_use_physical_chi2_and_stable_candidate_order(runtime_bundle):
    f = runtime_bundle
    adapter = _load(f)
    results = adapter.choose_many(f.photons, f.proton, f.energy)
    expected = opt.predict_scores(f.trained, opt.build_features(f.photons, f.proton, f.energy,
                                  f.config.feature_set), f.config).argmax(axis=1)
    physical = chi2_per_pairing(pair_masses(f.photons), ETA_PI0_HYP)
    for row, (choice, chi2) in enumerate(results):
        assert choice == pairings(ETA_PI0_HYP)[expected[row]]
        assert chi2 == pytest.approx(physical[row, expected[row]])
    assert adapter.model.get_params()['n_jobs'] == 1
    assert adapter.choose_many(f.photons[:0], f.proton[:0], f.energy[:0]) == []


@pytest.mark.parametrize('mutation', ['profile', 'energy', 'threshold', 'gate_model', 'gate_domain',
                                     'model_bytes', 'receipt', 'ineligible', 'counts', 'common_counts',
                                     'selection', 'schema'])
def test_loader_rejects_unbound_or_ineligible_models(runtime_bundle, mutation):
    f = runtime_bundle
    kwargs = {}
    if mutation == 'profile':
        kwargs['profile'] = 'vis'
    elif mutation == 'energy':
        kwargs['energy_range_gev'] = (1.1, 1.6)
    elif mutation == 'threshold':
        f.gate.threshold = .2
    elif mutation == 'gate_model':
        f.gate.model = f.trained
    elif mutation == 'gate_domain':
        f.gate.energy_range_gev = (1.1, 1.6)
    elif mutation == 'model_bytes':
        with (f.path / 'model.json').open('a') as stream:
            stream.write(' ')
    else:
        path = f.path.parent / ('selection.json' if mutation == 'selection' else 'metrics.json')
        if mutation == 'schema':
            path = f.path / 'metadata.json'
        value = json.loads(path.read_text())
        if mutation == 'receipt':
            value['selected_model_sha256'] = 'f'*64
        elif mutation == 'ineligible':
            value['empirical_eligible'] = False
        elif mutation in ('counts', 'common_counts'):
            (value['primary'] if mutation == 'counts' else value['selection']['qualified_common'])['spoiled'] = 3
        elif mutation == 'selection':
            value['test_predictions_started'] = True
        elif mutation == 'schema':
            value['feature_schema']['pairing_order'].reverse()
        _write(path, value)
    with pytest.raises(ValueError):
        _load(f, **kwargs)


def test_loader_accepts_narrower_domain_and_captures_immutable_provenance(runtime_bundle):
    f = runtime_bundle
    adapter = _load(f, energy_range_gev=(1.2, 1.4))
    before = copy.deepcopy(adapter.provenance)
    (f.path / 'metadata.json').write_text('{}')
    assert adapter.provenance == before
    assert before['stage2_domain']['energy_range_gev'] == [1.1, 1.5]
    assert before['stage2_domain']['experimental_only'] is True
    assert len(before['stage2_model_inputs']) == 7


@pytest.mark.parametrize('bad', ['multiplicity', 'nonfinite', 'energy'])
def test_inference_rejects_inputs_outside_evaluated_domain(runtime_bundle, bad):
    f = runtime_bundle
    adapter = _load(f)
    photons, energy = f.photons.copy(), f.energy.copy()
    if bad == 'multiplicity':
        photons = np.concatenate((photons, photons[:, :1]), axis=1)
    elif bad == 'nonfinite':
        photons[0, 0, 0] = np.nan
    else:
        energy[0] = 1.6
    with pytest.raises(ValueError):
        adapter.choose_many(photons, f.proton, energy)


def _reconstruction_metadata(f):
    adapter = _load(f)
    return dict(schema=2, selection_algorithm='pairing_missing_mass', channel='eta_pi0',
                beam_profile='uv', model_inputs=adapter.stage1_inputs,
                source_files=adapter.source_files,
                bdt_domain={'beam_profile': 'uv', 'energy_range_gev': [1.1, 1.5]},
                selection=dict(pairing=adapter.pairing_identity, bdt_threshold=0.,
                               photons='exactly_four_after_stage1', protons='exactly_one',
                               partner_mass_gev=M_PROTON, energy_range_gev=[1.1, 1.5]),
                **adapter.provenance)


def _validate_metadata(metadata):
    from reconstruction.runtime.provenance import validate_reconstruction_selection
    source = SimpleNamespace(Get=lambda _: SimpleNamespace(GetTitle=lambda: json.dumps(metadata)))
    tree = SimpleNamespace(GetListOfBranches=lambda: [])
    return validate_reconstruction_selection(source, tree)


def test_extraction_accepts_explicit_stage2_identity_and_domain(runtime_bundle):
    from reconstruction.runtime.provenance import validate_energy_domain
    metadata = _reconstruction_metadata(runtime_bundle)
    assert _validate_metadata(metadata) == metadata
    validate_energy_domain(metadata, 'uv', [1.2, 1.4], requires_bdt=True)


@pytest.mark.parametrize('mutation', ['marker', 'orphan', 'model_hash', 'stage1_hash', 'threshold',
                                     'domain', 'multiplicity', 'sources', 'stage1_domain'])
def test_extraction_rejects_malformed_explicit_stage2_declaration(runtime_bundle, mutation):
    metadata = _reconstruction_metadata(runtime_bundle)
    if mutation == 'marker':
        metadata['selection']['pairing'] = None
    elif mutation == 'orphan':
        del metadata['selection']['pairing']
    elif mutation == 'model_hash':
        metadata['stage2_domain']['model_sha256'] = 'f'*64
    elif mutation == 'stage1_hash':
        metadata['model_inputs'][0]['sha256'] = 'f'*64
    elif mutation == 'threshold':
        metadata['selection']['bdt_threshold'] = .5
    elif mutation == 'domain':
        metadata['stage2_domain']['energy_range_gev'] = [1.2, 1.5]
    elif mutation == 'multiplicity':
        metadata['selection']['photons'] = 'first_four_of_at_least_four'
    elif mutation == 'sources':
        metadata['source_files'] = []
    else:
        metadata['bdt_domain'] = {'beam_profile': 'vis', 'energy_range_gev': [.9313, 1.1]}
    with pytest.raises(ValueError, match='Stage-2'):
        _validate_metadata(metadata)


def test_stage2_domain_checked_before_shared_stage1_early_return(runtime_bundle):
    from reconstruction.runtime.provenance import validate_energy_domain
    metadata = _reconstruction_metadata(runtime_bundle)
    metadata['bdt_domain'] = {'supported_profiles': {'uv': [1.1, 1.5], 'vis': [.9313, 1.1]}}
    metadata['stage2_domain']['energy_range_gev'] = [1.2, 1.5]
    with pytest.raises(ValueError, match='Stage-2'):
        validate_energy_domain(metadata, 'uv', [1.1, 1.5], requires_bdt=True)


@pytest.mark.parametrize('field', ['max_abs_score_difference', 'repeat_threads'])
def test_pretest_receipt_rejects_boolean_numeric_fields(runtime_bundle, field):
    f = runtime_bundle
    path = f.path.parent / 'pretest-checks.json'
    record = json.loads(path.read_text())
    record[field] = False if field == 'max_abs_score_difference' else True
    _write(path, record)
    with pytest.raises(ValueError):
        _load(f)


def test_legacy_stage1_domain_cannot_qualify_stage2(runtime_bundle):
    f = runtime_bundle
    p = f.stage1 / 'stage1_provenance.json'
    record = json.loads(p.read_text())
    for key in ('beam_profile', 'energy_min_gev', 'energy_max_gev'):
        del record[key]
    _write(p, record)
    f.gate = Stage1Gate.load(f.stage1)
    digest = opt.file_hash(p)
    frozen_path = f.path.parent / 'frozen-inputs.json'
    frozen = json.loads(frozen_path.read_text())
    frozen['frozen_stage1_hashes']['stage1_provenance.json'] = digest
    _write(frozen_path, frozen)
    metadata_path = f.path / 'metadata.json'
    metadata = json.loads(metadata_path.read_text())
    metadata['provenance']['frozen_stage1_hashes']['stage1_provenance.json'] = digest
    metadata['provenance']['frozen_inputs_sha256'] = opt.file_hash(frozen_path)
    _write(metadata_path, metadata)
    metrics_path = f.path.parent / 'metrics.json'
    metrics = json.loads(metrics_path.read_text())
    metrics['frozen_stage1_hashes']['stage1_provenance.json'] = digest
    _write(metrics_path, metrics)
    with pytest.raises(ValueError, match='bounded Stage-1'):
        _load(f)


def test_common_nominal_counts_must_be_a_subset_of_primary(runtime_bundle):
    f = runtime_bundle
    path = f.path.parent / 'metrics.json'
    record = json.loads(path.read_text())
    record['selection']['qualified_common'] = dict(n=12, both_correct=7, both_wrong=1,
        recovered=3, spoiled=1, chi2_accuracy=8/12, bdt_accuracy=10/12, gain=2/12)
    _write(path, record)
    with pytest.raises(ValueError, match='subset'):
        _load(f)


@pytest.mark.parametrize('method', ['auto', 'stage2'])
@pytest.mark.parametrize('profile,bounds', [('uv', (1.1, 1.5)), ('vis', (.9313, 1.1))])
@pytest.mark.parametrize('hashes', [None, {}, {'bdt_stage1.json': 'a'*64}])
def test_default_pairing_uses_both_profiles_independent_of_reference_gate(monkeypatch, method, profile, bounds, hashes):
    from reconstruction.runtime import stage2_pairing as runtime, stage2_release as release
    monkeypatch.setattr(release, 'load_promotion', lambda _: dict(energy_range_gev=list(bounds)))
    assert runtime.resolve_stage2_model_dir(method, profile=profile, energy_range_gev=bounds,
        stage1_hashes=hashes) == release.DEFAULT_MODEL_DIRS[profile]


def test_explicit_pairing_override_does_not_fall_back():
    from reconstruction.runtime.stage2_pairing import resolve_stage2_model_dir
    options = dict(profile='uv', energy_range_gev=(1.1, 1.5))
    assert resolve_stage2_model_dir('auto', Path('/explicit'), **options) == Path('/explicit')
    assert resolve_stage2_model_dir('chi2', **options) is None
    with pytest.raises(ValueError, match='chi2'):
        resolve_stage2_model_dir('chi2', Path('/explicit'), **options)
    with pytest.raises(ValueError, match='pairing method'):
        resolve_stage2_model_dir('unknown', **options)


def test_missing_default_release_is_not_silently_replaced_by_chi2(monkeypatch):
    from reconstruction.runtime import stage2_pairing as runtime, stage2_release as release
    def missing(_):
        raise ValueError('missing promotion')
    monkeypatch.setattr(release, 'load_promotion', missing)
    with pytest.raises(ValueError, match='missing promotion'):
        runtime.resolve_stage2_model_dir('auto', profile='uv', energy_range_gev=(1.1, 1.5))


@pytest.mark.parametrize('profile,bounds,channel', [
    ('uv', (1., 1.5), 'eta_pi0'), ('uv', None, 'eta_pi0'),
    (None, (1.1, 1.5), 'eta_pi0'), ('uv', (1.1, 1.5), 'pi0_pi0')])
def test_invalid_default_domain_fails_instead_of_silent_chi2(monkeypatch, profile, bounds, channel):
    from reconstruction.runtime import stage2_pairing as runtime, stage2_release as release
    monkeypatch.setattr(release, 'load_promotion', lambda _: dict(energy_range_gev=[1.1, 1.5]))
    with pytest.raises((ValueError, KeyError)):
        runtime.resolve_stage2_model_dir('auto', profile=profile, energy_range_gev=bounds, channel=channel)


@pytest.mark.parametrize('profile', ['uv', 'vis'])
def test_named_stage1_resolves_stage2_in_its_checkout_even_with_installed_code(tmp_path, profile):
    from reconstruction.runtime import stage2_pairing as runtime, stage2_release as release
    models = tmp_path / 'checkout/results/_cache/bdt_models'
    expected = models / 'stage2/default-20261201' / profile / 'selected-model'
    assert runtime.default_stage2_model_dir(models / 'geant4' / profile, profile=profile) == expected
    assert runtime.default_stage2_model_dir(repo_root=tmp_path / 'checkout', profile=profile) == expected
    assert runtime.default_stage2_model_dir(tmp_path / 'custom-model', profile=profile) == release.DEFAULT_MODEL_DIRS[profile]


@pytest.fixture(params=[('uv', 'geant4'), ('vis', 'geant4'), ('uv', 'phase_space'), ('vis', 'phase_space')])
def promoted_runtime(request):
    from reconstruction.runtime.stage2_pairing import load_stage2_pairing, default_stage2_model_dir
    from reconstruction.runtime.provenance import stage1_domain
    profile, variant = request.param
    root = Path(__file__).resolve().parents[2]
    stage1 = root / 'results/_cache/bdt_models' / variant / profile
    directory = default_stage2_model_dir(stage1, profile=profile)
    if not directory.is_dir() or not stage1.is_dir():
        pytest.skip('retained deployment bundles unavailable')
    gate = Stage1Gate.load(stage1)
    bounds = [1.1, 1.5] if profile == 'uv' else [.9313, 1.1]
    adapter = load_stage2_pairing(directory, stage1_model_dir=stage1, gate=gate,
                                  profile=profile, energy_range_gev=bounds)
    metadata = dict(schema=2, selection_algorithm='pairing_missing_mass', channel='eta_pi0',
        beam_profile=profile, model_inputs=adapter.stage1_inputs, source_files=adapter.source_files,
        bdt_domain=stage1_domain(gate), selection=dict(pairing=adapter.pairing_identity,
        bdt_threshold=gate.threshold, photons='exactly_four_after_stage1', protons='exactly_one',
        partner_mass_gev=M_PROTON, energy_range_gev=bounds), **adapter.provenance)
    return SimpleNamespace(metadata=json.loads(json.dumps(metadata)), variant=variant, gate=gate, stage1=stage1,
                           directory=directory, profile=profile, bounds=bounds)


def test_promoted_runtime_records_actual_and_benchmark_gate_separately(promoted_runtime):
    f = promoted_runtime
    from reconstruction.runtime.provenance import validate_energy_domain
    assert _validate_metadata(f.metadata) == f.metadata
    validate_energy_domain(f.metadata, f.profile, f.bounds, requires_bdt=True)
    domain = f.metadata['stage2_domain']
    assert domain['stage1_reference_match'] is (f.variant == 'geant4')
    assert domain['actual_stage1_threshold'] == f.gate.threshold
    assert (domain['actual_stage1_hashes'] == domain['frozen_stage1_hashes']) is (f.variant == 'geant4')
    assert domain['performance_domain'] == ('reference_gate' if f.variant == 'geant4' else 'unmeasured_gate_transfer')


@pytest.mark.parametrize('field,value', [
    ('actual_stage1_hashes', {}), ('actual_stage1_threshold', -1.),
    ('frozen_stage1_hashes', {}), ('stage1_threshold', -1.),
    ('stage1_reference_match', None), ('performance_domain', 'validated_everywhere'),
    ('stage1_policy', 'anything'), ('performance_policy', 'anything')])
def test_promoted_provenance_rejects_false_actual_or_reference_binding(promoted_runtime, field, value):
    metadata = copy.deepcopy(promoted_runtime.metadata)
    metadata['stage2_domain'][field] = value
    with pytest.raises(ValueError):
        _validate_metadata(metadata)


def test_promoted_runtime_rejects_mismatched_actual_gate(promoted_runtime):
    from reconstruction.runtime.stage2_pairing import load_stage2_pairing
    f = promoted_runtime
    f.gate.threshold = .12345
    with pytest.raises(ValueError, match='actual Stage-1'):
        load_stage2_pairing(f.directory, stage1_model_dir=f.stage1, gate=f.gate,
                           profile=f.profile, energy_range_gev=f.bounds)
