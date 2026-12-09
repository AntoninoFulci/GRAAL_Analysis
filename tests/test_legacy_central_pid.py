"""Central SIM policy versus original compiled CUT_2D/CHECK_CUT_2D_BGO."""
import ctypes
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

_spec = importlib.util.spec_from_file_location(
    'legacy_pid_test_support', Path(__file__).with_name('test_legacy_forward_pid.py'))
_support = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_support)
REPO, CUTS, Common = _support.REPO, _support.CUTS, _support.Common
build_cpp, build_oracle = _support.build_cpp, _support.build_oracle
classify, load_oracle = _support.classify, _support.load_oracle


@pytest.fixture(scope='module')
def cpp(tmp_path_factory):
    return build_cpp(tmp_path_factory.mktemp('central-pid-cpp'), 'CentralPid')


@pytest.fixture(scope='module')
def oracle(tmp_path_factory):
    return build_oracle(tmp_path_factory.mktemp('central-pid-fortran'), 'bgo')


def expected(dll, rows):
    result = []
    for x, y, kind in rows:
        if kind not in (13, 14) or not np.isfinite(x) or not np.isfinite(y):
            result.append(0)
            continue
        xx, yy = ctypes.c_float(float(x)), ctypes.c_float(float(y))
        checks = [bool(dll.check_cut_2d_bgo_(ctypes.byref(xx), ctypes.byref(yy),
                       ctypes.byref(ctypes.c_int(i)))) for i in (1, 2)]
        result.append(1 if checks[0] else 2 if checks[1] else 0)
    return np.array(result)


def test_original_grid_boundaries_nextafter_and_ties(cpp, oracle):
    load_oracle(oracle, region='bgo')
    common = Common.in_dll(oracle, 'out_cut2d_pbgo_')
    x = np.ctypeslib.as_array(common.x).reshape(500, 2)
    lo = np.ctypeslib.as_array(common.lo).reshape(500, 20, 2)
    hi = np.ctypeslib.as_array(common.hi).reshape(500, 20, 2)
    counts = np.ctypeslib.as_array(common.counts).reshape(500, 2)
    rows = []
    for species in range(2):
        for i in range(300):
            xs = [x[i, species], np.nextafter(x[i, species], np.float32(-np.inf)),
                  np.nextafter(x[i, species], np.float32(np.inf))]
            if i < 299:
                mid = np.float32(np.float32(x[i, species] + x[i+1, species]) / np.float32(2))
                xs += [mid, np.nextafter(mid, np.float32(-np.inf)),
                       np.nextafter(mid, np.float32(np.inf))]
            for interval in range(counts[i, species]):
                for y in (lo[i, interval, species], hi[i, interval, species]):
                    for yy in (y, np.nextafter(y, np.float32(-np.inf)),
                               np.nextafter(y, np.float32(np.inf))):
                        rows.extend((xx, yy, 13 + species) for xx in xs)
    rows += [(.2, 4, kind) for kind in (-1, 1, 6, 7, 12, 13, 14, 15, 16, 99)]
    rows += [(np.nan, 5, 13), (.2, np.inf, 14), (np.inf, 5, 13)]
    assert np.array_equal(classify(cpp, rows), expected(oracle, rows))


def write_cut(path, points):
    path.write_text('# Paw Cut File V1.0\nCUT 10 GRAF\n2\ndedx_track(1)\neclusc_track(1)\n'
                    + str(len(points)) + '\n' + ''.join(f'{x} {y}\n' for x, y in points))
    _support.write_modern_cut(path, points, 'bgo')


def test_proton_priority_and_only_types_13_14(cpp, oracle, tmp_path):
    write_cut(tmp_path/'proton_bgo_sim.cut', [(.1, 0), (.3, 0), (.3, 5), (.1, 5)])
    write_cut(tmp_path/'pion_bgo_sim.cut', [(.1, 4), (.3, 4), (.3, 6), (.1, 6)])
    load_oracle(oracle, tmp_path, region='bgo')
    rows = [(.2, y, kind) for kind in (12, 13, 14, 15, 16) for y in (2, 4.5, 5.5, 7)]
    actual = classify(cpp, rows, tmp_path)
    assert np.array_equal(actual, expected(oracle, rows))
    assert actual.tolist() == [0, 0, 0, 0, 1, 1, 2, 0, 1, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0]


@pytest.mark.parametrize('problem', ['missing', 'header', 'axes'])
def test_central_pair_rejects_missing_or_wrong_format(cpp, tmp_path, problem):
    for species in ('proton', 'pion'):
        shutil.copyfile(_support.MODERN_CUTS/f'{species}_bgo_sim.json', tmp_path/f'{species}_bgo_sim.json')
    path = tmp_path/'pion_bgo_sim.json'
    value = json.loads(path.read_text())
    if problem == 'missing':
        path.unlink()
    elif problem == 'header':
        value['format'] = 'another format'
        path.write_text(json.dumps(value))
    else:
        value['coordinates']['x']['observable'] = 'tof_trf(1)'
        path.write_text(json.dumps(value))
    result = subprocess.run([str(cpp), str(tmp_path)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 3 and result.stderr and not result.stdout


def test_recorded_current_mc_5873_protons_391_pions(cpp, oracle):
    path = REPO/'results_test/geant4-mt-50k-20261111/batches/batch_000/h70/raw/1998_uv/run1321.root'
    if not path.exists():
        pytest.skip('Dated 50k diagnostic cohort not installed')
    import awkward as ak
    import uproot
    a = uproot.open(path)['h70'].arrays(
        ['Ncstrip', 'Eg_tag_strip', 'Itipo_track', 'Eclusc_track', 'Dedx_track'])
    beam = ak.fill_none(ak.firsts(a.Eg_tag_strip), -1)
    select = ((a.Ncstrip > 0) & (beam >= 1.1) & (beam <= 1.5)
              & ((a.Itipo_track == 13) | (a.Itipo_track == 14)))
    rows = np.column_stack([ak.to_numpy(ak.flatten(v[select]))
                            for v in (a.Eclusc_track, a.Dedx_track, a.Itipo_track)])
    load_oracle(oracle, region='bgo')
    actual = classify(cpp, rows)
    assert np.array_equal(actual, expected(oracle, rows))
    assert (len(rows), int((actual == 1).sum()), int((actual == 2).sum())) == (7131, 5873, 391)
