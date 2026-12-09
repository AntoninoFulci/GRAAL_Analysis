"""Full-entry extraction uses synthetic ROOT and conserved synthetic kinematics."""
import copy
import hashlib
import json
from pathlib import Path

import awkward as ak
import numpy as np
import pytest
import uproot

from scripts import build_pid_weak_dataset as weak


def physics_row(run=1700, number=7, photons=2):
    q = weak.q
    row = {name: value for count, (_, fields) in q.DOMAIN_SCHEMA.items()
           for name, value in [(count, 0), *((field, []) for field in fields)]}
    cm = np.array([[.3, 0., 0.], [-.1, .25, 0.], [-.2, -.25, 0.]])
    energies = np.sqrt((cm*cm).sum(axis=1) + np.array([q.MP,q.MPI,q.MPI])**2)
    total = float(energies.sum())
    beam = (total**2-q.MP**2)/(2*q.MP)
    cm[:,2] = energies*beam/total
    theta = np.degrees(np.arccos(cm[:,2]/np.linalg.norm(cm,axis=1))).tolist()
    phi = (np.degrees(np.arctan2(cm[:,1],cm[:,0])) % 360).tolist()
    theta += [65.]*photons
    phi += [15.+45.*i for i in range(photons)]
    n = 3+photons
    row.update(Idrun=run,Idevt=number,Ncstrip=1,Eg_tag_strip=[beam],Nass_3=n,
        Itipo_track=[13]*3+[11]*photons,
        Iass_3=[[i+1,i+1,0] for i in range(3)]+[[i+4,0,0] for i in range(photons)],
        I_bar_track=[1,2,3]+[0]*photons,Thet_centr_track=theta,Phi_centr_track=phi,
        Nbclus=n,Mclus=[1]*n,Tetclus=theta,Phiclus=phi,Nbar=3,Ibar=[1,2,3],
        Eclusc_track=[.3,0.,.2]+[.2]*photons,Dedx_track=[4.,5.,6.]+[0.]*photons,
        T_bar_track=[float('nan'),50.,42.]+[0.]*photons,De_trf=[],Tof_trf=[])
    return row


