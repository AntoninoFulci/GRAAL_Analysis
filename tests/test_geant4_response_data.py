"""Portable detector data: integrity and no implicit access to archived inputs."""
import hashlib
import json
from pathlib import Path

import pytest

from mc_simulation.geant4 import response_data


def put_bundle(directory, value=None):
    directory.mkdir(exist_ok=True)
    profile = directory/'newplan.json'
    profile.write_text(json.dumps({'schema': 1, 'profile': 'newplan',
        'data': value or {'schema': 1, 'mode': 'selected26_newplan_diagnostic', 'xp1_cm': 48.},
        'reference_sources': [{'path': 'docs/reference/fortran/prog/data/base/data26.base',
                               'sha256': 'a'*64}]}))
    manifest = {'format': 'graal-response-data', 'schema': 1, 'bundle_id': 'test-v1',
                'profiles': {'newplan': hashlib.sha256(profile.read_bytes()).hexdigest()},
                'origin_sources': {}, 'converter_sources': {}}
    (directory/'manifest.json').write_text(json.dumps(manifest))
    return directory


def test_portable_profile_retains_exact_values_and_documentary_origins(tmp_path):
    root = put_bundle(tmp_path/'bundle', {'schema': 1, 'value32': 0.10000000149011612,
                                         'value64': 0.1, 'indices': [1, 2, 3]})
    config = response_data.load_profile('newplan', root)
    assert config['value32'] == 0.10000000149011612
    assert config['value64'] == 0.1
    assert config['reference_sources'][0]['path'].startswith('docs/reference/fortran/')
    assert {Path(row['path']).name for row in config['sources']} == {'manifest.json', 'newplan.json'}
    assert all(Path(row['path']).parent == root for row in config['sources'])
    assert config['configuration_bundle']['id'] == 'test-v1'
    config['indices'].append(4)
    assert response_data.load_profile('newplan', root)['indices'] == [1, 2, 3]


def test_changed_profile_is_rejected(tmp_path):
    root = put_bundle(tmp_path)
    (root/'newplan.json').write_text((root/'newplan.json').read_text().replace('48.0', '49.0'))
    with pytest.raises(ValueError, match='SHA256'):
        response_data.load_profile('newplan', root)


@pytest.mark.parametrize('bad', ['{"schema":1,"schema":1}', '{"x":NaN}', '{"x":1e999}'])
def test_ambiguous_or_nonfinite_json_rejected(tmp_path, bad):
    root = put_bundle(tmp_path)
    (root/'manifest.json').write_text(bad)
    with pytest.raises(ValueError):
        response_data.load_profile('newplan', root)


@pytest.mark.parametrize('profile', ['../newplan', '/newplan', 'missing'])
def test_unlisted_or_escaping_profile_rejected(tmp_path, profile):
    with pytest.raises(ValueError):
        response_data.load_profile(profile, put_bundle(tmp_path))


def test_symlink_cannot_escape_bundle(tmp_path):
    root = put_bundle(tmp_path/'bundle')
    outside = tmp_path/'outside.json'
    (root/'newplan.json').rename(outside)
    (root/'newplan.json').symlink_to(outside)
    with pytest.raises(ValueError, match='outside|symlink'):
        response_data.load_profile('newplan', root)


def test_old_archive_directory_has_no_runtime_fallback(tmp_path):
    (tmp_path/'base').mkdir()
    (tmp_path/'base/data26.base').write_text('legacy')
    with pytest.raises((ValueError, FileNotFoundError), match='manifest|bundle'):
        response_data.load_profile('newplan', tmp_path)


def test_bundle_sources_are_checked_after_loading(tmp_path):
    config = response_data.load_profile('newplan', put_bundle(tmp_path))
    (tmp_path/'manifest.json').write_text('{}')
    with pytest.raises(RuntimeError, match='changed'):
        response_data.verify_sources(config)


def test_offline_conversion_is_byte_reproducible(tmp_path):
    from mc_simulation.geant4.tests.reference_import.convert import convert
    output = convert(tmp_path/'converted')
    assert {p.name: p.read_bytes() for p in output.iterdir()} == {
        p.name: p.read_bytes() for p in response_data.DEFAULT_DATA.iterdir()}


