#!/usr/bin/env python3
"""Isolated downstream replay of pinned, completed transport products."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import threading

ROOT=None
SOURCE=None
MANIFEST=None
MANIFEST_SHA=None
IDENTITY=None
AUDIT=Path(__file__).resolve().with_name("response_audit.py")
TIME_BIN='/usr/bin/time'
CHANNELS={'eta_pi0','pi0pi0','3pi0','eta_2pi0','omega_pi0','etaprime','eta_via_3pi0','4pi0','eta_pi0_via_3pi0'}
VIS=CHANNELS-{'eta_2pi0','omega_pi0','etaprime'}
SEED_NAMES={'generator','transport','digitize','cylinders','central','forward','tagger'}


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def validate(plan):
    profile=plan.get('profile'); channel=plan.get('channel'); phase=plan.get('phase')
    if profile not in ('uv','vis') or channel not in (CHANNELS if profile=='uv' else VIS):
        raise ValueError('unknown or physically closed channel/profile')
    if phase not in ('sizing','production'):raise ValueError('invalid phase')
    if (plan.get('acquisition_period'),plan.get('acquisition_run')) != (('1998_uv',1321) if profile=='uv' else ('1999_vis',1964)):
        raise ValueError('invalid acquisition identity')
    if plan.get('response_source_run') != 1321:raise ValueError('invalid response source')
    if plan.get('beam_window_GeV') != ([1.1,1.5] if profile=='uv' else [0.9313,1.1]):raise ValueError('invalid profile domain')
    n=plan.get('events'); threads=plan.get('threads'); seeds=plan.get('seeds',{})
    if type(n) is not int or not 1<=n<=2147483647 or type(threads) is not int or not 1<=threads<=48:raise ValueError('invalid event/thread count')
    if set(seeds)!=SEED_NAMES or any(type(x) is not int or not 1<=x<=2147483647 for x in seeds.values()) or len(set(seeds.values()))!=7:raise ValueError('invalid or repeated seeds')
    name=plan.get('stream_id','')
    if not name or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789_-' for c in name):raise ValueError('unsafe stream ID')
    for k in ('minimum_free_bytes','minimum_available_memory_bytes','rss_limit_bytes','projected_storage_bytes'):
        x=plan.get('resources',{}).get(k)
        if type(x) is not int or x<=0:raise ValueError('invalid resource policy')
    pins=plan.get('pins',{})
    if not pins or not all(Path(p).is_absolute() and isinstance(h,str) and len(h)==64 for p,h in pins.items()):raise ValueError('missing immutable input pins')
    for field in ('conditions','central_config','tagger_histograms'):
        if not Path(plan.get(field,'')).is_absolute():raise ValueError('missing absolute input path: '+field)
    if plan['central_config'] not in pins or plan['tagger_histograms'] not in pins:raise ValueError('unbound detector input')
    target=plan.get('beam_target',''); manifest=plan.get('target_manifest','')
    if not Path(target).is_absolute() or Path(target).name != profile+'.npz' or target not in pins or manifest not in pins:raise ValueError('invalid profile target binding')
    return plan


def check_pins(pins):
    for path,digest in pins.items():
        if sha(path)!=digest:raise RuntimeError('changed input: '+path)


def memory_available():
    values={}
    with open('/proc/meminfo') as f:
        for line in f:
            k,_,v=line.partition(':')
            if k in ('MemTotal','MemAvailable'):values[k]=int(v.split()[0])*1024
    return values


def resource_check(plan, pgids=()):
    disk=os.statvfs(ROOT);free=disk.f_bavail*disk.f_frsize;capacity=disk.f_blocks*disk.f_frsize
    memory=memory_available();r=plan['resources']
    disk_reserve=max(100*1024**3, math.ceil(.1*capacity),r['minimum_free_bytes'])
    memory_reserve=max(16*1024**3,math.ceil(.15*memory['MemTotal']),r['minimum_available_memory_bytes'])
    rss=0
    if pgids:
        out=subprocess.check_output(['ps','-eo','pgid=,rss='],text=True)
        rss=sum(int(x[1])*1024 for line in out.splitlines() if len(x:=line.split())==2 and int(x[0]) in pgids)
    if free<disk_reserve or memory['MemAvailable']<memory_reserve or rss>r['rss_limit_bytes']:
        raise RuntimeError('resource guard exceeded')
    return {'free_bytes':free,'memory_available_bytes':memory['MemAvailable'],'rss_bytes':rss,'reserve_bytes':disk_reserve}


def native_stage(name, plan, b):
    response_data=SOURCE/'data/geant4_response/selected26_legacy09_v1'
    raw=b/'transport/events/transport.root'; binary=lambda n:b/'transport/build'/('graal_'+n)
    s=plan['seeds']; run=plan['acquisition_run']; period=plan['acquisition_period']; response=plan['response_source_run']
    if name not in REPLAY_STAGES:raise ValueError('upstream stage forbidden in replay')
    if name=='digitize':
        from mc_simulation.geant4.digitize import digitize
        transfer={'transfer_acquisition_period':period,'transfer_acquisition_run':run} if plan['profile']=='vis' else {}
        digitize(raw,response,response_data,b/'response',binary('digitize'),s[name],**transfer)
    elif name=='cylinders':
        from mc_simulation.geant4.cylinders import reconstruct
        reconstruct(raw,response_data,b/'cylinders',binary('cylinders'),s[name])
    elif name=='central':
        from mc_simulation.geant4.central import reconstruct
        reconstruct(raw,b/'response/digits/response.root',b/'cylinders/cylinders/cylinders.root',plan['central_config'],b/'central',binary('central'),s[name])
    elif name=='newplan':
        from mc_simulation.geant4.newplan import reconstruct
        reconstruct(raw,response_data,b/'newplan',binary('newplan'))
    elif name=='forward':
        from mc_simulation.geant4.forward import reconstruct
        reconstruct(raw,b/'newplan/tracking/tracking.root',response_data,b/'forward',binary('forward'),s[name],source_run=response)
    elif name=='trigger':
        from mc_simulation.geant4.trigger import diagnose_trigger
        diagnose_trigger(b/'response/digits/response.root','either','09',response,response_data,b/'trigger',forward_root=b/'forward/forward/forward.root')
    elif name=='tagger':
        from mc_simulation.geant4.tagger import reconstruct
        reconstruct(raw,b/'beam.root',plan['tagger_histograms'],b/'tagger',acquisition_run=response,seed=s[name],data_directory=response_data)
    elif name=='h70':
        from mc_simulation.geant4.h70 import export_h70
        export_h70(raw,b/'central/central/central.root',b/'forward/forward/forward.root',b/'trigger/diagnostic/trigger.root',b/'h70',period=period,acquisition_run=run,response_source_run=response,polarization=0,tagger_root=b/'tagger/tagger/tagger.root',generation_ledger_root=b/'beam.root')
    elif name=='audit':
        import importlib.util
        spec=importlib.util.spec_from_file_location('response_audit', AUDIT)
        audit=importlib.util.module_from_spec(spec); spec.loader.exec_module(audit)
        paths,proof=audit.cohort(b,b/'h85'/f'analisi_{period}.root',plan['channel'],period,run)
        if proof['generated_origins']!=plan['events'] or proof['native_seed']!=s['transport'] or proof['native_threads']!=plan['threads']:raise RuntimeError('native audit mismatch')
        with (b/'audit.json').open('x') as f:json.dump({'paths':paths,'proof':proof},f,indent=2);f.write('\n')
    else:raise ValueError(name)


def command(name, plan_path, plan, b):
    if name=='preanalysis':
        return [sys.executable,'-B',str(SOURCE/'scripts/run_preanalysis.py'),'--raw-dir',str(b/'h70/raw'),'--output-dir',str(b/'h80'),'--cuts-dir',str(SOURCE/'01_pre_analysis/cuts'),'--cpus','1','--forward-pid-policy','auto']
    if name=='selection':
        return [sys.executable,'-B','-m','event_selector.select_events','--input-dir',str(b/'h80'),'--output-dir',str(b/'h85'),'--threads','1']
    return [sys.executable,'-B',str(Path(__file__).resolve()),str(plan_path),'--campaign-root',str(ROOT),'--source-root',str(SOURCE),'--source-manifest',str(MANIFEST),'--source-manifest-sha256',MANIFEST_SHA,'--mode',plan['mode'],'--internal-stage',name,'--stream-dir',str(b),'--controller-sha256',IDENTITY['controller_sha256'],'--audit-sha256',IDENTITY['audit_sha256'],'--plan-sha256',IDENTITY['plan_sha256']]


def group_members(pgid):
    """List non-zombie members of the exact group created by this controller."""
    rows=subprocess.check_output(['ps','-eo','pid=,pgid=,stat='],text=True)
    return [int(x[0]) for row in rows.splitlines() if len(x:=row.split())==3 and int(x[1])==pgid and not x[2].startswith('Z')]


def stop_group(pgid):
    """Bounded TERM then KILL for all live members, including orphaned children."""
    for sig in (signal.SIGTERM,signal.SIGKILL):
        if not group_members(pgid):return
        try:os.killpg(pgid,sig)
        except ProcessLookupError:return
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            if not group_members(pgid):return
            time.sleep(.05)
    if group_members(pgid):raise RuntimeError(f'process group {pgid} survived SIGKILL')


REPLAY_STAGES=('digitize','cylinders','central','newplan','forward','trigger','tagger','h70','preanalysis','selection','audit')
BRANCHES=(('digitize','cylinders','central'),('newplan','forward'))
TAIL=('trigger','tagger','h70','preanalysis','selection','audit')


def validate_replay(plan):
    validate(plan)
    if plan.get('mode') not in ('serial','overlap'):raise ValueError('invalid replay mode')
    source=Path(plan.get('replay_transport',''))
    beam=Path(plan.get('replay_beam',''))
    required=[source/'events/transport.root',source/'truth/truth.root',source/'run.json',beam]
    binaries=Path(plan.get('replay_binary_dir',''))
    required += [binaries/('graal_'+n) for n in ('digitize','cylinders','central','newplan','forward')]
    if not source.is_absolute() or not beam.is_absolute() or any(str(p) not in plan['pins'] for p in required):
        raise ValueError('replay transport, truth, manifest, beam and binaries must be pinned')
    if sha(MANIFEST)!=MANIFEST_SHA:raise ValueError('source manifest changed')
    payload=json.loads(MANIFEST.read_text())['files']
    if not isinstance(payload,dict) or not payload:raise ValueError('empty source manifest')
    resolved_pins={}
    for pinned,digest in plan['pins'].items():
        resolved=Path(pinned).resolve()
        if resolved in resolved_pins and resolved_pins[resolved]!=digest:raise ValueError('conflicting pins: '+pinned)
        resolved_pins[resolved]=digest
    for relative,digest in payload.items():
        rel=Path(relative)
        if rel.is_absolute() or '..' in rel.parts:raise ValueError('unsafe manifest path: '+relative)
        source_path=SOURCE/rel
        if not source_path.resolve().is_relative_to(SOURCE):raise ValueError('source path escape: '+relative)
        if resolved_pins.get(source_path.resolve())!=digest:raise ValueError('missing or mismatched source pin: '+relative)
    # Every importable source or extension must be part of the pinned snapshot.
    for candidate in SOURCE.rglob('*'):
        if candidate.is_symlink() and candidate.is_dir():
            raise ValueError('symlinked source directory: '+str(candidate))
        if candidate.is_file() and (candidate.suffix in ('.py','.pyc','.so') or '.so.' in candidate.name):
            relative=candidate.relative_to(SOURCE).as_posix()
            if relative not in payload:raise ValueError('unmanifested runtime code: '+relative)
    if plan['resources']['rss_limit_bytes']>24*1024**3:raise ValueError('RSS cap exceeds 24 GiB')
    return plan


def run_stream(path,plan,admitted_bytes=None):
    validate_replay(plan)
    admitted_bytes=path.read_bytes() if admitted_bytes is None else admitted_bytes
    plan_hash=hashlib.sha256(admitted_bytes).hexdigest()
    if sha(path)!=plan_hash:raise RuntimeError('queued plan changed after admission')
    check_pins(plan['pins']); initial=resource_check(plan)
    if initial['free_bytes'] < initial['reserve_bytes']+2*plan['resources']['projected_storage_bytes']:raise RuntimeError('insufficient projected storage headroom')
    if plan['resources']['rss_limit_bytes']>int(.7*initial['memory_available_bytes']):raise RuntimeError('RSS cap exceeds available memory admission')
    folder=ROOT/plan['phase']/plan['profile']/plan['stream_id']
    lock=(ROOT/'.controller.lock').open('a+')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('another controller holds campaign lock')
    folder.parent.mkdir(parents=True,exist_ok=True)
    folder.mkdir();(folder/'logs').mkdir();active={};stages=[];started=time.time();plan_copy=folder/'plan.json'
    old_handlers={sig:signal.getsignal(sig) for sig in (signal.SIGTERM,signal.SIGINT)}
    def interrupted(sig,frame):raise RuntimeError(f'interrupted: {sig}')
    for sig in old_handlers:signal.signal(sig,interrupted)
    def check():
        errors=[]
        def verify():
            try:
                if sha(path)!=plan_hash or sha(plan_copy)!=plan_hash:raise RuntimeError('plan changed during execution')
                check_pins(plan['pins']); check_identity()
            except BaseException as exc:errors.append(exc)
        worker=threading.Thread(target=verify,daemon=True);worker.start()
        while worker.is_alive():
            if active:
                resource_check(plan,[v['child'].pid for v in active.values()])
                for name,v in active.items():
                    code=v['child'].poll()
                    if code is not None and code!=0:raise RuntimeError(f'{name} failed with exit {code}')
                    if code is not None and group_members(v['child'].pid):raise RuntimeError(f'{name} left live descendants')
            worker.join(timeout=2)
        if errors:raise errors[0]
    def launch(name):
        check(); index=REPLAY_STAGES.index(name)
        log=(folder/'logs'/f'{index:02d}-{name}.log').open('x')
        try:child=subprocess.Popen([TIME_BIN,'-o',str(folder/'logs'/f'{index:02d}-{name}.time'),'--format','%U %S %M %I %O','--']+command(name,plan_copy,plan,folder),stdout=log,stderr=subprocess.STDOUT,start_new_session=True,cwd=SOURCE,env=runtime_env(folder),preexec_fn=lambda:os.nice(10))
        except BaseException:log.close();raise
        active[name]={'child':child,'log':log,'start':time.monotonic(),'peak':0}
        with (folder/'logs'/f'{index:02d}-{name}.process.json').open('x') as f:json.dump({'pid':child.pid,'pgid':child.pid,'started_unix':time.time()},f)
    def wait_one():
        while True:
            groups=[v['child'].pid for v in active.values()]
            resource_check(plan,groups)
            for name,v in list(active.items()):
                # Per-stage RSS is sampled separately; guard above always uses the aggregate.
                v['peak']=max(v['peak'],resource_check(plan,[v['child'].pid])['rss_bytes'])
                code=v['child'].poll()
                if code is None:continue
                remaining=group_members(v['child'].pid)
                if remaining:raise RuntimeError(f'{name} left live descendants {remaining}')
                if code:raise RuntimeError(f'{name} failed with exit {code}')
                v['log'].close(); timing=(folder/'logs'/f'{REPLAY_STAGES.index(name):02d}-{name}.time').read_text().splitlines()[-1].split(); stages.append({'name':name,'seconds':time.monotonic()-v['start'],'peak_rss_bytes_sampled':v['peak'],'cpu_user_seconds':float(timing[0]),'cpu_system_seconds':float(timing[1]),'gnu_time_max_single_process_kib':int(timing[2]),'filesystem_input_blocks':int(timing[3]),'filesystem_output_blocks':int(timing[4]),'io_bytes':'unsupported: GNU time reports blocks without portable byte units'})
                del active[name]
                return name
            time.sleep(2)
    try:
        with plan_copy.open('xb') as f:f.write(admitted_bytes)
        imports=folder/'imports'; imports.mkdir()
        for alias,target in (('graal_common','00_common'),('mc_simulation','03_mc_simulation'),('event_selector','02_event_selector'),('bdt_training','04_bdt_training'),('reconstruction','05_reconstruction')):
            (imports/alias).symlink_to(SOURCE/target,target_is_directory=True)
        for name in ('tmp','mpl','cache'):(folder/name).mkdir()
        transport=folder/'transport'; transport.mkdir()
        source=Path(plan['replay_transport'])
        for item in ('events','truth','run.json'):(transport/item).symlink_to(source/item,target_is_directory=item!='run.json')
        (transport/'build').symlink_to(plan['replay_binary_dir'],target_is_directory=True)
        (folder/'beam.root').symlink_to(plan['replay_beam'])
        if plan['mode']=='serial':
            for name in REPLAY_STAGES:launch(name);wait_one()
        else:
            positions=[0,0]
            for branch in BRANCHES:launch(branch[0])
            while active:
                done=wait_one()
                branch_index=next(i for i,b in enumerate(BRANCHES) if done in b)
                positions[branch_index]+=1
                if positions[branch_index]<len(BRANCHES[branch_index]):launch(BRANCHES[branch_index][positions[branch_index]])
            for name in TAIL:launch(name);wait_one()
        check()
        result={'status':'complete_pre_stage1','stages':stages,'plan_sha256':plan_hash,'audit_sha256':sha(folder/'audit.json'),'execution_identity':IDENTITY}
    except BaseException as exc:
        result={'status':'incomplete_not_training_input','stages':stages,'plan_sha256':plan_hash,'error':repr(exc),'execution_identity':IDENTITY}
        for sig in old_handlers:signal.signal(sig,signal.SIG_IGN)
        cleanup=[]
        # Stop every owned group even if inspection or cleanup of one fails.
        for v in active.values():
            try:stop_group(v['child'].pid)
            except BaseException as e:cleanup.append(repr(e))
        for v in active.values():
            try:v['child'].wait(timeout=5);v['log'].close()
            except BaseException as e:cleanup.append(repr(e))
        if cleanup:result['cleanup_error']=cleanup
        raise
    finally:
        result['started_unix']=started;result['ended_unix']=time.time()
        with (folder/'result.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
        for sig,handler in old_handlers.items():signal.signal(sig,handler)
        lock.close()


def check_identity():
    if sha(__file__)!=IDENTITY['controller_sha256'] or sha(AUDIT)!=IDENTITY['audit_sha256']:
        raise RuntimeError('controller or audit changed during execution')
    if sha(MANIFEST)!=MANIFEST_SHA:raise RuntimeError('source manifest changed during execution')


def runtime_env(folder):
    env=os.environ.copy()
    for name in ('PYTHONHOME','PYTHONSTARTUP','PYTHONINSPECT','LD_PRELOAD','EXTRA_CLING_ARGS','G4FORCENUMBEROFTHREADS'):
        env.pop(name,None)
    paths=[str(folder/'imports'),str(SOURCE)]
    if env.get('ROOTSYS'):paths.append(str(Path(env['ROOTSYS'])/'lib'))
    env.update(PYTHONPATH=os.pathsep.join(paths),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',
               TMPDIR=str(folder/'tmp'),MPLCONFIGDIR=str(folder/'mpl'),XDG_CACHE_HOME=str(folder/'cache'),
               OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    return env


def validate_paths(path,plan):
    # A campaign must exist, so validation and a dry run never create paths.
    if not ROOT.is_dir() or not SOURCE.is_dir() or not MANIFEST.is_file():raise ValueError('missing campaign, source or manifest')
    if ROOT.is_relative_to(SOURCE) or SOURCE.is_relative_to(ROOT):raise ValueError('campaign/source overlap')
    folder=ROOT/plan['phase']/plan['profile']/plan['stream_id']
    if not folder.resolve().is_relative_to(ROOT):raise ValueError('stream path escape')
    if folder.exists() or folder.is_symlink():raise FileExistsError(str(folder))
    protected=[path,MANIFEST,SOURCE,Path(__file__).resolve(),AUDIT]
    protected += [Path(p).resolve() for p in plan['pins']]
    protected += [Path(plan[k]).resolve() for k in ('conditions','replay_transport','replay_binary_dir','replay_beam')]
    for item in protected:
        if item.is_relative_to(ROOT) or ROOT.is_relative_to(item):raise ValueError('campaign overlaps protected input: '+str(item))
    for ancestor in (ROOT/'.controller.lock',folder.parent):
        if not ancestor.resolve().is_relative_to(ROOT):raise ValueError('campaign path escape')
    return folder


def main():
    global ROOT,SOURCE,MANIFEST,MANIFEST_SHA,IDENTITY
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan');p.add_argument('--campaign-root',required=True);p.add_argument('--source-root',required=True)
    p.add_argument('--source-manifest',required=True);p.add_argument('--source-manifest-sha256',required=True)
    p.add_argument('--mode',choices=('serial','overlap'),default='serial')
    action=p.add_mutually_exclusive_group();action.add_argument('--dry-run',action='store_true');action.add_argument('--run',action='store_true');action.add_argument('--internal-stage',choices=REPLAY_STAGES,help=argparse.SUPPRESS)
    p.add_argument('--stream-dir',help=argparse.SUPPRESS);p.add_argument('--controller-sha256',help=argparse.SUPPRESS);p.add_argument('--audit-sha256',help=argparse.SUPPRESS);p.add_argument('--plan-sha256',help=argparse.SUPPRESS)
    args=p.parse_args()
    if not (args.dry_run or args.run or args.internal_stage):p.error('choose --dry-run or --run')
    ROOT=Path(args.campaign_root).resolve();SOURCE=Path(args.source_root).resolve();MANIFEST=Path(args.source_manifest).resolve();MANIFEST_SHA=args.source_manifest_sha256
    if len(MANIFEST_SHA)!=64 or any(c not in '0123456789abcdef' for c in MANIFEST_SHA):raise ValueError('invalid manifest SHA256')
    IDENTITY={'controller_sha256':sha(__file__),'audit_sha256':sha(AUDIT),'source_manifest_sha256':MANIFEST_SHA,'source_manifest':str(MANIFEST),'source_root':str(SOURCE),'campaign_root':str(ROOT)}
    if args.internal_stage and (args.controller_sha256!=IDENTITY['controller_sha256'] or args.audit_sha256!=IDENTITY['audit_sha256']):raise RuntimeError('controller or audit identity mismatch')
    path=Path(args.plan).resolve();admitted=path.read_bytes();plan=json.loads(admitted)
    IDENTITY['plan_sha256']=hashlib.sha256(admitted).hexdigest()
    if args.internal_stage and args.plan_sha256!=IDENTITY['plan_sha256']:raise RuntimeError('internal plan identity mismatch')
    if plan.get('mode')!=args.mode:raise ValueError('plan mode contradicts CLI mode')
    validate_replay(plan);check_pins(plan['pins']);check_identity()
    if args.internal_stage:
        expected=(ROOT/plan['phase']/plan['profile']/plan['stream_id']).resolve()
        if not args.stream_dir or Path(args.stream_dir).resolve()!=expected or not expected.is_relative_to(ROOT) or path!=expected/'plan.json':raise ValueError('invalid stream directory')
        sys.path[:]=[p for p in sys.path if p and Path(p).resolve()!=Path(__file__).resolve().parent]
        native_stage(args.internal_stage,plan,expected);return
    validate_paths(path,plan)
    if args.dry_run:
        print(json.dumps({'status':'validated_plan_only','stages':REPLAY_STAGES,'plan_sha256':sha(path),'execution_identity':IDENTITY,'simulation_started':False},indent=2));return
    run_stream(path,plan,admitted_bytes=admitted)

if __name__=='__main__':main()