def write_root(path, rows, missing=()):
    columns = {}
    integers = {'Itipo_track','Iass_3','I_bar_track','Mclus','Mclus_sp','Ibar',
                'Index_trf','Iass_trf','Ind_traf'}
    specs = {field: f'var * {str(width)+" * " if width > 1 else ""}'
                   + ('int32' if field in integers else 'float64')
             for _,(_,fields) in weak.q.DOMAIN_SCHEMA.items() for field,width in fields.items()}
    for field in ('Eg_tag_strip','Eclusc_track','Dedx_track','T_bar_track','De_trf','Tof_trf'):
        specs[field] = 'var * float64'
    for field in rows[0]:
        if field in missing:
            continue
        values = [row[field] for row in rows]
        columns[field] = (ak.enforce_type(ak.Array(values),specs[field]) if field in specs
                          else np.asarray(values,dtype=np.int64))
    with uproot.recreate(path) as root:
        root['h70'] = columns
    stat = path.stat()
    return dict(run=rows[0]['Idrun'],path=str(path),period='1999_uv',role='training',
                size_bytes=stat.st_size,mtime_ns=stat.st_mtime_ns,entries=len(rows),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def forward_row():
    row=physics_row()
    theta,phi=row['Thet_centr_track'][2],row['Phi_centr_track'][2]
    for field in ('Itipo_track','Iass_3','I_bar_track','Thet_centr_track','Phi_centr_track',
                  'Eclusc_track','Dedx_track','T_bar_track'):
        row[field]=row[field][:2]+row[field][3:]
    row.update(Nass_3=4,Nparf=1,N_traf=1,Index_trf=[1],Iass_trf=[7],Ind_traf=[[1,1,1]],
        Theta_trf=[theta],Phi_trf=[phi],Nppln2=1,X_pc=[1.],Y_pc=[2.],M_wal=1,
        Wal_par=[[0.]*8],Nshow=1,Tetshow=[theta],Phishow=[phi],De_trf=[6.],Tof_trf=[42.])
    return row


def legacy_selection(raw,source,entry):
    q = weak.q
    audits = q.audit_event(raw,source,entry)
    event = q.EventKey(source.sha256,source.run,entry,raw['Idevt'])
    record = weak.owner.json_value(dict(event=event,role=source.role,
        event_issues=(*q.event_issues(raw,source,entry),*q.control_event_issues(raw)),
        audits=audits,controls=q.build_controls(raw,audits),signals=q.signal_inventory(raw,audits),
        kinematic_inputs=q.kinematic_inputs(raw,audits),angular_proximity=q.angular_proximity(raw,audits)))
    decision = weak.select_event(record)
    return decision,weak.join_candidates(record['event'],source.role,decision,raw)


def test_charged_only_controls_preserve_original_exact_three_selection():
    from scripts import build_pid_full_dataset as full
    raw = physics_row()
    source = weak.owner.InputIdentity('a'*64,'/synthetic/run1700.root',(),1700,'training',0,'fixture')
    expected,rows = legacy_selection(raw,source,11)
    actual,joined = full.select_raw(raw,source,11)
    assert expected['status'] == weak.LABEL_STATUS
    assert actual == expected
    assert joined == rows
    assert [row['weak_role'] for row in joined] == ['proton','pion','pion']
    assert joined[0]['feature_status']['tof'] == 'nan'
    assert joined[1]['measured_zero_features'] == ['energy']


def test_full_real_root_coverage_join_and_repeated_numbers(tmp_path):
    from scripts import build_pid_full_dataset as full
    a,b,c = (physics_row(number=n) for n in (7,7,9))
    b['Ncstrip'],b['Eg_tag_strip'] = 0,[]
    record = write_root(tmp_path/'run1700.root',[a,b,c])
    output = tmp_path/'output'
    audit = full.build(record,output,chunk_size=1)
    assert audit['status'] == 'complete' and audit['full_coverage'] is True
    assert audit['processed_entries'] == audit['full_entries'] == 3
    assert audit['selected_events'] == 2 and audit['candidate_rows'] == 6
    assert audit['prefilter']['reasons']['tagger_not_exactly_one_valid'] == 1
    assert audit['event_identity']['reused_event_numbers'] == 1
    assert audit['event_identity']['rows_with_reused_event_numbers'] == 2
    rows = [json.loads(line) for line in (output/'weak_candidates.jsonl').read_text().splitlines()]
    assert {row['source_entry'] for row in rows} == {0,2}
    assert all(row['acquisition']=='1999_uv' and row['source_sha256']==record['sha256'] for row in rows)
    assert audit['artifacts']['weak_candidates.jsonl'] == hashlib.sha256((output/'weak_candidates.jsonl').read_bytes()).hexdigest()
    assert not list(output.glob('*.sqlite*'))
    with pytest.raises(FileExistsError):
        full.build(record,output)


def test_explicit_pilot_is_not_published_as_full_coverage(tmp_path):
    from scripts import build_pid_full_dataset as full
    record = write_root(tmp_path/'run1700.root',[physics_row(number=i) for i in range(3)])
    audit = full.build(record,tmp_path/'pilot',entry_stop=1)
    assert audit['processed_entries']==1 and audit['full_entries']==3
    assert audit['full_coverage'] is False and audit['explicit_entry_stop']==1


@pytest.mark.parametrize('change', ['hash','size','mtime','entries','idrun'])
def test_source_identity_and_tree_coverage_fail_atomically(tmp_path,change):
    from scripts import build_pid_full_dataset as full
    rows = [physics_row(number=i) for i in range(2)]
    if change=='idrun':
        rows[1]['Idrun'] = 1701
    record = write_root(tmp_path/'run1700.root',rows)
    if change=='hash': record['sha256']='0'*64
    if change=='size': record['size_bytes']+=1
    if change=='mtime': record['mtime_ns']+=1
    if change=='entries': record['entries']+=1
    output=tmp_path/'out'
    with pytest.raises(ValueError): full.build(record,output,chunk_size=1)
    assert not output.exists()


def test_mutation_during_chunk_read_never_publishes(tmp_path,monkeypatch):
    from scripts import build_pid_full_dataset as full
    path=tmp_path/'run1700.root'
    record=write_root(path,[physics_row(number=i) for i in range(2)])
    original=full.select_raw
    def mutate(*args,**kwargs):
        result=original(*args,**kwargs)
        with path.open('ab') as stream: stream.write(b'changed')
        return result
    monkeypatch.setattr(full,'select_raw',mutate)
    with pytest.raises(ValueError,match='changed|mutation'):
        full.build(record,tmp_path/'out',chunk_size=1)
    assert not (tmp_path/'out').exists()


def test_missing_optional_audit_branch_quarantines_but_missing_topology_fails(tmp_path):
    from scripts import build_pid_full_dataset as full
    record=write_root(tmp_path/'audit.root',[physics_row()],missing=('Ibar',))
    audit=full.build(record,tmp_path/'quarantine')
    assert audit['candidate_rows']==0 and audit['processed_entries']==1
    assert 'Ibar' in audit['input_schema']['missing_branches']
    assert audit['physics']['rejection_reasons']['replay_event_audit']==1
    record=write_root(tmp_path/'topology.root',[physics_row()],missing=('Iass_trf',))
    with pytest.raises(ValueError,match='required.*branch|missing.*branch'):
        full.build(record,tmp_path/'invalid')


def test_ambiguous_shared_reference_and_bad_topology_are_explicit(tmp_path):
    from scripts import build_pid_full_dataset as full
    a=physics_row();a['Iass_3'][1]=a['Iass_3'][0].copy()
    b=physics_row(number=8);b['Nass_3']=-1
    record=write_root(tmp_path/'run1700.root',[a,b])
    audit=full.build(record,tmp_path/'out')
    assert audit['candidate_rows']==0 and audit['processed_entries']==2
    assert audit['prefilter']['invalid_topology_events']==1
    assert audit['physics']['rejection_reasons']['association_or_reference_unresolved']==1


def test_source_record_rejects_unsupported_period_forward_policy_before_hash(tmp_path,monkeypatch):
    from scripts import build_pid_full_dataset as full
    record=dict(run=4580,path='/unopened/source.root',period='2005_d1',role='training',
                size_bytes=10,mtime_ns=1,entries=1)
    monkeypatch.setattr(full,'hash_file',lambda *_: pytest.fail('must reject before hashing'))
    with pytest.raises(ValueError,match='forward|unsupported'):
        full.build(record,tmp_path/'out')


@pytest.mark.parametrize('case', ['normal','no_photons','no_tagger','multiple_taggers','negative_beam',
    'nan_beam','invalid_count','invalid_shape','zero_association','neutron','mask255',
    'unused_invalid_mask','shared_reference','missing_audit'])
def test_vector_prefilter_never_rejects_a_frozen_selection_acceptance(tmp_path,case):
    from scripts import build_pid_full_dataset as full
    row=forward_row()
    missing=()
    if case=='no_photons': row=physics_row(photons=0)
    if case=='no_tagger': row.update(Ncstrip=0,Eg_tag_strip=[])
    if case=='multiple_taggers': row.update(Ncstrip=2,Eg_tag_strip=[1.,1.1])
    if case=='negative_beam': row['Eg_tag_strip']=[-1.]
    if case=='nan_beam': row['Eg_tag_strip']=[float('nan')]
    if case=='invalid_count': row['Nass_3']=-1
    if case=='invalid_shape': row['Itipo_track'].pop()
    if case=='zero_association': row['Index_trf']=[0]
    if case=='neutron': row['Iass_trf']=[1]
    if case=='mask255': row['Iass_trf']=[255]
    if case=='unused_invalid_mask':
        row.update(N_traf=2,Iass_trf=[7,-1],Ind_traf=[[1,1,1],[0,0,0]])
    if case=='shared_reference': row['Iass_3'][1]=row['Iass_3'][0].copy()
    if case=='missing_audit': missing=('Ibar',)
    record=write_root(tmp_path/'run1700.root',[row],missing=missing)
    source=weak.owner.InputIdentity(record['sha256'],record['path'],(),1700,'training',record['size_bytes'],'synthetic')
    with uproot.open(record['path']) as root:
        arrays=root['h70'].arrays([field for field in weak.q.CONTROL_FIELDS if field in root['h70']],library='ak')
    typed=ak.to_list(arrays)[0]
    accepted,_=full.prefilter(arrays)
    decision,expected_rows=legacy_selection(typed,source,0)
    if decision['status']==weak.LABEL_STATUS:
        assert accepted[0],case
    if accepted[0]:
        actual,rows=full.select_raw(typed,source,0)
        assert actual==decision and rows==expected_rows
    if case in ('normal','unused_invalid_mask'):
        assert decision['status']==weak.LABEL_STATUS


def test_mixed_forward_root_feature_join_and_source_hash_once(tmp_path,monkeypatch):
    from scripts import build_pid_full_dataset as full
    path=tmp_path/'run1700.root'
    record=write_root(path,[forward_row()])
    original=full.hash_file
    calls=[]
    def observe(path):
        calls.append(Path(path).resolve())
        return original(path)
    monkeypatch.setattr(full,'hash_file',observe)
    audit=full.build(record,tmp_path/'out')
    rows=[json.loads(line) for line in (tmp_path/'out/weak_candidates.jsonl').read_text().splitlines()]
    assert len(rows)==3 and rows[-1]['detector']=='forward'
    assert rows[-1]['features']=={'dedx':6.,'tof':42.}
    assert calls.count(path.resolve())==1
    assert audit['input_stat_unchanged'] is True
    assert 'not post-read cryptographic verification' in audit['input_identity_guarantee']
