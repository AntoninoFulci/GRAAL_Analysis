import numpy as np
import pytest

from graal_common.physics.channels import get_channel, resolve_hypothesis
from graal_common.stage1.features import compute_stage1_features
from bdt_training.dataset.observed_samples import observed_features


def test_observed_features_preserve_order_and_use_longitudinal_beam():
    photons = np.array([[[.1, .2, .3, .4], [.2, .1, .3, .4],
                         [.3, .2, .1, .4], [.1, .3, .2, .4]]])
    proton = np.array([[.1, .2, .3, 1.]])
    hypothesis = resolve_hypothesis(get_channel('eta_pi0'), None)
    actual = observed_features(photons, proton, np.array([1.3]), hypothesis)
    expected = compute_stage1_features(photons, proton, np.array([[0., 0., 1.3, 1.3]]), hypothesis)
    np.testing.assert_array_equal(actual, expected)


def test_observed_features_reject_wrong_multiplicity():
    hypothesis = resolve_hypothesis(get_channel('eta_pi0'), None)
    with pytest.raises(ValueError):
        observed_features(np.zeros((1, 3, 4)), np.zeros((1, 4)), np.ones(1), hypothesis)
    with pytest.raises(ValueError):
        observed_features(np.zeros((1, 4, 4)), np.zeros((1, 2, 4)), np.ones(1), hypothesis)


def test_full_ledger_join_preserves_zero_selected_origins_and_rejects_duplicate():
    from bdt_training.dataset.observed_samples import join_origins
    exported = np.arange(10, dtype=np.uint64)
    h70_entry = np.array([-1, 0, -1, 1, 2, -1, 3, 4, -1, 5])
    full, selected = join_origins('a' * 64, exported, h70_entry, np.array([4, 0]))
    assert len(full) == 10
    assert selected.tolist() == ['a' * 64 + ':7', 'a' * 64 + ':1']
    with pytest.raises(ValueError):
        join_origins('a' * 64, exported, h70_entry, np.array([0, 0]))
    with pytest.raises(ValueError):
        join_origins('a' * 64, exported, h70_entry, np.array([9]))


def test_manifest_rejects_non_pre_stage1(tmp_path):
    import json
    from bdt_training.dataset.observed_samples import load_observed_manifest
    path = tmp_path / 'manifest.json'
    path.write_text(json.dumps({'schema': 1, 'selection_stage': 'reco_bdt'}))
    with pytest.raises(ValueError, match='selection'):
        load_observed_manifest(path)


def test_test_rows_do_not_affect_observed_training_weights():
    from bdt_training.dataset.observed_samples import observed_training_weights
    from bdt_training.dataset.mc_samples import ChannelSample
    from bdt_training.beam_spectrum import BeamSpectrum
    from graal_common.physics.channels import get_channel
    channels = [get_channel('eta_pi0'), get_channel('pi0pi0')]
    target = BeamSpectrum(edges=np.array([1.1, 1.5]), density=np.array([2.5]))
    split = np.r_[np.zeros(210, dtype=int), np.ones(5, dtype=int), np.full(5, 2)]
    def samples(test_energy):
        e = np.r_[np.full(215, 1.3), np.full(5, test_energy)]
        sample = ChannelSample(np.zeros((220, 26)), np.ones(220), e, 1., 220)
        return {c.name: sample for c in channels}
    splits = {c.name: split for c in channels}
    counts = {c.name: 210 for c in channels}
    first = observed_training_weights(channels, samples(1.3), splits, counts, target, .5)
    second = observed_training_weights(channels, samples(1.49), splits, counts, target, .5)
    for c in channels:
        np.testing.assert_array_equal(first[c.name][:210], second[c.name][:210])



def test_builder_requires_manifest_for_geant4(monkeypatch, capsys):
    import sys
    from bdt_training.build_background_features import main
    monkeypatch.setattr(sys, 'argv', ['builder', '--beam-spectrum', 'unused', '--detector-backend', 'geant4'])
    with pytest.raises(SystemExit):
        main()
    assert '--observed-manifest is required' in capsys.readouterr().err


