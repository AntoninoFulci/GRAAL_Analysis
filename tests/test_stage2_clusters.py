"""Actual ROOT-chain fixtures: failures protect source joins, not geometry guesses."""
from array import array
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
import uproot

from bdt_training.dataset import stage2_clusters as clusters


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _table(path, name, rows, metadata=None):
    with uproot.recreate(path) as root:
        for table, columns in rows.items():
            root.mktree(table, {k: str(np.asarray(v).dtype) for k, v in columns.items()})
            root[table].extend(columns)
        for key, value in (metadata or {}).items():
            root[key] = json.dumps(value)


def _fixture(tmp_path, *, defect=None):
    import ROOT
    files = {k: tmp_path / f'{k}.root' for k in
             ('central', 'observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger')}
    types = [13, 11, 14, 11, 11, 11]
    energy = np.array([.1, .2, .15, .3, .4, .5], dtype='float32')
    theta = np.array([50., 40., 60., 70., 100., 130.], dtype='float32')
    phi = np.array([5., 20., 50., 90., 180., 270.], dtype='float32')
    slots = [1, 3, 4, 5]
    photons = np.array([[float(energy[s])*math.sin(float(theta[s])/180.*math.pi)*math.cos(float(phi[s])/180.*math.pi),
                         float(energy[s])*math.sin(float(theta[s])/180.*math.pi)*math.sin(float(phi[s])/180.*math.pi),
                         float(energy[s])*math.cos(float(theta[s])/180.*math.pi), float(energy[s])] for s in slots])
    event = dict(run=[500], event=[19], source_entry=[7], good_bgo=[2], sp_bgo=[1],
                 associations=[6], bgo_measurements_available=[1])
    ass = dict(run=[500]*6, event=[19]*6, association_index=list(range(6)), type=types,
               bgo=[0, 2, 0, 1, 3, 0], bgo_energy_GeV=energy.astype('float64'),
               theta_deg=theta.astype('float64'), phi_deg=phi.astype('float64'))
    native = dict(run=[500]*3, event=[19]*3, kind=[0, 0, 1], object_index=[0, 1, 0],
                  source_cluster=[2, 1, 3], multiplicity=[2, 1, 1], problem_index=[0]*3,
                  flag=[0, 1, 0], status=[0, 16, 0], raw_energy_GeV=[.28, .18, .38],
                  maximum_energy_GeV=[.2, .18, .38], corrected_energy_GeV=[float(energy[3]), float(energy[1]), float(energy[4])],
                  theta_deg=[70.,40.,100.], phi_deg=[90.,20.,180.],
                  corrected_theta_deg=[70.,40.,100.], corrected_phi_deg=[90.,20.,180.],
                  old_shape_available=[1,0,0], new_shape_available=[1,1,0],
                  sx1=[2.,np.nan,0.], sy1=[3.,np.nan,0.], sx2=[4.,5.,0.], sy2=[6.,7.,0.])
    members = dict(run=[500]*4, event=[19]*4, cluster_index=[0,1,1,2], member_index=[0,0,1,0],
                   crystal_id=[101,102,103,104], channel=[1,2,3,4], digit_index=[0,1,2,3])
    grid = dict(run=[500]*4, event=[19]*4, channel=[1,2,3,4], digit_index=[0,1,2,3],
                theta=[1]*4, phi=[1,2,3,4], adc=[10]*4, energy_GeV=[.18,.2,.08,.38], problem=[0]*4)
    if defect == 'duplicate_association': ass['association_index'][2] = 1
    if defect == 'dangling_cluster': ass['bgo'][1] = 4
    if defect == 'wrong_membership': members['digit_index'][0] = 99
    if defect == 'wrong_crystal': members['crystal_id'][0] = 202
    if defect == 'wrong_grid_geometry': grid['phi'][0] = 2
    if defect == 'multiplicity': native['multiplicity'][1] = 2
    if defect == 'bad_shape': native['sx1'][0] = np.nan
    if defect == 'wrong_native_order': ass['bgo_energy_GeV'][1] += .01
    if defect == 'wrong_slot_type': types[1] = 12
    tables = dict(central_events=event, central_associations=ass,
                  central_bgo_clusters=native, central_ca_members=members, central_bgo_grid=grid)
    for table in tables.values():
        for key, values in table.items():
            table[key] = np.asarray(values, dtype='float64' if key.endswith(('GeV','deg')) or key in ('sx1','sy1','sx2','sy2') else 'int64')
    if defect == 'clipped_multiplicity':
        tables['central_bgo_clusters']['multiplicity'][1] = 50
        tables['central_bgo_clusters']['problem_index'][1] = -3
        for count,channel in enumerate(range(5,55),start=1):
            theta_index=(channel-1)//32+1; phi_index=(channel-1)%32+1
            additions=dict(run=500,event=19,cluster_index=0,member_index=count,
                           crystal_id=100*theta_index+phi_index,channel=channel,digit_index=channel-1)
            for key,value in additions.items():
                tables['central_ca_members'][key]=np.append(tables['central_ca_members'][key],value)
            additions=dict(run=500,event=19,channel=channel,digit_index=channel-1,
                           theta=theta_index,phi=phi_index,adc=1,energy_GeV=.001,problem=0)
            for key,value in additions.items():
                tables['central_bgo_grid'][key]=np.append(tables['central_bgo_grid'][key],value)
    if defect == 'native_schema':
        tables['central_associations']['bgo'] = tables['central_associations']['bgo'].astype('float64')
    _table(files['central'], '', tables)
    # A genuine variable-length raw h70 TTree; photon slots are recovered from it.
    with ROOT.TFile(str(files['h70']), 'RECREATE') as root:
        tree = ROOT.TTree('h70', 'raw fixture')
        run, count = array('i',[1321]), array('i',[6])
        tree.Branch('Idrun',run,'Idrun/I'); tree.Branch('Nass_3',count,'Nass_3/I')
        buffers = {}
        for key, values, code in [('Itipo_track',types,'i'),('Eclusc_track',energy,'f'),
                                   ('Thet_centr_track',theta,'f'),('Phi_centr_track',phi,'f')]:
            buffers[key] = array(code, values)
            tree.Branch(key,buffers[key],f'{key}[Nass_3]/{"I" if code=="i" else "F"}')
        tree.Fill(); tree.Write()
    rawsha = _sha(files['h70'])
    with ROOT.TFile(str(files['observed']), 'RECREATE') as root:
        tree = ROOT.TTree('h85','preanalysis fixture')
        vectors = {k: ROOT.std.vector('ROOT::Math::PxPyPzEVector')() for k in ('gammas','protons')}
        for k,v in vectors.items(): tree.Branch(k,v)
        for p in photons: vectors['gammas'].push_back(ROOT.Math.PxPyPzEVector(*p))
        vectors['protons'].push_back(ROOT.Math.PxPyPzEVector(0.,0.,.1,1.))
        beam = ROOT.Math.PxPyPzEVector(0.,0.,1.2,1.2)
        tree.Branch('beam',beam)
        source = ROOT.std.string(str(files['h70'] if defect != 'wrong_raw_source' else tmp_path/'other.root'))
        tree.Branch('RawSourceFile',source)
        entry,run = array('q',[0]),array('i',[1321])
        tree.Branch('RawSourceEntry',entry,'RawSourceEntry/L'); tree.Branch('RunNumber',run,'RunNumber/I')
        tree.Fill(); tree.Write()
        ROOT.TNamed('preanalysis_provenance',json.dumps(dict(inputs=[dict(path=str(files['h70']),sha256=rawsha)]))).Write()
    identity = dict(source_sha256='a'*64,channel='eta_pi0',polarization='not_modeled')
    if defect == 'wrong_origin_source': identity['source_sha256'] = 'b'*64
    beammeta = dict(source_identity=identity)
    _table(files['beam_ledger'],'',dict(beam_events={k:np.array(v) for k,v in dict(run=[500],event=[19],source_entry=[7]).items()}),dict(metadata=beammeta))
    config = dict(acquisition_run=1321,response_source=dict(run=500),generation_provenance=beammeta)
    led = dict(run=np.array([500]),event=np.array([19]),source_entry=np.array([7]),h70_entry=np.array([0]))
    _table(files['h70_ledger'],'',dict(h70_events=led),dict(metadata=config))
    proof = dict(configuration=config,input_sha256={str(files[k]):_sha(files[k]) for k in ('central','beam_ledger')},
                 output_sha256={'ledger.root':_sha(files['h70_ledger']), 'raw/1998_uv/run1321.root':rawsha})
    if defect == 'wrong_provenance': proof['input_sha256'][str(files['central'])] = 'f'*64
    _table(files['h70_provenance'],'',{},dict(metadata=proof))
    retained = dict(origin_id=np.array(['a'*64+':7']), source_entry=np.array([7]),split=np.array([1]),
                    photons=photons[None], proton=np.array([[0.,0.,.1,1.]]),beam_energy=np.array([1.2]),
                    response_run=np.array([1321]), unchanged=np.array(['sentinel']))
    if defect == 'photon_order': retained['photons'] = photons[[1,0,2,3]][None]
    if defect == 'unmatched_origin':
        retained['origin_id'][0] = 'a'*64+':8'
        retained['source_entry'][0] = 8
    rp = tmp_path/'retained.npz'; np.savez(rp,**retained)
    manifest = dict(schema=1,retained=dict(path=rp.name,sha256=_sha(rp)),sources=[dict(cohort='fixture',
        files={k:dict(path=p.name,sha256=_sha(p)) for k,p in files.items()})])
    if defect == 'hash': manifest['sources'][0]['files']['central']['sha256'] = 'f'*64
    mp=tmp_path/'manifest.json'; mp.write_text(json.dumps(manifest))
    return mp, retained


