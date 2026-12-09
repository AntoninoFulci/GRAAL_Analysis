import csv
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location('pid_inventory', Path(__file__).resolve().parents[1] / 'scripts/inventory_pid_h70.py')


def load():
    module = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(module)
    return module


def test_catalog_reconciliation_and_errors(tmp_path):
    mod = load()
    raw = tmp_path / 'raw'
    for period, run in [('1998_uv', 1321), ('1998_uv', 1322), ('1999_vis', 2000), ('2001_d', 3000), ('1998_uv', 9999)]:
        path = raw / period / f'run{run}.root'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'raw')
    catalog = tmp_path / 'runs.csv'
    with catalog.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['run_number', 'source_period', 'target', 'beam_type'])
        writer.writeheader()
        for run, period, target, beam in [(1321, '1998_uv', 'P', 'UV'), (1322, '1998_uv', 'P', 'UV'), (1324, '1998_uv', 'P', 'UV'), (2000, '1999_vis', 'P', 'VIS'), (3000, '2001_d', 'D', 'UV')]:
            writer.writerow(dict(run_number=run, source_period=period, target=target, beam_type=beam))
    quality = tmp_path / 'quality.json'
    quality.write_text(json.dumps({'excluded_runs': [{'run': 1322, 'period': '1998_uv'}]}))
    def header(path):
        if path.name == 'run2000.root':
            return {'entries': 1, 'uuid': 'uuid', 'branches': {}, 'errors': ['missing branches: Idrun']}
        return {'entries': 1, 'uuid': 'uuid', 'branches': {'Idrun': 'int32_t'}, 'errors': []}
    rows = mod.inventory(raw, catalog, quality, read_header=header)['files']
    by_run = {r['run']: r for r in rows}
    assert by_run[1321]['eligible'] and by_run[1321]['split_role'] == 'training'
    assert not by_run[1322]['eligible'] and 'quality_excluded' in by_run[1322]['issues']
    assert 'missing_file' in by_run[1324]['issues'] and by_run[1324]['split_role'] == 'tuning'
    assert not by_run[2000]['eligible'] and 'schema_error' in by_run[2000]['issues']
    assert not by_run[3000]['eligible'] and 'unsupported_target' in by_run[3000]['issues']
    assert not by_run[9999]['eligible'] and 'not_in_catalog' in by_run[9999]['issues']
    assert by_run[1321]['identity_strength'] == 'stat_provisional'


def test_output_is_never_overwritten(tmp_path):
    mod = load()
    out = tmp_path / 'out.json'
    mod.write_output(out, {'first': True})
    with pytest.raises(FileExistsError):
        mod.write_output(out, {'second': True})
    assert json.loads(out.read_text()) == {'first': True}


def test_root_header_rejects_wrong_type_and_empty(tmp_path):
    import numpy as np
    import uproot
    mod = load()
    path = tmp_path / 'wrong.root'
    with uproot.recreate(path) as f:
        tree = f.mktree('h70', {'Idrun': 'uint8', 'Nass_3': 'int32'})
        tree.extend({'Idrun': np.array([1], dtype=np.uint8), 'Nass_3': np.array([0], dtype=np.int32)})
    result = mod.read_root_header(path)
    assert any('incompatible branch Idrun' in e for e in result['errors'])
    assert any('missing branch: Ncstrip' in e for e in result['errors'])
    empty = tmp_path / 'empty.root'
    with uproot.recreate(empty) as f:
        f.mktree('h70', {'Idrun': 'uint32'})
    assert 'empty h70 tree' in mod.read_root_header(empty)['errors']


def test_missing_tree_is_reported_and_not_eligible(tmp_path):
    import uproot
    mod = load()
    raw = tmp_path / 'raw' / '1998_uv'
    raw.mkdir(parents=True)
    with uproot.recreate(raw / 'run1321.root'):
        pass
    catalog = tmp_path / 'runs.csv'
    catalog.write_text('run_number,source_period,target,beam_type\n1321,1998_uv,P,UV\n')
    quality = tmp_path / 'quality.json'
    quality.write_text('{"excluded_runs": []}')
    result = mod.inventory(raw.parent, catalog, quality)
    assert 'read_error' in result['files'][0]['issues']
    assert not result['files'][0]['eligible']
    assert result['catalog_sha256_before'] == result['catalog_sha256_after']
    assert result['quality_sha256_before'] == result['quality_sha256_after']


def test_wrong_count_leaf_is_rejected():
    mod = load()
    class Leaf:
        def member(self, name): return 1
    class Branch:
        typename = 'float[]'
        count_branch = type('Counter', (), {'name': 'Nparf'})()
        def member(self, name): return [Leaf()]
    class Tree:
        def __contains__(self, name): return name == 'Dedx_track'
        def __getitem__(self, name): return Branch()
    branches, errors = mod.check_schema(Tree())
    assert branches['Dedx_track']['count'] == 'Nparf'
    assert any('incompatible branch Dedx_track' in e for e in errors)


def test_malformed_catalog_fails(tmp_path):
    mod = load()
    raw = tmp_path / 'raw'
    raw.mkdir()
    catalog = tmp_path / 'catalog.csv'
    catalog.write_text('run_number,source_period,target,beam_type\n1,,P,UV\n')
    quality = tmp_path / 'quality.json'
    quality.write_text('{"excluded_runs": []}')
    with pytest.raises(ValueError, match='malformed catalog'):
        mod.inventory(raw, catalog, quality)


def test_ipol_type_is_required_and_metadata_mode_must_be_string(tmp_path):
    import numpy as np
    import uproot
    mod = load()
    wrong = tmp_path / 'wrong-ipol.root'
    with uproot.recreate(wrong) as f:
        tree = f.mktree('h70', {'Idrun': 'uint32', 'Ipol': 'int32'})
        tree.extend({'Idrun': np.array([1321], dtype=np.uint32),
                     'Ipol': np.array([1], dtype=np.int32)})
    result = mod.read_root_header(wrong)
    assert any('incompatible branch Ipol' in error for error in result['errors'])
    bad = tmp_path / 'bad-metadata.root'
    with uproot.recreate(bad) as f:
        f['metadata'] = '{"mode": null}'
        f.mktree('h70', {'Idrun': 'uint32'})
    with pytest.raises(ValueError, match='metadata mode'):
        mod.read_root_header(bad)
