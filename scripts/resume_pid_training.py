#!/usr/bin/env python3
"""Resume frozen PID fits using immutable detector views and bounded subprocesses."""
from __future__ import annotations
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import time

GIB = 1024 ** 3
TABICL_RETIREMENT = 'Owner suspended TabICL: excluded from active jobs; historical evidence retained.'
ACTIVE_FAMILIES = ('xgboost', 'logistic_regression', 'random_forest', 'mlp', 'resnet', 'transformer')
TJEPA_RETIREMENT = 'Owner retired T-JEPA: excluded from active jobs; historical evidence retained.'


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def save(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.writing')
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    temporary.replace(path)


def confined(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f'path escapes directory: {name}')
    return path


def verify_files(root, files):
    for name, expected in files.items():
        if digest(confined(root, name)) != expected:
            raise ValueError(f'input SHA mismatch: {name}')


def partition(parent, output, detector):
    """Hardlink every declared array; only the detector metadata is restricted."""
    parent, output = Path(parent).resolve(), Path(output).resolve()
    metadata = json.loads((parent / 'prepared.json').read_text())
    # Validate the entire declaration before creating even the first hardlink.
    verify_files(parent, metadata['files'])
    destinations = [(confined(parent, name), confined(output, name)) for name in metadata['files']]
    output.mkdir(parents=True, exist_ok=False)
    for source, target in destinations:
        target.parent.mkdir(parents=True, exist_ok=True)
        os.link(source, target)
    metadata['detectors'] = {detector: metadata['detectors'][detector]}
    metadata['execution_partition'] = dict(parent=str(parent / 'prepared.json'),
                                          parent_sha256=digest(parent / 'prepared.json'), detector=detector)
    save(output / 'prepared.json', metadata)
    verify_files(output, metadata['files'])
    return digest(output / 'prepared.json')


def validate_receipt(output, job):
    output = Path(output)
    path = output / 'training.json'
    receipt = json.loads(path.read_text())
    sidecar = json.loads((output / 'training.sha256.json').read_text())
    protocol = receipt['protocol']
    if (digest(path) != sidecar['sha256'] or protocol['family'] != job['family']
            or protocol['prepared_sha256'] != job['view_sha256']
            or protocol['fractions'] != [float(job['fraction'])]
            or set(receipt['detectors']) != {job['detector']}):
        raise ValueError('training receipt identity mismatch')
    fractions = receipt['detectors'][job['detector']]['fractions']
    if set(fractions) != {job['fraction']}:
        raise ValueError('training fractions mismatch')
    cell = fractions[job['fraction']]
    if cell['status'] != 'complete':
        if (cell['status'] == 'not_estimable' and receipt['status'] == 'partial'
                and cell.get('reason') in ('training_fraction_requires_both_classes',
                                           'covered_tuning_requires_both_classes', 'no_finite_tuning_loss')
                and 'artifact' not in cell and not cell.get('reload_parity')):
            return 'not_estimable'
        raise ValueError('invalid incomplete training receipt')
    if receipt['status'] != 'complete' or not cell.get('reload_parity'):
        raise ValueError('training reload or completion missing')
    if digest(confined(output, cell['artifact']['path'])) != cell['artifact']['sha256']:
        raise ValueError('artifact SHA mismatch')
    return 'complete'


def admissible(active, job, workers, cpus, budget, available):
    return (len(active) < workers
            and sum(item['cpu'] for item in active) + job['cpu'] <= cpus
            and sum(item['memory_gib'] for item in active) + job['memory_gib'] <= budget
            and available >= job['memory_gib'] + 25)


def available_memory():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) * 1024 / GIB
    raise RuntimeError('MemAvailable is unavailable')


def identity(root):
    config = json.loads((root / 'campaign.json').read_text())
    manifest = json.loads((root / 'source-manifest.json').read_text())
    if digest(root / 'source-manifest.json') != config['source_manifest_sha256']:
        raise ValueError('source manifest SHA mismatch')
    verify_files(root / 'source', manifest)
    parents = {}
    for tier in ('full', 'common100k'):
        parent = root / 'prepared' / tier
        data = json.loads((parent / 'prepared.json').read_text())
        verify_files(parent, data['files'])
        parents[tier] = digest(parent / 'prepared.json')
    return dict(config_sha256=digest(root / 'campaign.json'),
                source_manifest_sha256=digest(root / 'source-manifest.json'), parents=parents,
                launcher_sha256=digest(__file__)), config