def test_export_joins_original_slots_and_preserves_every_retained_array(tmp_path):
    manifest, original = _fixture(tmp_path)
    receipt = clusters.export_clusters(manifest,tmp_path/'out')
    with np.load(tmp_path/'out/predictions.npz',allow_pickle=False) as data:
        for key,value in original.items(): np.testing.assert_array_equal(data[key],value)
        np.testing.assert_array_equal(data['cluster_slot'],[[1,3,4,5]])
        np.testing.assert_array_equal(data['cluster_available'],[[True,True,True,False]])
        np.testing.assert_array_equal(data['cluster_multiplicity'][0,:3],[1,2,1])
        np.testing.assert_array_equal(data['cluster_old_shape_available'],[[False,True,False,False]])
        np.testing.assert_array_equal(data['cluster_new_shape_available'],[[True,True,False,False]])
        assert np.isnan(data['cluster_sx1'][0,[0,2,3]]).all()
        assert data['cluster_sx1'][0,1] == 2.
        assert np.isnan(data['cluster_sx2'][0,[2,3]]).all()
        assert data['cluster_sx2'][0,0] == 5.
    assert receipt['output']['sha256'] == _sha(tmp_path/'out/predictions.npz')
    stats=json.loads((tmp_path/'out/completeness.json').read_text())
    assert stats['total']['events'] == 1
    assert stats['total']['available_photons'] == 3
    assert stats['by_cohort_split']['fixture']['1']['missing_photons'] == 1
    with pytest.raises(FileExistsError): clusters.export_clusters(manifest,tmp_path/'out')


