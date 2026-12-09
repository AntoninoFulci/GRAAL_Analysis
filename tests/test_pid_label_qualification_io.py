"""I/O gates use synthetic bytes/ROOT only, including protected-role opener spies."""
from array import array
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[1]
ROLES = {'1321': 'training', '1324': 'tuning', '1325': 'calibration', '1326': 'calibration',
         '1328': 'test', '1329': 'test', '1322': 'excluded'}


@pytest.fixture
def io():
    path = REPO / 'scripts/qualify_pid_labels.py'
    assert path.exists(), 'Task 1 I/O module is not implemented'
    spec = importlib.util.spec_from_file_location('qualification_io_test', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module; spec.loader.exec_module(module)
    return module


def record(path, run=1321, role='training', **extra):
    return dict(canonical_path=str(path), aliases=[], run=run, role=role,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), size_bytes=path.stat().st_size,
                prior_pid_use='synthetic only', **extra)


def manifest(records):
    return dict(schema=1, role_map=dict(ROLES), inputs=records, pilot=dict(chunk_size=1024,
        max_entries_per_run=32768, windows={'1321': [[0, 8192], [146403, 154595],
        [292806, 300998], [439209, 447401]], '1324': [[0, 8192], [162001, 170193],
        [324003, 332195], [486004, 494196]]}, known_entry_counts={'1321': 585613, '1324': 648006}))


def write_manifest(tmp_path, data):
    path = tmp_path / 'split.json'; path.write_text(json.dumps(data)); return path


@pytest.mark.parametrize('run,role', [(1325, 'calibration'), (1326, 'calibration'),
    (1328, 'test'), (1329, 'test'), (1322, 'excluded'), (9999, 'unknown')])
def test_protected_roles_rejected_before_open(io, tmp_path, monkeypatch, run, role):
    raw = tmp_path / 'misleading.root'; raw.write_bytes(b'protected synthetic payload')
    data = manifest([record(raw, run, role)])
    calls = []
    monkeypatch.setattr(io, '_open_root', lambda path: calls.append(path))
    monkeypatch.setattr(io, '_hash_file', lambda path, deadline=None: calls.append(path))
    with pytest.raises(ValueError):
        io.authorize_inputs(data, [raw])
    assert calls == []


def test_role_unknown_path_and_protected_symlink_denied_before_hash(io, tmp_path, monkeypatch):
    protected = tmp_path / 'run1328.root'; protected.write_bytes(b'protected')
    alias = tmp_path / 'run1321.root'; alias.symlink_to(protected)
    data = manifest([record(protected, 1328, 'test')])
    calls = []; monkeypatch.setattr(io, '_hash_file', lambda path, deadline=None: calls.append(path))
    with pytest.raises(ValueError): io.authorize_inputs(data, [alias])
    unknown = tmp_path / 'unknown.root'; unknown.write_bytes(b'unknown')
    with pytest.raises(ValueError): io.authorize_inputs(data, [unknown])
    assert calls == []


def test_copy_cannot_cross_roles(io, tmp_path):
    first = tmp_path / 'a.root'; second = tmp_path / 'b.root'
    first.write_bytes(b'copy'); second.write_bytes(b'copy')
    data = manifest([record(first), record(second, 1324, 'tuning')])
    with pytest.raises(ValueError, match='content identity'):
        io.authorize_inputs(data, [first])


def test_copy_same_content_collapse_and_aliases_immutable(io, tmp_path):
    first = tmp_path / 'a.root'; second = tmp_path / 'b.root'
    first.write_bytes(b'copy'); second.write_bytes(b'copy')
    data = manifest([record(first), record(second)])
    identities = io.authorize_inputs(data, [first, second, first])
    assert len(identities) == 1
    assert set(identities[0].aliases) == {str(first.resolve()), str(second.resolve())}


