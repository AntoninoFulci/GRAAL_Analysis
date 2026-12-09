"""Opt-in exhaustive WALL identity sets; no Geant4 transport."""
from pathlib import Path
import importlib.util
_spec = importlib.util.spec_from_file_location('wall_oracle_support', Path(__file__).with_name('test_forward_reconstruction.py'))
_oracle = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_oracle)
bins, cfg, evidence = _oracle.bins, _oracle.cfg, _oracle.evidence
payload, run, wall_digit, compare = _oracle.payload, _oracle.run, _oracle.wall_digit, _oracle.compare
import pytest


def membership(case, bins, cfg):
    text = run([bins[0], 'on', 'members'], input=payload(case, cfg))
    return text, {tuple(map(int, line.split()[1:])) for line in text.splitlines() if line.startswith('MEM ')}


# Reachable native digit fixtures. H: unassociated pair enters a later single-H
# cluster, whose explicit second energy add meets an already present identity.
# V: an unassociated pair is subsequently shared by two DOUBLE_BAR clusters.
TRANSITIVE = [
    (dict(mode=1, h=[[8,69,70,832,746],[7,21,18,796,745]],
          v=[[10,56,81,1014,852],[12,58,73,968,775]]),
     {(0,0,0,0,8),(0,0,1,1,7)}),
    (dict(mode=1, h=[[10,39,37,1004,839],[12,62,54,1061,711]],
          v=[[8,89,85,737,672],[7,36,28,683,642]]),
     {(0,0,1,1,12),(0,1,0,0,8),(0,1,1,1,7),
      (1,0,0,0,10),(1,1,0,0,8),(1,1,1,1,7)}),
]


@pytest.mark.parametrize('case,expected', TRANSITIVE)
def test_wall_transitive_constituents_both_orientations(case, expected, bins, cfg):
    text, members = membership(case, bins, cfg)
    assert 'AVAILABLE 1' in text
    assert members == expected
    # Source representatives, measured fields, angles, status and ordering are
    # independently checked against unchanged Fortran, in both recording modes.
    compare(case, bins, cfg)


@pytest.mark.parametrize('orientation', (0,1))
def test_direct_association_and_adjacent_cluster_donor(orientation, bins, cfg):
    case = dict(mode=1, h=[wall_digit(cfg, 13)], v=[wall_digit(cfg, 13, plane=1)])
    case['h' if orientation==0 else 'v'].append(wall_digit(cfg,14,plane=orientation))
    text, members = membership(case,bins,cfg)
    expected={(0,0,0,0,13),(0,1,0,0,13),(0,orientation,1,1,14)}
    assert members==expected
    compare(case,bins,cfg)


def test_rejected_digit_absent_from_members(bins, cfg):
    case = dict(mode=1, h=[[1, 0, 0, 0, 0], wall_digit(cfg, 14)], v=[wall_digit(cfg, 14, plane=1)])
    text, members = membership(case, bins, cfg)
    assert 'AVAILABLE 1' in text
    assert members == {(0, 0, 0, 1, 14), (0, 1, 0, 0, 14)}


def test_membership_preserves_source_numerics_and_repeated_additions(bins, cfg):
    case, expected = TRANSITIVE[0]
    off = compare(case, bins, cfg)
    on, members = membership(case, bins, cfg)
    assert members == expected
    assert '\n'.join(l for l in on.splitlines() if not l.startswith(('MEM ', 'AVAILABLE ')))+'\n' == off
    # The paired second hit is already in the representative's propagated set;
    # the genuine native second energy addition is nevertheless retained.
    lines=[line.split() for line in off.splitlines()]
    cluster=next(line for line in lines if line[0]=='WC')
    hits=[line for line in lines if line[0]=='WH']
    energy=sum(float(line[6]) for line in hits)
    assert float(cluster[4])==pytest.approx(energy,rel=3e-6)
    assert float(cluster[8])==pytest.approx(energy,rel=3e-6)
    assert float(cluster[4])>max(float(line[6]) for line in hits)
    assert len(members)==2


