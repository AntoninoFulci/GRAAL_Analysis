"""Synthetic wiring checks only: these scorers are not scientific PID models."""
from array import array
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import awkward as ak
import pytest
import ROOT
import uproot

REPO = Path(__file__).resolve().parents[1]
ROOT_BIN = shutil.which('root') or str(Path(os.environ.get('ROOTSYS', sys.prefix)) / 'bin' / 'root')


def provenance():
    return dict(name='ml', model=dict(name='test_only', version='1', sha256='a' * 64),
                runtime=dict(name='test_only_cpp', version='1', config={}),
                features=[dict(name=n, unit=u, transform='identity', missingness='nan_allowed')
                          for n, u in [('energy', 'GeV'), ('dedx', 'MeV'), ('tof', 'ns'),
                                       ('theta', 'deg'), ('phi', 'deg')]],
                decision=dict(thresholds={'proton': .5, 'pion': .5}, rule='test_only_booleans'),
                domain={'detectors': ['central', 'forward'], 'purpose': 'test_only'},
                controls={'id': 'test_only'}, splits={'id': 'test_only'},
                input_identity={'id': 'test_only_synthetic_h70'})


def run_macro(work, body, *, include=None):
    work.mkdir(parents=True, exist_ok=True)
    macro = work / 'check_pid.C'
    source = include or REPO / '01_pre_analysis/PreAnalysis.C'
    macro.write_text(f'#pragma cling add_include_path({json.dumps(str(REPO / "01_pre_analysis"))})\n'
                     f'#include {json.dumps(str(source))}\n#include <fstream>\n#include <limits>\n'
                     'void check_pid() {\n' + body + '\n}\n')
    result = subprocess.run([ROOT_BIN, '-l', '-b', '-q', str(macro)],
                            capture_output=True, text=True, timeout=60)
    (work / 'root.log').write_text(result.stdout + result.stderr)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'error:' not in result.stderr, result.stdout + result.stderr
    return result


def fixture_h70(path, *, omit=None, incompatible=None, invalid_link=False, run=1321, deuteron=False,
                ending_run=4580, second_forward_mask=7):
    """Complete generated h70 schema; no detector samples or physics outputs copied."""
    path.parent.mkdir(parents=True, exist_ok=True)
    source = ROOT.TFile(str(path), 'RECREATE')
    tree = ROOT.TTree('h70', 'synthetic PID boundary')
    # The generated header's field block precedes its TBranch pointer block.
    declarations = (REPO / '01_pre_analysis/PreAnalysis.h').read_text().split('// Declaration of leaf types')[1].split('TBranch')[0]
    types = {'Int_t': ('i', 'I'), 'UInt_t': ('I', 'i'), 'Float_t': ('f', 'F'),
             'UChar_t': ('B', 'b'), 'Char_t': ('b', 'B'), 'Double_t': ('d', 'D'),
             'UShort_t': ('H', 's'), 'Short_t': ('h', 'S')}
    buffers = {}
    for kind, name, dimensions, count in re.findall(
            r'^\s*(\w+_t)\s+(\w+)((?:\[\d+\])*)?;[^\S\n]*(?://\[(\w+)\])?', declarations, re.M):
        if kind not in types or name == omit:
            continue
        code, leaf = types[kind]
        if name == incompatible:
            code, leaf = 'i', 'I'
        sizes = re.findall(r'\d+', dimensions)
        capacity = 1
        for size in sizes:
            capacity *= int(size)
        buffers[name] = array(code, [0] * capacity)
        shape = (f'[{count or sizes[0]}]' + ''.join(f'[{size}]' for size in sizes[1:])) if sizes else ''
        tree.Branch(name, buffers[name], f'{name}{shape}/{leaf}')
    def assign(name, values):
        if name in buffers:
            for i, value in enumerate(values):
                buffers[name][i] = int(value) if name == incompatible and value == value else (0 if name == incompatible else value)
    assign('Ncstrip', [1]); assign('Eg_tag_strip', [1.2]); assign('Xstrip', [17.])
    assign('Idrun', [run]); assign('Ipol', [1]); assign('Nass_3', [4])
    assign('Itipo_track', [13, 14, 13, 11]); assign('Eclusc_track', [.1, .1, 5., .2])
    assign('Dedx_track', [7., 2., 0., 0.]); assign('T_bar_track', [0., 8., float('nan'), 9.])
    assign('Thet_centr_track', [45., 55., 65., 75.]); assign('Phi_centr_track', [10., 20., 30., 40.])
    assign('Nparf', [4]); assign('N_traf', [4]); assign('Index_trf', [1, 2, 3, 4])
    assign('Iass_trf', [6, second_forward_mask, 1, 1]); assign('Tof_trf', [20., 10., 9., 20.])
    assign('De_trf', [400., 120., 0., 0.]); assign('Theta_trf', [10., 11., 12., 13.])
    assign('Phi_trf', [50., 60., 70., 80.])
    if deuteron:
        assign('Tof_trf', [40.]); assign('De_trf', [45.])
    if invalid_link:
        assign('Index_trf', [5])
    tree.Fill()
    assign('Ncstrip', [0]); tree.Fill()
    assign('Ncstrip', [1]); assign('Idrun', [ending_run]); tree.Fill()
    tree.Write(); source.Close()