def test_tiny_observed_training_bundle_loads_and_freezes_threshold(tmp_path, monkeypatch):
    import json
    from bdt_training.dataset.stage1_dataset import Stage1Dataset, Stage1DatasetMetadata, Stage1Rows, save_stage1_dataset
    from bdt_training.train_bdt_stage1 import train
    from bdt_training.training.stage1_training import TrainingConfig, fit_stage1
    from graal_common.stage1.features import feature_names
    from reconstruction.runtime.stage1_gate import Stage1Gate
    import bdt_training.train_bdt_stage1 as trainer
    hypothesis = resolve_hypothesis(get_channel('eta_pi0'), None)
    n = 60
    y = np.arange(n) % 2
    photons = np.tile(np.array([[[.1, .2, .3, .4], [.2, .1, .3, .4], [.3, .2, .1, .4], [.1, .3, .2, .4]]]), (n, 1, 1))
    photons[:, 0, 3] += y * .1
    protons = np.tile([.1, .2, .3, 1.], (n, 1))
    X = observed_features(photons, protons, np.full(n, 1.3), hypothesis)
    split = np.tile(np.repeat([0, 1, 2], [6, 2, 2]), 6)
    detector = dict(schema=1, backend='geant4', input_manifest_sha256='a' * 64,
                    selection_stage='h85_pre_stage1', response_status='diagnostic_uncertified', channels=['eta_pi0', 'pi0pi0'])
    detector['response_sources'] = {name: {'run': 1321, 'period': '1998_uv', 'acquisition_run': 1964, 'acquisition_period': '1999_vis'} for name in detector['channels']}
    data = Stage1Dataset(X, y, np.ones(n), Stage1DatasetMetadata(tuple(feature_names(hypothesis)), 'eta_pi0', 'eta_pi0', .5, True, 'uv', 1.1, 1.5, detector_training=detector),
                         Stage1Rows(np.array([f'{"b" * 64}:{i}' for i in range(n)]), np.where(y, 'eta_pi0', 'pi0pi0'), np.full(n, 'uv'), np.full(n, 'synthetic'), split),
                         split_origins=np.array([f'{"b" * 64}:{i}' for i in range(n)]), split_assignment=split, split_channels=np.where(y, 'eta_pi0', 'pi0pi0'))
    path = tmp_path / 'features.npz'; save_stage1_dataset(path, data)
    monkeypatch.setattr(trainer, '_HAVE_MPL', False)
    fit = fit_stage1(data, TrainingConfig(n_estimators=3, max_depth=2, nthread=1, verbose=False))
    from dataclasses import replace
    changed = data.X.copy(); changed[split == 2] += 100
    changed_fit = fit_stage1(replace(data, X=changed), TrainingConfig(n_estimators=3, max_depth=2, nthread=1, verbose=False))
    assert changed_fit.threshold == fit.threshold
    np.testing.assert_array_equal(changed_fit.scores_val, fit.scores_val)
    train(str(path), str(tmp_path / 'bundle'), n_estimators=3, max_depth=2, nthread=1, verbose=False)
    gate = Stage1Gate.load(tmp_path / 'bundle')
    assert gate.threshold == fit.threshold
    proof = json.loads((tmp_path / 'bundle' / 'stage1_provenance.json').read_text())['detector_training']
    assert proof['input_manifest_sha256'] == 'a' * 64
    assert proof['response_sources']['eta_pi0'] == {'run': 1321, 'period': '1998_uv', 'acquisition_run': 1964, 'acquisition_period': '1999_vis'}
    assert len(proof['dataset_sha256']) == len(proof['split_sha256']) == 64
    assert len(gate.model.predict_proba(X[split == 2])) == 12
    assert 'Held-out frozen-threshold F1:' in (tmp_path / 'bundle' / 'stage1_metrics.txt').read_text()


