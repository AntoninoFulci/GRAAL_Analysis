"""Identity/reference qualification; every fixture is synthetic, never a PID label."""
from dataclasses import FrozenInstanceError
import importlib.util
from pathlib import Path
import sys

import pytest

REPO = Path(__file__).resolve().parents[1]


def local_module(name, path):
    # Missing task interfaces must fail assertions, not collection/import errors.
    assert path.exists(), f'Task 1 module is not implemented: {path.name}'
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def q():
    return local_module('pid_qualification_test_runtime', REPO / '01_pre_analysis/pid_label_qualification.py')


@pytest.fixture
def source(q):
    return q.InputIdentity('a' * 64, '/synthetic/run1321.root', (), 1321, 'training', 123,
                           'synthetic fixture')


def event():
    """Complete identity/angle schema; no charged E/dE/dx/TOF fields needed."""
    return dict(Idrun=1321, Idevt=7, Nass_3=2, Nparf=2, Itipo_track=[13, 14],
                Iass_3=[[1, 1, 0], [3, 2, 1]], I_bar_track=[9, 12],
                Thet_centr_track=[45., 55.], Phi_centr_track=[10., 20.],
                Nbclus=2, Mclus=[1, 1], Tetclus=[45., 55.], Phiclus=[10., 20.],
                Nbclus_sp=1, Mclus_sp=[1], Tetclus_sp=[55.], Phiclus_sp=[20.],
                Nbar=2, Ibar=[9, 12], Nb_traces_cyl=1, Teta_trace_cyl=[55.], Phi_trace_cyl=[20.],
                N_traf=2, Index_trf=[1, 2], Iass_trf=[6, 7], Ind_traf=[[1, 1, 0], [2, 0, 1]],
                Theta_trf=[10., 12.], Phi_trf=[30., 40.],
                Nppln2=2, X_pc=[1., 2.], Y_pc=[1., 2.],
                M_wal=1, Wal_par=[[0.] * 8], Nshow=1, Tetshow=[10.], Phishow=[20.])


def issues(audits):
    return {issue for audit in audits for issue in audit.issues}


def test_identity_original_slots_and_direction_sources(q, source):
    audits = q.audit_event(event(), source, 123)
    assert [(a.key.detector, a.key.original_slot, a.direction_source) for a in audits] == [
        ('central', 0, 'bgo'), ('central', 1, 'chamber'),
        ('forward', 0, 'forward'), ('forward', 1, 'forward')]
    assert audits[0].key.event == q.EventKey('a' * 64, 1321, 123, 7)
    assert audits[0].physical_barrel_id == 9  # Barrel row 1 is physical bar 9.
    assert audits[1].raw_refs['bgo'] == 3  # Combined normal/SP domain.
    assert not issues(audits)
    assert {a.physical_uniqueness for a in audits} == {'unproven'}
    with pytest.raises(FrozenInstanceError):
        source.run = 1324
    with pytest.raises(TypeError):
        audits[0].raw_refs['bgo'] = 99


@pytest.mark.parametrize('count,capacity', [('Nass_3', 291), ('Nparf', 90), ('Nbclus', 30),
    ('Nbclus_sp', 30), ('Nbar', 32), ('Nb_traces_cyl', 5), ('N_traf', 90),
    ('Nppln2', 20), ('M_wal', 24), ('Nshow', 16)])
@pytest.mark.parametrize('bad', [-1, 'over', 1.5])
def test_reference_invalid_cardinality_quarantined(q, source, count, capacity, bad):
    row = event(); row[count] = capacity + 1 if bad == 'over' else bad
    audits = q.audit_event(row, source, 0)
    assert f'invalid_count:{count}' in issues(audits)
    assert all(not a.technical_valid for a in audits)


@pytest.mark.parametrize('branch', ['Itipo_track', 'Iass_3', 'I_bar_track', 'Thet_centr_track',
    'Phi_centr_track', 'Mclus', 'Tetclus', 'Phiclus', 'Mclus_sp', 'Tetclus_sp', 'Phiclus_sp',
    'Ibar', 'Teta_trace_cyl', 'Phi_trace_cyl', 'Index_trf', 'Iass_trf', 'Ind_traf',
    'Theta_trf', 'Phi_trf', 'X_pc', 'Y_pc', 'Wal_par', 'Tetshow', 'Phishow'])
def test_reference_each_component_shape_checked_before_lookup(q, source, branch):
    row = event(); row[branch] = []
    assert f'invalid_shape:{branch}' in issues(q.audit_event(row, source, 0))


@pytest.mark.parametrize('branch,width', [('Iass_3', 3), ('Ind_traf', 3), ('Wal_par', 8)])
def test_reference_nested_shape_checked(q, source, branch, width):
    row = event(); row[branch][0] = [1] * (width - 1)
    assert f'invalid_shape:{branch}' in issues(q.audit_event(row, source, 0))


@pytest.mark.parametrize('domain,index,ref', [('bgo', 0, -1), ('bgo', 0, 4),
    ('barrel', 1, -1), ('barrel', 1, 3), ('cylinder', 2, -1), ('cylinder', 2, 2)])
def test_reference_central_lower_and_upper_bound(q, source, domain, index, ref):
    row = event(); row['Iass_3'][0][index] = ref
    assert f'out_of_domain:{domain}' in q.audit_event(row, source, 0)[0].issues


@pytest.mark.parametrize('component,index,count', [('pc', 0, 2), ('ow', 1, 1), ('rw', 2, 1)])
@pytest.mark.parametrize('bad', [-1, 'over'])
def test_reference_forward_component_lower_and_upper_bound(q, source, component, index, count, bad):
    row = event(); row['Ind_traf'][0][index] = count + 1 if bad == 'over' else bad
    assert f'out_of_domain:{component}' in q.audit_event(row, source, 0)[2].issues


@pytest.mark.parametrize('ref', [-1, 0, 3])
def test_reference_forward_zero_is_quarantined(q, source, ref):
    row = event(); row['Index_trf'][0] = ref
    audit = q.audit_event(row, source, 0)[2]
    assert ('legacy_zero_index_quarantined' if ref == 0 else 'out_of_domain:association') in audit.issues
    assert not audit.technical_valid


def test_reference_zero_absent_valid_and_type13_no_cylinder_cut(q, source):
    row = event(); row.update(Nass_3=1, Itipo_track=[11], Iass_3=[[1, 0, 0]], I_bar_track=[0],
                              Thet_centr_track=[45.], Phi_centr_track=[10.])
    assert q.audit_event(row, source, 0)[0].technical_valid
    assert q.audit_event(event(), source, 0)[0].technical_valid