@pytest.fixture
def raw(tmp_path):
    base = tmp_path / 'raw'
    fixture_h70(base / '1998_uv/run1321.root')
    shutil.copyfile(base / '1998_uv/run1321.root', base / '1998_uv/run1322.root')
    fixture_h70(base / '2005_d1/run4580.root')
    return base


def setup(raw):
    return f'BuildCutMap({json.dumps(str(raw))}, {json.dumps(str(REPO / "01_pre_analysis/cuts"))});\n'


def adapter_code(*, recover=False, ambiguous=False):
    meta = json.dumps(provenance())
    return '''std::vector<graal::pid::Candidate> seen;
    graal::pid::Adapter adapter;
    adapter.provenance = nlohmann::json::parse(R"JSON(''' + meta + ''')JSON");
    adapter.classify = [&](const graal::pid::Candidate& c) {
       seen.push_back(c);
       bool central = c.detector == graal::pid::Detector::Central;
       bool p = RequireCut("Proton", central ? "Cnt" : "Fwd", c.run)->IsInside(central ? c.energy : c.tof, c.dedx);
       bool pi = RequireCut("Pion", central ? "Cnt" : "Fwd", c.run)->IsInside(central ? c.energy : c.tof, c.dedx);
       if (central) pi = pi && !p;
       ''' + ('if (central && c.index == 2) { p = true; pi = ' + ('true' if ambiguous else 'false') + '; }' if recover else '') + '''
       return graal::pid::Decision{p, pi, p ? .9 : .1, pi ? .9 : .1};
    };
    '''


def read_all(path):
    with uproot.open(path) as source:
        return ak.to_list(source['h80'].arrays()), json.loads(source['preanalysis_provenance'].member('fTitle'))


def test_adapter_validation(tmp_path):
    # Break caught: accepting absent callback or incomplete/unusable provenance.
    meta = json.dumps(provenance())
    run_macro(tmp_path, '''graal::pid::Adapter a;
      auto rejects = [](const graal::pid::Adapter& x) { try { graal::pid::ValidateAdapter(x); }
        catch (const std::invalid_argument&) { return true; } return false; };
      if (!rejects(a)) throw std::runtime_error("empty callback accepted");
      a.classify = [](const graal::pid::Candidate&) { return graal::pid::Decision{true,false,.9,.1}; };
      if (!rejects(a)) throw std::runtime_error("empty provenance accepted");
      a.provenance = nlohmann::json::parse(R"JSON(''' + meta + ''')JSON");
      graal::pid::ValidateAdapter(a);
      for (const auto* key : {"name", "model", "runtime", "features", "decision", "domain", "controls", "splits", "input_identity"}) {
        auto bad=a; bad.provenance.erase(key);
        if (!rejects(bad)) throw std::runtime_error(key);
      }
      auto bad=a; bad.provenance["model"]["sha256"]="bad";
      if (!rejects(bad)) throw std::runtime_error("invalid hash accepted");
      bad=a; bad.provenance["features"][0]["name"]="proton_momentum";
      if (!rejects(bad)) throw std::runtime_error("derived input accepted");
      bad=a; bad.provenance["decision"]["thresholds"]["pion"]="half";
      if (!rejects(bad)) throw std::runtime_error("invalid threshold accepted");
      graal::pid::ValidateDecision({false, false, std::numeric_limits<double>::quiet_NaN(), -2.});
      if (!a.classify({}).proton) throw std::runtime_error("known decision lost");''')


def test_same_decisions_preserve_h80(tmp_path, raw):
    # Break caught: routing changing any h80 payload value despite identical PID decisions.
    legacy, ml = tmp_path / 'legacy.root', tmp_path / 'ml.root'
    pattern = json.dumps(str(raw / '1998_uv/*.root'))
    run_macro(tmp_path / 'run', setup(raw) + adapter_code() +
              f'PreAnalysis({pattern}, {json.dumps(str(legacy))});\n'
              f'PreAnalysis({pattern}, {json.dumps(str(ml))}, "ml", "", "ml", &adapter, &adapter);')
    old, old_meta = read_all(legacy); new, meta = read_all(ml)
    assert old == new
    assert len(new) == 4
    assert [row['RawSourceEntry'] for row in new] == [0, 2, 0, 2]
    assert len({row['RawSourceFile'] for row in new}) == 2
    assert meta['central_pid_policy']['name'] == meta['forward_pid_policy']['name'] == 'ml'
    # Break caught: C++ provenance serialization or downstream input reading drops
    # adapter fields, reorders features, or substitutes a historical policy.
    expected = {**provenance(), 'requested': 'ml', 'algorithm': 'in_memory_callback',
                'precedence': 'adapter_booleans'}
    from reconstruction.runtime.provenance import input_pid_policies
    source = ROOT.TFile.Open(str(ml))
    try:
        assert input_pid_policies(source) == {'central': expected, 'forward': expected}
    finally:
        source.Close()
    assert meta['central_pid_policy'] == meta['forward_pid_policy'] == expected
    assert old_meta['central_pid_policy']['name'] == 'data_period'