@pytest.mark.parametrize('defect,match',[
    ('duplicate_association','duplicate'), ('dangling_cluster','reference'),
    ('wrong_membership','member'), ('wrong_crystal','crystal'),
    ('wrong_grid_geometry','geometry'), ('native_schema','integer'),
    ('multiplicity','multiplicity'), ('bad_shape','shape'),
    ('wrong_native_order','native.*h70'), ('wrong_slot_type','four.*photon'),
    ('wrong_raw_source','raw source'), ('wrong_origin_source','missing.*origin'),
    ('wrong_provenance','provenance'), ('photon_order','photon.*parity'),
    ('unmatched_origin','missing.*origin'), ('hash','SHA-256')])
def test_invalid_source_chain_fails_without_publishing(tmp_path,defect,match):
    manifest,_ = _fixture(tmp_path,defect=defect)
    with pytest.raises(ValueError,match=match): clusters.export_clusters(manifest,tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_cli_publishes_bound_receipt(tmp_path):
    import subprocess
    import sys
    manifest,_ = _fixture(tmp_path)
    command = Path(__file__).resolve().parents[1]/'scripts/export_stage2_clusters.py'
    result = subprocess.run([sys.executable,str(command),'--manifest',str(manifest),
                             '--output',str(tmp_path/'cli')],capture_output=True,text=True)
    assert result.returncode == 0, result.stderr
    receipt=json.loads(result.stdout)
    assert receipt['retained']['sha256'] == _sha(tmp_path/'retained.npz')
    assert receipt['output']['sha256'] == _sha(tmp_path/'cli/predictions.npz')


def test_multiple_sources_preserve_retained_order_and_split_denominators(tmp_path):
    paths=[]; datasets=[]; sources=[]
    for index in range(2):
        directory=tmp_path/f'source{index}'; directory.mkdir()
        path,data=_fixture(directory,defect='wrong_origin_source' if index else None)
        if index:
            data['origin_id']=np.array(['b'*64+':7'])
        data['split']=np.array([2 if index else 0])
        source=json.loads(path.read_text())['sources'][0]
        source['cohort']=f'cohort{index}'
        for record in source['files'].values():
            record['path']=f'source{index}/'+record['path']
        sources.append(source); datasets.append(data)
    retained={key:np.concatenate([datasets[1][key],datasets[0][key]]) for key in datasets[0]}
    retained_path=tmp_path/'combined.npz'; np.savez(retained_path,**retained)
    manifest=tmp_path/'combined.json'
    manifest.write_text(json.dumps(dict(schema=1,retained=dict(path='combined.npz',sha256=_sha(retained_path)),sources=sources)))
    clusters.export_clusters(manifest,tmp_path/'out')
    with np.load(tmp_path/'out/predictions.npz',allow_pickle=False) as output:
        np.testing.assert_array_equal(output['origin_id'],retained['origin_id'])
        np.testing.assert_array_equal(output['split'],[2,0])
        np.testing.assert_array_equal(output['cluster_source_index'],[[1]*4,[0]*4])
    stats=json.loads((tmp_path/'out/completeness.json').read_text())
    assert stats['total']['events'] == 2
    assert stats['by_cohort_split']['cohort0']['0']['photons'] == 4
    assert stats['by_cohort_split']['cohort1']['2']['missing_photons'] == 1


def test_good_native_multiplicity_clipping_preserves_all_51_member_references(tmp_path):
    manifest,_=_fixture(tmp_path,defect='clipped_multiplicity')
    clusters.export_clusters(manifest,tmp_path/'out')
    with np.load(tmp_path/'out/predictions.npz',allow_pickle=False) as output:
        assert output['cluster_multiplicity'][0,0] == 50
        assert output['cluster_available'][0,0]
    native=clusters.audit_native_clusters(tmp_path/'central.root')
    assert native['members'] == 54