@pytest.mark.parametrize('physical', [0, 33])
def test_reference_physical_barrel_bounds(q, source, physical):
    row = event(); row['Ibar'][0] = physical
    assert 'out_of_domain:physical_barrel_id' in q.audit_event(row, source, 0)[0].issues


def test_reference_barrel_id_mismatch(q, source):
    row = event(); row['I_bar_track'][0] = 1
    assert 'barrel_id_mismatch' in q.audit_event(row, source, 0)[0].issues


@pytest.mark.parametrize('missing', ['Ind_traf', 'Mclus_sp', 'Nbclus_sp', 'Ibar'])
def test_reference_missing_schema_explicitly_unaudited(q, source, missing):
    row = event(); del row[missing]
    audits = q.audit_event(row, source, 0)
    assert f'unaudited:{missing}' in issues(audits)
    assert not any(a.technical_valid for a in audits)


def test_reference_reuse_physical_bar_and_forward_components_separate(q, source):
    row = event(); row['Ibar'] = [9, 9]; row['I_bar_track'] = [9, 9]
    row['Iass_3'][1][0] = 1; row['Ind_traf'] = [[1, 1, 1], [1, 1, 1]]
    audits = q.audit_event(row, source, 0)
    assert {'shared_reference:bgo', 'shared_physical_barrel_id'} <= set(audits[0].issues)
    assert 'shared_reference:barrel' not in audits[0].issues
    assert {'shared_reference:pc', 'shared_reference:ow', 'shared_reference:rw'} <= set(audits[2].issues)
    assert all(a.physical_uniqueness == 'unproven' for a in audits)


@pytest.mark.parametrize('theta,phi,reason', [(float('nan'), 10., 'nonfinite_direction'),
    (20., float('inf'), 'nonfinite_direction'), (-1., 20., 'out_of_domain:theta'),
    (181., 20., 'out_of_domain:theta')])
def test_reference_undefined_directions_retain_reason(q, source, theta, phi, reason):
    row = event(); row['Thet_centr_track'][0] = theta; row['Phi_centr_track'][0] = phi
    assert reason in q.audit_event(row, source, 0)[0].issues


def test_reference_type_direction_mismatch(q, source):
    row = event(); row['Iass_3'][1][2] = 0
    assert 'type_direction_mismatch' in q.audit_event(row, source, 0)[1].issues


def test_identity_event_keys_distinct_from_potential_reused_event_numbers(q, source):
    ledger = q.EventIdentityAudit()
    first = q.EventKey(source.sha256, 1321, 0, 8)
    second = q.EventKey(source.sha256, 1321, 1, 8)
    ledger.add(first); ledger.add(second)
    assert ledger.report()['potential_event_number_reuse'] == 1
    assert not ledger.report()['labels_permitted']
    with pytest.raises(ValueError, match='duplicate event key'):
        ledger.add(first)


def test_reference_angular_proximity_does_not_merge_or_certify(q, source):
    row = event(); row['Thet_centr_track'][1] = 45.; row['Phi_centr_track'][1] = 10.
    audits = q.audit_event(row, source, 0)
    assert len(audits) == 4
    proximity = q.angular_proximity(row, audits)
    assert proximity[0]['separation_deg'] == pytest.approx(0.)
    assert 'shared_reference:barrel' not in issues(audits)


def test_reference_empty_malformed_event_stays_in_cutflow(q, source):
    row = event(); row['Nass_3'] = 0; row['Nparf'] = 0
    row['Itipo_track'] = []; row['Iass_3'] = []; row['I_bar_track'] = []
    row['Thet_centr_track'] = []; row['Phi_centr_track'] = []
    row['Index_trf'] = []; row['Theta_trf'] = []; row['Phi_trf'] = []
    del row['Ind_traf']
    assert q.audit_event(row, source, 0) == []
    assert 'unaudited:Ind_traf' in q.event_issues(row, source, 0)


@pytest.mark.parametrize('field,bad', [('Mclus', ['unsupported', 'schema']),
                                      ('Iass_trf', [6.5, 7.5])])
def test_reference_unsupported_component_schema_not_all_valid(q, source, field, bad):
    row = event(); row[field] = bad
    assert f'unsupported_schema:{field}' in issues(q.audit_event(row, source, 0))


def test_identity_alias_input_list_cannot_mutate_frozen_identity(q):
    aliases = ['/synthetic/copy.root']
    source = q.InputIdentity('a' * 64, '/synthetic/a.root', aliases, 1321, 'training', 3, 'fixture')
    aliases.append('/synthetic/later.root')
    assert source.aliases == ('/synthetic/copy.root',)


# Task 2 analytical controls. Expectations use independently boosted vectors.
import copy
import itertools
import math
import numpy as np


@pytest.fixture
def kin(q):
    for name in ('unit', 'mass2', 'solve_three', 'build_controls', 'signal_inventory'):
        assert hasattr(q, name), f'Task 2 missing public function {name}'
    return q


def control_event(charged=3, photons=2):
    row = dict(Idrun=1321, Idevt=17, Ncstrip=1, Eg_tag_strip=[1.],
        Nass_3=charged+photons, Nparf=0, Itipo_track=[13]*charged+[11]*photons,
        Iass_3=[[i+1, i+1, 0] for i in range(charged)] +
               [[charged+i+1, 0, 0] for i in range(photons)],
        I_bar_track=list(range(1, charged+1))+[0]*photons,
        Thet_centr_track=[45.]*charged+[60.]*photons,
        Phi_centr_track=[i*120. for i in range(charged)]+[i*90. for i in range(photons)],
        Eclusc_track=[0.]*charged+[.2]*photons,
        Nbclus=charged+photons, Mclus=[1]*(charged+photons),
        Tetclus=[45.]*(charged+photons), Phiclus=[0.]*(charged+photons),
        Nbclus_sp=0, Mclus_sp=[], Tetclus_sp=[], Phiclus_sp=[],
        Nbar=charged, Ibar=list(range(1, charged+1)),
        Nb_traces_cyl=0, Teta_trace_cyl=[], Phi_trace_cyl=[],
        N_traf=0, Index_trf=[], Iass_trf=[], Ind_traf=[], Theta_trf=[], Phi_trf=[],
        Nppln2=0, X_pc=[], Y_pc=[], M_wal=0, Wal_par=[], Nshow=0, Tetshow=[], Phishow=[])
    return row


