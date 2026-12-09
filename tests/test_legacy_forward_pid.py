"""Legacy OW SIM lookup versus original compiled binary32 Fortran routines."""
import ctypes
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
ARCHIVE = REPO / 'docs/reference/fortran/prog/etadeu'
CUTS = ARCHIVE / 'cut'
MODERN_CUTS = REPO / 'data/mc_pid/etadeu_v1'


def run(args, **kwargs):
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True,
                            timeout=120, **kwargs)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.fixture(scope='module')
def cpp(tmp_path_factory):
    return build_cpp(tmp_path_factory.mktemp('legacy-pid-cpp'))


def build_cpp(build, policy='ForwardPid'):
    compiler = shutil.which('c++')
    if not compiler:
        pytest.skip('C++ compiler unavailable')
    source = build / 'check.cc'
    source.write_text(r'''
#include "LegacyForwardPid.h"
#include <cstdlib>
#include <iostream>
#include <string>
int main(int argc, char** argv) {
  if (argc != 2) return 2;
  try {
    graal::legacy_pid::ForwardPid pid(argv[1]);
    std::string x, y; int association;
    while (std::cin >> x >> y >> association) {
      const auto d = pid.classify(std::strtof(x.c_str(), nullptr),
                                  std::strtof(y.c_str(), nullptr), association);
      std::cout << int(d.proton) + 2*int(d.pion) << '\n';
    }
  } catch (const std::exception& e) { std::cerr << e.what(); return 3; }
}
'''.replace('ForwardPid pid', policy + ' pid'))
    binary = build / 'check'
    # Intentionally do not require the caller to disable FP contraction:
    # the header must preserve REAL intermediate rounding itself.
    root_config = shutil.which('root-config')
    includes = ['-I', run([root_config, '--incdir']).strip()] if root_config else []
    run([compiler, '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', *includes,
         '-I', REPO/'01_pre_analysis', source, '-o', binary])
    return binary


class Common(ctypes.Structure):
    _fields_ = [('counts', ctypes.c_int*1000), ('x', ctypes.c_float*1000),
               ('lo', ctypes.c_float*20000), ('hi', ctypes.c_float*20000)]


@pytest.fixture(scope='module')
def oracle(tmp_path_factory):
    return build_oracle(tmp_path_factory.mktemp('legacy-pid-fortran'))


def build_oracle(build, region='ow'):
    compiler = shutil.which('gfortran')
    if not compiler:
        pytest.skip('Original Fortran oracle needs gfortran')
    sources = []
    for name in ('cut_2d', f'check_cut_2d_{region}'):
        text = (ARCHIVE/'src'/f'{name}.F').read_text()
        text = text.replace('#include "GRAAL_machine.h"', '').replace('#include "../pilot.h"', '')
        text = text.replace('#include "out_cut2d.inc"',
                            f"      INCLUDE '{ARCHIVE}/include/out_cut2d.inc'")
        path = build/f'{name}.f'; path.write_text(text); sources.append(path)
    physical = build/'physical.f'
    # Exact scalar expression and constant of TRACK_FORW_CLASSIFY; no
    # replacement double-precision arithmetic in the oracle.
    physical.write_text('''      LOGICAL FUNCTION PHYSICAL(TOF)
      PARAMETER (CLIGHT=29979245800.)
      AA=TOF*CLIGHT*1.E-09
      PHYSICAL=AA.GT.301.53
      END
''')
    lib = build/('oracle.dylib' if sys.platform == 'darwin' else 'oracle.so')
    run([compiler, '-dynamiclib' if sys.platform == 'darwin' else '-shared',
         *(['-mmacosx-version-min=14.0'] if sys.platform == 'darwin' else []),
         '-fPIC', '-O0', '-fno-fast-math', '-ffp-contract=off', '-ffixed-line-length-none',
         *sources, physical, '-o', lib])
    dll = ctypes.CDLL(str(lib))
    fp, ip = ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_int)
    dll.cut_2d_.argtypes = [ip, fp, fp, ip, ip]
    check = getattr(dll, f'check_cut_2d_{region}_')
    check.argtypes = [fp, fp, ip]
    check.restype = ctypes.c_int
    dll.physical_.argtypes = [fp]; dll.physical_.restype = ctypes.c_int
    return dll


