"""Modern PID inputs must work without archived files or a PAW fallback."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

import pytest

_spec = importlib.util.spec_from_file_location(
    'pid_oracle_support', Path(__file__).with_name('test_legacy_forward_pid.py'))
support = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(support)


def contour(species='proton', region='ow'):
    return dict(format='graal-pid-contour', schema=1, profile=f'{species}_{region}_sim',
                coordinates=dict(x=dict(observable='tof_trf(1)' if region == 'ow' else 'eclusc_track(1)',
                                        unit='ns' if region == 'ow' else 'GeV'),
                                 y=dict(observable='de_trf(1)' if region == 'ow' else 'dedx_track(1)', unit='MeV')),
                points=[[8., 0.], [12., 0.], [12., 5.], [8., 5.]],
                reference_sources=[dict(path='absent/original.cut', sha256='a'*64)])


@pytest.fixture(scope='module')
def cpp(tmp_path_factory):
    return support.build_cpp(tmp_path_factory.mktemp('modern-pid-cpp'))


def pair(directory):
    for species in ('proton', 'pion'):
        value = contour(species)
        if species == 'pion':
            value['points'] = [[8., 4.], [12., 4.], [12., 6.], [8., 6.]]
        (directory/f'{species}_ow_sim.json').write_text(json.dumps(value))


def test_json_only_directory_and_documentary_source_not_opened(cpp, tmp_path):
    pair(tmp_path)
    assert support.classify(cpp, [(11, 2, 6), (11, 4.5, 6), (9, 2, 6)], tmp_path).tolist() == [1, 2, 0]


def test_archived_directory_is_not_runtime_fallback(cpp):
    proc = subprocess.run([str(cpp), str(support.CUTS)], capture_output=True, text=True, timeout=10)
    assert proc.returncode == 3 and not proc.stdout


@pytest.mark.parametrize('problem', ['missing', 'schema', 'profile', 'axes', 'unit', 'count',
                                    'nan', 'huge', 'bool', 'truncated', 'flat', 'trailing',
                                    'duplicate', 'reference'])
def test_invalid_modern_input_fails_closed(cpp, tmp_path, problem):
    pair(tmp_path)
    path = tmp_path/'proton_ow_sim.json'
    value = json.loads(path.read_text())
    if problem == 'schema': value['schema'] = True
    elif problem == 'profile': value['profile'] = 'pion_ow_sim'
    elif problem == 'axes': value['coordinates']['x']['observable'] = 'de_trf(1)'
    elif problem == 'unit': value['coordinates']['x']['unit'] = 's'
    elif problem == 'count': value['points'] = [[1, 2]]*101
    elif problem == 'nan': value['points'][0][0] = float('nan')
    elif problem == 'huge': value['points'][0][0] = 1e100
    elif problem == 'bool': value['points'][0][0] = True
    elif problem == 'flat': value['points'] = [[1, 1], [1, 2], [1, 3]]
    elif problem == 'reference': value['reference_sources'][0]['sha256'] = 'bad'
    text = json.dumps(value)
    if problem == 'truncated': text = text[:-4]
    elif problem == 'trailing': text += '{}'
    elif problem == 'duplicate': text = text.replace('"schema": 1', '"schema": 2, "schema": 1')
    path.write_text(text)
    if problem == 'missing': path.unlink()
    proc = subprocess.run([str(cpp), str(tmp_path)], capture_output=True, text=True, timeout=10)
    assert proc.returncode == 3 and not proc.stdout and proc.stderr


def test_offline_conversion_reproduces_installed_inputs_exactly(tmp_path):
    import hashlib
    output = tmp_path/'converted'
    support.run([sys.executable, '-B', support.REPO/'scripts/convert_mc_pid_reference.py',
                 '--archive', support.ARCHIVE, '--output', output])
    for path in output.glob('*.json'):
        assert path.read_bytes() == (support.REPO/'data/mc_pid/etadeu_v1'/path.name).read_bytes()
        value = json.loads(path.read_text())
        old = support.CUTS/path.with_suffix('.cut').name
        lines = old.read_text().splitlines()
        original = np.array([list(map(float, s.split())) for s in lines[6:]], dtype='float32')
        assert np.array(value['points'], dtype='float32').tobytes() == original.tobytes()
        for source in value['reference_sources']:
            assert source['sha256'] == hashlib.sha256((support.ARCHIVE/source['path']).read_bytes()).hexdigest()
    assert len(list(output.glob('*.json'))) == 4
    # Conversion must never overwrite a preserved bundle.
    proc = subprocess.run([sys.executable, '-B', str(support.REPO/'scripts/convert_mc_pid_reference.py'),
                           '--archive', str(support.ARCHIVE), '--output', str(output)], capture_output=True)
    assert proc.returncode != 0