def test_ml_receives_pre_pid_candidates(tmp_path, raw):
    # Break caught: callback after contours, proton precedence imposed on ML, or lost raw identity/signals.
    output, seen_path = tmp_path / 'ml.root', tmp_path / 'seen.json'
    legacy = tmp_path / 'legacy.root'
    run_macro(tmp_path / 'run', setup(raw) +
              f'PreAnalysis({json.dumps(str(raw / "1998_uv/*.root"))}, {json.dumps(str(legacy))});\n' + adapter_code(recover=True) +
              f'PreAnalysis({json.dumps(str(raw / "1998_uv/*.root"))}, {json.dumps(str(output))}, "ml", "", "ml", &adapter, &adapter);\n' + '''
      nlohmann::json records=nlohmann::json::array();
      for (const auto& c: seen) records.push_back({{"file",c.source_file},{"entry",c.source_entry},
       {"run",c.run},{"detector",c.detector==graal::pid::Detector::Central?"central":"forward"},
       {"index",c.index},{"type",c.type_or_association},{"energy",c.energy},{"dedx",c.dedx},
       {"tof",c.tof},{"theta",c.theta},{"phi",c.phi}});
      std::ofstream(''' + json.dumps(str(seen_path)) + ''') << records.dump();''')
    seen = json.loads(seen_path.read_text())
    assert len(seen) == 16  # 3 central * 4 tagged events + 2 forward * 2 usable events.
    assert len({(c['file'], c['entry'], c['detector'], c['index']) for c in seen}) == 16
    outside = [c for c in seen if c['detector'] == 'central' and c['index'] == 2]
    assert len(outside) == 4
    assert all((c['energy'], c['dedx'], c['tof'], c['theta'], c['phi'], c['type']) ==
               (5., 0., None, 65., 30., 13) for c in outside)
    zero_time = [c for c in seen if c['detector'] == 'central' and c['index'] == 0]
    assert all(c['tof'] == 0. for c in zero_time)  # zero is never a missingness sentinel.
    forward = [c for c in seen if c['detector'] == 'forward']
    assert all(c['energy'] is None and c['run'] == 1321 for c in forward)
    assert {(c['index'], c['type'], c['tof'], c['dedx'], c['theta'], c['phi']) for c in forward} == {
        (0, 6, 20., 400., 10., 50.), (1, 7, 10., 120., 11., 60.)}
    rows, _ = read_all(output)
    old_rows, _ = read_all(legacy)
    for before, after in zip(old_rows, rows, strict=True):
        assert {k: v for k, v in before.items() if not k.startswith('protons.')} == {
            k: v for k, v in after.items() if not k.startswith('protons.')}
        assert len(after['protons.fCoordinates.fT']) == len(before['protons.fCoordinates.fT']) + 1
    assert all(len(row['protons.fCoordinates.fT']) >= 2 and 65. not in row['pions_theta'] for row in rows)
    assert all(len(row['gammas.fCoordinates.fT']) == 1 and len(row['neutrons.fCoordinates.fT']) == 1 for row in rows)


@pytest.mark.parametrize('case', ['absent', 'historical', 'missing', 'type', 'count'])
def test_invalid_ml_configuration_before_output(tmp_path, raw, case):
    # Break caught: opening/publishing output before adapter and all input feature schemas validate.
    output = tmp_path / 'must-not-exist.root'
    target = raw / '1998_uv/run1322.root'
    if case in ('missing', 'type'):
        fixture_h70(target, omit='T_bar_track' if case == 'missing' else None,
                    incompatible='T_bar_track' if case == 'type' else None)
    if case == 'count':
        # Float branch with the wrong count, despite otherwise valid ROOT schema.
        f = ROOT.TFile(str(target), 'UPDATE')
        t = f.Get('h70'); t.GetLeaf('T_bar_track').SetLeafCount(t.GetLeaf('Nparf'))
        t.Write('', ROOT.TObject.kOverwrite); f.Close()
    pointer = 'nullptr' if case == 'absent' else '&adapter'
    policy = 'data_period' if case == 'historical' else 'ml'
    run_macro(tmp_path / 'run', setup(raw) + adapter_code() + f'''
      bool rejected=false;
      try {{ PreAnalysis({json.dumps(str(raw / '1998_uv/*.root'))}, {json.dumps(str(output))},
                         "data_period", "", "{policy}", {pointer}); }}
      catch (const std::exception&) {{ rejected=true; }}
      if (!rejected) throw std::runtime_error("invalid ML configuration accepted");''')
    assert not output.exists()


def test_invalid_forward_association_never_reaches_callback(tmp_path, raw):
    # Break caught: classifying a candidate before validating its forward association.
    fixture_h70(raw / '1998_uv/run1321.root', invalid_link=True)
    run_macro(tmp_path / 'run', setup(raw) + adapter_code() + f'''
      bool rejected=false;
      try {{ PreAnalysis({json.dumps(str(raw / '1998_uv/run1321.root'))},
             {json.dumps(str(tmp_path / 'invalid.root'))}, "ml", "", "data_period", nullptr, &adapter); }}
      catch (const std::runtime_error&) {{ rejected=true; }}
      if (!rejected || !seen.empty()) throw std::runtime_error("invalid association reached callback");''')