def load_oracle(dll, directory=CUTS, region='ow'):
    for kind, name in enumerate(('proton', 'pion'), 3 if region == 'ow' else 1):
        lines = (directory/f'{name}_{region}_sim.cut').read_text().splitlines()
        n = int(lines[5]); xy = np.array([list(map(float, s.split())) for s in lines[6:6+n]], dtype='float32')
        x, y = np.zeros(100, 'float32'), np.zeros(100, 'float32')
        x[:n], y[:n] = xy.T
        args = ctypes.c_int(n), ctypes.c_int(300), ctypes.c_int(kind)
        dll.cut_2d_(ctypes.byref(args[0]), x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                   y.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), ctypes.byref(args[1]), ctypes.byref(args[2]))


def expected(dll, rows):
    result = []
    for x, y, mask in rows:
        if mask not in (6, 7) or not np.isfinite(x) or not np.isfinite(y):
            result.append(0); continue
        xx, yy = ctypes.c_float(float(x)), ctypes.c_float(float(y))
        checks = [bool(dll.check_cut_2d_ow_(ctypes.byref(xx), ctypes.byref(yy), ctypes.byref(ctypes.c_int(i)))) for i in (1, 2)]
        result.append(2 if checks[1] else int(checks[0] and dll.physical_(ctypes.byref(xx))))
    return np.array(result)


def classify(cpp, rows, directory=MODERN_CUTS):
    payload = ''.join(f'{float(x):.9g} {float(y):.9g} {int(mask)}\n' for x, y, mask in rows)
    return np.fromstring(run([cpp, directory], input=payload), dtype=int, sep=' ')


def test_original_grid_boundaries_nextafter_and_midpoint_ties(cpp, oracle):
    load_oracle(oracle)
    c = Common.in_dll(oracle, 'out_cut2d_ow_')
    x = np.ctypeslib.as_array(c.x).reshape(500, 2)
    lo = np.ctypeslib.as_array(c.lo).reshape(500, 20, 2)
    hi = np.ctypeslib.as_array(c.hi).reshape(500, 20, 2)
    counts = np.ctypeslib.as_array(c.counts).reshape(500, 2)
    rows = []
    for species in range(2):
        for i in range(300):
            xs = [x[i, species], np.nextafter(x[i, species], np.float32(-np.inf)),
                  np.nextafter(x[i, species], np.float32(np.inf))]
            if i < 299:
                mid = np.float32(np.float32(x[i, species]+x[i+1, species])/np.float32(2))
                xs += [mid, np.nextafter(mid, np.float32(-np.inf)), np.nextafter(mid, np.float32(np.inf))]
            for interval in range(counts[i, species]):
                for y in (lo[i, interval, species], hi[i, interval, species]):
                    for yy in (y, np.nextafter(y, np.float32(-np.inf)), np.nextafter(y, np.float32(np.inf))):
                        rows.extend((xx, yy, 6) for xx in xs)
    rows += [(12.0459156, 8.12137985, mask) for mask in (1, 2, 4, 5, 6, 7, -1, 99)]
    rows += [(np.nan, 5, 6), (20, np.inf, 7), (np.inf, 5, 6)]
    assert np.array_equal(classify(cpp, rows), expected(oracle, rows))
    assert classify(cpp, [(12.0459156, 8.12137985, 6)]).tolist() == [2]


def write_cut(path, points):
    path.write_text('# Paw Cut File V1.0\nCUT 40 GRAF\n2\nde_trf(1)\ntof_trf(1)\n'
                    + str(len(points))+'\n'+''.join(f'{x} {y}\n' for x,y in points))
    write_modern_cut(path, points, 'ow')


def write_modern_cut(path, points, region):
    """Independent fixture; PAW remains solely for the compiled oracle."""
    import hashlib
    labels = ('tof_trf(1)', 'de_trf(1)', 'ns') if region == 'ow' else ('eclusc_track(1)', 'dedx_track(1)', 'GeV')
    value = dict(format='graal-pid-contour', schema=1, profile=path.stem,
                 coordinates=dict(x=dict(observable=labels[0], unit=labels[2]),
                                  y=dict(observable=labels[1], unit='MeV')),
                 points=np.array(points, dtype='float32').astype(float).tolist(),
                 reference_sources=[dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())])
    path.with_suffix('.json').write_text(json.dumps(value))