def test_observed_training_can_explicitly_use_unweighted_beam():
    from bdt_training.dataset.observed_samples import observed_training_weights
    from bdt_training.dataset.mc_samples import ChannelSample
    channels = [get_channel('eta_pi0'), get_channel('pi0pi0')]
    sample = ChannelSample(np.zeros((10, 26)), np.ones(10), np.full(10, 1.3), 1., 10)
    splits = {c.name: np.array([0] * 6 + [1] * 2 + [2] * 2) for c in channels}
    weights = observed_training_weights(channels, {c.name: sample for c in channels}, splits,
                                        {c.name: 6 for c in channels}, None, .5)
    assert all(np.all(w > 0) for w in weights.values())
    assert sum(w[:6].sum() for w in weights.values()) == pytest.approx(12.)


def test_geant4_dataset_rejects_missing_group_split(tmp_path):
    from bdt_training.dataset.stage1_dataset import Stage1Dataset, Stage1DatasetMetadata, save_stage1_dataset
    from graal_common.stage1.features import FEATURE_NAMES_S1
    detector = dict(schema=1, backend='geant4', input_manifest_sha256='a' * 64,
                    selection_stage='h85_pre_stage1', response_status='diagnostic_uncertified', channels=['eta_pi0', 'pi0pi0'])
    metadata = Stage1DatasetMetadata(tuple(FEATURE_NAMES_S1), 'eta_pi0', 'eta_pi0', .5, False, 'uv', 1.1, 1.5, detector_training=detector)
    with pytest.raises(ValueError, match='split'):
        save_stage1_dataset(tmp_path / 'missing.npz', Stage1Dataset(np.zeros((2, 26)), np.array([0, 1]), np.ones(2), metadata))


def test_manifest_rejects_hash_mismatch(tmp_path):
    import json
    from bdt_training.dataset.observed_samples import load_observed_manifest
    source = tmp_path / 'input.root'; source.write_bytes(b'input')
    files = {k: {'path': 'input.root', 'sha256': 'a' * 64} for k in
             ('observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger', 'transport')}
    path = tmp_path / 'manifest.json'
    path.write_text(json.dumps(dict(schema=1, selection_stage='h85_pre_stage1', profile='uv',
                                    energy_range_gev=[1.1, 1.5], signal_channel='eta_pi0',
                                    channels={'eta_pi0': files, 'pi0pi0': files})))
    with pytest.raises(ValueError, match='SHA256 mismatch'):
        load_observed_manifest(path)


def test_join_rejects_incomplete_and_duplicate_ledger():
    from bdt_training.dataset.observed_samples import join_origins
    with pytest.raises(ValueError, match='incomplete'):
        join_origins('a' * 64, np.array([0, 2]), np.array([0, 1]), np.array([0]))
    with pytest.raises(ValueError, match='duplicate'):
        join_origins('a' * 64, np.array([0, 1]), np.array([0, 0]), np.array([0]))


def test_geant4_dataset_retains_unselected_split_origins(tmp_path):
    from bdt_training.dataset.stage1_dataset import Stage1Dataset, Stage1DatasetMetadata, Stage1Rows, save_stage1_dataset, load_stage1_dataset
    from graal_common.stage1.features import FEATURE_NAMES_S1
    detector = dict(schema=1, backend='geant4', input_manifest_sha256='a' * 64,
                    selection_stage='h85_pre_stage1', response_status='diagnostic_uncertified', channels=['eta_pi0', 'pi0pi0'])
    metadata = Stage1DatasetMetadata(tuple(FEATURE_NAMES_S1), 'eta_pi0', 'eta_pi0', .5, False, 'uv', 1.1, 1.5, detector_training=detector)
    origins = np.array(['x:0', 'x:1', 'x:2']); allocation = np.array([0, 1, 2])
    rows = Stage1Rows(origins[:2], np.array(['eta_pi0', 'pi0pi0']), np.full(2, 'uv'), np.full(2, 'synthetic'), allocation[:2])
    dataset = Stage1Dataset(np.zeros((2, 26)), np.array([1, 0]), np.ones(2), metadata, rows,
                            split_origins=origins, split_assignment=allocation, split_channels=np.array(["eta_pi0", "pi0pi0", "eta_pi0"]))
    path = tmp_path / 'features.npz'; save_stage1_dataset(path, dataset)
    actual = load_stage1_dataset(path)
    assert actual.split_origins.tolist() == ['x:0', 'x:1', 'x:2']
    assert actual.split_assignment.tolist() == [0, 1, 2]