def build_plan(args, root, output, provenance, config):
    views = {}
    (output / 'views').mkdir()
    for tier in ('full', 'common100k'):
        for detector in ('central', 'forward'):
            name = f'{tier}-{detector}'
            view = output / 'views' / name
            views[name] = dict(path=str(view), sha256=partition(root / 'prepared' / tier, view, detector))
    jobs = []
    choices = [
        ('full', family, fraction) for fraction in ('0.1', '0.3', '1')
        for family in config['families'] if family in ACTIVE_FAMILIES]
    for tier, family, fraction in choices:
        for detector in ('central', 'forward'):
            view = views[f'{tier}-{detector}']
            jobs.append(dict(id=f'{tier}-{family}-{detector}-{fraction}', tier=tier, family=family,
                             fraction=fraction, detector=detector, view=view['path'],
                             view_sha256=view['sha256'], cpu=args.tabicl_threads if family == 'tabicl' else 1,
                             memory_gib=args.tabicl_memory_gib if family == 'tabicl' else args.job_memory_gib))
    return dict(schema=1, identity=provenance, configuration=vars(args), views=views, jobs=jobs,
                reused_common100k='Original six successful models retained; no common100k scalar retraining.',
                original_logistic='Original partial common100k result retained and not promoted to success.',
                retired_families={'tjepa': TJEPA_RETIREMENT, 'tabicl': TABICL_RETIREMENT})


def command(root, output, job, config):
    cmd = [str(root / 'runtime/bin/python'), str(root / 'source/scripts/benchmark_pid_full.py'), 'run',
           '--prepared-dir', job['view'], '--prepared-sha256', job['view_sha256'],
           '--family', job['family'], '--fractions', job['fraction'], '--output-dir', str(output),
           '--epochs', str(config['epochs']), '--pretrain-epochs', str(config['pretrain_epochs']),
           '--batch-size', str(config['batch_size']), '--device', 'cpu']
    if job['family'] == 'tabicl':
        cmd += ['--checkpoint', str(root / 'data/tabicl-classifier-v2-20260212.ckpt'),
                '--checkpoint-sha256', config['checkpoint_sha256'], '--context-limit', str(config['context_limit'])]
    return ['/usr/bin/time', '-v', '/usr/bin/prlimit', f"--as={int(job['memory_gib'] * GIB)}", '--', *cmd]


def process_identity(pid):
    """Disambiguate PID reuse and retain ownership after the leader exits."""
    try:
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        if fields[0] in ('Z', 'X'):
            return None
        boot_id = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except FileNotFoundError:
        return None
    return dict(host=socket.gethostname(), boot_id=boot_id, start_ticks=fields[19],
                process_group=fields[2], session=fields[3])


def process_ids():
    return [int(path.name) for path in Path('/proc').iterdir() if path.name.isdigit()]


def owned_group_members(expected):
    """A session's descendants can outlive /usr/bin/time and retain its PGID."""
    if not expected or not all(key in expected for key in ('process_group', 'session')):
        return []
    members = []
    for pid in process_ids():
        actual = process_identity(pid)
        if actual and all(actual[key] == expected[key] for key in
                          ('host', 'boot_id', 'process_group', 'session')):
            if expected.get('start_ticks') is None or int(actual['start_ticks']) >= int(expected['start_ticks']):
                members.append(pid)
    return members


def refuse_live_child(state):
    if state.get('status') not in ('running', 'interrupted'):
        return
    actual = process_identity(state['pid'])
    expected = state.get('process_identity')
    if (actual is not None and (expected is None or actual == expected)) or owned_group_members(expected):
        raise ValueError(f"prior owned process group is still alive: PID {state['pid']}")