def test_ambiguous_adapter_decision_is_contract_error(tmp_path, raw):
    # Break caught: duplicating an ambiguous ML candidate or imposing historical priority.
    output = tmp_path / 'ambiguous.root'
    run_macro(tmp_path / 'run', setup(raw) + adapter_code(recover=True, ambiguous=True) + f'''
      bool rejected=false;
      try {{ PreAnalysis({json.dumps(str(raw / '1998_uv/run1321.root'))},
             {json.dumps(str(output))}, "data_period", "", "ml", &adapter); }}
      catch (const std::invalid_argument&) {{ rejected=true; }}
      if (!rejected) throw std::runtime_error("ambiguous ML decision accepted");''')
    # The first event cannot be published with a partially classified candidate.
    if output.exists():
        with uproot.open(output) as f:
            assert 'h80' not in f or f['h80'].num_entries == 0


@pytest.mark.parametrize('bad_branch,missing', [
    ('Eclusc_track', True), ('Phi_trf', False), ('Ipol', False)
])
def test_historical_pid_checks_each_input_before_output(tmp_path, raw, bad_branch, missing):
    fixture_h70(raw / '1998_uv/run1322.root', **{('omit' if missing else 'incompatible'): bad_branch})
    output = tmp_path / 'must-not-exist.root'
    run_macro(tmp_path / 'run', setup(raw) + f'''
      try {{ PreAnalysis({json.dumps(str(raw / "1998_uv/*.root"))}, {json.dumps(str(output))}); }}
      catch (const std::runtime_error& error) {{
         if (std::string(error.what()).find("{bad_branch}") != std::string::npos) return;
         throw;
      }}
      throw std::runtime_error("bad h70 accepted");''')
    assert not output.exists()


def test_preanalysis_refuses_output_alias_of_input(tmp_path, raw):
    source = raw / '1998_uv/run1321.root'
    original = source.read_bytes()
    output = tmp_path / 'alias.root'
    output.symlink_to(source)
    run_macro(tmp_path / 'run', setup(raw) + f'''
      try {{ PreAnalysis({json.dumps(str(source))}, {json.dumps(str(output))}); }}
      catch (const std::runtime_error& error) {{
         if (std::string(error.what()).find("overlaps") != std::string::npos) return;
         throw;
      }}
      throw std::runtime_error("input alias accepted as output");''')
    assert output.is_symlink()
    assert source.read_bytes() == original


def test_historical_policy_does_not_require_ml_timing(tmp_path, raw):
    # Break caught: introducing a new input-schema obligation in the historical route.
    fixture_h70(raw / '1998_uv/run1321.root', omit='T_bar_track')
    output = tmp_path / 'historical.root'
    run_macro(tmp_path / 'run', setup(raw) +
              f'PreAnalysis({json.dumps(str(raw / "1998_uv/run1321.root"))}, {json.dumps(str(output))});')
    rows, _ = read_all(output)
    assert len(rows) == 2


def test_snapshot_historical_oracle(tmp_path, raw):
    # Independent pre-change source catches changes shared by both new routes.
    snapshot = os.environ.get('GRAAL_PID_BASELINE_SOURCE')
    if not snapshot:
        pytest.skip('set GRAAL_PID_BASELINE_SOURCE to the preserved pre-change PreAnalysis.C')
    before, after = tmp_path / 'before.root', tmp_path / 'after.root'
    pattern = json.dumps(str(raw / '1998_uv/*.root'))
    run_macro(tmp_path / 'before', setup(raw) + f'PreAnalysis({pattern}, {json.dumps(str(before))});', include=snapshot)
    run_macro(tmp_path / 'after', setup(raw) + f'PreAnalysis({pattern}, {json.dumps(str(after))});')
    assert read_all(before) == read_all(after)


def test_ml_replaces_only_charged_contours(tmp_path, raw):
    # Break caught: retaining a dependency on contours that ML explicitly replaces.
    output = tmp_path / 'without-charged-cuts.root'
    code = adapter_code().replace(
        'RequireCut("Proton", central ? "Cnt" : "Fwd", c.run)->IsInside(central ? c.energy : c.tof, c.dedx)',
        'c.index == 0').replace(
        'RequireCut("Pion", central ? "Cnt" : "Fwd", c.run)->IsInside(central ? c.energy : c.tof, c.dedx)',
        'c.index == 1')
    run_macro(tmp_path / 'run', setup(raw) + 'gCutMap.clear();\n' + code +
              f'PreAnalysis({json.dumps(str(raw / "1998_uv/*.root"))}, {json.dumps(str(output))}, "ml", "", "ml", &adapter, &adapter);')
    rows, _ = read_all(output)
    assert len(rows) == 4
    assert all(len(row['gammas.fCoordinates.fT']) == 1 and len(row['neutrons.fCoordinates.fT']) == 1 for row in rows)