def triangle():
    cm = np.array([[.30, 0., 0.], [-.10, .25, 0.], [-.20, -.25, 0.]])
    energies = np.sqrt(np.sum(cm**2, axis=1)+np.array([.9382720813, .13957039, .13957039])**2)
    w = sum(energies)
    eg = (w*w-.9382720813**2)/(2*.9382720813)
    beta, gamma = eg/(eg+.9382720813), (eg+.9382720813)/w
    lab = cm.copy(); lab[:, 2] = gamma*beta*energies
    return eg, lab, gamma*energies


def set_angles(row, vectors, offset=0):
    for i, v in enumerate(vectors, offset):
        direction = v / np.linalg.norm(v)
        row['Thet_centr_track'][i] = math.degrees(math.acos(direction[2]))
        row['Phi_centr_track'][i] = math.degrees(math.atan2(direction[1], direction[0])) % 360


def test_kinematic_three_body_conservation_all_six_permutations(kin):
    eg, lab, energy = triangle()
    np.testing.assert_allclose(lab.sum(axis=0), [0., 0., eg], atol=1e-12, rtol=0)
    assert abs(sum(energy)-eg-.9382720813) < 1e-12
    magnitudes = np.linalg.norm(lab, axis=1)
    for perm in itertools.permutations(range(3)):
        result = kin.solve_three((lab/magnitudes[:, None])[list(perm)], eg)
        assert result.status == 'ok'
        np.testing.assert_allclose(result.momenta, magnitudes[list(perm)], atol=1e-12, rtol=0)
        assert abs(result.residuals[perm.index(0)]) < 1e-12
        assert result.ranking[0] == (perm.index(0),)
        for index, original in enumerate(perm):
            masses = np.full(3, .13957039); masses[index] = .9382720813
            expected = sum(np.hypot(magnitudes[list(perm)], masses))-eg-.9382720813
            assert result.residuals[index] == pytest.approx(expected, abs=1e-12)
    row = control_event()
    set_angles(row, lab)
    for theta, phi, v in zip(row['Thet_centr_track'], row['Phi_centr_track'], lab):
        np.testing.assert_allclose(kin.unit(theta, phi), v/np.linalg.norm(v), atol=1e-12, rtol=0)


def test_kinematic_gamma_gamma_boost_conservation_and_tangent_residuals(kin, source):
    mp, meson, eg = .9382720813, .134977, 1.
    s = mp*mp+2*mp*eg; w = math.sqrt(s)
    p = math.sqrt((s-(mp+meson)**2)*(s-(mp-meson)**2))/(2*w)
    em, ep = math.hypot(p, meson), math.hypot(p, mp)
    beta, gamma = eg/(eg+mp), (eg+mp)/w
    photons = [np.array([gamma*em/2, p/2, sign*meson/2, gamma*beta*em/2]) for sign in (-1, 1)]
    proton = np.array([gamma*ep, -p, 0., gamma*beta*ep])
    row = control_event(1, 2)
    set_angles(row, [proton[1:], *(v[1:] for v in photons)])
    row['Eclusc_track'][1:] = [v[0] for v in photons]
    controls = kin.build_controls(row, kin.audit_event(row, source, 0))
    result, = [h for h in controls if h.channel == 'gamma_gamma']
    np.testing.assert_allclose(result.four_vectors['missing'], proton, atol=1e-12, rtol=0)
    assert abs(result.residuals['missing_mass2_minus_proton2_gev2']) < 1e-12
    assert result.residuals['pair_mass_gev'] == pytest.approx(meson, abs=1e-12)
    np.testing.assert_allclose(result.residuals['direction_tangent_rad'], [0., 0.], atol=1e-12, rtol=0)
    assert result.residuals['named_mass_residuals_gev']['pi0'] == pytest.approx(0., abs=1e-12)
    assert result.residuals['named_mass_residuals_gev']['eta'] == pytest.approx(meson-.547862)


def test_kinematic_negative_mass2_and_negative_momenta_retained(kin):
    assert kin.mass2(np.array([1., 2., 0., 0.])) == -3.
    result = kin.solve_three(np.diag([1., 1., -1.]), 1.)
    assert result.momenta == (0., 0., -1.)
    assert result.status == 'nonpositive_momenta'
    assert len(result.residuals) == 3


def test_kinematic_singular_and_nearly_singular_retain_failure(kin):
    for directions in (np.zeros((3, 3)), [[1.,0.,0.], [0.,1.,0.], [1/math.sqrt(2),1/math.sqrt(2),1e-10]]):
        result = kin.solve_three(np.array(directions), 1.)
        assert result.status in ('invalid_directions', 'ill_conditioned')
        assert result.momenta is None and result.residuals is None
    result = kin.solve_three(np.array([[1.,0.,0.]]*3), 1.)
    assert result.status == 'ill_conditioned'
    assert result.condition is None or result.condition >= 1e6


def test_kinematic_equal_momentum_hypotheses_retain_tie(kin):
    result = kin.solve_three(np.array([kin.unit(45., phi) for phi in (0.,120.,240.)]), 1.)
    assert result.ranking == ((0, 1, 2),)
    assert result.gap == 0.
    assert max(result.residuals)-min(result.residuals) < 1e-12


def test_all_pairs_and_assignments_retained(kin, source):
    row = control_event(4, 4)
    row['Phi_centr_track'][3] = 40.
    controls = kin.build_controls(row, kin.audit_event(row, source, 0))
    gamma = [h for h in controls if h.channel == 'gamma_gamma']
    triples = [h for h in controls if h.channel == 'three_charged']
    assert len(gamma) == 6*4 and len(triples) == 4
    assert len({h.photon_keys for h in gamma}) == 6
    assert all(len(h.alternatives['three_direction'].residuals) == 3 for h in triples)
    assert all(len(h.alternatives['mass_assignments']) == 3 for h in triples)
    assert all(h.alternatives['extra_photon_multiplicity'] == 4 for h in triples)
    assert gamma[0].alternatives['candidate_audits'][0].direction_source == 'bgo'


