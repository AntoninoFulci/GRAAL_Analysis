"""An opt-in azimuth changes directions, never masses or estimator contracts."""
from dataclasses import replace

import numpy as np
import pytest

from observable_extraction import extraction as engine
from observable_extraction.core import kinematics
from observable_extraction.core.binning import PHI_EDGES_RAD
from observable_extraction.core.models import FluxExposure
from observable_extraction.tests.test_beam_asymmetry_cli import _synthetic_events


def options():
    events = _synthetic_events(phi_bins=24)
    # Deliberately violate transverse conservation, retaining finite masses.
    p = events.proton.copy()
    angle=.35
    rotation=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
    p[:, :2] = .4*(p[:, :2]@rotation.T)
    events = replace(events, proton=p)
    return dict(sample_name='raw_bdt', events=events,
                exposures={(811,17):FluxExposure(811,17,1.15,1.2,.9,.2,.6,.55)},
                estimator='both',retain_ratio_objects=True,energy_edges=np.array([1.1,1.2]))


def test_default_exact_and_candidate_keeps_all_masses():
    data=options()['events']; vectors=(data.proton,data.eta,data.pi0)
    default=kinematics.project_all_pairs(*vectors)
    explicit=kinematics.project_all_pairs(*vectors,azimuth_policy='pair_sum')
    candidate=kinematics.project_all_pairs(*vectors,azimuth_policy='complementary')
    for pair in default:
        np.testing.assert_array_equal(default[pair],explicit[pair])
        np.testing.assert_array_equal(default[pair][0],candidate[pair][0])
    np.testing.assert_array_equal(default['p_pi0'][1],candidate['p_pi0'][1])
    assert not np.allclose(default['eta_pi0'][1],candidate['eta_pi0'][1])
    for pair,spectator in (('eta_pi0',data.proton),('p_eta',data.pi0)):
        expected=(np.arctan2(spectator[:,1],spectator[:,0])+np.pi)%(2*np.pi)
        np.testing.assert_allclose(candidate[pair][1],expected,atol=1e-14)


def test_conservation_preserves_cosine_and_sine_second_harmonics():
    data=_synthetic_events(phi_bins=24)
    a=kinematics.project_all_pairs(data.proton,data.eta,data.pi0)
    b=kinematics.project_all_pairs(data.proton,data.eta,data.pi0,azimuth_policy='complementary')
    for pair in a:
        for harmonic in (np.cos,np.sin):
            np.testing.assert_allclose(harmonic(2*a[pair][1]),harmonic(2*b[pair][1]),atol=2e-14)


@pytest.mark.parametrize('policy',['unknown',None,[],1])
def test_unknown_policy_is_rejected(policy):
    assert hasattr(kinematics,'validate_azimuth_policy')
    with pytest.raises(ValueError,match='azimuth'):
        kinematics.validate_azimuth_policy(policy)


@pytest.mark.parametrize('field,value',[('proton',0.),('pi0',0.),('proton',np.nan)])
def test_undefined_candidate_direction_fails_without_dropping_rows(field,value):
    data=options()['events']; vectors={k:getattr(data,k).copy() for k in ('proton','eta','pi0')}
    vectors[field][0,:2]=value
    with pytest.raises(ValueError,match='transverse|finite'):
        kinematics.project_all_pairs(**vectors,azimuth_policy='complementary')


def test_undefined_retained_pair_direction_fails_for_candidate():
    data=options()['events'];p=data.proton.copy();p[0,:2]=-data.pi0[0,:2]
    with pytest.raises(ValueError,match='transverse'):
        kinematics.project_all_pairs(p,data.eta,data.pi0,azimuth_policy='complementary')


@pytest.mark.parametrize('policy',['pair_sum','complementary'])
def test_likelihood_only_skips_ratio_and_preserves_likelihood_results(monkeypatch,policy):
    opts={**options(),'azimuth_policy':policy}; expected=engine.extract_sample(**opts)
    calls=[]; real=engine.extract_ratio_grid
    def observed(**kw):
        calls.append(kw['pair']);return real(**kw)
    monkeypatch.setattr(engine,'extract_ratio_grid',observed)
    actual=engine.extract_sample(**{**opts,'estimator':'likelihood'},best_binning=True)
    assert actual.points==tuple(p for p in expected.points if p.estimator=='likelihood')
    assert calls==[], 'likelihood-only performed unused ratio fits'
    assert actual.ratio_objects==actual.binning_candidates==actual.candidate_ratio_objects==()


