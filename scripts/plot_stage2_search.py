"""Render saved Stage-2 search results; never fit or choose a model."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def plot_cluster_coverage(predictions, output):
    """Compare identical qualified test events, including unavailable shapes."""
    if not all('cluster_old_shape_available' in data for data in predictions.values()):
        return
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), constrained_layout=True)
    rows = []
    for ax, (profile, data) in zip(axes, predictions.items()):
        availability = data['cluster_old_shape_available']
        if availability.shape != (len(data['split']), 4) or availability.dtype.kind != 'b':
            raise ValueError('malformed cluster availability')
        keep = (data['split'] == 2) & data['stage1_pass'] & data['valid_match']
        counts = availability.sum(axis=1)
        denominators = []
        for count in range(5):
            mask = keep & (counts == count)
            n = int(mask.sum())
            denominators.append(n)
            row = dict(profile=profile, available_old_shapes=count, n=n)
            for method, offset, color in (('chi2', -.08, '#4976a8'), ('bdt', .08, '#d16b31')):
                correct = int((data[method + '_choice'][mask] == data['truth_candidate'][mask]).sum())
                row[method + '_correct'] = correct
                if n:
                    p = correct / n
                    center = (p + .5/n) / (1 + 1/n)
                    half = np.sqrt(p*(1-p)/n + .25/n**2) / (1 + 1/n)
                    errors = 100 * np.array([[max(0, p-center+half)], [max(0, center+half-p)]])
                    ax.errorbar(count + offset, 100*p, yerr=errors, fmt='o', color=color, capsize=3)
            rows.append(row)
        for method, color in (('χ²', '#4976a8'), ('BDT', '#d16b31')):
            ax.plot([], [], 'o', color=color, label=method)
        ax.set_xticks(range(5), [f'{i}\nn={n}' for i, n in enumerate(denominators)])
        ax.set(title=profile.upper(), xlabel='Fotoni con forma legacy disponibile, su 4',
               ylabel='Assegnazioni corrette [%]', ylim=(0, 100.5), xlim=(-.4, 4.4))
        ax.legend()
    fig.suptitle('Disponibilità delle forme: stessi eventi test qualificati\n'
                 'Intervalli Wilson 68%; disponibilità non equivale a qualità o calibrazione')
    for extension in ('png', 'pdf'):
        fig.savefig(output / f'cluster_coverage_accuracy.{extension}')
    plt.close(fig)
    (output / 'cluster_coverage_accuracy.json').write_text(json.dumps(rows, indent=2) + '\n')


def render(input_dir: Path, output: Path) -> None:
    """Plot UV/VIS metrics and declared validation finalists in a fresh folder."""
    reports, predictions, rows, hashes = {}, {}, {}, {}
    for profile in ('uv', 'vis'):
        folder = input_dir / profile
        for name in ('metrics.json', 'predictions.npz', 'validation.json', 'selection.json', 'manifest.json', 'completion.json'):
            with (folder / name).open('rb') as stream:
                hashes[f'{profile}/{name}'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        reports[profile] = json.loads((folder / 'metrics.json').read_text())
        completion = json.loads((folder / 'completion.json').read_text())
        expected = {name + '_sha256': hashes[f'{profile}/{filename}']
                    for name, filename in (('metrics', 'metrics.json'), ('predictions', 'predictions.npz'),
                                           ('selection', 'selection.json'), ('manifest', 'manifest.json'))}
        if completion != expected:
            raise ValueError('incomplete or inconsistent search result')
        if reports[profile]['profile'] != profile:
            raise ValueError('profile differs from output directory')
        if reports[profile]['predictions_sha256'] != hashes[f'{profile}/predictions.npz']:
            raise ValueError('metrics/predictions checksum mismatch')
        with np.load(folder / 'predictions.npz', allow_pickle=False) as archive:
            predictions[profile] = dict(archive)
        rows[profile] = json.loads((folder / 'validation.json').read_text())
        selection = json.loads((folder / 'selection.json').read_text())
        if (reports[profile]['selection_sha256'] != hashes[f'{profile}/selection.json']
                or rows[profile] != selection['finalists']
                or reports[profile]['selected_config'] != selection['selected']['config']):
            raise ValueError('metrics/selection/validation identity mismatch')
        keys = [(r['config']['feature_set'], r['config']['objective']) for r in rows[profile]]
        if not keys or len(set(keys)) != len(keys):
            raise ValueError('validation table must contain one finalist per family/objective')
        for row in rows[profile]:
            for prefix in ('validation', 'oof'):
                correct, n = row[prefix + '_correct'], row[prefix + '_n']
                if type(correct) is not int or type(n) is not int or not 0 <= correct <= n or n == 0:
                    raise ValueError('invalid finalist counts')

    spec = importlib.util.spec_from_file_location(
        'stage2_plot_helpers', Path(__file__).with_name('benchmark_stage2_pairing.py'))
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    output.mkdir(parents=True, exist_ok=False)
    helpers.make_plots(reports, predictions, output, accuracy_ylim=(0., 100.5))
    plot_cluster_coverage(predictions, output)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    plotted_values = []
    for ax, profile in zip(axes, ('uv', 'vis')):
        table = rows[profile]
        labels = [r['config']['feature_set'] + '\n' + r['config']['objective'] for r in table]
        x = np.arange(len(table))
        for prefix, offset, label, color in (
            ('oof', -.18, 'Training: predizioni fuori fold', '#4976a8'),
            ('validation', .18, 'Validation: selezione finale', '#d16b31'),
        ):
            y = [100 * r[prefix + '_correct'] / r[prefix + '_n'] for r in table]
            ax.scatter(x + offset, y, color=color, label=label, s=45)
            plotted_values.extend(y)
        data = predictions[profile]
        mask = (data['split'] == 1) & data['stage1_pass'] & data['valid_match']
        if not mask.any():
            raise ValueError('empty qualified validation cohort')
        baseline = 100 * np.mean(data['chi2_choice'][mask] == data['truth_candidate'][mask])
        plotted_values.append(baseline)
        ax.axhline(baseline, color='black', ls='--', label='χ²: validation')
        ax.set(title=profile.upper(), ylabel='Assegnazioni corrette [%]')
        ax.set_xticks(x, labels, rotation=30, ha='right', fontsize=8)
        ax.legend(fontsize=8)
    margin = max(.15, .12 * (max(plotted_values) - min(plotted_values)))
    for ax in axes:
        ax.set_ylim(max(0, min(plotted_values) - margin), min(100.5, max(plotted_values) + margin))
    fig.suptitle('Scelta del modello: CV sul training e validation\n'
                 'Dati usati per scegliere; non una prestazione indipendente di test')
    for extension in ('png', 'pdf'):
        fig.savefig(output / f'model_selection.{extension}')
    plt.close(fig)
    (output / 'inputs.json').write_text(json.dumps(hashes, indent=2) + '\n')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='search output with uv/ and vis/')
    parser.add_argument('--output', type=Path, required=True, help='fresh plot directory')
    args = parser.parse_args()
    render(args.input, args.output)


if __name__ == '__main__':
    main()