def test_original_physical_gate_binary32_and_pion_precedence(cpp, oracle, tmp_path):
    write_cut(tmp_path/'proton_ow_sim.cut', [(8,0),(12,0),(12,5),(8,5)])
    write_cut(tmp_path/'pion_ow_sim.cut', [(8,4),(12,4),(12,6),(8,6)])
    load_oracle(oracle, tmp_path)
    middle = np.float32(301.53/29.9792458)
    xs = [middle]
    for _ in range(5): xs.insert(0, np.nextafter(xs[0],np.float32(-np.inf))); xs.append(np.nextafter(xs[-1],np.float32(np.inf)))
    rows = [(x,y,mask) for x in xs for y in (2,4.5) for mask in (6,7)]
    assert np.array_equal(classify(cpp,rows,tmp_path),expected(oracle,rows))
    assert set(classify(cpp,[(x,2,6) for x in xs],tmp_path)) == {0,1}


@pytest.mark.parametrize('problem', ['missing','count','nan','truncated','flat','header','trailing'])
def test_malformed_cut_pair_fails_closed(cpp, tmp_path, problem):
    for name in ('proton','pion'): shutil.copyfile(MODERN_CUTS/f'{name}_ow_sim.json',tmp_path/f'{name}_ow_sim.json')
    p = tmp_path/'proton_ow_sim.json'; value = json.loads(p.read_text())
    if problem == 'missing': p.unlink()
    else:
        if problem == 'count': value['points'] = [[1, 2]]*101
        elif problem == 'nan': value['points'][0] = [float('nan'), 2]
        elif problem == 'flat': value['points'] = [[1,1],[1,2],[1,3]]
        elif problem == 'header': value['coordinates']['y']['observable'] = 'tof_trf(1)'
        text = json.dumps(value)
        if problem == 'truncated': text = text[:-4]
        elif problem == 'trailing': text += '\n123\n'
        p.write_text(text)
    proc=subprocess.run([str(cpp),str(tmp_path)],capture_output=True,text=True,timeout=10)
    assert proc.returncode==3 and not proc.stdout and proc.stderr


def test_recorded_current_mc_1752_protons_33_pions(cpp, oracle):
    path=REPO/'results_test/geant4-mt-50k-20261111/batches/batch_000/h70/raw/1998_uv/run1321.root'
    if not path.exists(): pytest.skip('Dated 50k diagnostic cohort not installed')
    import awkward as ak
    import uproot
    a=uproot.open(path)['h70'].arrays(['Ncstrip','Eg_tag_strip','Index_trf','Iass_trf','Tof_trf','De_trf'])
    index=ak.values_astype(ak.where(a.Index_trf==0,0,a.Index_trf-1),np.int64)
    masks=a.Iass_trf[index]; beam=ak.fill_none(ak.firsts(a.Eg_tag_strip),-1)
    select=(a.Ncstrip>0)&(beam>=1.1)&(beam<=1.5)&((masks==6)|(masks==7))
    rows=np.column_stack([ak.to_numpy(ak.flatten(v[select])) for v in (a.Tof_trf,a.De_trf,masks)])
    load_oracle(oracle); actual=classify(cpp,rows)
    assert np.array_equal(actual,expected(oracle,rows))
    assert (len(rows),int((actual==1).sum()),int((actual==2).sum()))==(1946,1752,33)


def test_recorded_old_mc_original_grid_not_polygon(cpp, oracle):
    path=REPO/'results_test/geant4-forward-origin-20261112/provenance/old-mc-forward.root'
    if not path.exists(): pytest.skip('Dated old-image MC probe not installed')
    import uproot
    a=uproot.open(path)['old_forward_rows'].arrays(library='np')
    rows=np.column_stack([a[k] for k in ('tof','de','mask')])
    load_oracle(oracle)
    assert np.array_equal(classify(cpp,rows),expected(oracle,rows))