def stop(active):
    for item in active.values():
        try:
            os.killpg(item['process'].pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 10
    for item in active.values():
        process = item['process']
        try:
            process.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        item['stream'].close()


def execute(args):
    root, output = Path(args.source_root).resolve(), Path(args.output_dir).resolve()
    if root == output or output.is_relative_to(root):
        raise ValueError('output must be separate from frozen campaign')
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.launcher.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        provenance, config = identity(root)
        if (config['epochs'], config['pretrain_epochs'], config['batch_size']) != (100, 50, 256):
            raise ValueError('unexpected frozen training settings')
        configuration = vars(args).copy()
        configuration.pop('resume'); configuration.pop('prepare_only')
        plan_path = output / 'plan.json'
        if args.resume:
            plan = json.loads(plan_path.read_text())
            if plan['identity'] != provenance or plan['configuration'] != configuration:
                raise ValueError('resume plan identity/configuration mismatch')
        else:
            if plan_path.exists():
                raise ValueError('existing plan requires explicit --resume')
            plan = build_plan(args, root, output, provenance, config)
            plan['configuration'] = configuration
            save(plan_path, plan)
        for view in plan['views'].values():
            if digest(Path(view['path']) / 'prepared.json') != view['sha256']:
                raise ValueError('view metadata changed')
            verify_files(view['path'], json.loads((Path(view['path']) / 'prepared.json').read_text())['files'])
        if args.prepare_only:
            return 0
        status_path = output / 'status.json'
        states = json.loads(status_path.read_text())['jobs'] if args.resume and status_path.exists() else {}
        pending, active = [], {}
        for job in plan['jobs']:
            state = states.get(job['id'], {})
            refuse_live_child(state)
            if state.get('status') in ('complete', 'not_estimable'):
                if validate_receipt(state['output'], job) != state['status']:
                    raise ValueError('resume receipt status changed')
            elif state.get('status') == 'invalid_receipt':
                raise ValueError(f"invalid prior receipt requires investigation: {job['id']}")
            else:
                pending.append(job)
                states[job['id']] = dict(state, status='pending')
        def report(stage='running'):
            save(status_path, dict(stage=stage, jobs=states, counts=dict(Counter(s['status'] for s in states.values())),
                                   active=list(active), updated_unix=time.time()))
        def interrupted(signum, frame):
            raise KeyboardInterrupt
        previous = signal.signal(signal.SIGTERM, interrupted)
        heartbeat = 0
        try:
            while pending or active:
                for name, item in list(active.items()):
                    code = item['process'].poll()
                    if code is None:
                        continue
                    item['stream'].close()
                    state = states[name]
                    state['exit_code'] = code
                    try:
                        state['status'] = validate_receipt(state['output'], item['job']) if code == 0 else 'failed'
                    except (ValueError, KeyError, OSError, TypeError) as error:
                        state.update(status='invalid_receipt', error=str(error))
                    del active[name]
                    report()
                for job in list(pending):
                    if job['family'] == 'tabicl' and any(i['job']['family'] == 'tabicl' for i in active.values()):
                        continue
                    if not admissible([i['job'] for i in active.values()], job, args.max_workers,
                                      args.cpu_budget, args.memory_budget_gib, available_memory()):
                        continue
                    directory = output / 'attempts' / job['id']
                    directory.mkdir(parents=True, exist_ok=True)
                    attempt = directory / f'attempt-{len(list(directory.iterdir())) + 1:04d}'
                    attempt.mkdir()
                    log = attempt / 'time.log'
                    stream = log.open('x')
                    env = os.environ.copy()
                    for key in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'TORCH_NUM_THREADS', 'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
                        env[key] = str(job['cpu'])
                    (attempt / 'tmp').mkdir()
                    (attempt / 'mpl').mkdir()
                    env.update(TMPDIR=str(attempt / 'tmp'), MPLCONFIGDIR=str(attempt / 'mpl'), PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=os.pathsep.join((str(root / 'aliases'), str(root / 'source'))))
                    cmd = command(root, attempt / 'model', job, config)
                    try:
                        process = subprocess.Popen(cmd, cwd=root / 'source', env=env, stdout=stream,
                                                   stderr=subprocess.STDOUT, start_new_session=True)
                    except OSError as error:
                        stream.close()
                        states[job['id']] = dict(status='failed', error=str(error), log=str(log), command=cmd)
                        pending.remove(job)
                        report()
                        continue
                    active[job['id']] = dict(process=process, stream=stream, job=job)
                    states[job['id']] = dict(status='running', pid=process.pid, log=str(log),
                                             output=str(attempt / 'model'), command=cmd,
                                             process_identity=(process_identity(process.pid) or dict(
                                                 host=socket.gethostname(), boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                                                 process_group=str(process.pid), session=str(process.pid), start_ticks=None)))
                    pending.remove(job)
                    report()
                if time.monotonic() - heartbeat >= 30:
                    report()
                    print(json.dumps(dict(active=list(active), pending=len(pending))), flush=True)
                    heartbeat = time.monotonic()
                time.sleep(1)
        finally:
            stop(active)
            for name in active:
                states[name]['status'] = 'interrupted'
            if active or pending:
                stage = 'interrupted'
            elif any(s['status'] not in ('complete', 'not_estimable') for s in states.values()):
                stage = 'completed_with_failures'
            elif any(s['status'] == 'not_estimable' for s in states.values()):
                stage = 'completed_with_nonestimable'
            else:
                stage = 'complete'
            report(stage)
            signal.signal(signal.SIGTERM, previous)
        return int(any(s['status'] != 'complete' for s in states.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--max-workers', type=int, required=True)
    parser.add_argument('--memory-budget-gib', type=float, required=True)
    parser.add_argument('--job-memory-gib', type=float, required=True)
    parser.add_argument('--tabicl-memory-gib', type=float, default=24)
    parser.add_argument('--tabicl-threads', type=int, default=1)
    parser.add_argument('--cpu-budget', type=int, default=len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count())
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    for key in ('max_workers', 'memory_budget_gib', 'job_memory_gib', 'tabicl_memory_gib', 'tabicl_threads', 'cpu_budget'):
        if not math.isfinite(getattr(args, key)) or getattr(args, key) <= 0:
            parser.error(f'{key} must be finite and positive')
    if args.job_memory_gib > args.memory_budget_gib:
        parser.error('jobs exceed declared resource budget')
    raise SystemExit(execute(args))


if __name__ == '__main__':
    main()