@pytest.mark.parametrize('value', [0., 12345., -99., float('nan')])
def test_kinematic_target_signals_independent_and_inventory_afterward(kin, source, value):
    row = control_event()
    audits = kin.audit_event(row, source, 0)
    expected = kin.build_controls(row, audits)
    changed = copy.deepcopy(row)
    changed['Eclusc_track'][:3] = [value]*3
    for field in ('Dedx_track', 'T_bar_track'):
        changed[field] = [value]*5
    assert kin.build_controls(changed, audits) == expected
    inventory = kin.signal_inventory(changed, audits)
    assert inventory[0]['signals']['energy']['status'] == ('nonfinite' if math.isnan(value) else 'measured')
    assert inventory[0]['signals']['energy']['zero'] == (value == 0)


@pytest.mark.parametrize('change,reason', [({'Ncstrip': 0, 'Eg_tag_strip': []}, 'tagger_not_exactly_one'),
    ({'Ncstrip': 2, 'Eg_tag_strip': [1., 2.]}, 'tagger_not_exactly_one'),
    ({'Eg_tag_strip': [float('nan')]}, 'invalid_beam'),
    ({'Eg_tag_strip': [-1.]}, 'invalid_beam'),
    ({'Eg_tag_strip': []}, 'invalid_tagger_schema')])
def test_kinematic_invalid_taggers_accounted(kin, source, change, reason):
    row = control_event(); row.update(change)
    controls = kin.build_controls(row, kin.audit_event(row, source, 0))
    assert len(controls) == 1 and controls[0].channel == 'event_failure'
    assert reason in controls[0].issues


def test_kinematic_bad_candidate_keeps_all_hypotheses_and_reasons(kin, source):
    row = control_event(); row['Thet_centr_track'][0] = float('nan')
    row['Iass_3'][1][0] = 99
    controls = kin.build_controls(row, kin.audit_event(row, source, 0))
    assert len([h for h in controls if h.channel == 'gamma_gamma']) == 3
    bad = [h for h in controls if 'nonfinite_direction' in h.issues]
    assert bad and all(h.residuals['direction_tangent_rad'] is None for h in bad if h.channel == 'gamma_gamma')
    assert any('out_of_domain:bgo' in h.issues for h in controls)


def test_kinematic_zero_missing_momentum_and_antipodal_explicit(kin, source):
    row = control_event(1, 2)
    row['Eclusc_track'][1:] = [.5, .5]
    row['Thet_centr_track'][1:] = [0., 0.]
    result, = kin.build_controls(row, kin.audit_event(row, source, 0))
    assert 'zero_missing_momentum' in result.issues
    assert result.residuals['direction_tangent_rad'] is None
    row['Eclusc_track'][1:] = [.2, .2]
    row['Thet_centr_track'][0] = 180.
    result, = kin.build_controls(row, kin.audit_event(row, source, 0))
    assert 'antipodal_direction' in result.issues
    assert result.residuals['direction_tangent_rad'] is None


def add_neutron(row, tof=None):
    row.update(Nparf=1, N_traf=1, Index_trf=[1], Iass_trf=[1], Ind_traf=[[0,0,1]],
               Theta_trf=[20.], Phi_trf=[30.], Nshow=1, Tetshow=[20.], Phishow=[30.])
    if tof is not None:
        row['Tof_trf'] = [tof]


@pytest.mark.parametrize('tof,reason', [(None,'missing_neutral_timing'), (0.,'invalid_neutral_timing'),
    (float('nan'),'invalid_neutral_timing'), (11.99,'invalid_neutral_timing')])
def test_kinematic_absent_invalid_neutral_timing_retained(kin, source, tof, reason):
    row = control_event(1, 0); add_neutron(row, tof)
    result, = kin.build_controls(row, kin.audit_event(row, source, 0))
    assert result.channel == 'neutron_pion' and reason in result.issues
    assert 'neutron_path_and_nature_unqualified' in result.issues
    assert result.four_vectors['neutron'] is None


def test_kinematic_neutron_historical_formula_and_target_tof_independence(kin, source):
    row = control_event(1, 0); add_neutron(row, 15.)
    audits = kin.audit_event(row, source, 0)
    result, = kin.build_controls(row, audits)
    beta = 335./(15.*29.9792458)
    energy = .939485/math.sqrt(1-beta*beta)
    assert result.four_vectors['neutron'][0] == pytest.approx(energy, abs=1e-12)
    assert result.residuals['missing_mass2_minus_pion2_gev2'] == pytest.approx(
        (1.+.9382720813-energy)**2 - np.dot(np.array([0,0,1.])-np.array(result.four_vectors['neutron'][1:]),
        np.array([0,0,1.])-np.array(result.four_vectors['neutron'][1:])) - .13957039**2, abs=1e-12)
    row['T_bar_track'] = [float('nan')]; row['Dedx_track']=[0.]; row['Eclusc_track']=[999.]
    assert kin.build_controls(row, audits) == [result]


@pytest.mark.parametrize('value', [0., 123., float('nan')])
def test_kinematic_forward_target_signal_independence(kin, source, value):
    row = event(); row.update(Ncstrip=1, Eg_tag_strip=[1.])
    audits = kin.audit_event(row, source, 0)
    expected = kin.build_controls(row, audits)
    row.update(Tof_trf=[value, value], De_trf=[value, value])
    assert kin.build_controls(row, audits) == expected
    assert any(a.key.detector == 'forward' for h in expected for a in h.alternatives['candidate_audits'])


def test_kinematic_optional_short_signal_array_is_explicit(kin, source):
    row = control_event(); row['Dedx_track'] = [0.]
    inventory = kin.signal_inventory(row, kin.audit_event(row, source, 0))
    assert all(item['signals']['dedx']['status'] == 'invalid_shape' for item in inventory)


def test_kinematic_replay_inputs_reproduce_solver_and_exclude_target_signals(kin, source):
    assert hasattr(kin,'kinematic_inputs'), 'raw kinematic replay inputs missing'
    row = control_event()
    eg,lab,energy = triangle(); row['Eg_tag_strip']=[eg]
    set_angles(row,lab)
    audits=kin.audit_event(row,source,0)
    inputs=kin.kinematic_inputs(row,audits)
    charged=[obj for obj in inputs['objects'] if obj['topology']['central_type'] in (13,14)]
    directions=[obj['direction'] for obj in charged]
    result=kin.solve_three(np.array(directions),inputs['beam']['taggers_gev'][0]['value'])
    expected=kin.build_controls(row,audits)
    triple,=[h for h in expected if h.channel=='three_charged']
    assert result == triple.alternatives['three_direction']
    assert charged[0]['theta_deg']['value'] == row['Thet_centr_track'][0]
    assert charged[0]['direction_source']=='bgo'
    photons=[obj for obj in inputs['objects'] if obj['topology']['central_type']==11]
    assert photons[0]['neutral_energy_gev']['value']==.2
    for field in ('Dedx_track','T_bar_track'):
        row[field]=[float('nan')]*5
    row['Eclusc_track'][:3]=[float('nan'),123.,0.]
    assert kin.kinematic_inputs(row,audits)==inputs