def test_archive_free_writers_preserve_every_native_value(tmp_path, monkeypatch):
    import builtins
    import importlib
    import io
    import numpy as np
    import uproot
    from mc_simulation.geant4 import bgo_config, trigger, tagger
    from mc_simulation.geant4.tests.reference_import import trigger as old_trigger
    from mc_simulation.geant4.tests.reference_import import tagger as old_tagger
    archive = Path(__file__).resolve().parents[1]/'docs/reference/fortran/prog/data'
    settings = dict(crystal_threshold=.002, cluster_threshold=.015,
                    barrel_energy_threshold_mev=1, ca_rcnt=.5, ca_tde=.1,
                    xba1=[.25]*32, initialization_claim='Declared comparison fixture')
    jobs = [('legacy_response', 'write_response_config', (1321,), {}),
            ('legacy_response', 'write_response_config', (1324,), {}),
            ('legacy_response', 'write_newplan_config', (), {}),
            ('forward_config', 'write_forward_config', (), {}),
            ('forward_reconstruction_config', 'write_forward_reconstruction_config', (), {'source_run': 1321}),
            ('cylinder_config', 'write_cylinder_config', (), {}),
            ('bgo_config', 'write_bgo_config', (), settings),
            ('bgo_config', 'write_modern_prean_profile', (), {})]
    calls = []
    for i, (module, function, args, kwargs) in enumerate(jobs):
        old = importlib.import_module('mc_simulation.geant4.tests.reference_import.'+module)
        modern = importlib.import_module('mc_simulation.geant4.'+module)
        old_path, new_path = tmp_path/f'old{i}.root', tmp_path/f'new{i}.root'
        old_kwargs = dict(kwargs)
        if function == 'write_modern_prean_profile':
            old_kwargs['environment_evidence'] = archive.parents[1]/'prean-environment-20261110.txt'
        getattr(old, function)(archive, *args, old_path, **old_kwargs)
        calls.append((getattr(modern, function), args, kwargs, old_path, new_path))
    expected_trigger = {p: old_trigger.read_trigger_config(archive, p, 1321) for p in ('09','26')}
    expected_tagger = {r: old_tagger.read_config(r) for r in (1321,3172,3173,4511,4512)}
    opened = []
    def guard(original):
        def guarded(file, *args, **kwargs):
            if not isinstance(file, int):
                path = str(file)
                opened.append(path)
                if '/docs/reference/fortran/' in path:
                    raise AssertionError('Production reopened original: '+path)
            return original(file, *args, **kwargs)
        return guarded
    monkeypatch.setattr(builtins, 'open', guard(builtins.open))
    monkeypatch.setattr(io, 'open', guard(io.open))
    for writer, args, kwargs, old_path, new_path in calls:
        config = writer(response_data.DEFAULT_DATA, *args, new_path, **kwargs)
        response_data.validate_configuration(config)
        with uproot.open(old_path) as old, uproot.open(new_path) as new:
            trees = [k for k in old.keys(cycle=False) if old[k].classname == 'TTree']
            for name in trees:
                before, after = old[name].arrays(library='np'), new[name].arrays(library='np')
                assert before.keys() == after.keys()
                for key in before:
                    assert before[key].dtype == after[key].dtype
                    assert np.array_equal(before[key], after[key]), (name,key)
    for period, old in expected_trigger.items():
        new = trigger.read_trigger_config(response_data.DEFAULT_DATA, period, 1321)
        assert new['threshold_GeV'] == old['threshold_GeV']
        assert new['reference_database_sha256'] == old['source_sha256']
    for run, old in expected_tagger.items():
        new = tagger.read_config(run)
        for key in old.keys()-{'sources'}:
            assert new[key] == old[key]
    # Old ROOT configs can be regenerated with their explicit initialization,
    # without access to any archived file or a guessed environment.
    old_path = calls[-1][3]
    migrated = bgo_config.migrate_config(old_path, tmp_path/'migrated.root', response_data.DEFAULT_DATA)
    response_data.validate_configuration(migrated)
    with uproot.open(old_path) as old:
        assert migrated['scalars'] == json.loads(str(old['metadata']))['scalars']
    assert any('manifest.json' in p for p in opened)


def test_old_central_configuration_rejected_before_archive_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Old source opened')
    monkeypatch.setattr(Path, 'read_bytes', forbidden)
    with pytest.raises(ValueError, match='regenerate'):
        response_data.validate_configuration({'sources': [{'path': '/old/fortran.F'}]})


def test_configuration_writer_rejects_bundle_change(tmp_path, monkeypatch):
    from mc_simulation.geant4 import legacy_response
    original = legacy_response.verify_sources
    def changed(config):
        config['sources'][0]['sha256'] = '0'*64
        original(config)
    monkeypatch.setattr(legacy_response, 'verify_sources', changed)
    target = tmp_path/'config.root'
    with pytest.raises(RuntimeError, match='changed'):
        legacy_response.write_newplan_config(response_data.DEFAULT_DATA, target)
    assert not target.exists()


@pytest.mark.parametrize('name', ['digitize', 'newplan'])
def test_launcher_rejects_bundle_change_before_publication(tmp_path, monkeypatch, name):
    import importlib
    import shutil
    import subprocess
    import uproot
    module = importlib.import_module('mc_simulation.geant4.'+name)
    data = tmp_path/'data'
    shutil.copytree(response_data.DEFAULT_DATA, data)
    source = tmp_path/'input.root'; source.write_bytes(b'fake transport identity')
    status = 'legacy09_diagnostic_complete' if name == 'digitize' else 'selected26_newplan_diagnostic_complete'
    tree = 'response' if name == 'digitize' else 'tracking'
    def native(command, **kwargs):
        staging = Path(command[3]); staging.mkdir()
        with uproot.create(staging/(tree+'.root')) as root:
            root['summary'] = json.dumps(dict(status=status, physics_validation=False))
        (data/'manifest.json').write_text('{}')
        return subprocess.CompletedProcess(command, 0, '', '')
    monkeypatch.setattr(module.subprocess, 'run', native)
    output = tmp_path/'output'
    with pytest.raises(RuntimeError, match='changed'):
        if name == 'digitize':
            module.digitize(source, 1321, data, output, __file__, 1)
        else:
            module.reconstruct(source, data, output, __file__)
    assert not (output/('digits' if name == 'digitize' else 'tracking')).exists()


def test_bgo_migration_rejects_changed_native_types(tmp_path):
    import numpy as np
    import uproot
    from mc_simulation.geant4 import bgo_config
    valid, bad, output = (tmp_path/name for name in ('valid.root','bad.root','out.root'))
    bgo_config.write_modern_prean_profile(response_data.DEFAULT_DATA, valid)
    with uproot.open(valid) as source, uproot.create(bad) as target:
        target['metadata'] = str(source['metadata'])
        for name in ('scalars', 'theta', 'phi', 'corrections'):
            arrays = source[name].arrays(library='np')
            if name == 'scalars':
                arrays['crystal_threshold'] = arrays['crystal_threshold'].astype('int32')
            target.mktree(name, {k:v.dtype for k,v in arrays.items()}).extend(arrays)
    with pytest.raises(ValueError, match='type differs'):
        bgo_config.migrate_config(bad, output, response_data.DEFAULT_DATA)
    assert not output.exists()
