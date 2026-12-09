"""Paired diagnostic pseudo-polarization closure; never detector validation.

Input choices use graal_common.physics.pairing.pairings(ETA_PI0.hypothesis).
Truth photons must be ordered eta, eta, pi0, pi0; four-vectors are px,py,pz,E.
Default cohort: all Stage-1 survivors in split 2, regardless of proxy-match validity.
Optional common_nominal cohort additionally requires both arms' nominal cuts.
No additional pair invariant-mass window is imposed by this diagnostic.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Mapping

import numpy as np
from graal_common.physics.beam_profiles import get_beam_profile
from graal_common.physics.pairing import pairings
from reconstruction.core.reco_physics import ETA_PI0
from observable_extraction.core.conditional_likelihood import fit_conditional_sigma
from observable_extraction.core.kinematics import project_all_pairs
from observable_extraction.core.models import FluxExposure

PAIRS = ('p_eta', 'p_pi0', 'eta_pi0')
ARMS = ('truth', 'chi2', 'bdt')


def assignment_vectors(photons, choice):
    photons = np.asarray(photons, dtype=float)
    choice = np.asarray(choice)
    if photons.ndim != 3 or photons.shape[1:] != (4, 4):
        raise ValueError('photons must have shape (N,4,4)')
    if choice.shape != (len(photons),) or not np.all(np.isin(choice, np.arange(6))):
        raise ValueError('candidate choices must be aligned integer indices 0..5')
    candidates = pairings(ETA_PI0.hypothesis)
    heavy = np.array([p.heavy for p in candidates])[choice.astype(int)]
    light = np.array([p.light for p in candidates])[choice.astype(int)]
    rows = np.arange(len(photons))[:, None]
    return photons[rows, heavy].sum(axis=1), photons[rows, light].sum(axis=1)


def expected_sigma(phi, probability, *, polarization=.7, weights=None):
    """Bounded expected Bernoulli log-likelihood root, equal pseudo exposures.

    Probability may be an exact truth injection or binary toy observations.
    This is mathematically the maintained conditional likelihood with equal
    flux and fixed P. It also accepts paired bootstrap event multiplicities.
    """
    phi = np.asarray(phi, dtype=float)
    q = np.atleast_2d(np.asarray(probability, dtype=float))
    if not 0 < polarization < 1 or phi.ndim != 1 or not len(phi):
        raise ValueError('finite nonempty phi and 0<P<1 required')
    if q.shape[1] != len(phi) or not np.all(np.isfinite(phi)) or not np.all((q>=0)&(q<=1)):
        raise ValueError('probabilities must be finite in [0,1] and aligned with phi')
    w = np.ones((1,len(phi))) if weights is None else np.atleast_2d(np.asarray(weights,float))
    if w.shape[1] != len(phi) or not np.all(np.isfinite(w)) or np.any(w<0) or np.any(w.sum(1)<=0):
        raise ValueError('weights must be nonnegative, aligned and nonempty')
    q,w = np.broadcast_arrays(q,w)
    c = polarization*np.cos(2*phi)
    if np.sum(c*c) < 1e-20:
        raise ValueError('no azimuthal information')
    out=[]
    for start in range(0,len(q),32):
        qb,wb=q[start:start+32],w[start:start+32]
        lo=np.full(len(qb),-1.); hi=np.full(len(qb),1.); s=np.zeros(len(qb))
        for _ in range(60):
            cs=s[:,None]*c
            score=(wb*c*(qb/(1+cs)-(1-qb)/(1-cs))).sum(1)
            info=(wb*c*c*(qb/(1+cs)**2+(1-qb)/(1-cs)**2)).sum(1)
            lo=np.where(score>0,s,lo); hi=np.where(score<0,s,hi)
            proposal=np.clip(s+score/np.maximum(info,1e-300),-1.,1.)
            proposal=np.where((proposal<lo)|(proposal>hi),(lo+hi)/2,proposal)
            if np.max(abs(proposal-s))<1e-11:
                s=proposal; break
            s=proposal
        else:
            raise RuntimeError('conditional score solver did not converge')
        out.extend(s.tolist())
    return np.asarray(out)


def paired_diagnostic(truth_phi, phis, *, sigma, n_toys=100, seed=20261125,
                      polarization=.7, uniforms=None, bootstrap=None):
    """Shared-label toys and paired event-bootstrap of expected response.

    Toy SD describes random-label counting variation at fixed MC kinematics.
    Bootstrap percentiles describe finite-MC expected-response uncertainty.
    Neither includes detector model, flux calibration, or background errors.
    """
    truth_phi=np.asarray(truth_phi,float); n=len(truth_phi)
    if n_toys<2 or n<2:
        raise ValueError('at least two events and two toys required')
    if set(phis)!=set(ARMS) or any(np.shape(p)!=(n,) for p in phis.values()):
        raise ValueError('truth/chi2/bdt phi arrays must be event aligned')
    rng=np.random.default_rng(seed)
    uniforms=rng.random((n_toys,n)) if uniforms is None else np.asarray(uniforms)
    bootstrap=(rng.multinomial(n,np.full(n,1/n),size=n_toys)
               if bootstrap is None else np.asarray(bootstrap))
    if uniforms.shape!=(n_toys,n) or bootstrap.shape!=(n_toys,n):
        raise ValueError('toy and bootstrap arrays must match (n_toys,n_events)')
    q=(1+polarization*sigma*np.cos(2*truth_phi))/2
    states=(uniforms<q).astype(float)
    exposure={(1,1):FluxExposure(1,1,1.3,1.,1.,0.,polarization,polarization)}
    ones=np.ones(n,int)
    result={'n':n,'injected':float(sigma),'arms':{}}
    toys={}; boots={}
    for name in ARMS:
        phi=np.asarray(phis[name],float)
        response=float(expected_sigma(phi,q,polarization=polarization)[0])
        toys[name]=expected_sigma(phi,states,polarization=polarization)
        boots[name]=expected_sigma(phi,q,polarization=polarization,weights=bootstrap)
        actual=fit_conditional_sigma(phi,np.where(states[0],1,2),ones,ones,exposure)
        if abs(actual.sigma-toys[name][0])>2e-6:
            raise AssertionError('score solver disagrees with maintained estimator')
        low,high=np.quantile(boots[name],[.025,.975])
        result['arms'][name]=dict(expected=response,mc_low=float(low),mc_high=float(high),
            single=float(actual.sigma),single_low=float(actual.interval_low),single_high=float(actual.interval_high),
            toy_mean=float(toys[name].mean()),toy_sd=float(toys[name].std(ddof=1)),
            boundary_fraction=float(np.mean(abs(toys[name])>.9999)))
    delta=toys['bdt']-toys['chi2']; db=boots['bdt']-boots['chi2']
    result.update(delta_single=float(delta[0]),delta_toy_mean=float(delta.mean()),
        delta_toy_sd=float(delta.std(ddof=1)),delta_expected=float(result['arms']['bdt']['expected']-result['arms']['chi2']['expected']),
        delta_mc_low=float(np.quantile(db,.025)),delta_mc_high=float(np.quantile(db,.975)),
        toy_covariance=np.cov(np.stack([toys[a] for a in ARMS])).tolist(),
        mc_covariance=np.cov(np.stack([boots[a] for a in ARMS])).tolist())
    return result


def _plot(report, output_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    colors={'truth':'0.4','chi2':'#4976a8','bdt':'#d16b31'}
    pair_titles={'p_eta':'pη','p_pi0':'pπ⁰','eta_pi0':'ηπ⁰'}
    labels={'truth':'Verità','chi2':'Abbinamento χ²','bdt':'Abbinamento BDT'}
    for kind in ('null','response'):
        injections=(0.,) if kind=='null' else (-.5,.5)
        fig,axes=plt.subplots(len(injections),3,figsize=(13,3.7*len(injections)),squeeze=False,constrained_layout=True)
        for ri,sigma in enumerate(injections):
            for ci,pair in enumerate(PAIRS):
                ax=axes[ri,ci]
                rows=[r for r in report['rows'] if r['pair']==pair and r['injected']==sigma]
                for arm in ARMS:
                    points=[r['arms'][arm] for r in rows]
                    y=np.array([p['single' if kind=='null' else 'expected'] for p in points])
                    low=np.array([p['single_low' if kind=='null' else 'mc_low'] for p in points])
                    high=np.array([p['single_high' if kind=='null' else 'mc_high'] for p in points])
                    # Percentile MC intervals need not contain the point estimate.
                    x=np.arange(len(rows))+(ARMS.index(arm)-1)*.12
                    ax.vlines(x,low,high,color=colors[arm],linewidth=1)
                    ax.plot(x,y,'o',color=colors[arm],label=labels[arm],markersize=4)
                ax.axhline(sigma,color='black',linestyle='--',linewidth=.8)
                ax.set_xticks(np.arange(len(rows)),[r['energy_label'] for r in rows],rotation=25,ha='right',fontsize=8)
                ax.set_title(pair_titles[pair]+' — Σ generata '+str(sigma))
                ax.set_xlabel('Energia fascio ricostruita [GeV]',fontsize=9)
                ax.set_ylabel('Σ stimata'); ax.grid(alpha=.2)
                if not rows: ax.text(.5,.5,'Nessuna cella stimabile',transform=ax.transAxes,ha='center')
        axes[0,0].legend(fontsize=8)
        title=('Null pseudo-POL: singola estrazione condivisa; barre profilo 68%' if kind=='null'
               else 'Iniezione su φ vero: risposta media; intervalli MC bootstrap 95%')
        cohort_label=('Stessi eventi di test, tagli nominali superati da entrambi gli abbinamenti'
                      if report['cohort']=='common_nominal' else 'Stessi eventi Stage-1 di test, prima dei tagli nominali')
        fig.suptitle(report['profile'].upper()+' — '+title+'\n'+cohort_label+'; flussi uguali, P='+str(report['polarization'])+
                     '. Diagnostica, non validazione del bias del rivelatore.',fontsize=10)
        for suffix in ('.png','.pdf'): fig.savefig(output_dir/('closure-'+kind+suffix),dpi=160)
        plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(13,3.6),constrained_layout=True)
    for ax,pair in zip(axes,PAIRS):
        rows=[r for r in report['rows'] if r['pair']==pair and r['injected']==0]
        ax.errorbar(np.arange(len(rows)),[r['delta_single'] for r in rows],
                    yerr=[r['delta_toy_sd'] for r in rows],fmt='o',color=colors['bdt'])
        ax.axhline(0,color='black',linewidth=.8)
        ax.set_xticks(np.arange(len(rows)),[r['energy_label'] for r in rows],rotation=25,ha='right',fontsize=8)
        ax.set_title(pair_titles[pair]); ax.set_ylabel('ΔΣ = BDT − χ²'); ax.grid(alpha=.2)
        ax.set_xlabel('Energia fascio ricostruita [GeV]',fontsize=9)
    fig.suptitle(report['profile'].upper()+' — Null pseudo-POL: differenza della singola estrazione; barre = SD dei toy appaiati\n'+cohort_label+'\nDispersione condizionale, non sistematica del rivelatore.',fontsize=10)
    for suffix in ('.png','.pdf'): fig.savefig(output_dir/('closure-null-paired'+suffix),dpi=160)
    plt.close(fig)


def run_closure(data: Mapping[str,np.ndarray], output_dir: Path, *, n_toys=100,
                seed=20261125, polarization=.70, profile='uv', min_events=20, cohort='stage1'):
    started=time.monotonic(); output_dir=Path(output_dir); output_dir.mkdir(parents=True,exist_ok=True)
    energy=np.asarray(data['beam_energy'],float); n=len(energy)
    selected=(np.asarray(data['split'])==2)&np.asarray(data['stage1_pass'],bool)
    selection='split==2 and stage1_pass; no nominal reconstruction or mass cuts'
    if cohort not in ('stage1','common_nominal'):
        raise ValueError('cohort must be stage1 or common_nominal')
    if cohort=='common_nominal':
        for key in ('chi2_nominal_pass','bdt_nominal_pass'):
            if key not in data or np.shape(data[key])!=(n,):
                raise ValueError(f'common_nominal requires aligned {key}')
            selected &= np.asarray(data[key],bool)
        selection='split==2 and stage1_pass and chi2_nominal_pass and bdt_nominal_pass; common nominal reconstruction cuts; no additional pair mass-window cuts'
    origins=np.asarray(data['origin_id'])
    if selected.shape!=(n,) or origins.shape!=(n,): raise ValueError('event arrays must align')
    if len(np.unique(origins[selected]))!=np.count_nonzero(selected):
        raise ValueError('closure requires one observation per origin; group response replicas first')
    keys=('photons','proton','true_photons','true_proton','chi2_choice','bdt_choice')
    arrays={k:np.asarray(data[k if k in data else 'observed_'+k])[selected] for k in keys}
    if any(len(np.asarray(data[k if k in data else 'observed_'+k]))!=n for k in keys):
        raise ValueError('event arrays must align')
    energy=energy[selected]
    if not np.all(np.isfinite(energy)) or any(not np.all(np.isfinite(x)) for x in arrays.values()):
        raise ValueError('nonfinite closure inputs')
    projections={}
    for arm in ('chi2','bdt'):
        eta,pi0=assignment_vectors(arrays['photons'],arrays[arm+'_choice'])
        projections[arm]=project_all_pairs(arrays['proton'],eta,pi0)
    truth=arrays['true_photons']
    projections['truth']=project_all_pairs(arrays['true_proton'],truth[:,:2].sum(1),truth[:,2:].sum(1))
    edges=np.array(get_beam_profile(profile).energy_edges_gev)
    in_profile=(energy>=edges[0])&(energy<=edges[-1])
    masks=[('inclusivo',in_profile)]
    for j,(lo,hi) in enumerate(zip(edges[:-1],edges[1:])):
        masks.append((f'{lo:.3f}–{hi:.3f}',(energy>=lo)&((energy<=hi) if j==len(edges)-2 else (energy<hi))))
    report=dict(schema_version=1,profile=profile,cohort=cohort,selected=int(selected.sum()),profile_selected=int(in_profile.sum()),
                valid_match_selected=int(np.asarray(data.get('valid_match',np.zeros(n,bool)))[selected].sum()),
                polarization=polarization,equal_pseudo_flux=True,n_toys=n_toys,n_bootstrap=n_toys,seed=seed,
                selection=selection,
                limitations='Pseudo labels assigned after response. Estimator QA and truth-angle response, not detector-bias validation. Finite MC/counting only; no background, model or exposure systematic.',
                covariance_order=list(ARMS),rows=[],excluded_cells=[])
    rng=np.random.default_rng(seed)
    # One origin receives the same random draw in inclusive and energy views.
    all_uniforms=rng.random((n_toys,len(energy)))
    for label,mask in masks:
        count=int(mask.sum())
        if count<min_events:
            report['excluded_cells'].append(dict(energy_label=label,n=count,reason='below_min_events'))
            continue
        uniforms=all_uniforms[:,mask]
        bootstrap=rng.multinomial(count,np.full(count,1/count),size=n_toys)
        for pair in PAIRS:
            phis={arm:projections[arm][pair][1][mask] for arm in ARMS}
            for sigma in (0.,-.5,.5):
                row=paired_diagnostic(phis['truth'],phis,sigma=sigma,n_toys=n_toys,seed=seed,
                    polarization=polarization,uniforms=uniforms,bootstrap=bootstrap)
                row.update(pair=pair,energy_label=label)
                report['rows'].append(row)
    report['elapsed_seconds']=time.monotonic()-started
    (output_dir/'closure-summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    _plot(report,output_dir)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True); parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--toys',type=int,default=100); parser.add_argument('--seed',type=int,default=20261125)
    parser.add_argument('--profile',choices=('uv','vis'),default='uv')
    parser.add_argument('--cohort',choices=('stage1','common_nominal'),default='stage1')
    args=parser.parse_args()
    with np.load(args.input,allow_pickle=False) as data:
        report=run_closure(data,args.output,n_toys=args.toys,seed=args.seed,profile=args.profile,cohort=args.cohort)
    print(json.dumps({k:report[k] for k in ('selected','profile_selected','elapsed_seconds')}))


if __name__=='__main__': main()