def test_kinematic_replay_preserves_invalid_angles_tagger_alternatives_and_neutron_timing(kin,source):
    assert hasattr(kin,'kinematic_inputs'), 'raw kinematic replay inputs missing'
    row=control_event(1,0); add_neutron(row,15.)
    row.update(Ncstrip=2,Eg_tag_strip=[1.,2.],Phi_centr_track=[float('nan')])
    inputs=kin.kinematic_inputs(row,kin.audit_event(row,source,0))
    assert [entry['value'] for entry in inputs['beam']['taggers_gev']]==[1.,2.]
    assert inputs['beam']['issues']==('tagger_not_exactly_one',)
    assert inputs['objects'][0]['phi_deg']==dict(value=None,status='nonfinite')
    assert inputs['objects'][0]['direction'] is None
    assert inputs['objects'][1]['neutron_tof_ns']['value']==15.
    assert inputs['objects'][1]['topology']['forward_association']==1


def test_kinematic_zero_forward_association_preserves_current_charged_topology(kin,source):
    row=event(); row.update(Ncstrip=1,Eg_tag_strip=[1.],Iass_trf=[0,7])
    controls=kin.build_controls(row,kin.audit_event(row,source,0))
    triples=[h for h in controls if h.channel=='three_charged']
    assert len(triples)==4
    assert any(a.direction_source=='chamber' for h in triples for a in h.alternatives['candidate_audits'])


def test_kinematic_gamma_control_preserves_negative_missing_mass_squared(kin,source):
    row=control_event(1,2)
    row['Eclusc_track'][1:]=[1.,1.]
    row['Thet_centr_track'][1:]=[90.,90.]
    row['Phi_centr_track'][1:]=[0.,180.]
    result,=kin.build_controls(row,kin.audit_event(row,source,0))
    expected=(1.+.9382720813-2.)**2-1.-.9382720813**2
    assert expected<0
    assert result.residuals['missing_mass2_minus_proton2_gev2']==pytest.approx(expected,abs=1e-12)
    assert 'nonphysical_prediction' in result.issues


def test_kinematic_shared_references_keep_numerical_alternatives_and_ambiguity(kin,source):
    row=control_event(3,0)
    row['Iass_3'][1][0]=1
    audits=kin.audit_event(row,source,0)
    assert 'shared_reference:bgo' in audits[0].issues
    result,=kin.build_controls(row,audits)
    assert result.alternatives['three_direction'].status=='ok'
    assert len(result.alternatives['three_direction'].residuals)==3
    assert 'shared_reference:bgo' in result.issues
    assert all(a.physical_uniqueness=='unproven' for a in result.alternatives['candidate_audits'])
    assert all(obj['direction'] is not None for obj in kin.kinematic_inputs(row,audits)['objects'])


@pytest.mark.parametrize('theta,phi,undefined_component', [(0., 0., 1), (90., 90., 0)])
def test_kinematic_undefined_tangent_projection_retains_hypothesis_and_inputs(
        kin, source, theta, phi, undefined_component):
    # Q spatial momentum is (-.2,0,0). The tangent basis is (lab-z,lab-y).
    # A charged direction along either basis axis has no projection in the
    # other coordinate plane, so that coordinate is atan2(0,0), undefined.
    row = control_event(1, 2)
    row['Thet_centr_track'] = [theta, 90., 0.]
    row['Phi_centr_track'] = [phi, 0., 0.]
    row['Eclusc_track'][1:] = [.2, 1.]
    audits = kin.audit_event(row, source, 0)
    assert all(not audit.issues for audit in audits)
    inputs = kin.kinematic_inputs(row, audits)

    result, = kin.build_controls(row, audits)

    np.testing.assert_allclose(result.four_vectors['missing'], [.7382720813, -.2, 0., 0.],
                               atol=1e-12, rtol=0)
    np.testing.assert_allclose(result.residuals['predicted_direction'], [-1., 0., 0.],
                               atol=1e-12, rtol=0)
    assert result.residuals['direction_tangent_rad'] is None
    assert f'undefined_tangent_component:{undefined_component}' in result.issues
    assert result.candidate_keys == (audits[0].key,)
    assert result.photon_keys == (audits[1].key, audits[2].key)
    assert kin.kinematic_inputs(row, audits) == inputs
    assert inputs['objects'][0]['theta_deg']['value'] == theta
    assert inputs['objects'][0]['phi_deg']['value'] == phi


def test_kinematic_nearby_nonzero_tangent_projection_remains_defined(kin, source):
    row = control_event(1, 2)
    row['Thet_centr_track'] = [1e-6, 90., 0.]
    row['Phi_centr_track'] = [180., 0., 0.]
    row['Eclusc_track'][1:] = [.2, 1.]

    result, = kin.build_controls(row, kin.audit_event(row, source, 0))

    np.testing.assert_allclose(result.residuals['direction_tangent_rad'],
                               [math.pi/2-math.radians(1e-6), 0.], atol=1e-12, rtol=0)
    assert result.issues == ()


def statistical_rows(kin, source, n=5):
    rows=[]
    eg,lab,_=triangle()
    for index in range(n):
        row=control_event(3,0); row['Idrun']=source.run; row['Idevt']=index; row['Eg_tag_strip']=[eg + .01*index]
        set_angles(row,lab)
        rows.extend(kin.build_controls(row,kin.audit_event(row,source,index)))
    return rows


def test_statistics_event_bootstrap_determinism_and_common_support(kin,source):
    rows=statistical_rows(kin,source)
    result=kin.summarize_controls(rows,20261113)
    assert result==kin.summarize_controls(rows,20261113)
    assert result['bootstrap']['replicas']==256
    domain,=result['domains'].values()
    assert domain['events']==5 and domain['hypotheses']==5
    assert len(domain['mixing'])==3
    for mixed in domain['mixing']:
        assert mixed['common_support']['hypotheses']==5
        assert mixed['common_support']['events']==5
        assert mixed['nominal']['compatible_counts'][0]<=5
        assert mixed['mixed']['compatible_counts'][0]<=5
        assert len(mixed['paired_count_difference_interval'])==6
    assert domain['empirical']['assignment_signed_gev']['covariance_support']==5
    assert domain['bootstrap']['unit']=='physical_event'


