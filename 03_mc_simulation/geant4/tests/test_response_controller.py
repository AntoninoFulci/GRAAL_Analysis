"""Focused tests for the maintained response-only command."""
import subprocess
import sys
from pathlib import Path

CONTROLLER = Path(__file__).resolve().parents[1] / 'response_controller.py'


def test_cli_exposes_explicit_bindings():
    result = subprocess.run([sys.executable, str(CONTROLLER), '--help'], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    for option in ('--mode', '--campaign-root', '--source-root', '--source-manifest', '--source-manifest-sha256', '--dry-run', '--run'):
        assert option in result.stdout

import hashlib
import importlib.util
import json
import os
import signal
import time

import pytest

spec = importlib.util.spec_from_file_location('response_controller', CONTROLLER)
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    return path


def fixture(tmp_path, mode='serial'):
    source = tmp_path / 'source'
    source.mkdir()
    output = tmp_path / 'campaign'
    output.mkdir()
    data = tmp_path / 'inputs'
    transport = data / 'transport'
    binary = data / 'bin'
    truth = put(transport / 'truth/truth.root', json.dumps({'mc': {'num_entries': 1}}))
    events = put(transport / 'events/transport.root', json.dumps({'summary': {'events': 1, 'attempted_events': 1, 'aborted': 0, 'storage_mode': 'compact', 'hit_schema_version': 3, 'seed': 2, 'threads': 1}, 'events': {'event': [0], 'aborted': [False]}}))
    put(transport / 'run.json', '{}')
    beam_data = {'events': 1, 'exported_events': 1, 'source_events': 1, 'source_identity': {'events': 1, 'source_events': 1, 'channel': '3pi0', 'source': str(truth), 'source_sha256': digest(truth), 'beam_window_GeV': [1.1, 1.5]}, 'transport_sha256': digest(events), 'truth_path': str(truth), 'truth_sha256': digest(truth)}
    beam = put(data / 'beam.root', json.dumps({'metadata': beam_data, 'beam_events': {'event': [0], 'source_entry': [0], 'generation_weight': [1]}}))
    for name in ('digitize', 'cylinders', 'central', 'newplan', 'forward'):
        put(binary / ('graal_' + name), 'fake')
    for name in ('central.root', 'tagger.root', 'uv.npz', 'targets.json'):
        put(data / name, 'fixture')
    (data / 'conditions').mkdir()
    # A fake uproot reader lets the unchanged maintained audit inspect tiny JSON
    # records; all reader code is pinned and is confined to this test source.
    put(source / 'uproot.py', '''import json\nfrom pathlib import Path\nimport numpy as np\nclass Node:\n def __init__(self, x): self.x=x; self.classname="fake"; self.num_entries=x.get("num_entries", 0)\n def __str__(self): return json.dumps(self.x)\n def arrays(self, fields=None, library=None): return {k:np.array(v) for k,v in self.x.items() if fields is None or k in fields}\nclass File:\n def __init__(self,p): self.data=json.loads(Path(p).read_text())\n def __enter__(self): return self\n def __exit__(self,*args): pass\n def __getitem__(self,k): return Node(self.data[k])\ndef open(p): return File(p)\n''')
    fake = '''import hashlib,json,os,time\nfrom pathlib import Path\ndef sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()\ndef write(p,x):\n p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x))\ndef stage(name,b):\n p=Path(b)/"trace"\n with p.open("a") as f: f.write(name+" start\\n")\n time.sleep(.03)\n with p.open("a") as f: f.write(name+" end\\n")\ndef h70(raw,central,forward,trigger,out,**kw):\n b=Path(out).parent;stage("h70",b); period=kw["period"]; run=kw["acquisition_run"]; beam=Path(kw["generation_ledger_root"]).resolve()\n rawout=Path(out)/"raw"/period/f"run{run}.root"; ledger=Path(out)/"ledger.root"\n write(rawout,{})\n write(ledger,{"metadata":{"generation_ledger_sha256":sha(beam)},"h70_events":{"event":[0],"source_entry":[0],"generation_weight":[1],"h70_entry":[0]}})\n config={"period":period,"acquisition_run":run,"response_source":{"run":1321,"period":"1998_uv"},"generation_ledger_sha256":sha(beam)}\n write(Path(out)/"provenance.root",{"metadata":{"configuration":config,"output_sha256":{str(rawout.relative_to(out)):sha(rawout),str(ledger.relative_to(out)):sha(ledger)},"input_sha256":{str(beam):sha(beam)}}})\ndef select(out):\n b=Path(out).parent;stage("selection",b); raw=b/"h70/raw/1998_uv/run1321.root"\n pp={"inputs":[{"path":str(raw),"sha256":sha(raw)}],"central_pid_policy":{"name":"legacy_mc_etadeu_bgo"},"forward_pid_policy":{"name":"legacy_mc_etadeu_ow"}}\n write(Path(out)/"analisi_1998_uv.root",{"preanalysis_provenance":pp,"h85":{"RawSourceFile":[str(raw)],"RawSourceEntry":[0]}})\n'''
    put(source / '03_mc_simulation/__init__.py', '')
    put(source / '03_mc_simulation/geant4/__init__.py', '')
    put(source / '03_mc_simulation/geant4/fake.py', fake)
    definitions = {
        'digitize': 'def digitize(raw,run,legacy,out,*a,**k): stage("digitize",Path(out).parent)',
        'cylinders': 'def reconstruct(raw,legacy,out,*a,**k): stage("cylinders",Path(out).parent)',
        'central': 'def reconstruct(raw,digits,cyl,config,out,*a,**k): stage("central",Path(out).parent)',
        'newplan': 'def reconstruct(raw,legacy,out,*a,**k): stage("newplan",Path(out).parent)',
        'forward': 'def reconstruct(raw,tracking,legacy,out,*a,**k): stage("forward",Path(out).parent)',
        'trigger': 'def diagnose_trigger(digits,kind,setting,run,legacy,out,*a,**k): stage("trigger",Path(out).parent)',
        'tagger': 'def reconstruct(raw,beam,hist,out,*a,**k): stage("tagger",Path(out).parent)',
        'h70': 'export_h70=h70',
    }
    for name, body in definitions.items():
        put(source / f'03_mc_simulation/geant4/{name}.py', 'from pathlib import Path\nfrom .fake import stage,h70\n' + body + '\n')
    put(source / 'scripts/run_preanalysis.py', 'import sys\nfrom pathlib import Path\nfrom mc_simulation.geant4.fake import stage\nout=Path(sys.argv[sys.argv.index("--output-dir")+1]);stage("preanalysis",out.parent)\n')
    put(source / '02_event_selector/__init__.py', '')
    put(source / '02_event_selector/select_events.py', 'import sys\nfrom mc_simulation.geant4.fake import select\nselect(sys.argv[sys.argv.index("--output-dir")+1])\n')
    files = {str(p.relative_to(source)): digest(p) for p in source.rglob('*') if p.is_file()}
    manifest = put(tmp_path / 'manifest.json', json.dumps({'files': files}))
    pinned = [p for p in data.rglob('*') if p.is_file()] + [source / name for name in files]
    plan = {'phase': 'sizing', 'stream_id': 'test', 'profile': 'uv', 'channel': '3pi0', 'events': 1, 'threads': 1, 'beam_window_GeV': [1.1, 1.5], 'acquisition_period': '1998_uv', 'acquisition_run': 1321, 'response_source_run': 1321, 'central_config': str(data/'central.root'), 'tagger_histograms': str(data/'tagger.root'), 'conditions': str(data/'conditions'), 'beam_target': str(data/'uv.npz'), 'target_manifest': str(data/'targets.json'), 'seeds': dict(zip(('generator','transport','digitize','cylinders','central','forward','tagger'), range(1,8))), 'resources': {'minimum_free_bytes': 1, 'minimum_available_memory_bytes': 1, 'rss_limit_bytes': 1024**3, 'projected_storage_bytes': 1}, 'pins': {str(p): digest(p) for p in pinned}, 'mode': mode, 'replay_transport': str(transport), 'replay_binary_dir': str(binary), 'replay_beam': str(beam)}
    plan_path = put(tmp_path / 'plan.json', json.dumps(plan))
    args = [sys.executable, '-B', str(CONTROLLER), str(plan_path), '--campaign-root', str(output), '--source-root', str(source), '--source-manifest', str(manifest), '--source-manifest-sha256', digest(manifest)]
    return args, plan_path, plan, output, source, manifest


def execute(args, *options):
    return subprocess.run(args + list(options), text=True, capture_output=True, timeout=120)


def test_dry_run_binds_inputs_and_rejects_mutation(tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path)
    result = execute(args, '--dry-run')
    assert result.returncode == 0, result.stderr
    receipt = json.loads(result.stdout)
    assert receipt['execution_identity']['source_root'] == str(source)
    assert receipt['execution_identity']['source_manifest_sha256'] == digest(manifest)
    assert list(output.iterdir()) == []
    (source / 'uproot.py').write_text('changed')
    assert execute(args, '--dry-run').returncode != 0
    assert list(output.iterdir()) == []


def test_mode_and_path_escape_are_rejected_before_output(tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path, 'overlap')
    assert execute(args, '--dry-run').returncode != 0
    assert execute(args, '--dry-run', '--mode', 'overlap').returncode == 0
    (output / 'sizing').symlink_to(source, target_is_directory=True)
    result = execute(args, '--dry-run', '--mode', 'overlap')
    assert result.returncode != 0 and 'escape' in result.stderr


@pytest.mark.skipif(sys.platform != 'linux', reason='actual adapter requires Linux and GNU time')
@pytest.mark.parametrize('mode', ['serial', 'overlap'])
def test_real_cli_fake_stages_and_audit(tmp_path, mode):
    args, path, plan, output, source, manifest = fixture(tmp_path, mode)
    result = execute(args, '--run', '--mode', mode)
    assert result.returncode == 0, result.stderr
    stream = output / 'sizing/uv/test'
    receipt = json.loads((stream/'result.json').read_text())
    assert receipt['status'] == 'complete_pre_stage1'
    assert receipt['execution_identity']['controller_sha256'] == digest(CONTROLLER)
    assert receipt['execution_identity']['audit_sha256'] == digest(CONTROLLER.with_name('response_audit.py'))
    assert json.loads((stream/'audit.json').read_text())['proof']['generated_origins'] == 1
    trace = (stream/'trace').read_text().splitlines()
    for before, after in [('digitize','cylinders'),('cylinders','central'),('newplan','forward'),('central','trigger'),('forward','trigger'),('trigger','tagger'),('tagger','h70'),('h70','preanalysis'),('preanalysis','selection')]:
        assert trace.index(before+' end') < trace.index(after+' start')
    if mode == 'serial':
        assert [x['name'] for x in receipt['stages']] == list(controller.REPLAY_STAGES)
    assert execute(args, '--run', '--mode', mode).returncode != 0


def test_internal_stage_rejects_changed_controller_or_plan(tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path)
    stream = output / 'sizing/uv/test'
    stream.mkdir(parents=True)
    copy = put(stream/'plan.json', path.read_text())
    internal = args.copy()
    internal[3] = str(copy)
    identity = ['--internal-stage','digitize','--stream-dir',str(stream), '--controller-sha256', '0'*64, '--audit-sha256',digest(CONTROLLER.with_name('response_audit.py')), '--plan-sha256', digest(copy)]
    result = execute(internal, *identity)
    assert result.returncode != 0 and 'identity mismatch' in result.stderr
    identity[5] = digest(CONTROLLER)
    identity[-1] = '0'*64
    result = execute(internal, *identity)
    assert result.returncode != 0 and 'plan identity mismatch' in result.stderr


def scheduler_fixture(monkeypatch, tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path, 'overlap')
    monkeypatch.setattr(controller, 'ROOT', output)
    monkeypatch.setattr(controller, 'SOURCE', source)
    monkeypatch.setattr(controller, 'MANIFEST', manifest)
    monkeypatch.setattr(controller, 'MANIFEST_SHA', digest(manifest))
    monkeypatch.setattr(controller, 'IDENTITY', {'controller_sha256': digest(CONTROLLER), 'audit_sha256': digest(CONTROLLER.with_name('response_audit.py')), 'plan_sha256': digest(path)})
    timebin = put(tmp_path/'time', '#!/bin/sh\nout="$2"; shift 5; "$@"; code=$?; echo 0 0 0 0 0 > "$out"; exit $code\n')
    timebin.chmod(0o755)
    monkeypatch.setattr(controller, 'TIME_BIN', str(timebin))
    monkeypatch.setattr(controller, 'resource_check', lambda *a: {'free_bytes':10**15,'reserve_bytes':1,'memory_available_bytes':10**15,'rss_bytes':0})
    return path, plan, output


@pytest.mark.skipif(sys.platform != 'linux', reason='process scheduling requires Linux')
def test_failure_cleans_owned_sibling_and_preserves_unrelated(monkeypatch, tmp_path):
    path, plan, output = scheduler_fixture(monkeypatch, tmp_path)
    child_file = tmp_path/'child'
    stubborn = "import subprocess,sys,time;from pathlib import Path;c=subprocess.Popen([sys.executable,'-c','import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);time.sleep(30)']);Path(sys.argv[1]).write_text(str(c.pid));time.sleep(30)"
    monkeypatch.setattr(controller, 'command', lambda name,*a: [sys.executable, '-c', stubborn, str(child_file)] if name == 'digitize' else [sys.executable, '-c', 'import time;time.sleep(.5);raise SystemExit(7)'])
    unrelated = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(30)'], start_new_session=True)
    try:
        with pytest.raises(RuntimeError, match='exit 7'):
            controller.run_stream(path, plan)
        receipt=json.loads((output/'sizing/uv/test/result.json').read_text())
        assert receipt['status'] == 'incomplete_not_training_input'
        assert unrelated.poll() is None
        pid=int(child_file.read_text())
        rows=subprocess.check_output(['ps','-eo','pid=,stat='], text=True)
        assert not any(x[0]==str(pid) and not x[1].startswith('Z') for line in rows.splitlines() if len(x:=line.split())==2)
    finally:
        os.killpg(unrelated.pid, signal.SIGKILL)
        unrelated.wait()


@pytest.mark.skipif(sys.platform != 'linux', reason='process scheduling requires Linux')
@pytest.mark.parametrize('sig', [signal.SIGINT, signal.SIGTERM])
def test_cancellation_cleans_both_groups(monkeypatch, tmp_path, sig):
    path, plan, output = scheduler_fixture(monkeypatch, tmp_path)
    seen=[]
    def resources(plan, pgids=()):
        if len(pgids)==2:
            seen.extend(pgids)
            os.kill(os.getpid(), sig)
        return {'free_bytes':10**15,'reserve_bytes':1,'memory_available_bytes':10**15,'rss_bytes':0}
    monkeypatch.setattr(controller, 'resource_check', resources)
    monkeypatch.setattr(controller, 'command', lambda *a:[sys.executable,'-c','import time;time.sleep(30)'])
    with pytest.raises(RuntimeError, match='interrupted'):
        controller.run_stream(path, plan)
    assert len(seen)==2 and all(not controller.group_members(pgid) for pgid in seen)
    assert json.loads((output/'sizing/uv/test/result.json').read_text())['status']=='incomplete_not_training_input'


def test_unmanifested_importable_code_is_rejected(tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path)
    put(source/'rogue.py', 'raise RuntimeError("unexpected import")')
    result = execute(args, '--dry-run')
    assert result.returncode != 0 and 'unmanifested runtime code' in result.stderr
    assert list(output.iterdir()) == []


def test_source_manifest_accepts_pins_through_source_alias(tmp_path):
    args, path, plan, output, source, manifest = fixture(tmp_path)
    alias = tmp_path/'source-alias'
    alias.symlink_to(source, target_is_directory=True)
    plan['pins'] = {str(alias / Path(p).relative_to(source)) if Path(p).is_relative_to(source) else p: h for p, h in plan['pins'].items()}
    path.write_text(json.dumps(plan))
    args[args.index('--source-root')+1] = str(alias)
    result = execute(args, '--dry-run')
    assert result.returncode == 0, result.stderr


def test_rss_guard_sums_only_active_groups(monkeypatch):
    monkeypatch.setattr(controller, 'memory_available', lambda: {'MemTotal':10**15, 'MemAvailable':10**15})
    monkeypatch.setattr(controller.os, 'statvfs', lambda p:type('V',(),dict(f_bavail=10**15,f_frsize=1,f_blocks=10**15))())
    monkeypatch.setattr(controller.subprocess, 'check_output', lambda *a,**k:'1 7\n2 8\n3 100\n')
    plan={'resources':{'minimum_free_bytes':1,'minimum_available_memory_bytes':1,'rss_limit_bytes':14*1024}}
    with pytest.raises(RuntimeError, match='resource guard'):
        controller.resource_check(plan, [1,2])
    assert controller.resource_check(plan, [1])['rss_bytes']==7*1024
