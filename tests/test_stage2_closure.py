"""Physics-contract tests for the isolated pairing closure diagnostic."""
import numpy as np
import pytest
from scripts.stage2_closure import assignment_vectors, expected_sigma, paired_diagnostic, run_closure


def test_expected_likelihood_recovers_truth_injection_and_sign():
    phi = np.linspace(0, 2*np.pi, 300, endpoint=False)
    for sigma in (-0.5, 0., 0.5):
        q = (1 + 0.7*sigma*np.cos(2*phi))/2
        assert expected_sigma(phi, q, polarization=.7)[0] == pytest.approx(sigma, abs=1e-9)
        assert expected_sigma(phi+np.pi/2, q, polarization=.7)[0] == pytest.approx(-sigma, abs=1e-9)


def test_identity_has_exact_paired_zero_despite_counting_noise():
    phi=np.linspace(0,2*np.pi,80,endpoint=False)
    result=paired_diagnostic(phi, {'truth':phi,'chi2':phi,'bdt':phi},
                             sigma=.5, n_toys=20, seed=1)
    assert result['delta_single'] == 0
    assert result['delta_toy_sd'] == 0
    assert result['delta_mc_low'] == result['delta_mc_high'] == 0
    assert result['arms']['chi2']['toy_sd'] > 0


def test_total_neutral_vector_invariant_under_assignment():
    rng=np.random.default_rng(1)
    photons=rng.normal(size=(6,4,4)); photons[:,:,3]=5
    eta,pion=assignment_vectors(photons,np.arange(6))
    np.testing.assert_allclose(eta+pion,photons.sum(axis=1))


def test_empty_closure_is_reported_without_fabricated_zero_points(tmp_path):
    n=2
    photons=np.zeros((n,4,4)); photons[:,:,3]=1
    data=dict(origin_id=np.arange(n),split=np.zeros(n),beam_energy=np.full(n,1.3),
              photons=photons,proton=np.tile([0,0,0,1],(n,1)),true_photons=photons,
              true_proton=np.tile([0,0,0,1],(n,1)),chi2_choice=np.zeros(n,int),
              bdt_choice=np.ones(n,int),stage1_pass=np.ones(n,bool),valid_match=np.ones(n,bool))
    report=run_closure(data,tmp_path,n_toys=3)
    assert report['selected']==0 and report['rows']==[]
    assert (tmp_path/'closure-summary.json').exists()


def test_score_solver_matches_production_for_uneven_phi_and_boundary():
    from observable_extraction.core.conditional_likelihood import fit_conditional_sigma
    from observable_extraction.core.models import FluxExposure
    rng=np.random.default_rng(3)
    phi=rng.normal(.2,.5,100)
    exposure={(1,1):FluxExposure(1,1,1.3,1,1,0,.7,.7)}
    for states in (rng.integers(1,3,100),np.ones(100,int)):
        expected=fit_conditional_sigma(phi,states,np.ones(100,int),np.ones(100,int),exposure)
        assert expected_sigma(phi,states==1)[0] == pytest.approx(expected.sigma,abs=1e-6)


def test_report_excludes_training_and_keeps_ambiguous_truth_events(tmp_path):
    rng=np.random.default_rng(32); n=28
    photons=rng.normal(0,.15,(n,4,4)); photons[:,:,3]=.3
    proton=np.tile([0,0,.1,1.],(n,1))
    data=dict(origin_id=np.arange(n),split=np.r_[np.zeros(4),np.full(24,2)],
              beam_energy=np.full(n,1.25),photons=photons,proton=proton,
              true_photons=photons,true_proton=proton,chi2_choice=np.zeros(n,int),
              bdt_choice=np.ones(n,int),stage1_pass=np.ones(n,bool),valid_match=np.zeros(n,bool))
    report=run_closure(data,tmp_path,n_toys=3)
    assert report['selected']==24 and report['valid_match_selected']==0
    assert len(report['rows'])==18
    neutral=[r for r in report['rows'] if r['pair']=='eta_pi0']
    assert all(abs(r['delta_single'])<1e-12 for r in neutral)
    assert all(r['delta_toy_sd']<1e-12 for r in neutral)
    assert (tmp_path/'closure-null.png').exists()
    assert (tmp_path/'closure-response.png').exists()


def test_common_nominal_requires_both_arm_cuts_on_identical_events(tmp_path):
    rng=np.random.default_rng(7); n=6
    photons=rng.normal(0,.1,(n,4,4)); photons[:,:,3]=.4
    proton=np.tile([0,0,.1,1.],(n,1))
    data=dict(origin_id=np.arange(n),split=np.array([0,2,2,2,2,2]),
              beam_energy=np.full(n,1.25),photons=photons,proton=proton,
              true_photons=photons,true_proton=proton,chi2_choice=np.zeros(n,int),
              bdt_choice=np.zeros(n,int),stage1_pass=np.array([1,1,1,1,1,0],bool),
              valid_match=np.ones(n,bool),chi2_nominal_pass=np.array([1,1,0,1,1,1],bool),
              bdt_nominal_pass=np.array([1,1,1,0,1,1],bool))
    result=run_closure(data,tmp_path,n_toys=3,min_events=2,cohort='common_nominal')
    assert result['selected']==2
    assert result['cohort']=='common_nominal'
    assert 'chi2_nominal_pass' in result['selection'] and 'bdt_nominal_pass' in result['selection']
    assert all(row['n']==2 for row in result['rows'])
    assert all(row['delta_single']==0 for row in result['rows'])
    del data['bdt_nominal_pass']
    with pytest.raises(ValueError,match='bdt_nominal_pass'):
        run_closure(data,tmp_path,n_toys=3,cohort='common_nominal')