def test_statistics_single_empty_and_run_separation(kin,source):
    assert kin.summarize_controls([],1)['domains']=={}
    rows=statistical_rows(kin,source,1)
    other=kin.InputIdentity('b'*64,'/synthetic/run1324.root',(),1324,'tuning',1,'synthetic')
    rows+=statistical_rows(kin,other,2)
    result=kin.summarize_controls(rows,1)
    assert len(result['domains'])==2
    one=next(d for d in result['domains'].values() if d['run']==1321)
    assert one['bootstrap']['compatible_count_interval'] is None
    assert all(m['common_support']['events']==0 for m in one['mixing'])


def test_statistics_event_duplicates_are_clustered(kin,source):
    rows=statistical_rows(kin,source,5)
    original=kin.summarize_controls(rows,7)
    doubled=kin.summarize_controls(rows+rows,7)
    a,=original['domains'].values(); b,=doubled['domains'].values()
    assert b['events']==a['events']
    np.testing.assert_allclose(b['bootstrap']['compatible_count_interval'],
                               2*np.array(a['bootstrap']['compatible_count_interval']))


def test_statistics_conditional_zero_covariance_and_rejection(kin,source):
    h=statistical_rows(kin,source,1)[0]
    result=kin.propagate_covariance(h,np.zeros((7,7)),3)
    assert result['replicas']==128 and result['assignment_switch_rate']==0
    assert result['sign_flip_rate']==0 and result['threshold_migration_counts']==[0]*6
    assert result['interpretation']=='conditional_numerical_sensitivity'
    for covariance in (np.eye(6),np.eye(7)*-1,np.full((7,7),np.nan)):
        with pytest.raises(ValueError): kin.propagate_covariance(h,covariance,3)
    wrong=np.eye(7); wrong[0,1]=1
    with pytest.raises(ValueError): kin.propagate_covariance(h,wrong,3)


def test_statistics_known_covariance_reproducible_and_raw_direction(kin,source):
    h=statistical_rows(kin,source,1)[0]
    covariance=np.diag([.04]+[.02]*6)
    a=kin.propagate_covariance(h,covariance,4)
    assert a==kin.propagate_covariance(h,covariance,4)
    assert sum(a['threshold_migration_counts'])>0
    assert a['supplied_covariance']==covariance.tolist()
    assert a['physical_error_calibrated'] is False


def test_statistics_observed_convolution_and_flag_cannot_qualify(kin,source):
    summary=kin.summarize_controls(statistical_rows(kin,source),7)
    a=kin.qualify_domains(summary,{})
    b=kin.qualify_domains(summary,{'validated':True,'calibrated':True})
    assert a==b
    for domain in a['domains'].values():
        assert domain['empirical_convolution']['status']=='measured'
        assert domain['response_identifiability']['charged_covariance'] is None
        assert domain['assignment_error_identifiability']['status']=='not_identifiable'
        assert domain['labels_published'] is False


def test_statistics_batch_replay_matches_nominal_and_retains_nonphysical(kin,source):
    rows=statistical_rows(kin,source)
    batch=kin.replay_controls(rows)
    np.testing.assert_allclose(batch['assignment_signed_gev'],[h.residuals['assignment_signed_gev'] for h in rows],atol=1e-12)
    assert batch['positive'].all()
    row=control_event(3,0); set_angles(row,np.diag([1.,1.,-1.]))
    h,=kin.build_controls(row,kin.audit_event(row,source,99))
    replay=kin.replay_controls([h])
    assert not replay['positive'][0] and np.isfinite(replay['assignment_signed_gev']).all()


def test_statistics_histogram_retains_overflows_and_missing(kin):
    result=kin.empirical_distribution([[-3.,0.],[3.,1.],[np.nan,np.nan]],[-2.,0.,2.])
    assert result['histograms'][0]['underflow']==1
    assert result['histograms'][0]['overflow']==1
    assert result['histograms'][0]['nonfinite']==1
    assert result['covariance_support']==2


def test_statistics_null_sculpting_and_ambiguity(kin,source):
    # Explicit null demonstration: selecting min and gap changes the joint law.
    null=np.random.default_rng(8).normal(size=(20000,3))
    ordered=np.sort(np.abs(null),axis=1)
    assert np.median(ordered[:,0])<np.median(np.abs(null[:,0]))
    assert np.mean(ordered[ordered[:,1]-ordered[:,0]>.5,0])<np.mean(ordered[:,0])
    row=control_event(3,0)
    h,=kin.build_controls(row,kin.audit_event(row,source,0))
    result=kin.propagate_covariance(h,np.zeros((7,7)),8)
    assert result['tie_rate']==1 and result['assignment_switch_support']==0
    assert result['assignment_switch_rate'] is None


def test_statistics_mixing_breaks_signal_and_correlated_background_counterexample(kin,source):
    rows=[]; eg,lab,_=triangle()
    for index in range(30):
        row=control_event(3,0); row['Idevt']=index; row['Eg_tag_strip']=[eg]
        row['Nb_traces_cyl']=1; row['Teta_trace_cyl']=[45.]; row['Phi_trace_cyl']=[0.]; row['Iass_3'][1][2]=1
        row['Itipo_track']=[13,14,13]  # Slot-1 chamber donor is always slot-1.
        angle=index*.37
        rotated=lab@np.array([[math.cos(angle),math.sin(angle),0.],[-math.sin(angle),math.cos(angle),0.],[0.,0.,1.]])
        set_angles(row,rotated)
        rows.extend(kin.build_controls(row,kin.audit_event(row,source,index)))
    summary=kin.summarize_controls(rows,7)
    domain,=summary['domains'].values()
    mixed=domain['mixing'][1]
    assert mixed['nominal']['compatible_counts'][0]==30
    assert mixed['mixed']['compatible_counts'][0]<15
    assert mixed['paired_count_difference_interval'][0][1]<0
    # The very same measured four-vectors can be background with hidden origin.
    # Without an independent origin/species anchor the observable stress is equal.
    hidden_correlated_background=list(rows)
    assert kin.summarize_controls(hidden_correlated_background,7)==summary
    qualified=kin.qualify_domains(summary,{})
    assert next(iter(qualified['domains'].values()))['background_closure']['status']=='not_identifiable'