def test_ml_preserves_existing_deuteron_path(tmp_path, raw):
    # Break caught: replacing proton/pion PID also changing or dropping the deuteron branch.
    source = raw / '1999_d1/run2001.root'
    fixture_h70(source, run=2001, deuteron=True)
    legacy, ml = tmp_path / 'legacy.root', tmp_path / 'ml.root'
    run_macro(tmp_path / 'run', setup(raw) + adapter_code() +
              f'PreAnalysis({json.dumps(str(source))}, {json.dumps(str(legacy))});\n' +
              f'PreAnalysis({json.dumps(str(source))}, {json.dumps(str(ml))}, "ml", "", "ml", &adapter, &adapter);')
    old, _ = read_all(legacy); new, _ = read_all(ml)
    assert old == new
    assert len(new[0]['deuterons.fCoordinates.fT']) == 1
    assert new[0]['deuterons_theta'] == [10.]


def test_forward_ml_without_adapter_rejected_before_output(tmp_path, raw):
    # Break caught: forward-only ML falls back to historical PID or opens output.
    output = tmp_path / 'must-not-exist.root'
    run_macro(tmp_path / 'run', setup(raw) + f'''
      bool rejected=false;
      try {{ PreAnalysis({json.dumps(str(raw / '1998_uv/*.root'))}, {json.dumps(str(output))},
                         "ml", "", "data_period"); }}
      catch (const std::exception&) {{ rejected=true; }}
      if (!rejected) throw std::runtime_error("forward ML without adapter accepted");''')
    assert not output.exists()