def test_copy_same_resolved_path_conflicting_run_denied(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    link = tmp_path / 'b.root'; link.symlink_to(raw)
    data = manifest([record(raw), record(link, 1324, 'tuning')])
    with pytest.raises(ValueError): io.authorize_inputs(data, [raw])


def test_role_filename_run_disagreement(io, tmp_path):
    raw = tmp_path / 'run1325.root'; raw.write_bytes(b'synthetic')
    with pytest.raises(ValueError, match='run disagreement'):
        io.authorize_inputs(manifest([record(raw)]), [raw])


def test_identity_hash_mismatch_missing_and_mutation(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'first')
    data = manifest([record(raw)])
    raw.write_bytes(b'other')
    with pytest.raises(ValueError, match='hash mismatch'):
        io.authorize_inputs(data, [raw])
    raw.unlink()
    with pytest.raises((FileNotFoundError, ValueError)): io.authorize_inputs(data, [raw])


def test_identity_manifest_exact_role_policy_and_windows(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'synthetic')
    data = manifest([record(raw)])
    data['role_map']['1328'] = 'training'
    with pytest.raises(ValueError, match='role map'): io.load_split(write_manifest(tmp_path, data))
    data = manifest([record(raw)]); data['pilot']['windows']['1321'][0] = [0, 8193]
    with pytest.raises(ValueError, match='pilot'): io.load_split(write_manifest(tmp_path, data))


def test_metadata_only_does_not_open_root_or_hash(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'not even ROOT')
    split = write_manifest(tmp_path, manifest([record(raw)])); output = tmp_path / 'metadata'
    calls = []
    monkeypatch.setattr(io, '_open_root', lambda path: calls.append(path))
    monkeypatch.setattr(io, '_hash_file', lambda path, deadline=None: calls.append(path))
    assert io.main(['--manifest', str(split), '--inputs', str(raw), '--output-dir', str(output),
                    '--metadata-only', '--max-runtime-seconds', '300']) == 0
    result = json.loads((output / 'metadata.json').read_text())
    assert result['input_verification'] == 'manifest_and_stat_only'
    assert result['root_payload_opened'] is False
    assert result['stage'] == 'task1_metadata_only'
    assert calls == []
    assert not (output / 'qualification.json').exists()
    assert not (output / 'labels.jsonl').exists()


def test_metadata_no_overwrite_and_source_alias_denied(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    split = write_manifest(tmp_path, manifest([record(raw)]))
    out = tmp_path / 'out'; out.mkdir(); (out / 'keep').write_text('preserve')
    args = ['--manifest', str(split), '--inputs', str(raw), '--metadata-only', '--output-dir']
    assert io.main(args + [str(out)]) != 0
    assert (out / 'keep').read_text() == 'preserve'
    assert io.main(args + [str(tmp_path)]) != 0
    assert io.main(args + [str(raw)]) != 0


def test_metadata_missing_input_no_discovery(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    split = write_manifest(tmp_path, manifest([record(raw)])); raw.unlink()
    calls = []; monkeypatch.setattr(io, '_open_root', lambda p: calls.append(p))
    assert io.main(['--manifest', str(split), '--inputs', str(raw), '--output-dir', str(tmp_path / 'out'),
                    '--metadata-only']) != 0
    assert not (tmp_path / 'out' / 'metadata.json').exists()
    assert calls == []


def test_metadata_cli_rejects_wrong_payload_hash_before_root(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    split = write_manifest(tmp_path, manifest([record(raw)]))
    calls = []; monkeypatch.setattr(io, '_open_root', lambda p: calls.append(p))
    monkeypatch.setattr(io, '_hash_file', lambda path,deadline=None: '0'*64)
    assert io.main(['--manifest', str(split), '--inputs', str(raw), '--output-dir', str(tmp_path / 'pilot')]) != 0
    assert not (tmp_path / 'pilot').exists()
    assert calls == []


def tiny_root(path):
    import ROOT
    file = ROOT.TFile(str(path), 'RECREATE'); tree = ROOT.TTree('h70', 'synthetic identity only')
    run = array('I', [1321]); number = array('I', [0]); signal = array('f', [123.])
    tree.Branch('Idrun', run, 'Idrun/i'); tree.Branch('Idevt', number, 'Idevt/i')
    tree.Branch('ForbiddenSignal', signal, 'ForbiddenSignal/F')
    for i in range(4): number[0] = i; tree.Fill()
    tree.Write(); file.Close()


def test_identity_real_root_bounded_chunks_and_provenance(io, tmp_path):
    raw = tmp_path / 'tiny.root'; tiny_root(raw)
    data = manifest([record(raw)])
    source = io.authorize_inputs(data, [raw])[0]
    provenance = {}
    chunks = list(io.read_identity_chunks(source, [(0, 2), (3, 4)], expected_entries=4,
                                          chunk_size=1, provenance=provenance))
    assert [start for start, rows in chunks] == [0, 1, 3]
    assert [row['Idevt'] for _, rows in chunks for row in rows] == [0, 1, 3]
    assert all('ForbiddenSignal' not in row for _, rows in chunks for row in rows)
    assert provenance['entries'] == 4 and provenance['root_uuid']
    assert provenance['historical_build_link'] == 'unestablished'
    assert provenance['completed_ranges'] == [[0, 1], [1, 2], [3, 4]]


def test_role_real_root_protected_gate_spy(io, tmp_path, monkeypatch):
    raw = tmp_path / 'holdout.root'; tiny_root(raw)
    data = manifest([record(raw, 1328, 'test')])
    calls = []; original = io._open_root
    def spy(path): calls.append(path); return original(path)
    monkeypatch.setattr(io, '_open_root', spy)
    with pytest.raises(ValueError): io.authorize_inputs(data, [raw])
    assert calls == []


def test_identity_chunk_invalid_ranges_and_postread_mutation(io, tmp_path):
    raw = tmp_path / 'tiny.root'; tiny_root(raw)
    source = io.authorize_inputs(manifest([record(raw)]), [raw])[0]
    for windows in [[(0, 5)], [(0, 2), (1, 3)], [(-1, 1)], [(2, 2)]]:
        with pytest.raises(ValueError):
            list(io.read_identity_chunks(source, windows, expected_entries=4))
    iterator = io.read_identity_chunks(source, [(0, 2)], expected_entries=4, chunk_size=1)
    next(iterator)
    with raw.open('ab') as stream: stream.write(b'mutation')
    with pytest.raises(ValueError, match='mutat'):
        list(iterator)


def test_identity_root_run_disagreement(io, tmp_path):
    raw = tmp_path / 'tiny.root'; tiny_root(raw)
    source = io.authorize_inputs(manifest([record(raw, 1324, 'tuning')]), [raw])[0]
    with pytest.raises(ValueError, match='run disagreement'):
        list(io.read_identity_chunks(source, [(0, 1)], expected_entries=4))


def test_metadata_watchdog_failure_has_no_success_report(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    split = write_manifest(tmp_path, manifest([record(raw)])); output = tmp_path / 'out'
    ticks = iter([0., 1000., 1001., 1002.])
    monkeypatch.setattr(io.time, 'monotonic', lambda: next(ticks, 1002.))
    assert io.main(['--manifest', str(split), '--inputs', str(raw), '--output-dir', str(output),
                    '--metadata-only']) != 0
    assert not (output / 'metadata.json').exists()
    failure = json.loads((tmp_path / 'out.failed' / 'failure.json').read_text())
    assert failure['status'] == 'incomplete'


def test_metadata_subprocess_cli_uses_repository_runtime(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    split = write_manifest(tmp_path, manifest([record(raw)])); output = tmp_path / 'out'
    result = subprocess.run([sys.executable, str(REPO / 'scripts/qualify_pid_labels.py'),
        '--manifest', str(split), '--inputs', str(raw), '--output-dir', str(output), '--metadata-only'],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads((output / 'metadata.json').read_text())['inputs'][0]['run'] == 1321


def test_copy_declared_alias_must_match_content_even_when_not_requested(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'first')
    alias = tmp_path / 'b.root'; alias.write_bytes(b'other')
    item = record(raw); item['aliases'] = [str(alias)]
    with pytest.raises(ValueError, match='hash mismatch'):
        io.authorize_inputs(manifest([item]), [raw])


def test_identity_hash_only_once_per_inode_and_all_gates_precede_hash(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'same')
    link = tmp_path / 'b.root'; link.hardlink_to(raw)
    data = manifest([record(raw), record(link)])
    calls = []; original = io._hash_file
    def spy(path, deadline=None): calls.append(path); return original(path, deadline)
    monkeypatch.setattr(io, '_hash_file', spy)
    assert len(io.authorize_inputs(data, [raw, link])) == 1
    assert len(calls) == 1
    protected = tmp_path / 'holdout.root'; protected.write_bytes(b'protected')
    data['inputs'].append(record(protected, 1328, 'test')); calls.clear()
    with pytest.raises(ValueError): io.authorize_inputs(data, [raw, protected])
    assert calls == []


def test_identity_chunk_rejects_malformed_entry_count(io, tmp_path):
    raw = tmp_path / 'tiny.root'; tiny_root(raw)
    source = io.authorize_inputs(manifest([record(raw)]), [raw])[0]
    with pytest.raises(ValueError):
        list(io.read_identity_chunks(source, [(0, 1)], expected_entries='4'))


def test_identity_frozen_manifest_six_actual_identities(io):
    split = io.load_split(REPO / 'config/support/pid_label_split_20261113.json')
    assert [(r['run'], r['role']) for r in split['inputs']] == [(1321, 'training'), (1324, 'tuning'),
        (1325, 'calibration'), (1326, 'calibration'), (1328, 'test'), (1329, 'test')]
    # The evidence is metadata-only: tests never touch the actual raw inputs.
    assert len({r['sha256'] for r in split['inputs']}) == 6


def test_identity_production_entrycount_requires_frozen_windows_before_open(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'synthetic bytes')
    source = io.authorize_inputs(manifest([record(raw)]), [raw])[0]
    calls = []; monkeypatch.setattr(io, '_open_root', lambda p: calls.append(p))
    with pytest.raises(ValueError, match='frozen'):
        list(io.read_identity_chunks(source, [(0, 1)], expected_entries=585613))
    assert calls == []


def test_copy_symlink_alias_spelling_retained_in_identity(io, tmp_path):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    alias = tmp_path / 'linked.root'; alias.symlink_to(raw)
    source = io.authorize_inputs(manifest([record(raw)]), [alias])[0]
    assert source.canonical_path == str(raw)
    assert str(alias) in source.aliases


def test_role_misleading_requested_symlink_run_denied_before_hash(io, tmp_path, monkeypatch):
    raw = tmp_path / 'a.root'; raw.write_bytes(b'payload')
    alias = tmp_path / 'run1328.root'; alias.symlink_to(raw)
    calls = []; monkeypatch.setattr(io, '_hash_file', lambda p, deadline=None: calls.append(p))
    with pytest.raises(ValueError, match='run disagreement'):
        io.authorize_inputs(manifest([record(raw)]), [alias])
    assert calls == []


@pytest.fixture
def control_io(io):
    assert hasattr(io, 'read_control_chunks'), 'Task 2 bounded control reader missing'
    assert hasattr(io, 'diagnostic_records'), 'Task 2 event record stream missing'
    assert hasattr(io, 'json_value'), 'Task 2 strict JSON converter missing'
    return io


def control_root(path):
    import ROOT
    # Float32/uint8 counted leaves and fixed matrix widths match the measured
    # development schema in the preserved aggregates, not a new RNTuple schema.
    spec = importlib.util.spec_from_file_location('task2_synthetic_fixture', REPO/'tests/test_pid_label_qualification.py')
    fixture = importlib.util.module_from_spec(spec); spec.loader.exec_module(fixture)
    row = fixture.event()
    row.update(Ncstrip=1, Eg_tag_strip=[1.], Eclusc_track=[0., 0.],
               Dedx_track=[float('nan'), 0.], T_bar_track=[0., 0.], De_trf=[0., float('nan')], Tof_trf=[0., 0.])
    rows = [dict(row, Idevt=i) for i in range(3)]
    rows[1] = dict(rows[1], Itipo_track=[11, 14])
    rows[2] = dict(rows[2], Eg_tag_strip=[float('nan')])
    counts = {
        'Nass_3': ['Itipo_track','Iass_3','I_bar_track','Thet_centr_track','Phi_centr_track',
                   'Eclusc_track','Dedx_track','T_bar_track'],
        'Nparf': ['Index_trf','Theta_trf','Phi_trf','Tof_trf','De_trf'],
        'N_traf': ['Iass_trf','Ind_traf'],
        'Nbclus': ['Mclus','Tetclus','Phiclus'], 'Nbclus_sp': ['Mclus_sp','Tetclus_sp','Phiclus_sp'],
        'Nbar': ['Ibar'], 'Nb_traces_cyl': ['Teta_trace_cyl','Phi_trace_cyl'],
        'Nppln2': ['X_pc','Y_pc'], 'M_wal': ['Wal_par'], 'Nshow': ['Tetshow','Phishow'],
        'Ncstrip': ['Eg_tag_strip']}
    by_field = {name: count for count,names in counts.items() for name in names}
    integer_arrays = {'Itipo_track','Iass_3'}
    unsigned_arrays = {'I_bar_track','Ibar','Index_trf','Iass_trf','Ind_traf'}
    char_arrays = {'Mclus','Mclus_sp'}
    buffers = {}
    file = ROOT.TFile(str(path),'RECREATE')
    tree = ROOT.TTree('h70','synthetic measured-schema controls')
    for name,value in row.items():
        if isinstance(value,list):
            width = len(value[0]) if isinstance(value[0],list) else 1
            code,leaf = ('i','I') if name in integer_arrays else ('B','b') if name in unsigned_arrays else ('b','B') if name in char_arrays else ('f','F')
            buffer = array(code,[0]*(len(value)*width))
            suffix = f'[{width}]' if width > 1 else ''
            tree.Branch(name,buffer,f'{name}[{by_field[name]}]{suffix}/{leaf}')
        else:
            code,leaf = ('I','i') if name in ('Idrun','Idevt') else ('i','I')
            buffer = array(code,[0])
            tree.Branch(name,buffer,f'{name}/{leaf}')
        buffers[name] = buffer
    for data in rows:
        for name,value in data.items():
            values = [v for part in value for v in part] if isinstance(value,list) and isinstance(value[0],list) else value if isinstance(value,list) else [value]
            for index,v in enumerate(values):
                buffers[name][index] = v
        tree.Fill()
    tree.Write(); file.Close()


def test_kinematic_synthetic_root_chunk_invariance_strict_json(control_io, tmp_path):
    io = control_io
    raw = tmp_path/'synthetic.root'; control_root(raw)
    source, = io.authorize_inputs(manifest([record(raw)]), [raw])
    products = []
    for size in (1, 2):
        provenance = {}
        chunks = io.read_control_chunks(source, [(0,3)], expected_entries=3,
                                         chunk_size=size, provenance=provenance)
        records = list(io.diagnostic_records(source, chunks))
        payload = io.json_value(records)
        encoded = json.dumps(payload, allow_nan=False, sort_keys=True)
        assert len(records) == 3
        assert [r['event'].source_entry for r in records] == [0,1,2]
        assert sum(len(r['audits']) for r in records) == 12
        assert len(records[0]['controls']) == 4  # all C(4,3) triples
        assert records[2]['controls'][0].issues == ('invalid_beam',)
        assert records[0]['signals'][0]['signals']['dedx']['status'] == 'nonfinite'
        assert records[0]['signals'][2]['signals']['energy']['status'] == 'absent'
        keys = [(h.channel, h.candidate_keys, h.photon_keys) for r in records for h in r['controls']]
        assert len(keys) == len(set(keys))
        assert provenance['root_payload_opened'] and 'Eg_tag_strip' in provenance['branches']
        products.append(encoded)
    assert products[0] == products[1]


@pytest.mark.parametrize('run,role', [(1325,'calibration'),(1328,'test')])
def test_kinematic_control_reader_holdout_denied_before_opener(control_io, tmp_path, monkeypatch, run, role):
    io = control_io
    raw = tmp_path/'protected.root'; raw.write_bytes(b'synthetic')
    source = io.q.InputIdentity('a'*64,str(raw),(),run,role,9,'synthetic')
    def blocked(path):
        pytest.fail('protected ROOT opener reached')
    monkeypatch.setattr(io,'_open_root',blocked)
    with pytest.raises(ValueError, match='protected'):
        list(io.read_control_chunks(source, [(0,1)], expected_entries=1))


def test_kinematic_stream_duplicate_event_fails_and_deadline_checked(control_io):
    io = control_io
    source=io.q.InputIdentity('a'*64,'/synthetic',(),1321,'training',1,'synthetic')
    row=dict(Idrun=1321,Idevt=7,Ncstrip=0,Eg_tag_strip=[])
    with pytest.raises(ValueError,match='duplicate event'):
        list(io.diagnostic_records(source, [(0,[row]),(0,[row])]))
    with pytest.raises(TimeoutError):
        list(io.diagnostic_records(source, [(0,[row])], deadline=0.))


def test_kinematic_empty_candidate_event_retains_beam_failure(control_io):
    io = control_io
    source=io.q.InputIdentity('a'*64,'/synthetic',(),1321,'training',1,'synthetic')
    row=dict(Idrun=1321,Idevt=7,Nass_3=0,Nparf=0,Ncstrip=2,Eg_tag_strip=[1.,2.])
    record, = list(io.diagnostic_records(source, [(0,[row])]))
    assert 'tagger_not_exactly_one' in record['event_issues']
    assert record['audits'] == []


def test_kinematic_reader_records_measured_branch_schema(control_io, tmp_path):
    io=control_io
    raw=tmp_path/'synthetic.root'; control_root(raw)
    source,=io.authorize_inputs(manifest([record(raw)]),[raw])
    provenance={}
    list(io.read_control_chunks(source,[(0,3)],expected_entries=3,provenance=provenance))
    assert provenance['branch_types']['Eg_tag_strip'] == 'float[]'
    assert provenance['branch_types']['Iass_3'] == 'int32_t[][3]'
    assert provenance['branch_types']['Index_trf'] == 'uint8_t[]'


def test_kinematic_event_record_keeps_replay_inputs(control_io):
    io=control_io
    source=io.q.InputIdentity('a'*64,'/synthetic',(),1321,'training',1,'synthetic')
    row=dict(Idrun=1321,Idevt=7,Nass_3=0,Nparf=0,Ncstrip=2,Eg_tag_strip=[1.,2.])
    result,=list(io.diagnostic_records(source,[(0,[row])]))
    assert [v['value'] for v in result['kinematic_inputs']['beam']['taggers_gev']]==[1.,2.]
    assert result['kinematic_inputs']['objects']==()


def test_statistics_pilot_watchdog_during_hash_no_final(io,tmp_path,monkeypatch):
    raw=tmp_path/'tiny.root'; raw.write_bytes(b'synthetic')
    split=write_manifest(tmp_path,manifest([record(raw)])); output=tmp_path/'pilot'
    def expired(path,deadline=None): raise TimeoutError('synthetic hash expiry')
    monkeypatch.setattr(io,'_hash_file',expired)
    assert io.main(['--manifest',str(split),'--inputs',str(raw),'--output-dir',str(output)])!=0
    failure=json.loads((tmp_path/'pilot.failed'/'failure.json').read_text())
    assert failure['status']=='incomplete' and failure['stage']=='hash_authorization'
    assert not (output/'qualification.json').exists()


def test_statistics_root_pipeline_chunk_equivalence(control_io,tmp_path):
    io=control_io
    raw=tmp_path/'synthetic.root'; control_root(raw)
    source,=io.authorize_inputs(manifest([record(raw)]),[raw])
    results=[]
    for size in (1,2):
        records=list(io.diagnostic_records(source,io.read_control_chunks(source,[(0,3)],expected_entries=3,chunk_size=size)))
        results.append(io.q.summarize_controls([h for r in records for h in r['controls']],20261113))
    assert results[0]==results[1]


@pytest.mark.parametrize('stage',['bounded_reads','event_bootstrap_and_mixing','publication'])
def test_statistics_watchdog_preserves_progress_without_final(io,tmp_path,monkeypatch,stage):
    raw=tmp_path/'tiny.root'; raw.write_bytes(b'synthetic')
    split=write_manifest(tmp_path,manifest([record(raw)])); output=tmp_path/'pilot'
    def expire(sources,manifest,staging,deadline,progress):
        progress.update(stage=stage,completed_ranges={'1321':[[0,2]]},counters={'events':2,'hypotheses':4})
        (staging/'qualification.json').write_text('{}')
        (staging/'summary.json').write_text('{}')
        raise TimeoutError('synthetic stage expiry')
    monkeypatch.setattr(io,'run_pilot',expire)
    assert io.main(['--manifest',str(split),'--inputs',str(raw),'--output-dir',str(output)])!=0
    failed=tmp_path/'pilot.failed'
    failure=json.loads((failed/'failure.json').read_text())
    assert failure['stage']==stage and failure['completed_ranges']=={'1321':[[0,2]]}
    assert failure['counters']['hypotheses']==4
    assert not (output/'qualification.json').exists()
    assert not (failed/'qualification.json').exists() and not (failed/'summary.json').exists()


def test_statistics_synthetic_root_full_publication(control_io,tmp_path,monkeypatch):
    io=control_io
    raw=tmp_path/'synthetic.root'; control_root(raw)
    data=manifest([record(raw)])
    windows={'1321':[[0,3]],'1324':[[0,3]]}; counts={'1321':3,'1324':3}
    monkeypatch.setattr(io.q,'PILOT_WINDOWS',windows); monkeypatch.setattr(io.q,'KNOWN_ENTRY_COUNTS',counts)
    data['pilot'].update(windows=windows,known_entry_counts=counts)
    split=write_manifest(tmp_path,data); output=tmp_path/'pilot'
    assert io.main(['--manifest',str(split),'--inputs',str(raw),'--output-dir',str(output)])==0
    result=json.loads((output/'qualification.json').read_text())
    assert result['status']=='complete' and result['labels_published'] is False
    assert len((output/'candidate_hypotheses.jsonl').read_text().splitlines())==3
    assert (output/'report.md').exists() and (output/'audit.json').exists() and (output/'execution.json').exists()
    assert (output/'response_evidence.json').exists()
    summary=json.loads((output/'summary.json').read_text())
    assert summary['bootstrap']['events_per_run']=={'1321':3}
    assert summary['bootstrap']['event_universe']=='explicit_audited_events'
    for name,domain in result['domains'].items():
        stability=domain['conditional_stability']
        support=[dict(slot=item['slot'],hypotheses=item['joint_residual_comparison']['finite_paired_hypotheses'])
                 for item in summary['domains'][name]['mixing']]
        assert stability['comparable_support_by_slot']==support
        assert stability['measured_slots']==[item['slot'] for item in support if item['hypotheses']>0]
        if not any(item['hypotheses'] for item in support):
            assert stability['status']=='unavailable' and stability['reason']
    assert not (output/'controls.jsonl').exists()
    assert (output/'protocol.json').exists() and (output/'summary.json').exists()
    assert not (output/'labels.jsonl').exists() and not output.with_name('pilot.incomplete').exists()


def test_statistics_historical_overlap_uses_four_actual_windows(io):
    result=io.historical_overlap(1321,io.q.PILOT_WINDOWS['1321'])
    assert result['historical_windows']==[[0,1024],[146403,147427],[292806,293830],[439209,440233]]
    assert result['overlapping_entries']==4096 and result['additional_declared_entries']==28672
    assert result['historical_windows']!=[[0,4096]]


@pytest.mark.parametrize('output_exists',[False,True])
def test_statistics_staging_collision_preserves_other_invocation(io,tmp_path,monkeypatch,output_exists):
    raw=tmp_path/'tiny.root'; raw.write_bytes(b'synthetic development bytes')
    split=write_manifest(tmp_path,manifest([record(raw)])); output=tmp_path/'pilot'
    if output_exists:
        output.mkdir()
    staging=tmp_path/'pilot.incomplete'; staging.mkdir()
    original={name:('other invocation '+name).encode() for name in
              ('qualification.json','summary.json','report.md','audit.json','execution.json','owner.marker')}
    original['nested/owner.bin']=bytes(range(256))
    for name,payload in original.items():
        path=staging/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(payload)
    inode=staging.stat().st_ino
    calls=[]
    monkeypatch.setattr(io,'_hash_file',lambda *args,**kwargs:calls.append('hash'))
    monkeypatch.setattr(io,'_open_root',lambda *args,**kwargs:calls.append('ROOT'))
    result=io.main(['--manifest',str(split),'--inputs',str(raw),'--output-dir',str(output)])
    assert result!=0 and calls==[]
    assert staging.exists() and staging.stat().st_ino==inode
    assert {str(path.relative_to(staging)):path.read_bytes() for path in staging.rglob('*') if path.is_file()}==original
    assert not (tmp_path/'pilot.failed').exists()
    assert output.exists()==output_exists
    if output_exists:
        assert list(output.iterdir())==[]