def test_statistics_uncorrelated_null_compatible_with_zero_paired_rate_change(kin,source):
    rng=np.random.default_rng(51); rows=[]
    for index in range(90):
        row=control_event(3,0); row['Idevt']=index
        row['Nb_traces_cyl']=1; row['Teta_trace_cyl']=[45.]; row['Phi_trace_cyl']=[0.]; row['Iass_3'][1][2]=1
        row['Itipo_track']=[13,14,13]
        row['Thet_centr_track']=rng.uniform(15,80,3).tolist()
        row['Phi_centr_track']=rng.uniform(0,360,3).tolist()
        rows.extend(kin.build_controls(row,kin.audit_event(row,source,index)))
    domain,=kin.summarize_controls(rows,7)['domains'].values()
    for lo,hi in domain['mixing'][1]['paired_rate_difference_interval']:
        assert lo<=0<=hi


def test_statistics_donors_distinct_physical_events_and_weighted_support(kin,source):
    rows=statistical_rows(kin,source,4)
    events={h.event:i for i,h in enumerate(rows)}
    pools=kin._mixing_pool(rows,events)
    coordinates=np.stack([kin._coordinates(h) for h in rows])
    # Multiple bootstrap copies of event0 cannot donate to one another.
    _,available,donors=kin._mixed_coordinates(rows,coordinates,pools,events,np.array([4,0,0,0]),0)
    assert not available.any() and all(d is None for d in donors)
    _,available,donors=kin._mixed_coordinates(rows,coordinates,pools,events,np.array([3,0,1,0]),0)
    assert available.all()
    assert all(h.event!=donor.event for h,donor in zip(rows,donors))
    assert {d.event for d in donors}<={rows[0].event,rows[2].event}


def test_statistics_undefined_tangent_support_and_gamma_zero_covariance(kin,source):
    rows=[]
    for index,theta in enumerate([0.,1e-6]):
        row=control_event(1,2); row['Idevt']=index
        row['Thet_centr_track']=[theta,90.,0.]; row['Phi_centr_track']=[180.,0.,0.]
        row['Eclusc_track'][1:]=[.2,1.]
        rows+=kin.build_controls(row,kin.audit_event(row,source,index))
    domain,=kin.summarize_controls(rows,7)['domains'].values()
    assert domain['hypotheses']==2
    assert domain['issues']['undefined_tangent_component:1']==1
    assert domain['empirical']['direction_tangent_rad']['covariance_support']==1
    assert domain['empirical']['direction_tangent_rad']['empirical_covariance'] is None
    result=kin.propagate_covariance(rows[1],np.zeros((9,9)),9)
    assert result['threshold_migration_counts']==[0]*3
    np.testing.assert_allclose(np.array(result['empirical']['direction_tangent_rad']['quantiles_16_50_84'])[:,0],rows[1].residuals['direction_tangent_rad'])


def test_statistics_deadline_checked_inside_bootstrap(kin,source):
    calls=[]
    def expired():
        calls.append(1)
        if len(calls)>10: raise TimeoutError('synthetic bootstrap expiry')
    with pytest.raises(TimeoutError):
        kin.summarize_controls(statistical_rows(kin,source),7,check_deadline=expired)


@pytest.mark.parametrize('invalid_slot',[0,1])
def test_statistics_gamma_replay_preserves_neutral_vs_charged_audit_missingness(kin,source,invalid_slot):
    row=control_event(1,2)
    row['Phi_centr_track'][invalid_slot]=-1.
    h,=kin.build_controls(row,kin.audit_event(row,source,0))
    replay=kin.replay_controls([h])
    if invalid_slot==1:
        assert h.residuals['pair_mass_gev'] is None
        assert np.isnan(replay['pair_mass_gev'][0])
        assert np.isnan(replay['missing_mass2_minus_proton2_gev2'][0])
    else:
        assert h.residuals['pair_mass_gev'] is not None
        assert replay['pair_mass_gev'][0]==pytest.approx(h.residuals['pair_mass_gev'])
    assert np.isnan(replay['direction_tangent_rad']).all()


def test_statistics_full_event_universe_zero_contribution_and_pairing(kin,source):
    rows=statistical_rows(kin,source,2)
    extra=[kin.EventKey(source.sha256,source.run,i,i) for i in range(2,8)]
    universe=[h.event for h in rows]+extra
    conditional=kin.summarize_controls(rows,7)
    complete=kin.summarize_controls(rows,7,event_universe=universe)
    doubled=kin.summarize_controls(rows+rows,7,event_universe=universe)
    a,=conditional['domains'].values(); b,=complete['domains'].values(); c,=doubled['domains'].values()
    assert b['compatible_counts']==a['compatible_counts']
    assert b['bootstrap']['compatible_count_interval']!=a['bootstrap']['compatible_count_interval']
    np.testing.assert_allclose(c['bootstrap']['compatible_count_interval'],2*np.array(b['bootstrap']['compatible_count_interval']))
    assert complete['bootstrap']['events_per_run']=={'1321':8}
    assert b['events']==2
    for invalid in (universe+universe[:1],extra):
        with pytest.raises(ValueError): kin.summarize_controls(rows,7,event_universe=invalid)


def test_statistics_historical_gamma_reduces_nearest_pair_and_requires_missing_mass(kin,source):
    from dataclasses import replace
    row=control_event(1,2)
    h,=kin.build_controls(row,kin.audit_event(row,source,0))
    measured=h.alternatives['kinematic_inputs']['objects'][0]['direction']
    residuals={**h.residuals,'pair_mass_gev':.13,
        'missing_mass2_minus_proton2_gev2':.9**2-kin.MP**2,'predicted_direction':measured}
    h=replace(h,residuals=residuals,four_vectors={**h.four_vectors,'missing':(1.,*measured)})
    duplicate=replace(h,candidate_keys=(kin.CandidateKey(h.event,'central',9),),
        alternatives={**h.alternatives,'kinematic_inputs':{**h.alternatives['kinematic_inputs'],
            'objects':tuple({**obj,'key':kin.CandidateKey(h.event,'central',9)} if obj['key']==h.candidate_keys[0] else obj
                            for obj in h.alternatives['kinematic_inputs']['objects'])}})
    result=kin.historical_gamma_diagnostic([h,duplicate])
    counts=result['runs']['1321']['central']['pi0']
    assert counts['events']==[1,1,1]
    assert counts['pair_combinations']==[1,1,1]
    assert counts['candidate_hypothesis_matches']==[2,2,2]
    invalid=replace(h,residuals={**h.residuals,'missing_mass2_minus_proton2_gev2':-kin.MP**2})
    assert kin.historical_gamma_diagnostic([invalid])['runs']['1321']['central']['pi0']['pair_combinations']==[0,0,0]