def _write_hybrid_bundle(work, source, *, score, detector='central', reverse_booster_features=False):
    import numpy as np
    import xgboost as xgb

    work.mkdir()
    # Keep the executable fixture independent of ignored study artifacts.
    features = {'central': [('energy', 'GeV'), ('dedx', 'MeV'), ('tof', 'ns')],
                'forward': [('dedx', 'MeV'), ('tof', 'ns')]}[detector]
    feature_names = [name for name, _ in features]
    if reverse_booster_features:
        feature_names.reverse()
    ranges = ({'energy': [0., 6.], 'dedx': [0., 7.], 'tof': [0., 9.]}
              if detector == 'central' else {'dedx': [1., 410.], 'tof': [10., 20.]})
    region = {'type_or_association': 13 if detector == 'central' else 6,
              'feature_ranges': ranges,
              'allowed_missing_features': [[], ['tof']] if detector == 'central' else [[]]}
    model = xgb.train(
        {'objective': 'binary:logistic', 'base_score': score, 'eta': 0, 'nthread': 1},
        xgb.DMatrix(np.array([[0.] * len(features), [1.] * len(features)], dtype=np.float32),
                    label=[0., 1.], feature_names=feature_names, nthread=1),
        num_boost_round=1,
    )
    model_path = work / 'model.ubj'
    model.save_model(model_path)
    split = {'id': 'test_split', 'inputs': [
        {'run': 1321, 'role': 'tuning', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
    ]}
    split_path = work / 'split.json'
    split_path.write_text(json.dumps(split))
    descriptor = dict(
        schema=1, detector=detector,
        model=dict(name='synthetic_role_model', version='1', file=model_path.name,
                   sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
                   objective='binary:logistic', class_map={'0': 'pion', '1': 'proton'}),
        runtime=dict(name='xgboost_c_api', version='3.2.0',
                     config=dict(device='cpu', nthread=1, iteration_begin=0, iteration_end=1,
                                 prediction='probability')),
        features=[dict(name=name, unit=unit, transform='identity', missingness='native_nan')
                  for name, unit in features],
        domain=dict(acquisitions=['1998_uv'], runs=[1321], regions=[region]),
        decision=dict(rule='exclusive_thresholds_else_data_period', fallback='data_period',
                      thresholds=dict(proton=.5, pion=.5)),
        controls=dict(id='three_direction_p_piplus_piminus_weak_roles',
                      study_kind='exploratory_weak_kinematic',
                      label_status='provisional_weak_kinematic',
                      max_abs_residual_gev=.02, min_assignment_gap_gev=.05),
        splits=dict(id=split['id'], file=split_path.name,
                    sha256=hashlib.sha256(split_path.read_bytes()).hexdigest()),
        input_identity=dict(id='graal_measured_h70_pid_v1'),
    )
    manifest = work / 'bundle.json'
    manifest.write_text(json.dumps(descriptor))
    return manifest, descriptor


def _pid_cli(raw_dir, out, *args):
    return subprocess.run([
        sys.executable, '-B', str(REPO / 'scripts/run_preanalysis.py'),
        '--raw-dir', str(raw_dir), '--output-dir', str(out), '--cpus', '1', *args,
    ], cwd=REPO, capture_output=True, text=True, timeout=45)


def _write_inference_cohort(path, bundle, source, *, run=1323, acquisition='1998_uv'):
    cohort = dict(schema=1, id='synthetic-frozen-transfer',
                  study_kind='exploratory_frozen_model_transfer',
                  purpose='uncalibrated_argmax_sensitivity',
                  input_identity='graal_measured_h70_pid_v1',
                  bundle_sha256={'central': hashlib.sha256(bundle.read_bytes()).hexdigest()},
                  inputs=[dict(acquisition=acquisition, run=run,
                               sha256=hashlib.sha256(source.read_bytes()).hexdigest())])
    path.write_text(json.dumps(cohort))
    return cohort


@pytest.mark.parametrize('acquisition', ['1998_uv', '2003_vis'])
def test_explicit_inference_cohort_extends_sources_without_changing_frozen_bundle(tmp_path, acquisition):
    original = tmp_path / 'original.root'
    fixture_h70(original, ending_run=1321)
    source = tmp_path / 'raw' / acquisition / 'run1323.root'
    fixture_h70(source, run=1323, ending_run=1323)
    bundle, descriptor = _write_hybrid_bundle(tmp_path / 'central', original, score=.9)
    forward, _ = _write_hybrid_bundle(tmp_path / 'forward', original, score=.9, detector='forward')
    frozen = {path: path.read_bytes() for directory in (bundle.parent, forward.parent) for path in directory.iterdir()}
    cohort_path = tmp_path / 'inference.json'
    cohort = _write_inference_cohort(cohort_path, bundle, source, acquisition=acquisition)
    cohort['bundle_sha256']['forward'] = hashlib.sha256(forward.read_bytes()).hexdigest()
    cohort_path.write_text(json.dumps(cohort))
    common = ('--central-pid-policy', 'ml', '--central-pid-bundle', str(bundle),
              '--forward-pid-policy', 'ml', '--forward-pid-bundle', str(forward))
    default = _pid_cli(source.parents[1], tmp_path / 'default', *common)
    assert default.returncode == 0, default.stdout + default.stderr
    result = _pid_cli(source.parents[1], tmp_path / 'transfer', *common,
                      '--pid-inference-cohort', str(cohort_path))
    assert result.returncode == 0, result.stdout + result.stderr
    _, old = read_all(tmp_path / 'default' / f'pre_analisi_{acquisition}.root')
    _, meta = read_all(tmp_path / 'transfer' / f'pre_analisi_{acquisition}.root')
    before = old['counts'][0]['pid_candidate_counts']
    after = meta['counts'][0]['pid_candidate_counts']
    assert sum(row['ml_proton'] for row in before) == 0
    assert sum(row['ml_proton'] for row in after if row['detector'] == 'central') == 4
    assert sum(row['ml_proton'] for row in after if row['detector'] == 'forward') == 2
    # Extending source authorization must not expand the frozen feature domain.
    assert sum(row['fallback_unsupported_domain'] for row in after if row['detector'] == 'central') == 2
    policy = meta['central_pid_policy']
    assert policy['domain'] == descriptor['domain']
    assert policy['splits']['inputs'][0]['run'] == 1321
    assert policy['inference_cohort']['inputs'] == cohort['inputs']
    assert policy['inference_cohort']['scope'] == 'explicit_frozen_model_transfer'
    assert policy['inference_cohort']['sha256'] == hashlib.sha256(cohort_path.read_bytes()).hexdigest()
    assert all(path.read_bytes() == payload for path, payload in frozen.items())


@pytest.mark.parametrize('failure', ['bundle', 'duplicate', 'period', 'digest', 'absent', 'split_run', 'split_digest', 'actual_run'])
def test_explicit_inference_cohort_rejects_conflicting_or_inexact_sources(tmp_path, failure):
    original = tmp_path / 'original.root'
    fixture_h70(original, ending_run=1321)
    source = tmp_path / 'raw/1998_uv/run1323.root'
    fixture_h70(source, run=1323, ending_run=1323)
    bundle, _ = _write_hybrid_bundle(tmp_path / 'central', original, score=.9)
    cohort_path = tmp_path / 'inference.json'
    cohort = _write_inference_cohort(cohort_path, bundle, source)
    if failure == 'bundle':
        cohort['bundle_sha256']['central'] = '0' * 64
    elif failure == 'duplicate':
        cohort['inputs'].append(dict(cohort['inputs'][0]))
    elif failure == 'period':
        cohort['inputs'][0]['acquisition'] = '1999_uv'
    elif failure == 'digest':
        cohort['inputs'][0]['sha256'] = '0' * 64
    elif failure == 'absent':
        cohort['inputs'].append(dict(acquisition='1998_uv', run=1324, sha256='0' * 64))
    elif failure == 'split_run':
        cohort['inputs'][0]['sha256'] = hashlib.sha256(original.read_bytes()).hexdigest()
    elif failure == 'split_digest':
        cohort['inputs'][0]['run'] = 1321
    else:
        cohort['inputs'][0]['run'] = 1327
    cohort_path.write_text(json.dumps(cohort))
    output = tmp_path / 'rejected'
    result = _pid_cli(source.parents[1], output, '--central-pid-policy', 'ml',
                      '--central-pid-bundle', str(bundle), '--pid-inference-cohort', str(cohort_path))
    assert result.returncode != 0
    assert 'inference cohort' in result.stderr
    assert not output.exists()


def test_inference_cohort_mutation_aborts_publication(tmp_path, monkeypatch):
    from scripts import run_preanalysis as preanalysis

    original = tmp_path / 'original.root'
    fixture_h70(original, ending_run=1321)
    source = tmp_path / 'raw/1998_uv/run1323.root'
    fixture_h70(source, run=1323, ending_run=1323)
    bundle, _ = _write_hybrid_bundle(tmp_path / 'central', original, score=.9)
    cohort_path = tmp_path / 'inference.json'
    _write_inference_cohort(cohort_path, bundle, source)
    original_merge = preanalysis._merge

    def mutate_cohort(*args):
        original_merge(*args)
        cohort_path.write_text(cohort_path.read_text() + '\n')

    monkeypatch.setattr(preanalysis, '_merge', mutate_cohort)
    output = tmp_path / 'rejected'
    with pytest.raises(RuntimeError, match='inference cohort changed'):
        preanalysis.run(source.parents[1], output, central_pid_policy='ml',
                        central_pid_bundle=bundle, pid_inference_cohort=cohort_path)
    assert not output.exists()


def test_explicit_inference_cohort_rejects_empty_h70_before_conversion(tmp_path):
    original = tmp_path / 'original.root'
    fixture_h70(original, ending_run=1321)
    source = tmp_path / 'raw/1998_uv/run1323.root'
    fixture_h70(source, run=1323, ending_run=1323)
    empty = ROOT.TFile.Open(str(source), 'UPDATE')
    tree = empty.Get('h70')
    tree.Reset()
    tree.Write('', ROOT.TObject.kOverwrite)
    empty.Close()
    with uproot.open(source) as root:
        assert root['h70'].num_entries == 0
    bundle, _ = _write_hybrid_bundle(tmp_path / 'central', original, score=.9)
    cohort_path = tmp_path / 'inference.json'
    _write_inference_cohort(cohort_path, bundle, source)
    output = tmp_path / 'rejected'
    result = _pid_cli(source.parents[1], output, '--central-pid-policy', 'ml',
                      '--central-pid-bundle', str(bundle), '--pid-inference-cohort', str(cohort_path))
    assert result.returncode != 0
    assert 'inference cohort contains an empty h70 source' in result.stderr
    assert not output.exists()


@pytest.mark.parametrize('score,coverage', [(.5, 'both'), (.9, 'both'), (.1, 'missing_only'), (.9, 'different_source')])
def test_frozen_pid_cli_counts_fallback_and_executes_native_scores(tmp_path, score, coverage):
    original = tmp_path / 'original/run1321.root'
    fixture_h70(original, ending_run=1321, second_forward_mask=5)
    staged = tmp_path / 'raw/1998_uv/run1321.root'
    staged.parent.mkdir(parents=True)
    staged.symlink_to(original)
    central, descriptor = _write_hybrid_bundle(tmp_path / 'central', original, score=score)
    forward, _ = _write_hybrid_bundle(tmp_path / 'forward', original, score=.5, detector='forward')
    descriptor['decision']['thresholds']['pion'] = .6  # p=.5 qualifies only for proton but must still fall back.
    if coverage == 'missing_only':
        region, = descriptor['domain']['regions']
        region['feature_ranges']['tof'] = None
        region['allowed_missing_features'] = [['tof']]
    if coverage == 'different_source':
        split = central.parent / descriptor['splits']['file']
        frozen = json.loads(split.read_text())
        frozen['inputs'][0]['sha256'] = '0' * 64
        split.write_text(json.dumps(frozen))
        descriptor['splits']['sha256'] = hashlib.sha256(split.read_bytes()).hexdigest()
    central.write_text(json.dumps(descriptor))
    cuts = tmp_path / 'cuts'
    hybrid = tmp_path / 'hybrid'
    cut_result = _pid_cli(staged.parents[1], cuts, '--central-pid-policy', 'data_period',
                          '--forward-pid-policy', 'data_period')
    assert cut_result.returncode == 0, cut_result.stdout + cut_result.stderr
    ml_result = _pid_cli(staged.parents[1], hybrid, '--central-pid-policy', 'ml',
                         '--central-pid-bundle', str(central), '--forward-pid-policy', 'ml',
                         '--forward-pid-bundle', str(forward))
    assert ml_result.returncode == 0, ml_result.stdout + ml_result.stderr
    path = 'pre_analisi_1998_uv.root'
    old, old_meta = read_all(cuts / path)
    new, meta = read_all(hybrid / path)
    assert old_meta['source_sha256'] == meta['source_sha256']
    assert len(old) == len(new) == 2
    if score == .5 or coverage == 'different_source':
        assert old == new
    elif score == .9:
        assert all(len(a['protons.fCoordinates.fT']) < len(b['protons.fCoordinates.fT'])
                   for a, b in zip(old, new, strict=True))
    else:
        assert all(65.0 not in before['pions_theta'] and 65.0 in after['pions_theta']
                   for before, after in zip(old, new, strict=True))
    source_counts = meta['counts'][0]
    assert source_counts['source'] == str(staged)
    assert source_counts['source_sha256'] == meta['inputs'][0]['sha256']
    counters = {(row['detector'], row['type_or_association']): row for row in source_counts['pid_candidate_counts']}
    assert counters['central', 13]['candidates'] == 4
    assert counters['central', 13]['ml_proton'] == (4 if score == .9 and coverage == 'both' else 0)
    assert counters['central', 13]['ml_pion'] == (2 if coverage == 'missing_only' else 0)
    assert counters['central', 13]['fallback_unsupported_domain'] == (
        2 if coverage == 'missing_only' else 4 if coverage == 'different_source' else 0)
    assert counters['central', 13]['fallback_ambiguous_score'] == (4 if score == .5 else 0)
    assert counters['central', 14]['fallback_unsupported_domain'] == 2
    assert counters['forward', 6]['fallback_ambiguous_score'] == 2
    assert counters['forward', 5]['fallback_unsupported_domain'] == 2
    assert meta['central_pid_policy']['model']['sha256'] == descriptor['model']['sha256']
    assert meta['central_pid_policy']['controls']['label_status'] == 'provisional_weak_kinematic'
    assert 'pid_candidate_counts' not in meta['central_pid_policy']
    manifest = json.loads((hybrid / 'preanalysis_manifest.json').read_text())
    assert manifest['counts'][0] == source_counts
    if score == .9 and coverage == 'both':
        from event_selector.select_events import run as select

        selected = tmp_path / 'h85'
        select(hybrid, selected, pattern=path, threads=1)
        h85 = selected / 'analisi_1998_uv.root'
        with uproot.open(h85) as result:
            assert json.loads(result['preanalysis_provenance'].member('fTitle')) == meta
        reco = tmp_path / 'reco.root'
        result = subprocess.run([
            sys.executable, '-B', '-m', 'reconstruction.reconstruct_eta_pi0_chi2',
            '--input-dir', str(selected), '--input-tree', 'h85', '--profile', 'uv',
            '--output-file', str(reco),
        ], cwd=REPO, capture_output=True, text=True, timeout=45)
        assert result.returncode == 0, result.stdout + result.stderr
        with uproot.open(reco) as output:
            provenance = json.loads(output['reconstruction_provenance'].member('fTitle'))
            for detector in ('central', 'forward'):
                record, = provenance[f'{detector}_pid_policies']
                assert record['policy'] == meta[f'{detector}_pid_policy']
                assert record['sha256'] == hashlib.sha256(h85.read_bytes()).hexdigest()


@pytest.mark.parametrize('failure', ['digest', 'feature_order', 'booster_feature_order', 'runtime'])
def test_frozen_pid_cli_rejects_incompatible_bundle(tmp_path, failure):
    source = tmp_path / 'raw/1998_uv/run1321.root'
    fixture_h70(source, ending_run=1321)
    bundle, descriptor = _write_hybrid_bundle(
        tmp_path / 'central', source, score=.9, reverse_booster_features=failure == 'booster_feature_order')
    if failure == 'digest':
        descriptor['model']['sha256'] = '0' * 64
    if failure == 'feature_order':
        descriptor['features'].reverse()
    if failure == 'runtime':
        descriptor['runtime']['config']['device'] = 'cuda'
    bundle.write_text(json.dumps(descriptor))
    out = tmp_path / 'rejected'
    result = _pid_cli(source.parents[1], out, '--central-pid-policy', 'ml',
                      '--central-pid-bundle', str(bundle))
    assert result.returncode != 0
    message = {'digest': 'model SHA-256', 'feature_order': 'feature order',
               'booster_feature_order': 'booster feature order differs', 'runtime': 'unsupported runtime settings'}
    assert message[failure] in result.stderr
    assert not out.exists()


@pytest.mark.parametrize('branch_name,policy', [('T_bar_track', 'ml'), ('Dedx_track', 'data_period')])
def test_tagged_payload_read_error_aborts_preanalysis_publication(tmp_path, branch_name, policy):
    original = tmp_path / 'original.root'
    fixture_h70(original, ending_run=1321)
    staged = tmp_path / 'raw/1998_uv/run1321.root'
    staged.parent.mkdir(parents=True)
    source = ROOT.TFile.Open(str(original), 'READ')
    target = ROOT.TFile.Open(str(staged), 'RECREATE')
    target.SetCompressionSettings(101)
    try:
        original_tree = source.Get('h70')
        tree = original_tree.CloneTree(0)
        for entry in (0, 2):  # Two tagged groups with separate baskets.
            assert original_tree.GetEntry(entry) > 0
            for _ in range(8):
                tree.Fill()
            tree.FlushBaskets()
        tree.Write()
    finally:
        target.Close()
        source.Close()

    with uproot.open(staged) as source:
        key = source['h70'][branch_name].basket_key(1)
        offset = int(key.fSeekKey + key.fKeylen)
    with staged.open('r+b') as stream:
        stream.seek(offset)
        assert stream.read(2) == b'ZL'
        stream.seek(offset)
        stream.write(b'??')
    # The branch schema and denominator are still readable. The bundle, when
    # active, must bind this exact corrupted source to reach the event reader.
    with uproot.open(staged) as source:
        tree = source['h70']
        assert tree['Idrun'].array(library='np').tolist() == [1321] * 16
        with pytest.raises(ValueError, match='unrecognized compression'):
            tree[branch_name].array(library='ak')
    args = ['--central-pid-policy', policy, '--forward-pid-policy', 'data_period']
    if policy == 'ml':
        bundle, _ = _write_hybrid_bundle(tmp_path / 'central', staged, score=.9)
        args.extend(['--central-pid-bundle', str(bundle)])
    output = tmp_path / 'must-not-publish'
    result = _pid_cli(staged.parents[1], output, *args)
    assert result.returncode != 0, result.stdout + result.stderr
    assert f'Cannot read tagged h70 entry 8 from {staged}' in result.stderr
    assert not output.exists()
