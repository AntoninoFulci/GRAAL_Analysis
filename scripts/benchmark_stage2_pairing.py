"""Run the isolated, origin-grouped eta/pi0 pairing diagnostic.

Inputs are the verified export produced by the dated campaign exporter.
This command never installs a model into operational reconstruction.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time

import numpy as np


def validate_origin_split(origins, split, full_origins, full_split):
    origins, split, full_origins, full_split = map(np.asarray, (origins, split, full_origins, full_split))
    if (origins.ndim != 1 or split.shape != origins.shape or full_origins.ndim != 1
            or full_split.shape != full_origins.shape or len(np.unique(origins)) != len(origins)
            or len(np.unique(full_origins)) != len(full_origins)):
        raise ValueError('duplicate or malformed origin mapping')
    if (split.dtype.kind not in 'iu' or full_split.dtype.kind not in 'iu'
            or not np.isin(split, [0, 1, 2]).all() or not np.isin(full_split, [0, 1, 2]).all()):
        raise ValueError('invalid frozen split')
    lookup = dict(zip(full_origins.tolist(), full_split.tolist()))
    if any(o not in lookup for o in origins):
        raise ValueError('selected origin absent from frozen full-origin universe')
    if any(lookup[o] != s for o, s in zip(origins, split)):
        raise ValueError('selected split differs from frozen parent split')


def paired_accuracy(baseline_correct, candidate_correct):
    from scipy.stats import binomtest
    a, b = np.asarray(baseline_correct, dtype=bool), np.asarray(candidate_correct, dtype=bool)
    if a.ndim != 1 or b.shape != a.shape:
        raise ValueError('paired correctness arrays must align')
    n = len(a)
    if not n:
        return dict(n=0, chi2_accuracy=None, bdt_accuracy=None, gain=None, gain_se=None,
                    gain_ci95=None, mcnemar_exact_p=None, recovered=0, spoiled=0, both_correct=0, both_wrong=0)
    delta = b.astype(float) - a.astype(float)
    gain = float(delta.mean())
    se = float(delta.std(ddof=1) / np.sqrt(n)) if n > 1 else None
    recovered, spoiled = int((~a & b).sum()), int((a & ~b).sum())
    discordant = recovered + spoiled
    return dict(n=n, chi2_accuracy=float(a.mean()), bdt_accuracy=float(b.mean()),
                gain=gain, gain_se=se, gain_ci95=[gain - 1.96 * se, gain + 1.96 * se] if se is not None else None,
                gain_interval_method='paired normal approximation; use exact McNemar p for sparse discordance',
                mcnemar_exact_p=float(binomtest(recovered, discordant, .5).pvalue) if discordant else 1.,
                recovered=recovered, spoiled=spoiled,
                both_correct=int((a & b).sum()), both_wrong=int((~a & ~b).sum()))


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def nominal_selection(data, choices):
    from graal_common.physics.pairing import pairings, pair_masses, chi2_per_pairing
    from graal_common.physics.channels import ETA_PI0_HYP
    from reconstruction.core.event_logic import EventInput, PairingCuts, ReconstructedEvent, reconstruct_event
    from reconstruction.core.reco_physics import ETA_PI0
    hypotheses = pairings(ETA_PI0_HYP)
    chi2 = chi2_per_pairing(pair_masses(data['photons']), ETA_PI0_HYP)
    accepted = np.zeros(len(choices), bool)
    for i in np.flatnonzero(data['stage1_pass']):
        energy = data['beam_energy'][i]
        event = EventInput(data['photons'][i], data['proton'][i], np.zeros(4),
                           np.array([0., 0., energy, energy]), 0, 0, 0.)
        choice = int(choices[i])
        decision = reconstruct_event(event, ETA_PI0, PairingCuts(),
                                     pairing_fn=lambda _p, _h: (hypotheses[choice], float(chi2[i, choice])))
        accepted[i] = isinstance(decision, ReconstructedEvent)
    return accepted


def run_profile(profile, raw, provenance, output, threads):
    from graal_common.physics.channels import ETA_PI0_HYP
    from graal_common.physics.beam_profiles import get_beam_profile
    from graal_common.physics.pairing import pair_masses, chi2_per_pairing
    from graal_common.stage1.features import compute_stage1_features
    from reconstruction.runtime.stage1_gate import Stage1Gate
    from bdt_training.dataset.stage2_matching import match_photons
    from bdt_training.training.stage2_diagnostic import (
        FEATURE_NAMES, candidate_features, fit_candidate_bdt, labels_from_truth_indices, predict_candidates,
    )
    start = time.monotonic()
    output.mkdir(parents=True, exist_ok=False)
    data = {k[len(profile) + 1:]: v for k, v in raw.items() if k.startswith(profile + '_')}
    validate_origin_split(data['origin_id'], data['split'], data['split_origins'], data['split_assignment'])
    bundle = Path(__file__).resolve().parents[1] / 'results/_cache/bdt_models/geant4' / profile
    hashes = {name: sha(bundle / name) for name in provenance['model_hashes']}
    if hashes != provenance['model_hashes']:
        raise ValueError('local frozen Stage-1 bundle differs from exported training bundle')
    meta = json.loads((bundle / 'stage1_provenance.json').read_text())
    for name in ('dataset_sha256', 'split_sha256'):
        if meta['detector_training'][name] != provenance[name]:
            raise ValueError(f'export {name} differs from frozen Stage-1 model')
    gate = Stage1Gate.load(bundle)
    gate.check_hypothesis(ETA_PI0_HYP)
    gate.check_profile(get_beam_profile(profile), energy_range_gev=gate.energy_range_gev)
    energy = data['beam_energy']
    if np.any((energy < gate.energy_range_gev[0]) | (energy > gate.energy_range_gev[1])):
        raise ValueError('export extends beyond frozen model energy domain')
    beam = np.column_stack((np.zeros(len(energy)), np.zeros(len(energy)), energy, energy))
    rebuilt = compute_stage1_features(data['photons'], data['proton'], beam, ETA_PI0_HYP)
    np.testing.assert_array_equal(rebuilt.astype(np.float32), data['stage1_X'])
    data['stage1_score'] = gate.model.predict_proba(data['stage1_X'])[:, 1]
    data['stage1_pass'] = data['stage1_score'] >= gate.threshold
    matching = match_photons(data['photons'], data['true_photons'])
    data['valid_match'] = matching['valid'] & matching['stable_assignment']
    data['truth_candidate'] = labels_from_truth_indices(matching['truth_indices'])
    labels = data['truth_candidate']
    X = candidate_features(data['photons'], data['proton'], energy)
    trainable = data['valid_match'] & data['stage1_pass']
    train_start = time.monotonic()
    model = fit_candidate_bdt(X[trainable], labels[trainable], data['split'][trainable], nthread=threads)
    elapsed_fit = time.monotonic() - train_start
    scores = predict_candidates(model, X)
    data['bdt_choice'] = np.argmax(scores, axis=1)
    data['chi2_choice'] = np.argmin(chi2_per_pairing(pair_masses(data['photons']), ETA_PI0_HYP), axis=1)
    # Reproducibility check uses training/validation only; no parameter choice follows.
    repeat = fit_candidate_bdt(X[trainable], labels[trainable], data['split'][trainable], nthread=1)
    check = data['split'] != 2
    repeated_scores = predict_candidates(repeat, X[check])
    max_diff = float(np.max(np.abs(repeated_scores - scores[check])))
    if not np.allclose(repeated_scores, scores[check], rtol=0, atol=1e-6):
        raise ValueError('CPU thread reproducibility check failed')
    model.save_model(output / 'stage2_candidate.json')
    data['chi2_nominal_pass'] = nominal_selection(data, data['chi2_choice'])
    data['bdt_nominal_pass'] = nominal_selection(data, data['bdt_choice'])
    for key in ('valid', 'stable_assignment', 'cost', 'gap', 'max_angle_deg', 'max_abs_log_energy'):
        data['match_' + key] = matching[key]
    baseline, candidate = data['chi2_choice'] == labels, data['bdt_choice'] == labels
    primary = (data['split'] == 2) & trainable
    report = dict(profile=profile, n_h85=len(energy), stage1_threshold=gate.threshold,
                  frozen_stage1_hashes=hashes, dataset_sha256=provenance['dataset_sha256'],
                  split_sha256=provenance['split_sha256'],
                  label_policy='unique global angle/log-energy proxy; no certified detector ancestry; require stable map across energy weights',
                  matching=dict(angle_scale_deg=5, log_energy_scale=.25, max_angle_deg=10,
                                max_abs_log_energy=.5, min_cost_gap=4, energy_sensitivity_weights=[0,.25,.5,1,2,4]),
                  train_config={k: model.get_params()[k] for k in (
                      'n_estimators', 'max_depth', 'learning_rate', 'objective', 'tree_method',
                      'device', 'n_jobs', 'random_state', 'subsample', 'colsample_bytree', 'eval_metric')},
                  feature_names=list(FEATURE_NAMES),
                  event_weight_policy='unit signal event weights; each of six candidates receives 1/6',
                  fit_seconds=elapsed_fit, training_events=int((trainable & (data['split'] == 0)).sum()),
                  training_candidates_per_second=float(6 * (trainable & (data['split'] == 0)).sum() / elapsed_fit),
                  repeat_threads=1, reproducibility_max_abs_score_difference=max_diff,
                  splits={}, primary=paired_accuracy(baseline[primary], candidate[primary]),
                  energy=[], matching_sensitivity={}, selection={})
    for i, name in enumerate(('train', 'validation', 'test')):
        mask = data['split'] == i
        qualified = mask & trainable
        report['splits'][name] = dict(h85=int(mask.sum()), stage1=int((mask & data['stage1_pass']).sum()),
                                     unique_valid=int((mask & matching['valid'] & data['stage1_pass']).sum()),
                                     qualified=int(qualified.sum()),
                                     performance=paired_accuracy(baseline[qualified], candidate[qualified]))
    edges = np.asarray(get_beam_profile(profile).energy_edges_gev)
    for low, high in zip(edges[:-1], edges[1:]):
        mask = primary & (energy >= low) & ((energy < high) if high != edges[-1] else (energy <= high))
        report['energy'].append(dict(low=float(low), high=float(high), **paired_accuracy(baseline[mask], candidate[mask])))
    for name, mask in {
        'strict_5deg_logE0.3': primary & (matching['max_angle_deg'] <= 5) & (matching['max_abs_log_energy'] <= .3),
        'nominal_without_stability': (data['split'] == 2) & data['stage1_pass'] & matching['valid'],
    }.items():
        report['matching_sensitivity'][name] = paired_accuracy(baseline[mask], candidate[mask])
    heldout = data['split'] == 2
    ca, cb = data['chi2_nominal_pass'], data['bdt_nominal_pass']
    report['selection'] = dict(test_stage1=int((heldout & data['stage1_pass']).sum()),
                               chi2_selected=int((heldout & ca).sum()), bdt_selected=int((heldout & cb).sum()),
                               both=int((heldout & ca & cb).sum()),
                               gained=int((heldout & ~ca & cb).sum()), lost=int((heldout & ca & ~cb).sum()),
                               qualified_common=paired_accuracy(baseline[primary & ca & cb], candidate[primary & ca & cb]))
    report['elapsed_seconds'] = time.monotonic() - start
    for name, digest in hashes.items():
        if sha(bundle / name) != digest:
            raise ValueError('operational Stage-1 artifact changed during diagnostic')
    # Avoid duplicating frozen full-origin universes and stage-1 feature matrices in predictions.
    predictions = {k: v for k, v in data.items() if k not in ('split_origins', 'split_assignment', 'stage1_X', 'stage1_weight')}
    np.savez_compressed(output / 'predictions.npz', **predictions)
    (output / 'metrics.json').write_text(json.dumps(report, indent=2, allow_nan=False))
    print(profile, json.dumps(report['primary']), flush=True)
    return report, predictions


def make_plots(reports, predictions, output, *, accuracy_ylim=(97., 100.15)):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 11, 'axes.grid': True, 'grid.alpha': .2, 'savefig.dpi': 150})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), constrained_layout=True)
    for ax, profile in zip(axes, ('uv', 'vis')):
        r = reports[profile]
        bins = r['energy']
        x = np.array([(b['low'] + b['high']) / 2 for b in bins])
        for key, color, label, offset in [('chi2_accuracy', '#4976a8', 'Pairing masse χ²', -.004),
                                          ('bdt_accuracy', '#d16b31', 'BDT Stage 2', .004)]:
            y = np.array([np.nan if b[key] is None else b[key] for b in bins])
            # Wilson z=1 intervals remain nonzero at 0% and 100% accuracy.
            limits = []
            for b in bins:
                if not b['n']:
                    limits.append((np.nan, np.nan)); continue
                n, p = b['n'], b[key]
                center = (p + .5/n)/(1+1/n)
                half = np.sqrt(p*(1-p)/n + .25/n**2)/(1+1/n)
                limits.append((max(0., p-center+half), max(0., center+half-p)))
            ax.errorbar(x+offset, 100*y, yerr=100*np.array(limits).T, marker='o', color=color, label=label, capsize=3)
        ax.set(title=f'{profile.upper()} — {r["primary"]["n"]} eventi qualificati', xlabel='Energia fascio ricostruita [GeV]', ylabel='Assegnazioni η e π⁰ corrette [%]')
        ax.set_xlim(bins[0]['low']-.01, bins[-1]['high']+.01)
        ax.set_ylim(*accuracy_ylim)
        ax.legend(loc='best')
    fig.suptitle('Stessi eventi test dopo Stage 1 — etichette cinematiche proxy, intervalli Wilson 68%')
    fig.savefig(output / 'pairing_accuracy.png'); fig.savefig(output / 'pairing_accuracy.pdf'); plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), constrained_layout=True)
    for ax, profile in zip(axes, ('uv','vis')):
        p = reports[profile]['primary']
        ax.bar(['Recuperati\nda BDT', 'Rovinati\nda BDT'], [p['recovered'],p['spoiled']], color=['#27846a','#b74c50'])
        ax.set(title=f'{profile.upper()} — guadagno netto {100*p["gain"]:+.2f} punti %', ylabel='Eventi test qualificati')
        for i, v in enumerate([p['recovered'],p['spoiled']]): ax.text(i, v, str(v), ha='center', va='bottom')
    fig.suptitle('Confronto appaiato: ogni evento pesa una volta')
    fig.savefig(output/'recovered_spoiled.png'); fig.savefig(output/'recovered_spoiled.pdf'); plt.close(fig)
    from graal_common.physics.pairing import pairings
    from graal_common.physics.channels import ETA_PI0_HYP
    from graal_common.physics.pairing import pair_masses, pair_slot
    ps = pairings(ETA_PI0_HYP)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
    for row, profile in enumerate(('uv','vis')):
        d = predictions[profile]
        mask = (d['split']==2) & d['stage1_pass']  # All test events, no proxy-quality selection.
        masses = pair_masses(d['photons'][mask])
        for col, meson in enumerate(('eta','pi0')):
            ax = axes[row,col]
            pole = ETA_PI0_HYP.heavy_mass if meson=='eta' else ETA_PI0_HYP.light_mass
            for method, color, label in [('chi2','#4976a8','Pairing masse χ²'),('bdt','#d16b31','BDT Stage 2')]:
                slots=np.array([pair_slot(*(p.heavy if meson=='eta' else p.light)) for p in ps])
                m=masses[np.arange(mask.sum()),slots[d[method+'_choice'][mask]]]
                ax.hist(1000*(m-pole), bins=np.linspace(-200,200,81), histtype='step', color=color, label=label)
            ax.set(title=f'{profile.upper()} — {"η" if meson=="eta" else "π⁰"}', xlabel='Massa coppia − massa nominale [MeV]', ylabel='Eventi / 5 MeV')
            ax.legend()
    fig.suptitle('Stesso campione test dopo Stage 1, prima dei tagli di pairing')
    fig.savefig(output/'meson_masses.png'); fig.savefig(output/'meson_masses.pdf'); plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), constrained_layout=True)
    topology_rows = []
    for ax, profile in zip(axes, ('uv','vis')):
        d = predictions[profile]
        test = (d['split'] == 2) & d['stage1_pass']
        norm = np.linalg.norm(d['proton'][:, :3], axis=1)
        cosine = np.divide(d['proton'][:, 2], norm, out=np.zeros_like(norm), where=norm>0)
        edges = [-1., 0., .5, .8, .95, 1.]
        rows = []
        for low, high in zip(edges[:-1], edges[1:]):
            mask = test & (cosine>=low) & ((cosine<high) if high<1 else (cosine<=high))
            valid = mask & d['valid_match']
            r = dict(profile=profile,low=low,high=high,total=int(mask.sum()),qualified=int(valid.sum()),
                     **paired_accuracy(d['chi2_choice'][valid]==d['truth_candidate'][valid],
                                       d['bdt_choice'][valid]==d['truth_candidate'][valid]))
            rows.append(r); topology_rows.append(r)
        use = [r for r in rows if r['n'] > 1]
        ax.errorbar([(r['low']+r['high'])/2 for r in use], [100*r['gain'] for r in use],
                    yerr=[100*r['gain_se'] for r in use], fmt='o',color='#d16b31',capsize=3)
        ax.axhline(0,color='gray',ls='--')
        ax.set(title=profile.upper(),xlabel='cos θ del protone ricostruito',ylabel='Guadagno BDT − χ² [punti %], ±1 SE')
        ax.set_xticks([(r['low']+r['high'])/2 for r in rows], [f"{r['low']:g}…{r['high']:g}\nN={r['qualified']}/{r['total']}" for r in rows],fontsize=8)
    fig.suptitle('Dipendenza dalla cinematica del protone — N qualificati / eventi Stage 1 di test')
    fig.savefig(output/'proton_topology.png'); fig.savefig(output/'proton_topology.pdf'); plt.close(fig)
    (output/'proton_topology.json').write_text(json.dumps(topology_rows,indent=2,allow_nan=False))
    from observable_extraction.core.kinematics import project_all_pairs
    from observable_extraction.core.binning import pair_mass_edges
    pair_names = ('p_eta', 'p_pi0', 'eta_pi0')
    pair_titles = ('pη', 'pπ⁰', 'ηπ⁰')
    fig_m, axes_m = plt.subplots(2,3,figsize=(13,7),constrained_layout=True)
    fig_a, axes_a = plt.subplots(2,3,figsize=(13,7),constrained_layout=True)
    migrations=[]
    heavy=np.asarray([p.heavy for p in ps]); light=np.asarray([p.light for p in ps])
    for row,profile in enumerate(('uv','vis')):
        d=predictions[profile]; keep=(d['split']==2)&d['stage1_pass']; g=d['photons'][keep]; pr=d['proton'][keep]
        indices=np.arange(len(g))[:,None]; projections={}
        for method in ('chi2','bdt'):
            choice=d[method+'_choice'][keep]
            eta=g[indices,heavy[choice]].sum(axis=1); pi0=g[indices,light[choice]].sum(axis=1)
            projections[method]=project_all_pairs(pr,eta,pi0)
        truth=d['true_photons'][keep]
        true_proj=project_all_pairs(d['true_proton'][keep],truth[:,:2].sum(1),truth[:,2:].sum(1))
        for col,(pair,title) in enumerate(zip(pair_names,pair_titles)):
            edges=pair_mass_edges(pair)
            limits=(edges[0],edges[-1])
            ma,mb=projections['chi2'][pair][0],projections['bdt'][pair][0]
            matrix,_,_=np.histogram2d(ma,mb,bins=(edges,edges))
            ax=axes_m[row,col];im=ax.imshow(np.log1p(matrix.T),origin='lower',extent=(*limits,*limits),aspect='auto',cmap='Blues')
            ax.plot(limits,limits,'--',color='gray',lw=.8)
            ax.set(title=f'{profile.upper()} — {title}',xlabel='Massa con χ² [GeV]',ylabel='Massa con BDT [GeV]')
            fig_m.colorbar(im,ax=ax,label='ln(1 + eventi)')
            migrations.append(dict(profile=profile,pair=pair,edges=edges.tolist(),counts=matrix.astype(int).tolist(),
                                   total=len(ma),outside_display=int(len(ma)-matrix.sum())))
            ax=axes_a[row,col]
            for method,color,label in [('chi2','#4976a8','Masse χ²'),('bdt','#d16b31','BDT')]:
                delta=projections[method][pair][1]-true_proj[pair][1]
                residual=.5*np.arctan2(np.sin(2*delta),np.cos(2*delta))
                ax.hist(np.rad2deg(residual),bins=np.linspace(-90,90,73),histtype='step',color=color,label=label)
            ax.set(title=f'{profile.upper()} — {title}',xlabel='Residuo azimutale modulo π [gradi]',ylabel='Eventi / 2,5°')
            ax.set_yscale('log');ax.legend()
    fig_m.suptitle('Migrazione fra pairing — tutti gli eventi Stage 1 di test; finestre di massa mantenute')
    fig_a.suptitle('Errore sulla direzione rispetto al generatore — stessi eventi Stage 1 di test')
    for figure,name in ((fig_m,'mass_migration'),(fig_a,'angular_residuals')):
        figure.savefig(output/(name+'.png'));figure.savefig(output/(name+'.pdf'));plt.close(figure)
    (output/'mass_migration.json').write_text(json.dumps(migrations,indent=2,allow_nan=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--threads-per-profile', type=int, default=4)
    args=parser.parse_args()
    if args.threads_per_profile < 1: parser.error('threads must be positive')
    args.output.mkdir(parents=True, exist_ok=True)
    with np.load(args.input, allow_pickle=False) as f: raw={k:f[k] for k in f.files}
    provenance=json.loads(str(raw['provenance_json']))
    reports, predictions = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures={p:pool.submit(run_profile,p,raw,provenance[p],args.output/p,args.threads_per_profile) for p in ('uv','vis')}
        for p, future in futures.items(): reports[p], predictions[p] = future.result()
    make_plots(reports,predictions,args.output)
    (args.output/'summary.json').write_text(json.dumps(dict(input_sha256=sha(args.input), profiles=reports),indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