def test_domain_filter_uses_inclusive_runtime_energy_and_keeps_export_denominator():
    from bdt_training.dataset.observed_samples import select_domain
    from bdt_training.dataset.mc_samples import ChannelSample
    energies = np.array([1.09, 1.1, 1.3, 1.5, 1.51])
    sample = ChannelSample(np.zeros((5, 26)), np.ones(5), energies, .5, 10)
    selected, origins = select_domain(sample, np.array(['a', 'b', 'c', 'd', 'e']), (1.1, 1.5))
    assert origins.tolist() == ['b', 'c', 'd']
    assert selected.beam_E.tolist() == [1.1, 1.3, 1.5]
    assert selected.n_gen == 10


def test_loader_rejects_authentic_style_native_channel_mismatch(monkeypatch):
    from bdt_training.dataset.observed_samples import load_observed_channel
    from mc_simulation.geant4 import beam_ledger
    import sys
    import types
    monkeypatch.setitem(sys.modules, 'ROOT', types.ModuleType('ROOT'))
    native = {'source_identity': {'channel': 'pi0pi0', 'beam_window_GeV': [1.1, 1.5]}}
    monkeypatch.setattr(beam_ledger, 'read_beam_ledger', lambda *a, **kw: ({}, native, {}))
    files = {name: {'path': 'unused.root'} for name in ('observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger', 'transport')}
    hypothesis = resolve_hypothesis(get_channel('eta_pi0'), None)
    with pytest.raises(ValueError, match='native.*channel'):
        load_observed_channel(files, hypothesis, None, channel=get_channel('eta_pi0'), domain=(1.1, 1.5))


def test_native_generator_window_must_cover_supported_domain():
    from bdt_training.dataset.observed_samples import validate_native_coverage
    channel = get_channel('eta_pi0')
    source = {'channel': 'eta_pi0', 'beam_window_GeV': [1.1, 1.5]}
    validate_native_coverage(source, channel, (1.1, 1.5))
    with pytest.raises(ValueError, match='coverage'):
        validate_native_coverage(source, channel, (.9313, 1.5))
    with pytest.raises(ValueError, match='coverage'):
        validate_native_coverage(source, channel, (1.1, 1.51))


def test_threshold_clipped_native_coverage_is_allowed_without_tolerance_shortcut():
    from bdt_training.dataset.observed_samples import validate_native_coverage
    etaprime = get_channel('etaprime')
    threshold = etaprime.production_threshold_gev
    validate_native_coverage({'channel': 'etaprime', 'beam_window_GeV': [threshold, 1.5]}, etaprime, (1.1, 1.5))
    omega = get_channel('omega_pi0')
    # Native macro mass differs from registry by ~20 keV; preserve its actual bound.
    validate_native_coverage({'channel': 'omega_pi0', 'beam_window_GeV': [1.3663451281808472, 1.5]}, omega, (1.1, 1.5))
    with pytest.raises(ValueError, match='coverage'):
        validate_native_coverage({'channel': 'etaprime', 'beam_window_GeV': [threshold + .001, 1.5]}, etaprime, (1.1, 1.5))


def test_builder_checks_manifest_channel_against_native_source(monkeypatch):
    from types import SimpleNamespace, ModuleType
    import sys
    import bdt_training.dataset.observed_samples as observed
    from bdt_training.build_background_features import build_observed_dataset
    from mc_simulation.geant4 import beam_ledger
    files = {name: {'path': 'unused.root'} for name in ('observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger', 'transport')}
    manifest = {'signal_channel': 'eta_pi0', 'profile': 'uv', 'energy_range_gev': [1.1, 1.5],
                'channels': {'eta_pi0': files, 'pi0pi0': files}}
    monkeypatch.setattr(observed, 'load_observed_manifest', lambda path: manifest)
    monkeypatch.setattr(beam_ledger, 'read_beam_ledger', lambda *a, **kw: ({}, {'source_identity': {'channel': 'pi0pi0', 'beam_window_GeV': [1.1, 1.5]}}, {}))
    monkeypatch.setitem(sys.modules, 'ROOT', ModuleType('ROOT'))
    args = SimpleNamespace(observed_manifest='unused', signal_channel='eta_pi0', profile='uv',
                           background_channels=['pi0pi0'], hypothesis=None, beam_spectrum=None)
    with pytest.raises(ValueError, match='native.*channel'):
        build_observed_dataset(args)