@pytest.mark.parametrize('case', [
    dict(mode=1),
    dict(mode=1,h=[[1,0,0,0,0]]),
    dict(mode=1,h=[[1,100,100,100,100],[1,100,100,100,100]]),
])
def test_membership_off_skips_sets_and_failure_is_unavailable(case,bins,cfg):
    text=run([bins[0],'off','members'],input=payload(case,cfg))
    assert 'AVAILABLE 0' in text and 'MEM ' not in text
    if 'UNSUPPORTED' in text:
        on,members=membership(case,bins,cfg)
        assert 'AVAILABLE 0' in on and not members


def test_membership_undefined_and_multiplicity_rejected_unavailable(bins,cfg):
    for case in (
        dict(mode=1,h=[wall_digit(cfg,12),wall_digit(cfg,13)]),
        dict(mode=1,h=[wall_digit(cfg,ch) for ch in (2,6,10,20)]),
    ):
        text,members=membership(case,bins,cfg)
        assert 'AVAILABLE 0' in text and not members


def test_generated_instrumentation_reproducible(tmp_path):
    from pathlib import Path
    module, G4 = _oracle.module, _oracle.G4
    import hashlib
    import os
    configured = os.environ.get('GRAAL_PINNED_F2C')
    if not configured:
        pytest.skip('optional regeneration dependency: set GRAAL_PINNED_F2C to pinned Netlib f2c 20240504')
    f2c = Path(configured).expanduser().resolve()
    if not f2c.is_file():
        pytest.skip(f'optional pinned f2c executable unavailable: {f2c}')
    assert hashlib.sha256(f2c.read_bytes()).hexdigest() in module('generator').PINNED_F2C_SHA256
    output, manifest = tmp_path/'ForwardSourceKernels.hh', tmp_path/'manifest.json'
    module('generator').generate(f2c, tmp_path/'generation', output=output, manifest=manifest)
    assert output.read_bytes() == (G4/'src/ForwardSourceKernels.hh').read_bytes()
    import json
    provenance=json.loads(manifest.read_text())
    assert len(provenance['wall_truth_transitions'])==16
    assert provenance['f2c_sha256']==hashlib.sha256(f2c.read_bytes()).hexdigest()
    assert provenance['generator_sha256']==hashlib.sha256((G4/'tests/generate_forward_kernels.py').read_bytes()).hexdigest()
    assert provenance['sources'][-1]['sha256']==hashlib.sha256(output.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        module('generator').generate(f2c, tmp_path/'generation2', output=output, manifest=tmp_path/'other.json')


@pytest.fixture
def launcher(monkeypatch):
    """Load this checkout even when an unrelated package is installed."""
    import sys
    path = _oracle.G4/'forward_reconstruction_config.py'
    spec = importlib.util.spec_from_file_location('mc_simulation.geant4.forward_reconstruction_config', path)
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    monkeypatch.setitem(sys.modules, spec.name, config)
    spec = importlib.util.spec_from_file_location('wall_membership_launcher', _oracle.G4/'forward.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_launch(tmp_path, monkeypatch, launcher, *, truth, native_membership=True, horizontal13_14=None):
    import hashlib
    import json
    import subprocess
    import uproot
    import numpy as np
    source, tracking = tmp_path/'input.root', tmp_path/'tracking.root'
    source.write_bytes(b'synthetic transport identity only; no transport')
    with uproot.create(tracking) as root:
        root['metadata'] = json.dumps(dict(input_md5=hashlib.md5(source.read_bytes()).hexdigest()))
    called=[]
    def native(command, **kwargs):
        called.append(command)
        target=Path(command[4]);target.mkdir()
        with uproot.create(target/'forward.root') as root:
            root.mktree('forward_events', {'run':'int32', 'event':'int32'})
            root['forward_events'].extend(dict(run=np.array([1],dtype='i4'),event=np.array([0],dtype='i4')))
            root['summary']=json.dumps(dict(status='selected26_forward_diagnostic_complete',physical_validation=False,physics_validation=False,events=1))
            vertical = command[command.index('--vertical14')+1]
            horizontal = command[command.index('--horizontal13-14')+1]
            root['metadata']=json.dumps(dict(truth_provenance=native_membership,vertical14=vertical,horizontal13_14=horizontal,
                wall_response_identity=f'selected26_run1321_v14_{vertical}_h13h14_{horizontal}'))
            if native_membership:
                root.mktree('wall_cluster_members',dict(run='int32',event='int32',cluster_index='uint64',orientation='int32',accepted_hit_index='int32',digit_index='int32',channel='int32'))
                root.mktree('wall_membership_events',dict(run='int32',event='int32',available='int32'))
                root['wall_membership_events'].extend(dict(run=np.array([1],dtype='i4'),event=np.array([0],dtype='i4'),available=np.array([1],dtype='i4')))
        return subprocess.CompletedProcess(command,0,'synthetic response','')
    monkeypatch.setattr(launcher.subprocess,'run',native)
    output=launcher.reconstruct(source,tracking,launcher.DEFAULT_DATA,tmp_path/'output',Path(__file__),1618,truth_provenance=truth,horizontal13_14=horizontal13_14)
    with uproot.open(output.parent/'provenance.root') as root:
        provenance=json.loads(str(root['metadata']))
    return called,provenance


@pytest.mark.parametrize('truth',(False,True))
def test_python_opt_in_provenance_and_default_source_run(tmp_path,monkeypatch,launcher,truth):
    calls,provenance=fake_launch(tmp_path,monkeypatch,launcher,truth=truth)
    assert calls[0][6:]==(['--truth-provenance','on'] if truth else [])+['--vertical14','unit','--horizontal13-14','unit']
    assert provenance['vertical14']=='unit'
    assert provenance['horizontal13_14']=='unit'
    assert provenance['truth_provenance'] is truth
    assert provenance['source_run']==1321


def test_python_explicit_unit_horizontal_response(tmp_path,monkeypatch,launcher):
    calls,provenance=fake_launch(tmp_path,monkeypatch,launcher,truth=False,horizontal13_14='unit')
    assert calls[0][-2:]==['--horizontal13-14','unit']
    assert provenance['horizontal13_14']=='unit'
    assert provenance['wall_response_identity']=='selected26_run1321_v14_unit_h13h14_unit'


@pytest.mark.parametrize('source_run,value',[(4300,'unit'),(1321,'invalid'),(1321,False)])
def test_python_rejects_invalid_horizontal_response(launcher,source_run,value):
    with pytest.raises(ValueError,match='H13/H14'):
        launcher.reconstruct('missing','missing','missing','missing','missing',1618,source_run=source_run,horizontal13_14=value)


def test_python_on_rejects_missing_native_membership(tmp_path,monkeypatch,launcher):
    with pytest.raises(RuntimeError,match='membership'):
        fake_launch(tmp_path,monkeypatch,launcher,truth=True,native_membership=False)


@pytest.mark.parametrize('value',('on',1,None))
def test_python_truth_mode_strict_bool(launcher,value):
    with pytest.raises(ValueError,match='bool'):
        launcher.reconstruct('missing','missing','missing','missing','missing',1618,truth_provenance=value)


def test_python_duplicate_or_invalid_mode_flags(launcher):
    for flags in (['--truth-provenance','on','--truth-provenance','off'], ['--truth-provenance','invalid'],
                  ['--vertical14','own-channel','--vertical14=historical'],
                  ['--horizontal13-14','unit','--horizontal13-14=historical']):
        with pytest.raises(SystemExit) as error:
            launcher.main(['--mode','selected26_forward_reconstruction_diagnostic','--input','missing','--tracking','missing','--output','missing','--seed','1618','--source-run','1321',*flags])
        assert error.value.code==2


@pytest.mark.parametrize('orientation,associated',[(0,0),(0,1),(1,0),(1,1)])
def test_double_bar_all_four_membership_branches(orientation,associated,bins,cfg):
    case=dict(mode=5,double=[orientation+1,associated])
    compare(case,bins,cfg)
    text=run([bins[0],'on','members'],input=payload(case,cfg))
    actual={tuple(map(int,line.split()[1:])) for line in text.splitlines() if line.startswith('KM ')}
    expected={(1,orientation,1),(1,1-orientation,0)}
    if not associated:expected|={(0,orientation,0),(0,1-orientation,0)}
    assert actual==expected
