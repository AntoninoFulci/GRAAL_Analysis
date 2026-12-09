"""Preflight or execute the approved diagnostic 27+72 Stage-2 staged search.

Defaults require fresh qualified cluster exports; kinematic controls must be
explicitly requested. Output supports exact-identity resume, never overwrites
incompatible campaigns, and never installs an operational pairing model.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import time

import numpy as np

from bdt_training.training import stage2_search as search
from bdt_training.training.stage2_cluster_features import build_features, feature_schema

_spec = importlib.util.spec_from_file_location('stage2_search_retained_helpers',
                                             Path(__file__).with_name('optimize_stage2_pairing.py'))
_retained = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_retained)
nominal_selection = _retained.nominal_selection
paired_accuracy = _retained.paired_accuracy


def load_inputs(profile, baseline, exported=None, *, require_clusters=True):
    """Bind original Stage-1 identities plus fresh, byte-bound export parity."""
    data, prior, identity = _retained.load_inputs(profile, Path(baseline))
    if exported is None:
        if require_clusters:
            raise ValueError('clusters require a fresh aligned export; no kinematic fallback')
        return data, prior, identity
    exported = Path(exported)
    provenance_path, predictions = exported/'provenance.json', exported/'predictions.npz'
    provenance = json.loads(provenance_path.read_text())
    if (provenance.get('schema') != 1 or provenance.get('kind') != 'stage2_measured_cluster_export'
            or provenance['output']['path'] != predictions.name
            or provenance['output']['sha256'] != search.file_hash(predictions)
            or provenance['retained']['sha256'] != identity['input_sha256']['predictions.npz']):
        raise ValueError('export provenance/output/retained identity mismatch')
    completeness = exported/provenance['completeness']['path']
    if completeness.parent.resolve() != exported.resolve() or search.file_hash(completeness) != provenance['completeness']['sha256']:
        raise ValueError('export completeness identity mismatch')
    with np.load(predictions, allow_pickle=False) as archive:
        fresh = {key: archive[key] for key in archive.files}
    for key, old in data.items():
        new = fresh.get(key)
        equal = (new is not None and old.shape == new.shape and old.dtype == new.dtype
                 and np.array_equal(old, new, equal_nan=True) if old.dtype.kind in 'fc'
                 else new is not None and np.array_equal(old, new) and old.dtype == new.dtype)
        if not equal:
            raise ValueError(f'export changed retained field/order: {key}')
    if 'cluster_available' not in fresh:
        raise ValueError('export lacks aligned measured cluster arrays')
    identity['export'] = dict(directory=str(exported.resolve()), predictions_sha256=search.file_hash(predictions),
                              provenance_sha256=search.file_hash(provenance_path),
                              completeness_sha256=search.file_hash(completeness), provenance=provenance)
    return fresh, prior, identity


def preflight(profile, baseline, exported, feature_sets, workers, threads):
    data, prior, identity = load_inputs(profile, baseline, exported, require_clusters='clusters' in feature_sets)
    search.origin_folds(data['origin_id'], data['split'])
    clusters = {name: value for name, value in data.items() if name.startswith('cluster_')}
    features = {name: build_features(data['photons'], data['proton'], data['beam_energy'], name,
                                     clusters=clusters if name == 'clusters' else None)
                for name in feature_sets}
    budget = search.resource_budget(workers, threads)
    qualified = data['stage1_pass'] & data['valid_match']
    summary = dict(profile=profile, identity=identity, budget=budget,
                   feature_schemas={name: feature_schema(name) for name in feature_sets},
                   events=len(data['origin_id']), qualified=int(qualified.sum()),
                   qualified_by_split={label: int((qualified & (data['split'] == index)).sum())
                                       for index, label in enumerate(('train', 'validation', 'test'))},
                   cluster_coverage=(float(data['cluster_available'].mean()) if 'cluster_available' in data else None),
                   maximum_fold_fits=len(feature_sets)*2*99*3,
                   grids=dict(stage_a=27, stage_b=72, folds=3),
                   diagnostic_only=True, test_previously_examined=True)
    return data, prior, identity, features, summary


def _output_json(path, value):
    if path.exists():
        if search._read_json(path) != value:
            raise ValueError(f'existing output identity mismatch: {path}')
    else:
        search._write_json(path, value)


def run_profile(profile, baseline, exported, output, feature_sets, workers, threads):
    start = time.monotonic()
    data, prior, identity, features, _ = preflight(profile, baseline, exported, feature_sets, workers, threads)
    labels, split = data['truth_candidate'], data['split']
    qualified = data['valid_match'] & data['stage1_pass']
    output = Path(output)
    pilot_family = 'clusters' if 'clusters' in feature_sets else feature_sets[-1]
    pilot = search.pregrid_pilot(features[pilot_family], labels, (split == 0) & qualified,
                                 pilot_family, output.parent/'preflight'/profile, identity,
                                 workers=workers, threads=threads)
    identity = dict(identity, pregrid_pilot_sha256=pilot['receipt_sha256'])
    config, model, receipt = search.select_model(features, labels, split, data['origin_id'], qualified,
                                                 output, identity, feature_sets=feature_sets,
                                                 workers=workers, threads=threads, baseline_choices=data['chi2_choice'])
    selected_path = output/'selected-model'
    provenance = dict(**identity, manifest_sha256=search.file_hash(output/'manifest.json'),
                      selection_sha256=search.file_hash(output/'selection.json'), diagnostic_only=True,
                      test_previously_examined=True,
                      frozen_search=search._read_json(output/'manifest.json'), selection=receipt)
    if selected_path.exists():
        loaded, metadata = search.load_bundle(selected_path)
        if metadata['provenance'] != provenance or metadata['config'] != config.to_dict():
            raise ValueError('selected bundle differs from frozen selection')
    else:
        metadata = search.save_bundle(model, config, selected_path, provenance)
        loaded, _ = search.load_bundle(selected_path)
    X = features[config.feature_set]
    check = split != 2
    expected = search.predict_scores(model, X[check], config)
    np.testing.assert_array_equal(expected, search.predict_scores(loaded, X[check], config))
    # Representative selected fit checks throughput and numeric thread repeatability;
    # this is a new original-train fit, never train+validation.
    train = (split == 0) & qualified
    repeat_start = time.monotonic()
    repeat = search.fit_model(X, labels, train, config, threads=1)
    repeated = search.predict_scores(repeat, X[check], config)
    max_difference = float(np.max(np.abs(expected-repeated)))
    if not np.allclose(expected, repeated, rtol=0, atol=1e-6):
        raise ValueError('selected fit thread reproducibility check failed')
    check_path = output/'pretest-checks.json'
    if check_path.exists():
        saved_check = search._read_json(check_path)
        if saved_check['selection_sha256'] != provenance['selection_sha256'] or saved_check['saved_model_roundtrip_exact'] is not True:
            raise ValueError('pretest receipt identity mismatch')
    else:
        search._write_json(check_path, dict(selection_sha256=provenance['selection_sha256'],
                                           repeat_threads=1, max_abs_score_difference=max_difference,
                                           repeat_fit_seconds=time.monotonic()-repeat_start,
                                           saved_model_roundtrip_exact=True))
    # First test feature prediction occurs only after immutable selection and bundle.
    data['bdt_choice'] = search.predict_scores(loaded, X, config).argmax(axis=1)
    data['bdt_nominal_pass'] = nominal_selection(data, data['bdt_choice'])
    a, b = data['chi2_choice'] == labels, data['bdt_choice'] == labels
    primary = (split == 2) & qualified
    ca, cb = data['chi2_nominal_pass'], data['bdt_nominal_pass']
    common = primary & ca & cb
    heldout = split == 2
    report = dict(profile=profile, n_h85=len(labels), selected_config=config.to_dict(),
                  primary=paired_accuracy(a[primary], b[primary]),
                  selection=dict(test_stage1=int((heldout & data['stage1_pass']).sum()),
                                 chi2_selected=int((heldout & ca).sum()), bdt_selected=int((heldout & cb).sum()),
                                 both=int((heldout & ca & cb).sum()), gained=int((heldout & ~ca & cb).sum()),
                                 lost=int((heldout & ca & ~cb).sum()), qualified_common=paired_accuracy(a[common], b[common])),
                  empirical_eligible=bool(primary.any() and common.any() and b[primary].sum() >= a[primary].sum()
                                          and b[common].sum() >= a[common].sum()),
                  eligibility_policy='at least chi2 correct count on qualified primary and common nominal test',
                  diagnostic_only=True, runtime_eligible=False, test_previously_examined=True,
                  label_policy=prior['label_policy'], frozen_stage1_hashes=identity['frozen_stage1_hashes'],
                  dataset_sha256=identity['dataset_sha256'], split_sha256=identity['split_sha256'],
                  selected_model_sha256=metadata['model_sha256'], feature_schema_sha256=metadata['feature_schema_sha256'],
                  repeat_max_abs_score_difference=max_difference, saved_model_roundtrip_exact=True,
                  splits={}, energy=[], matching_sensitivity={},
                  manifest_sha256=provenance['manifest_sha256'], selection_sha256=provenance['selection_sha256'])
    for index, label in enumerate(('train', 'validation', 'test')):
        mask = (split == index) & qualified
        report['splits'][label] = dict(qualified=int(mask.sum()), performance=paired_accuracy(a[mask], b[mask]))
    from graal_common.physics.beam_profiles import get_beam_profile
    edges = np.asarray(get_beam_profile(profile).energy_edges_gev)
    for low, high in zip(edges[:-1], edges[1:]):
        energy = data['beam_energy']
        mask = primary & (energy >= low) & ((energy < high) if high != edges[-1] else (energy <= high))
        report['energy'].append(dict(low=float(low), high=float(high), **paired_accuracy(a[mask], b[mask])))
    for label, mask in {
        'strict_5deg_logE0.3': primary & (data['match_max_angle_deg'] <= 5) & (data['match_max_abs_log_energy'] <= .3),
        'nominal_without_stability': heldout & data['stage1_pass'] & data['match_valid'],
    }.items():
        report['matching_sensitivity'][label] = paired_accuracy(a[mask], b[mask])
    # Revalidate all input bytes and the Stage-1 bundle after training.
    _, _, final_identity = load_inputs(profile, baseline, exported, require_clusters='clusters' in feature_sets)
    if final_identity != {key: value for key, value in identity.items() if key != 'pregrid_pilot_sha256'}:
        raise ValueError('input bytes changed during search')
    predictions = output/'predictions.npz'
    if predictions.exists():
        old_report = search._read_json(output/'metrics.json')
        completion = search._read_json(output/'completion.json')
        expected_completion = dict(metrics_sha256=search.file_hash(output/'metrics.json'),
                                   predictions_sha256=search.file_hash(predictions),
                                   selection_sha256=report['selection_sha256'],
                                   manifest_sha256=report['manifest_sha256'])
        if completion != expected_completion or completion['predictions_sha256'] != old_report['predictions_sha256']:
            raise ValueError('completed metrics/predictions checksum mismatch')
        if {key: value for key, value in old_report.items() if key not in ('elapsed_seconds', 'predictions_sha256')} != report:
            raise ValueError('completed metrics disagree with deterministic recomputation')
        with np.load(predictions, allow_pickle=False) as saved:
            if set(saved.files) != set(data):
                raise ValueError('completed predictions fields disagree')
            for key, value in data.items():
                equal_nan = value.dtype.kind in 'fc'
                if not np.array_equal(saved[key], value, equal_nan=equal_nan):
                    raise ValueError('completed predictions disagree with deterministic recomputation')
        return old_report
    if (output/'metrics.json').exists() or (output/'completion.json').exists():
        raise ValueError('malformed partial metrics output')
    np.savez_compressed(predictions, **data)
    report['predictions_sha256'] = search.file_hash(predictions)
    report['elapsed_seconds'] = time.monotonic()-start
    search._write_json(output/'metrics.json', report)
    search._write_json(output/'completion.json', dict(metrics_sha256=search.file_hash(output/'metrics.json'),
                                                     predictions_sha256=report['predictions_sha256'],
                                                     selection_sha256=report['selection_sha256'],
                                                     manifest_sha256=report['manifest_sha256']))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True, help='retained benchmark root with uv/ and vis/')
    parser.add_argument('--input', type=Path, help='fresh aligned cluster-export root with uv/ and vis/')
    parser.add_argument('--output', type=Path, help='new campaign root or compatible exact-identity resume')
    parser.add_argument('--profiles', nargs='+', choices=('uv', 'vis'), default=['uv', 'vis'])
    parser.add_argument('--feature-sets', nargs='+', choices=search.FEATURE_SETS, default=list(search.FEATURE_SETS))
    parser.add_argument('--workers', type=int, help='explicit concurrent independent fold-fit budget')
    parser.add_argument('--threads-per-fit', type=int, help='explicit estimator CPU-thread budget')
    parser.add_argument('--dry-run', '--preflight', action='store_true', help='verify inputs/resources/features without fitting or writes')
    args = parser.parse_args(argv)
    if not args.dry_run and args.output is None:
        parser.error('--output is required for execution')
    if not args.dry_run and (args.workers is None or args.threads_per_fit is None):
        parser.error('execution requires explicit --workers and --threads-per-fit after resource preflight')
    workers = 1 if args.workers is None else args.workers
    threads = 1 if args.threads_per_fit is None else args.threads_per_fit
    if len(set(args.profiles)) != len(args.profiles) or len(set(args.feature_sets)) != len(args.feature_sets):
        parser.error('duplicate profiles or feature sets')
    reports = {}
    for profile in args.profiles:
        baseline = args.baseline/profile
        exported = args.input/profile if args.input else None
        if args.dry_run:
            *_, reports[profile] = preflight(profile, baseline, exported, tuple(args.feature_sets), workers, threads)
        else:
            reports[profile] = run_profile(profile, baseline, exported, args.output/profile,
                                          tuple(args.feature_sets), workers, threads)
    print(json.dumps(dict(profiles=reports, diagnostic_only=True), indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