def test_complementary_serial_parallel_results_match():
    opts={**options(),'azimuth_policy':'complementary','retain_ratio_objects':False}
    serial=engine.extract_sample(**opts,workers=1)
    parallel=engine.extract_sample(**opts,workers=2)
    assert serial.points==parallel.points


@pytest.mark.parametrize('best',[False,True])
def test_both_estimators_receive_same_selected_phi(monkeypatch,best):
    opts=options();data=opts['events'];captured={'ratio':[],'likelihood':[]}
    for method in captured:
        name=f'extract_{method}_grid';real=getattr(engine,name)
        def observed(_method=method,_real=real,**kw):
            captured[_method].append((kw['pair'],kw['phi_rad'].copy()))
            return _real(**kw)
        monkeypatch.setattr(engine,name,observed)
    result=engine.extract_sample(**opts,azimuth_policy='complementary',best_binning=best)
    assert {p.estimator for p in result.points}=={'ratio','likelihood'}
    reference=kinematics.project_all_pairs(data.proton,data.eta,data.pi0,azimuth_policy='complementary')
    for calls in captured.values():
        assert calls
        for pair,phi in calls:np.testing.assert_array_equal(phi,reference[pair][1])


def test_internal_reextractions_propagate_candidate(monkeypatch):
    from observable_extraction import extraction_systematics as syst, extraction_background as bkg
    from observable_extraction import candle_comparison as candle, comparison
    opts=options();data=opts['events'];exp=opts['exposures'];edges=opts['energy_edges']
    # One populated run per stratum guarantees every bootstrap remains estimable.
    run=data.run_number.copy();run[::2]=812;data=replace(data,run_number=run)
    exp={**exp,(812,17):replace(exp[(811,17)],run_number=812)}
    opts={**opts,'events':data,'exposures':exp,'azimuth_policy':'complementary'}
    points=engine.extract_sample(**opts).points
    recorded=[]
    def observed(**kw):
        recorded.append(kw.get('azimuth_policy'));return engine.extract_sample(**kw)
    for module in (syst,bkg,candle,comparison):monkeypatch.setattr(module,'extract_sample',observed)
    syst._bootstrap_covariance_for_points(points=points,events=data,exposures=exp,
        sample_name='raw_bdt',estimator='ratio',replicas=2,seed=4,energy_edges=edges,azimuth_policy='complementary')
    syst._paired_bootstrap_diagnostics(points=points,samples={'raw_bdt':data},exposures=exp,
        run_strata={811:'a',812:'b'},point_keys=tuple(map(str,range(len(points)))),nominal_sample='raw_bdt',
        estimator='both',replicas=2,seed=4,energy_edges=edges,phi_edges=PHI_EDGES_RAD,azimuth_policy='complementary')
    shift,_,_=syst._photon_multiplicity_component(points=points,events=data,exposures=exp,
        sample_name='raw_bdt',estimator='both',fractions={},background_by_bin={},energy_edges=edges,azimuth_policy='complementary')
    np.testing.assert_allclose(shift,0.,atol=1e-14)
    windows=bkg.SIDEBAND_WINDOWS
    hard=replace(data,eta_mass_gev=np.full(len(data),windows.eta_center+2.5*windows.eta_half_width),
                 pi0_mass_gev=np.full(len(data),windows.pi0_center+2.5*windows.pi0_half_width),
                 missing_mass_gev=np.full(len(data),windows.missing_center+2.5*windows.missing_half_width))
    assert bkg._background_asymmetries(hard,exp,'both',edges,azimuth_policy='complementary')
    samples={name:data for name in candle.SAMPLE_NAMES}
    fits={name:engine.extract_sample(**{**opts,'sample_name':name}).points for name in samples}
    report,_=candle.compare_candle_samples(samples,fits,exp,edges,PHI_EDGES_RAD,estimator='both',
        replicas=2,run_strata={811:'a',812:'b'},azimuth_policy='complementary')
    assert report['azimuth_policy']=='complementary'
    report,_=comparison.compare_samples({'a':data,'b':data},exp,{811:'a',812:'b'},edges,
        replicas=2,seed=4,azimuth_policy='complementary')
    assert report['azimuth_policy']=='complementary'
    assert recorded and set(recorded)=={'complementary'}