def test_detector_provenance_accepts_separate_response_and_acquisition():
    from graal_common.stage1.artifacts import validate_detector_training
    sources = {name: {'run': 1321, 'period': '1998_uv', 'acquisition_run': 1964,
                      'acquisition_period': '1999_vis'} for name in ('eta_pi0', 'pi0pi0')}
    value = dict(schema=1, backend='geant4', input_manifest_sha256='a' * 64,
                 selection_stage='h85_pre_stage1', response_status='diagnostic_uncertified',
                 channels=['eta_pi0', 'pi0pi0'], response_sources=sources)
    assert validate_detector_training(value)['response_sources'] == sources
    invalid = dict(value, response_sources={'eta_pi0': sources['eta_pi0']})
    with pytest.raises(ValueError):
        validate_detector_training(invalid)


def test_final_weighted_admission_counts_each_split_and_rejects_sparse_background():
    from types import SimpleNamespace
    from copy import deepcopy
    from bdt_training.beam_spectrum import BeamSpectrum
    from bdt_training.dataset.observed_samples import final_weighted_support
    from graal_common.stage1.artifacts import validate_detector_training
    from graal_common.stage1.training_support import required_channels

    names = sorted(required_channels("vis"))
    edges = np.linspace(.9313, 1.1, 18)
    target = BeamSpectrum(edges, np.ones(17) / (edges[-1] - edges[0]))
    centers = (edges[:-1] + edges[1:]) / 2
    energy = np.r_[np.repeat(centers, 2000), edges[0], edges[-1]]
    samples = {n: SimpleNamespace(beam_E=energy) for n in names}
    splits = {n: np.r_[np.zeros(34000, dtype=int), 1, 2] for n in names}
    support = final_weighted_support("vis", target, samples, splits)
    assert len(support["counts"]) == 6
    assert support["counts"]["3pi0"]["train"] == [2000] * 17
    assert support["counts"]["3pi0"]["test"][-1] == 1
    assert support["counts"]["3pi0"]["validation"][0] == 1
    just_below = np.nextafter(edges[1], -np.inf)
    assert np.float32(just_below) == np.float32(edges[1])
    original_signal = samples["eta_pi0"]
    samples["eta_pi0"] = SimpleNamespace(beam_E=np.r_[energy[:-2], just_below, edges[-1]])
    assert final_weighted_support("vis", target, samples, splits)["counts"]["eta_pi0"]["validation"][0] == 1
    samples["eta_pi0"] = original_signal
    source = dict(run=1321, period="1998_uv", acquisition_run=1964, acquisition_period="1999_vis")
    detector = dict(schema=2, backend="geant4", input_manifest_sha256="a" * 64,
                    selection_stage="h85_pre_stage1", response_status="diagnostic_uncertified",
                    channels=names, response_sources={n: source for n in names},
                    final_weighted_support=support)
    assert validate_detector_training(detector) == detector
    invalid = deepcopy(detector)
    invalid["final_weighted_support"]["counts"]["3pi0"]["train"][0] = 0
    with pytest.raises(ValueError, match="2000.*3pi0"):
        validate_detector_training(invalid)
    splits["3pi0"][0] = 2
    with pytest.raises(ValueError, match="3pi0.*1999"):
        final_weighted_support("vis", target, samples, splits)
    with pytest.raises(ValueError, match="all channels"):
        final_weighted_support("vis", target, {"eta_pi0": samples["eta_pi0"]}, splits)
    with pytest.raises(ValueError, match="complete reconstructed energy grid"):
        final_weighted_support("vis", BeamSpectrum(edges[[0, -1]], np.ones(1)), samples, splits)