@pytest.mark.parametrize('case', ['no_charged_target', 'one_event_pool', 'blocked_neutral'])
def test_statistics_qualification_requires_comparable_mixing_support(kin,source,case):
    if case=='one_event_pool':
        rows=statistical_rows(kin,source,1)
    else:
        rows=[]
        for index in range(2):
            row=control_event(0 if case=='no_charged_target' else 1,2)
            row['Idevt']=index
            if case=='blocked_neutral':
                row['Phi_centr_track'][1]=-1.
            rows+=kin.build_controls(row,kin.audit_event(row,source,index))
    summary=kin.summarize_controls(rows,7)
    domain,=summary['domains'].values()
    stability,= [d['conditional_stability'] for d in kin.qualify_domains(summary,{})['domains'].values()]
    assert domain['mixing']
    assert stability['status']=='unavailable'
    assert stability['measured_slots']==[]
    assert all(item['hypotheses']==0 for item in stability['comparable_support_by_slot'])
    if case=='blocked_neutral':
        assert domain['mixing'][0]['common_support']['hypotheses']==2
        assert stability['reason']=='no_finite_nominal_mixed_joint_residual_pairs'
    else:
        assert all(item['common_support']['hypotheses']==0 for item in domain['mixing'])
        assert stability['reason']=='no_available_distinct_event_donor_or_charged_target'


def test_statistics_qualification_reports_supported_slots(kin,source):
    summary=kin.summarize_controls(statistical_rows(kin,source),7)
    stability,=[d['conditional_stability'] for d in kin.qualify_domains(summary,{})['domains'].values()]
    assert stability['status']=='measured_combinatoric_stress'
    assert stability['reason'] is None
    assert stability['measured_slots']==[0]
    assert stability['comparable_support_by_slot'][0]=={'slot':0,'hypotheses':5}


def test_statistics_conditional_analytical_nonzero_sign_flip(kin,source):
    row=control_event(3,0)
    row['Thet_centr_track']=[90.,30.,60.]
    row['Phi_centr_track']=[0.,91.,270.]
    hypothesis,=kin.build_controls(row,kin.audit_event(row,source,0))
    sigma=math.radians(3.)
    covariance=np.zeros((7,7)); covariance[4,4]=sigma**2
    center=np.array([1.,math.pi/2,0.,math.pi/6,math.radians(91.),math.pi/3,3*math.pi/2])
    samples=np.random.default_rng(23).multivariate_normal(center,covariance,size=128)
    phi=samples[:,4]
    # Transverse/longitudinal conservation gives p2>0, p3>0 and
    # p1=-p2*sin(30deg)*cos(phi). Its sign flips exactly across phi=90deg.
    denominator=math.cos(math.pi/6)+math.sin(math.pi/6)*np.sin(phi)/math.tan(math.pi/3)
    assert np.all(denominator>0) and np.all((phi>0)&(phi<math.pi))
    expected_flips=int(np.count_nonzero(phi<math.pi/2))
    assert 0<expected_flips<128
    result=kin.propagate_covariance(hypothesis,covariance,23)
    assert result['comparable_replicas']==128
    assert result['sign_flip_rate']==expected_flips/128


def test_statistics_conditional_analytical_proton_role_switch(kin,source):
    row=control_event(3,0)
    row['Eg_tag_strip']=[10.]
    row['Thet_centr_track']=[35.,40.,60.]
    row['Phi_centr_track']=[0.,120.,240.]
    hypothesis,=kin.build_controls(row,kin.audit_event(row,source,0))
    covariance=np.zeros((7,7)); covariance[1,1]=math.radians(7.)**2
    center=np.array([10.,math.radians(35.),0.,math.radians(40.),2*math.pi/3,math.pi/3,4*math.pi/3])
    samples=np.random.default_rng(31).multivariate_normal(center,covariance,size=128)
    theta=samples[:,1]
    assert np.all((theta>0)&(theta<math.pi/3))
    # All transverse momenta equal t. Thus p_i=t/sin(theta_i), with
    # t=Eg/sum(cot(theta_i)). All energy residuals are positive here.
    # The mass correction sqrt(p^2+mp^2)-sqrt(p^2+mpi^2) decreases with p,
    # so the unique best proton role changes from slot0 to slot1 at 40deg.
    transverse=10./(1./np.tan(theta)+1./math.tan(math.radians(40.))+1./math.tan(math.pi/3))
    total_momentum=transverse*(1./np.sin(theta)+1./math.sin(math.radians(40.))+1./math.sin(math.pi/3))
    assert np.all(total_momentum-10.-kin.MP>0)
    expected_switches=int(np.count_nonzero(theta>math.radians(40.)))
    assert 0<expected_switches<128
    result=kin.propagate_covariance(hypothesis,covariance,31)
    assert result['comparable_replicas']==128
    assert result['assignment_switch_support']==128 and result['tie_rate']==0
    assert result['assignment_switch_rate']==expected_switches/128


def test_statistics_conditional_common_azimuth_correlation_preserves_analytical_event(kin,source):
    hypothesis=statistical_rows(kin,source,1)[0]
    azimuths=[2,4,6]
    correlated=np.zeros((7,7)); correlated[np.ix_(azimuths,azimuths)]=.125**2
    independent=np.diag(np.diag(correlated))
    common=kin.propagate_covariance(hypothesis,correlated,47)
    separate=kin.propagate_covariance(hypothesis,independent,47)
    # A common azimuth rotation about the beam preserves momentum conservation
    # and every energy residual. Independent azimuth fluctuations break it.
    expected_momenta=np.linalg.norm(triangle()[1],axis=1)
    assert common['comparable_replicas']==128
    np.testing.assert_allclose(common['empirical']['momenta_gev']['quantiles_16_50_84'],
                               np.repeat(expected_momenta[:,None],3,axis=1),atol=1e-7,rtol=0)
    assert np.trace(common['empirical']['assignment_signed_gev']['empirical_covariance'])<1e-12
    assert np.trace(separate['empirical']['assignment_signed_gev']['empirical_covariance'])>1e-6
    assert common['assignment_switch_rate']==0 and common['sign_flip_rate']==0
    assert common['threshold_migration_counts']==[0]*6
