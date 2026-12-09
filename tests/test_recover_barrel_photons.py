"""Regression tests for the separate, measured fourth-photon hypothesis."""
import csv
import gzip
import json

import awkward as ak
import uproot

import numpy as np
import pytest

from event_selector import recover_barrel_photons as recovery


def event(kind=14):
    mass = 0.9382720813
    beam = 1.3
    momentum = 0.8
    proton_energy = np.hypot(mass, momentum)
    available = beam + mass - proton_energy
    photon_e = available / 4
    theta = np.degrees(np.arccos((beam - momentum) / available))
    phi = [0., 90., 180., 270.]
    corrected = np.array([theta] * 4)
    tracks = corrected.copy()
    if kind == 14:
        tracks[1] = 100.
    raw = dict(Idrun=1324, Idevt=17, Itipo_track=[11, kind, 11, 11],
               Ncstrip=1, Eg_tag_strip=[beam], Eclusc_track=[photon_e]*4,
               Thet_centr_track=tracks, Phi_centr_track=phi,
               Thet_bgo_track=corrected, Phi_bgo_track=phi)
    gamma = np.column_stack([recovery.direction(corrected, phi)*photon_e, [photon_e]*4])
    central_energy = mass+photon_e
    central_p = np.sqrt(central_energy**2-mass**2)
    central = [*list(recovery.direction(tracks[1], phi[1])*central_p), central_energy]
    forward = [0., 0., momentum, proton_energy]
    pre = {'RunNumber':1324, recovery.BEAM:beam, 'fcharged_theta':[0.],
           'fcharged_phi':[0.], 'fcharged_beta':[momentum/proton_energy],
           'pions_theta':[], 'pions_phi':[]}
    for i, key in enumerate(recovery.PROTON):
        pre[key] = [central[i],forward[i]] if kind in (13,14) else [forward[i]]
    for i, key in enumerate(recovery.GAMMA):
        pre[key] = gamma[[0,2,3],i].tolist()
    return raw,pre,gamma


@pytest.mark.parametrize('kind', [13,14,17])
def test_photon_uses_bgo_and_retains_original_raw_slot_and_probe_pid(kind):
    raw,pre,gamma=event(kind)
    result=recovery.candidate(raw,pre,53,'source.root')
    assert result['match'] and abs(result['closure'])<1.e-12
    assert (result['entry'],result['probe'],result['kind'])==(53,1,kind)
    assert result['probe_pid']==('p' if kind in (13,14) else 'none')
    np.testing.assert_allclose([[result[f'g{i}_{c}'] for c in ('px','py','pz','e')] for i in range(4)],
                               gamma, atol=1.e-12)
    assert not (result['eta_only'] and result['pi2'])


def test_mismatched_forward_tof_or_unrelated_pion_prevents_recovery():
    raw,pre,_=event()
    pre['pions_theta']=[50.]
    pre['pions_phi']=[44.]
    assert recovery.candidate(raw,pre,0,'raw') is None
    pre['pions_theta']=[]
    pre['pions_phi']=[]
    pre['fcharged_beta']=[.03]
    assert recovery.candidate(raw,pre,0,'raw') is None


def test_pion_at_probe_and_multiple_probe_exclusion():
    raw,pre,_=event()
    for key in recovery.PROTON:
        pre[key]=pre[key][-1:]
    pre['pions_theta']=[raw['Thet_centr_track'][1]]
    pre['pions_phi']=[90.]
    assert recovery.candidate(raw,pre,0,'raw')['probe_pid']=='pi'
    raw['Itipo_track'].append(17)
    assert recovery.candidate(raw,pre,0,'raw') is None


def test_source_join_uses_digest_and_handles_merged_period_files():
    metadata={'counts':[{'source':'a.root','written':3,'source_sha256':'a'},
                        {'source':'b.root','written':4,'source_sha256':'b'}]}
    row,offset=recovery.source_range(metadata,'b')
    assert (offset,row['source'])==(3,'b.root')
    with pytest.raises(ValueError,match='SHA-256'):
        recovery.source_range(metadata,'unknown')


def test_output_joins_standard_sources_keeps_header_and_preserves_inputs(tmp_path):
    root = pytest.importorskip("ROOT")
    raw_row, pre_row, _ = event(17)
    raw_file, pre_file = tmp_path/"run1324.root", tmp_path/"pre_analisi_1998_uv.root"
    with uproot.recreate(raw_file) as f:
        f.mktree("h70", {k: ak.Array([v]) if np.ndim(v) else np.array([v]) for k,v in raw_row.items()})
    digest = recovery.sha256(raw_file)
    pre_row.update(RawSourceEntry=0, RawSourceFile=str(raw_file), Polarization=2, Xstrip=3.)
    fields = {}
    for k, value in pre_row.items():
        if isinstance(value,list):
            fields[k] = ak.Array([value]) if value else ak.unflatten(np.array([],dtype=float),[0])
        else:
            fields[k] = [value]
    with uproot.recreate(pre_file) as f:
        f.mktree("h80", fields)
    metadata = dict(acquisition='1998_uv', tagger_policy='discard_zero', source_sha256='pre-src',
                    forward_pid_policy={'name':'data_period'},central_pid_policy={'name':'data_period'},
                    counts=[dict(source=str(raw_file),input=1,written=1,source_sha256=digest)])
    f=root.TFile.Open(str(pre_file),'UPDATE')
    root.TNamed('preanalysis_provenance',json.dumps(metadata)).Write()
    f.Close()
    pre_digest = recovery.sha256(pre_file)
    dest = tmp_path/'separate'
    manifest = recovery.run(raw_file,pre_file,dest)
    assert recovery.sha256(raw_file)==digest and recovery.sha256(pre_file)==pre_digest
    assert manifest['by_type']['17']['match']==1
    with gzip.open(dest/'probes.csv.gz','rt') as stream:
        row, = csv.DictReader(stream)
    assert row['kind']=='17' and row['entry']=='0' and row['match']=='True'
    assert row['polarization']=='2' and float(row['tagger_strip'])==3.
    assert 'stage1_score' not in row
    with pytest.raises(FileExistsError):
        recovery.run(raw_file,pre_file,dest)


def test_mesons_are_evaluated_on_disjoint_pairs_with_independent_windows():
    pion = .13498/2
    eta = .54786/2
    photons = np.array([[pion,0,0,pion],[-pion,0,0,pion],[0,eta,0,eta],[0,-eta,0,eta]])
    assert recovery.mass_windows(photons) == (True,False)
    photons[2:] *= pion/eta
    assert recovery.mass_windows(photons) == (False,True)


def test_both_pid_decisions_can_belong_to_the_same_probe():
    raw,pre,_=event()
    pre['pions_theta']=[100.]
    pre['pions_phi']=[90.]
    assert recovery.candidate(raw,pre,0,'raw')['probe_pid']=='p+pi'
