from pathlib import Path
import hashlib
import json
import shutil

import pytest
import numpy as np
import ROOT
import uproot
import awkward as ak

from scripts import run_preanalysis


@pytest.mark.parametrize('branch', ['RunNumber', 'Polarization'])
def test_shard_rejects_misassigned_events_with_unchanged_total(branch):
    raw = dict(Idrun=np.array([811, 811, 812]), Ipol=np.array([1, 1, 2]),
               Ncstrip=np.array([1, 0, 2]))
    converted = dict(RunNumber=np.array([811, 812]), Polarization=np.array([1, 2]))
    run_preanalysis._validate_tagged_states(raw, converted)
    converted[branch] = converted[branch][::-1]
    with pytest.raises(ValueError, match=branch):
        run_preanalysis._validate_tagged_states(raw, converted)


def _empty_h70(path, metadata=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with uproot.recreate(path) as source:
        source.mktree('h70', {'Idrun': 'uint32', 'Ipol': 'uint8', 'Ncstrip': 'int32'})
        if metadata is not None:
            source['metadata'] = json.dumps(metadata)


@pytest.mark.parametrize('marker,requested,resolved', [
    (None, 'auto', 'data_period'),
    ({'mode': 'measured_h70_diagnostic'}, 'auto', 'legacy_mc_etadeu_ow'),
    ({'mode': 'measured_h70_diagnostic'}, 'data_period', 'data_period'),
    ({'mode': 'another_producer'}, 'auto', 'data_period'),
])
def test_forward_pid_policy_resolution_and_provenance(tmp_path, monkeypatch, marker, requested, resolved):
    raw = tmp_path / 'raw' / '1998_uv'
    source = raw / 'arbitrary-name.root'
    _empty_h70(source, marker)
    tasks = []
    merged = []

    def convert(task):
        tasks.append(task)
        return {'source': str(task[0]), 'shard': str(task[1]), 'input': 0,
                'written': 0, 'skipped_no_tagger': 0, 'input_run_states': []}

    monkeypatch.setattr(run_preanalysis, '_convert', convert)
    monkeypatch.setattr(run_preanalysis, '_merge', lambda path, rows, metadata: merged.append(metadata))
    output = tmp_path / 'out'
    manifest = run_preanalysis.run(raw.parent, output, forward_pid_policy=requested)
    policy = merged[0]['forward_pid_policy']
    assert policy['name'] == resolved
    assert policy['requested'] == requested
    assert tasks[0][5] == resolved
    assert policy['input_kind'] == ('geant4_mc' if marker and marker.get('mode') == 'measured_h70_diagnostic' else 'data')
    assert manifest['forward_pid_policies']['1998_uv'] == policy
    assert json.loads((output / 'preanalysis_manifest.json').read_text())['forward_pid_policies']['1998_uv'] == policy
    assert manifest['inputs'][0]['sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    source_names = {Path(item['path']).name for item in manifest['sources']}
    assert {'LegacyForwardPid.h', 'PidBoundary.h'} <= source_names
    if resolved == 'legacy_mc_etadeu_ow':
        assert policy['algorithm'] == 'legacy_binary32_nearest_300'
        assert policy['precedence'] == 'pion_first'
        assert policy['charged_masks'] == [6, 7]
        assert len(policy['cut_sources']) == 2
        for item in policy['cut_sources']:
            assert item['sha256'] == hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()
        assert {'proton_ow_sim.json', 'pion_ow_sim.json'} <= source_names
        assert all('/docs/reference/fortran/' not in item['path'] for item in manifest['sources'])
    else:
        assert policy['algorithm'] == 'TCutG'
        if policy['input_kind'] == 'data':
            assert 'cut_2d.F' not in source_names


@pytest.mark.parametrize('forward,central,expected_forward,expected_central', [
    ('auto', 'auto', 'legacy_mc_etadeu_ow', 'legacy_mc_etadeu_bgo'),
    ('data_period', 'auto', 'data_period', 'legacy_mc_etadeu_bgo'),
    ('auto', 'data_period', 'legacy_mc_etadeu_ow', 'data_period'),
    ('data_period', 'data_period', 'data_period', 'data_period'),
])
def test_independent_central_forward_mc_policy_provenance(
        tmp_path, monkeypatch, forward, central, expected_forward, expected_central):
    raw = tmp_path / 'raw' / '1998_uv'
    _empty_h70(raw / 'arbitrary.root', {'mode': 'measured_h70_diagnostic'})
    tasks, merged = [], []

    def convert(task):
        tasks.append(task)
        return {'source': str(task[0]), 'shard': str(task[1]), 'input': 0,
                'written': 0, 'skipped_no_tagger': 0, 'input_run_states': []}

    monkeypatch.setattr(run_preanalysis, '_convert', convert)
    monkeypatch.setattr(run_preanalysis, '_merge', lambda path, rows, metadata: merged.append(metadata))
    manifest = run_preanalysis.run(raw.parent, tmp_path / 'out',
                                  forward_pid_policy=forward, central_pid_policy=central)
    central_metadata = merged[0]['central_pid_policy']
    assert tasks[0][5:] == (expected_forward, expected_central)
    assert merged[0]['forward_pid_policy']['central_pid_policy'] == expected_central
    assert central_metadata == manifest['central_pid_policies']['1998_uv']
    assert central_metadata['name'] == expected_central
    assert central_metadata['requested'] == central
    assert central_metadata['input_kind'] == 'geant4_mc'
    assert central_metadata['precedence'] == 'proton_first'
    assert central_metadata['charged_types'] == [13, 14]
    source_names = {Path(item['path']).name for item in manifest['sources']}
    if expected_central == 'legacy_mc_etadeu_bgo':
        assert central_metadata['algorithm'] == 'legacy_binary32_nearest_300'
        assert {Path(item['path']).name for item in central_metadata['cut_sources']} == {
            'proton_bgo_sim.json', 'pion_bgo_sim.json'}
        assert {'proton_bgo_sim.json', 'pion_bgo_sim.json'} <= source_names
        assert all('/docs/reference/fortran/' not in item['path'] for item in manifest['sources'])
        for item in central_metadata['cut_sources']:
            assert item['sha256'] == hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()
    else:
        assert central_metadata['algorithm'] == 'TCutG'
        assert central_metadata['historical_comparison_override']
        assert 'check_cut_2d_bgo.F' not in source_names


def test_mc_central_pid_requires_embedded_marker(tmp_path):
    raw = tmp_path / 'geant4-simulation' / '1998_uv'
    _empty_h70(raw / 'run1321.root')
    with pytest.raises(ValueError, match='marker'):
        run_preanalysis.run(raw.parent, tmp_path / 'out', central_pid_policy='legacy_mc_etadeu_bgo')
    assert not (tmp_path / 'out').exists()


def test_central_pid_rejects_unknown_policy(tmp_path):
    with pytest.raises(ValueError, match='policy'):
        run_preanalysis.run(tmp_path, tmp_path / 'out', central_pid_policy='legacy_guess')


def test_central_source_change_aborts_publication(tmp_path, monkeypatch):
    raw = tmp_path / 'raw' / '1998_uv'
    _empty_h70(raw / 'run1321.root', {'mode': 'measured_h70_diagnostic'})
    original_base = run_preanalysis.MC_CUT_DIRECTORY
    copied_base = tmp_path / 'modern-pid'
    for source in run_preanalysis._legacy_central_pid_sources():
        target = copied_base / source.relative_to(original_base)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    monkeypatch.setattr(run_preanalysis, 'MC_CUT_DIRECTORY', copied_base)

    def convert(task):
        source = copied_base / 'pion_bgo_sim.json'
        source.write_text(source.read_text() + '\n')
        return {'source': str(task[0]), 'shard': str(task[1]), 'input': 0,
                'written': 0, 'skipped_no_tagger': 0, 'input_run_states': []}

    monkeypatch.setattr(run_preanalysis, '_convert', convert)
    monkeypatch.setattr(run_preanalysis, '_merge', lambda *args: None)
    with pytest.raises(RuntimeError, match='sources changed'):
        run_preanalysis.run(raw.parent, tmp_path / 'out', forward_pid_policy='data_period')
    assert not (tmp_path / 'out').exists()


def test_mc_launcher_and_direct_root_without_archive(tmp_path, monkeypatch):
    from tests.test_pid_boundary import fixture_h70, run_macro
    snapshot = tmp_path / 'checkout'
    source_dir = snapshot / '01_pre_analysis'
    source_dir.mkdir(parents=True)
    for path in (run_preanalysis.REPO_ROOT/'01_pre_analysis').iterdir():
        if path.suffix in ('.h', '.C'):
            shutil.copyfile(path, source_dir/path.name)
    shutil.copytree(run_preanalysis.REPO_ROOT/'01_pre_analysis/cuts', source_dir/'cuts')
    modern = snapshot/'data/mc_pid/etadeu_v1'
    shutil.copytree(run_preanalysis.MC_CUT_DIRECTORY, modern)
    raw = tmp_path/'raw'
    source = raw/'1998_uv/run1321.root'
    fixture_h70(source, ending_run=1321)
    with uproot.update(source) as root:
        root['metadata'] = json.dumps(dict(mode='measured_h70_diagnostic'))
    monkeypatch.setattr(run_preanalysis, 'REPO_ROOT', snapshot)
    monkeypatch.setattr(run_preanalysis, 'MC_CUT_DIRECTORY', modern)
    manifest = run_preanalysis.run(raw, tmp_path/'out', cuts_dir=source_dir/'cuts')
    assert not (snapshot/'docs').exists()
    assert all('/docs/reference/fortran/' not in row['path'] for row in manifest['sources'])
    output = next((tmp_path/'out').glob('*.root'))
    with uproot.open(output) as root:
        assert root['h80'].num_entries == 2
    direct = tmp_path/'direct.root'
    run_macro(tmp_path/'direct',
              f'BuildCutMap({json.dumps(str(raw))}, {json.dumps(str(source_dir/"cuts"))});\n'
              f'PreAnalysis({json.dumps(str(source))}, {json.dumps(str(direct))});',
              include=source_dir/'PreAnalysis.C')
    with uproot.open(direct) as root:
        assert root['h80'].num_entries == 2
        provenance = json.loads(root['preanalysis_provenance'].member('fTitle'))
        assert provenance['forward_pid_policy']['cut_directory'] == str(modern)


@pytest.mark.parametrize('requested', ['auto', 'data_period', 'legacy_mc_etadeu_ow'])
def test_forward_pid_rejects_mixed_input_kinds_in_acquisition(tmp_path, requested):
    raw = tmp_path / 'raw' / '1998_uv'
    _empty_h70(raw / 'data.root')
    _empty_h70(raw / 'simulation.root', {'mode': 'measured_h70_diagnostic'})
    output = tmp_path / 'out'
    with pytest.raises(ValueError, match='mixed'):
        run_preanalysis.run(raw.parent, output, forward_pid_policy=requested)
    assert not output.exists()


def test_mc_forward_pid_requires_embedded_marker(tmp_path):
    raw = tmp_path / 'geant4-simulation' / '1998_uv'
    _empty_h70(raw / 'run1321.root')
    output = tmp_path / 'out'
    with pytest.raises(ValueError, match='marker'):
        run_preanalysis.run(raw.parent, output, forward_pid_policy='legacy_mc_etadeu_ow')
    assert not output.exists()


def test_forward_pid_rejects_unknown_policy(tmp_path):
    with pytest.raises(ValueError, match='policy'):
        run_preanalysis.run(tmp_path, tmp_path / 'out', forward_pid_policy='legacy_guess')


def test_merge_preserves_compression_to_avoid_recompressing_every_event(tmp_path, monkeypatch):
    from array import array

    shard = tmp_path / 'part.root'
    source = ROOT.TFile(str(shard), 'RECREATE')
    compression = source.GetCompressionSettings()
    tree = ROOT.TTree('h80', 'h80')
    value = array('i', [7])
    tree.Branch('value', value, 'value/I')
    tree.Fill()
    tree.Write()
    source.Close()
    native_merger = ROOT.TFileMerger

    class CheckedMerger:
        def __init__(self, *args):
            self.native = native_merger(*args)

        def __getattr__(self, name):
            return getattr(self.native, name)

        def Merge(self):
            assert not self.native.HasCompressionChange(), 'ROOT would recompress all tree baskets'
            return self.native.Merge()

    monkeypatch.setattr(ROOT, 'TFileMerger', CheckedMerger)
    output = tmp_path / 'merged.root'
    run_preanalysis._merge(output, [{'shard': str(shard), 'written': 1, 'skipped_no_tagger': 2}], {})
    result = ROOT.TFile.Open(str(output))
    try:
        assert result.GetCompressionSettings() == compression
        assert result.Get('h80').GetEntries() == 1
        assert result.Get('preanalysis_skipped_no_tagger').GetVal() == 2
    finally:
        result.Close()


def test_merge_disables_inherited_root_pool(tmp_path, monkeypatch):
    class CheckedMerger:
        def __init__(self, *args):
            assert not ROOT.IsImplicitMTEnabled()

        def OutputFile(self, *args):
            return False

    monkeypatch.setattr(ROOT, 'TFileMerger', CheckedMerger)
    ROOT.EnableImplicitMT(2)
    try:
        with pytest.raises(RuntimeError, match='Cannot create'):
            run_preanalysis._merge(tmp_path / 'output.root', [], {})
    finally:
        ROOT.DisableImplicitMT()


@pytest.mark.parametrize('only_untagged', [False, True])
def test_raw_parallel_equivalence_and_skip_counts(tmp_path, only_untagged):
    repo = Path(__file__).resolve().parents[1]
    import os
    original_path = Path(os.environ.get('GRAAL_RAW_SAMPLE', str(repo / 'data_test/raw_data/1998_uv/run1321.root')))
    if not original_path.exists():
        pytest.skip('local raw sample unavailable')
    raw = tmp_path / 'raw' / '1998_uv'
    raw.mkdir(parents=True)
    source_file = ROOT.TFile.Open(str(original_path))
    source = source_file.Get('h70')
    subset = ROOT.TFile(str(raw / 'run1321.root'), 'RECREATE')
    clone = source.CloneTree(0)
    for entry in ([21, 21] if only_untagged else [21, *range(48)]):
        source.GetEntry(entry)
        clone.Fill()
    clone.Write()
    subset.Close()
    source_file.Close()
    shutil.copyfile(raw / 'run1321.root', raw / 'run1322.root')
    outputs = []
    for cpus in (1, 2):
        out = tmp_path / f'h80-{cpus}'
        run_preanalysis.run(raw.parent, out, cpus=cpus)
        with uproot.open(out / 'pre_analisi_1998_uv.root') as file:
            tree = file['h80']
            outputs.append(ak.to_list(tree.arrays()))
            assert file['preanalysis_skipped_no_tagger'].member('fVal') > 0
            assert 'preanalysis_provenance' in file
            metadata = json.loads(file['preanalysis_provenance'].member('fTitle'))
            assert metadata['forward_pid_policy']['name'] == 'data_period'
            assert metadata['central_pid_policy']['name'] == 'data_period'
            assert metadata['central_pid_policy']['algorithm'] == 'TCutG'
        from graal_workflow.artifact_manifest import validate_current_preanalysis
        validate_current_preanalysis([out / 'pre_analisi_1998_uv.root'])
        from event_selector.select_events import run as select
        select(out, tmp_path / f'h85-{cpus}', threads=cpus, pattern='pre_*.root')
        with uproot.open(tmp_path / f'h85-{cpus}' / 'analisi_1998_uv.root') as file:
            assert 'preanalysis_provenance' in file
        assert (out / 'preanalysis_manifest.json').exists()
    assert outputs[0] == outputs[1]
    assert len(outputs[0]) < 98
    if only_untagged:
        assert outputs[0] == []


def test_failed_raw_preserves_destination(tmp_path):
    raw = tmp_path / 'raw' / '1998_uv'
    raw.mkdir(parents=True)
    (raw / 'run1321.root').write_text('not ROOT')
    out = tmp_path / 'output'
    with pytest.raises((RuntimeError, ValueError)):
        run_preanalysis.run(raw.parent, out, cpus=2)
    assert not out.exists()


def test_preanalysis_refuses_existing_output(tmp_path):
    raw = tmp_path / 'raw' / '1998_uv'
    raw.mkdir(parents=True)
    (raw / 'run1321.root').touch()
    out = tmp_path / 'out'
    out.mkdir()
    sentinel = out / 'keep'
    sentinel.write_text('keep')
    with pytest.raises(FileExistsError):
        run_preanalysis.run(raw.parent, out, cpus=1)
    assert sentinel.read_text() == 'keep'


@pytest.mark.parametrize('changed', ['raw', 'cut'])
def test_new_inputs_during_processing_abort_publication(tmp_path, monkeypatch, changed):
    raw = tmp_path / 'raw' / '1998_uv'
    raw.mkdir(parents=True)
    _empty_h70(raw / 'run1321.root')
    cuts = tmp_path / 'cuts'
    cuts.mkdir()
    (cuts / 'original.cpp').write_text('// cut')
    def convert(task):
        if changed == 'raw':
            (raw / 'run1322.root').write_bytes(b'new raw')
        else:
            (cuts / 'new.cpp').write_text('// new cut')
        return {'source': str(task[0]), 'shard': str(task[1]), 'input': 0,
                'written': 0, 'skipped_no_tagger': 0, 'input_run_states': []}
    monkeypatch.setattr(run_preanalysis, '_convert', convert)
    monkeypatch.setattr(run_preanalysis, '_merge', lambda *args: None)
    out = tmp_path / 'out'
    with pytest.raises(RuntimeError, match='changed'):
        run_preanalysis.run(raw.parent, out, cuts_dir=cuts)
    assert not out.exists()


@pytest.mark.parametrize('detector', ['central', 'forward'])
@pytest.mark.parametrize('entrypoint', ['run', 'cli'])
def test_ml_without_bundle_rejected_before_any_io(tmp_path, monkeypatch, detector, entrypoint):
    # Break caught: accepting ML without a bundle or inspecting inputs before rejection.
    import sys
    raw, output = tmp_path / 'absent-raw', tmp_path / 'absent-parent' / 'out'
    message = 'ML PID requires a frozen model bundle'
    if entrypoint == 'cli':
        monkeypatch.setattr(sys, 'argv', ['run_preanalysis', '--raw-dir', str(raw),
                            '--output-dir', str(output), f'--{detector}-pid-policy', 'ml'])
        invoke = run_preanalysis.main
    else:
        invoke = lambda: run_preanalysis.run(raw, output, **{f'{detector}_pid_policy': 'ml'})
    with pytest.raises(ValueError, match=message):
        invoke()
    assert not output.parent.exists()
    assert not raw.exists()


def test_pid_boundary_source_change_aborts_publication(tmp_path, monkeypatch):
    # Break caught: boundary source omitted from both acquisition policy fingerprints
    # or from the final mutation check before publication.
    raw = tmp_path / 'raw' / '1998_uv'
    _empty_h70(raw / 'run1321.root')
    repo = tmp_path / 'repo'
    shutil.copytree(run_preanalysis.REPO_ROOT / '01_pre_analysis', repo / '01_pre_analysis')
    monkeypatch.setattr(run_preanalysis, 'REPO_ROOT', repo)
    boundary = repo / '01_pre_analysis/PidBoundary.h'

    def convert(task):
        boundary.write_text(boundary.read_text() + '\n// changed during conversion\n')
        return {'source': str(task[0]), 'shard': str(task[1]), 'input': 0,
                'written': 0, 'skipped_no_tagger': 0, 'input_run_states': []}

    monkeypatch.setattr(run_preanalysis, '_convert', convert)
    monkeypatch.setattr(run_preanalysis, '_merge', lambda *args: None)
    output = tmp_path / 'out'
    with pytest.raises(RuntimeError, match='sources changed'):
        run_preanalysis.run(raw.parent, output)
    assert not output.exists()
