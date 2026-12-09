"""Run the predeclared 24-fit/profile optimization on retained benchmark data.

The previously examined test remains excluded from fitting and selection. This
runner writes new diagnostic output only and never installs operational models.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import time

import numpy as np

from bdt_training.training.stage2_optimization import (
    GRID, SEED, ModelConfig, build_features, feature_schema, file_hash, fit_model,
    json_hash, load_bundle, predict_scores, save_bundle, select_validation,
)

# Import the maintained diagnostic helpers both for CLI and importlib callers.
_spec = importlib.util.spec_from_file_location('stage2_benchmark_helpers',
                                             Path(__file__).with_name('benchmark_stage2_pairing.py'))
_benchmark = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_benchmark)
nominal_selection = _benchmark.nominal_selection
paired_accuracy = _benchmark.paired_accuracy


def write_json(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')


def validate_retained_split(origins, split):
    _benchmark.validate_origin_split(origins, split, origins, split)
    if not all(np.any(split == i) for i in (0, 1, 2)):
        raise ValueError('retained cohort requires all three frozen splits')


def load_inputs(profile, directory):
    """Verify retained identity and the still-frozen upstream Stage-1 bundle."""
    directory = Path(directory)
    paths = {name: directory/name for name in ('predictions.npz', 'metrics.json')}
    hashes = {name: file_hash(path) for name, path in paths.items()}
    prior = json.loads(paths['metrics.json'].read_text())
    if prior['profile'] != profile:
        raise ValueError('input metrics profile mismatch')
    with np.load(paths['predictions.npz'], allow_pickle=False) as archive:
        data = {key: archive[key] for key in archive.files}
    validate_retained_split(data['origin_id'], data['split'])
    n = len(data['origin_id'])
    if any(value.ndim == 0 or len(value) != n for value in data.values()):
        raise ValueError('retained fields must align with origin rows')
    if n != prior['n_h85']:
        raise ValueError('retained row count differs from prior metrics')
    for name in ('stage1_pass', 'valid_match', 'chi2_nominal_pass', 'bdt_nominal_pass'):
        if data[name].dtype.kind != 'b':
            raise ValueError(f'{name} must be boolean')
    qualified = data['stage1_pass'] & data['valid_match']
    if (data['truth_candidate'].dtype.kind not in 'iu'
            or not np.isin(data['truth_candidate'][qualified], np.arange(6)).all()):
        raise ValueError('qualified truth candidate labels must be 0..5')
    for i, name in enumerate(('train', 'validation', 'test')):
        mask = data['split'] == i
        expected = prior['splits'][name]
        if (int(mask.sum()) != expected['h85']
                or int((mask & data['stage1_pass']).sum()) != expected['stage1']
                or int((mask & qualified).sum()) != expected['qualified']):
            raise ValueError('retained split/qualification counts differ from prior metrics')
    bundle = Path(__file__).resolve().parents[1]/'results/_cache/bdt_models/geant4'/profile
    hashes_stage1 = prior['frozen_stage1_hashes']
    if not hashes_stage1 or any(file_hash(bundle/name) != digest for name, digest in hashes_stage1.items()):
        raise ValueError('frozen Stage-1 bundle differs from prior benchmark')
    provenance = json.loads((bundle/'stage1_provenance.json').read_text())
    for name in ('dataset_sha256', 'split_sha256'):
        if provenance['detector_training'][name] != prior[name]:
            raise ValueError('frozen Stage-1 dataset/split provenance differs from prior metrics')
    from reconstruction.runtime.stage1_gate import Stage1Gate
    from graal_common.physics.beam_profiles import get_beam_profile
    from graal_common.physics.channels import ETA_PI0_HYP
    gate = Stage1Gate.load(bundle)
    gate.check_hypothesis(ETA_PI0_HYP)
    gate.check_profile(get_beam_profile(profile), energy_range_gev=gate.energy_range_gev)
    if (prior['stage1_threshold'] != gate.threshold
            or not np.array_equal(data['stage1_pass'], data['stage1_score'] >= gate.threshold)):
        raise ValueError('retained Stage-1 threshold/pass mismatch')
    energy = data['beam_energy']
    if not np.isfinite(energy).all() or np.any((energy < gate.energy_range_gev[0]) | (energy > gate.energy_range_gev[1])):
        raise ValueError('retained cohort outside frozen profile energy domain')
    identity = dict(profile=profile, input_directory=str(directory.resolve()), input_sha256=hashes,
                    origin_split_sha256=json_hash(list(zip(data['origin_id'].tolist(), data['split'].tolist()))),
                    frozen_stage1_hashes=hashes_stage1, dataset_sha256=prior['dataset_sha256'],
                    split_sha256=prior['split_sha256'], stage1_threshold=gate.threshold,
                    energy_range_gev=list(gate.energy_range_gev), label_policy=prior['label_policy'])
    return data, prior, identity


def fit_validation_grid(features, labels, split, qualified, output, threads):
    """Persist validation table and selection receipt before returning a model.

    Only validation rows are scored here. Test rows are neither predicted nor
    used by any ordering key; selected model is the original training-only fit.
    """
    validation = (split == 1) & qualified
    if not validation.any():
        raise ValueError('selection requires qualified validation events')
    if not np.isin(labels[validation], np.arange(6)).all():
        raise ValueError('qualified validation labels must be 0..5')
    rows, best_model, best = [], None, None
    for config in GRID:
        start = time.monotonic()
        model = fit_model(features[config.feature_set], labels, split, config,
                          qualified=qualified, nthread=threads)
        choice = predict_scores(model, features[config.feature_set][validation], config).argmax(axis=1)
        row = dict(config=config.to_dict(), validation_correct=int((choice == labels[validation]).sum()),
                   validation_n=int(validation.sum()), fit_and_validation_seconds=time.monotonic()-start)
        rows.append(row)
        if best is None or select_validation([best, row]) is row:
            best, best_model = row, model
        print(json.dumps(row), flush=True)
    write_json(output/'validation.json', rows)
    receipt = dict(selected=best, validation_table_sha256=file_hash(output/'validation.json'),
                   selection_policy='max correct count; fewer trees, lower depth, fewer features, classifier first',
                   test_predictions_started=False, retrained_on_validation=False)
    write_json(output/'selection.json', receipt)
    return ModelConfig(**best['config']), best_model, rows


def run_profile(profile, input_directory, output, threads):
    start = time.monotonic()
    data, prior, identity = load_inputs(profile, input_directory)
    output.mkdir(parents=True, exist_ok=False)
    freeze = dict(**identity, grid=[c.to_dict() for c in GRID], seed=SEED, learning_rate=.05,
                  tree_method='hist', device='cpu', threads=threads,
                  event_weights='classifier: 1/6 per candidate; ranker: unit per six-candidate group',
                  feature_schemas={name: feature_schema(name) for name in ('mass2', 'full18', 'geometry23')},
                  runner_sha256=file_hash(__file__))
    import bdt_training.training.stage2_optimization as implementation
    freeze['implementation_sha256'] = file_hash(implementation.__file__)
    write_json(output/'frozen-inputs.json', freeze)
    features = {name: build_features(data['photons'], data['proton'], data['beam_energy'], name)
                for name in ('mass2', 'full18', 'geometry23')}
    labels, split = data['truth_candidate'], data['split']
    qualified = data['valid_match'] & data['stage1_pass']
    config, model, rows = fit_validation_grid(features, labels, split, qualified, output, threads)
    X = features[config.feature_set]
    check = split != 2
    expected = predict_scores(model, X[check], config)
    repeat = fit_model(X, labels, split, config, qualified=qualified, nthread=1)
    repeated = predict_scores(repeat, X[check], config)
    max_diff = float(np.max(np.abs(expected-repeated)))
    if not np.allclose(expected, repeated, rtol=0, atol=1e-6):
        raise ValueError('selected model thread reproducibility failed')
    metadata = save_bundle(model, config, output/'selected-model',
                           dict(**identity, frozen_inputs_sha256=file_hash(output/'frozen-inputs.json'),
                                selection_sha256=file_hash(output/'selection.json'),
                                experimental_only=True, test_previously_examined=True))
    loaded, _ = load_bundle(output/'selected-model')
    np.testing.assert_array_equal(predict_scores(loaded, X[check], config), expected)
    write_json(output/'pretest-checks.json', dict(repeat_threads=1, max_abs_score_difference=max_diff,
                                               saved_model_roundtrip_exact=True,
                                               selection_sha256=file_hash(output/'selection.json')))
    # Selection is now durable; this is the first prediction of test rows.
    data['bdt_choice'] = predict_scores(loaded, X, config).argmax(axis=1)
    data['bdt_nominal_pass'] = nominal_selection(data, data['bdt_choice'])
    a, b = data['chi2_choice'] == labels, data['bdt_choice'] == labels
    primary = (split == 2) & qualified
    common = primary & data['chi2_nominal_pass'] & data['bdt_nominal_pass']
    heldout = split == 2
    ca, cb = data['chi2_nominal_pass'], data['bdt_nominal_pass']
    report = dict(profile=profile, n_h85=len(labels), selected_config=config.to_dict(),
                  primary=paired_accuracy(a[primary], b[primary]),
                  selection=dict(test_stage1=int((heldout & data['stage1_pass']).sum()),
                                 chi2_selected=int((heldout & ca).sum()), bdt_selected=int((heldout & cb).sum()),
                                 both=int((heldout & ca & cb).sum()), gained=int((heldout & ~ca & cb).sum()),
                                 lost=int((heldout & ca & ~cb).sum()), qualified_common=paired_accuracy(a[common], b[common])),
                  empirical_eligible=bool(primary.any() and common.any() and b[primary].sum() >= a[primary].sum()
                                          and b[common].sum() >= a[common].sum()),
                  eligibility_policy='at least chi2 correct count on qualified primary and common nominal test',
                  test_previously_examined=True, label_policy=prior['label_policy'],
                  frozen_stage1_hashes=identity['frozen_stage1_hashes'], dataset_sha256=identity['dataset_sha256'],
                  split_sha256=identity['split_sha256'], selected_model_sha256=metadata['model_sha256'],
                  feature_schema_sha256=metadata['feature_schema_sha256'],
                  repeat_max_abs_score_difference=max_diff, saved_model_roundtrip_exact=True,
                  splits={}, energy=[], matching_sensitivity={})
    for i, name in enumerate(('train', 'validation', 'test')):
        mask = (split == i) & qualified
        report['splits'][name] = dict(qualified=int(mask.sum()), performance=paired_accuracy(a[mask], b[mask]))
    from graal_common.physics.beam_profiles import get_beam_profile
    edges = np.asarray(get_beam_profile(profile).energy_edges_gev)
    for low, high in zip(edges[:-1], edges[1:]):
        energy = data['beam_energy']
        mask = primary & (energy >= low) & ((energy < high) if high != edges[-1] else (energy <= high))
        report['energy'].append(dict(low=float(low), high=float(high), **paired_accuracy(a[mask], b[mask])))
    for name, mask in {
        'strict_5deg_logE0.3': primary & (data['match_max_angle_deg'] <= 5) & (data['match_max_abs_log_energy'] <= .3),
        'nominal_without_stability': heldout & data['stage1_pass'] & data['match_valid'],
    }.items():
        report['matching_sensitivity'][name] = paired_accuracy(a[mask], b[mask])
    # Input archives and upstream models must remain unchanged during the run.
    for name, digest in identity['input_sha256'].items():
        if file_hash(input_directory/name) != digest:
            raise ValueError('retained input changed during optimization')
    bundle = Path(__file__).resolve().parents[1]/'results/_cache/bdt_models/geant4'/profile
    if any(file_hash(bundle/name) != digest for name, digest in identity['frozen_stage1_hashes'].items()):
        raise ValueError('frozen Stage-1 changed during optimization')
    np.savez_compressed(output/'predictions.npz', **data)
    report['elapsed_seconds'] = time.monotonic()-start
    report['predictions_sha256'] = file_hash(output/'predictions.npz')
    write_json(output/'metrics.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='old benchmark directory containing uv/ and vis/')
    parser.add_argument('--output', type=Path, required=True, help='new output directory, must not exist')
    parser.add_argument('--threads-per-profile', type=int, default=4)
    args = parser.parse_args()
    if args.threads_per_profile < 1:
        parser.error('threads must be positive')
    args.output.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {p: pool.submit(run_profile, p, args.input/p, args.output/p, args.threads_per_profile)
                   for p in ('uv', 'vis')}
        reports = {p: future.result() for p, future in futures.items()}
    write_json(args.output/'summary.json', dict(profiles=reports, grid_size_per_profile=len(GRID)))


if __name__ == '__main__':
    main()
