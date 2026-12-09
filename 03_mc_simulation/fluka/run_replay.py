#!/usr/bin/env python3
"""Run eta-pi0 FLUKA replay, ROOT translation, energy audit and diagnostic plots.

This runs the transport test, not digitization, clustering or h85 selection.
Default truth/vertices are the existing 128-origin period-specific pilot.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
from geometry.assemble_input import prepare_replay

MODULE = Path(__file__).resolve().parent
REPO = MODULE.parents[1]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, record):
    path.write_text(json.dumps(record, indent=2) + '\n')


def execute(command, *, cwd, env, log, timeout):
    """Bound a complete process group; do not leave transport running on Ctrl-C."""
    with log.open('x') as stream:
        process = subprocess.Popen(list(map(str, command)), cwd=cwd, env=env,
                                   stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = process.wait(timeout=timeout)
        except BaseException:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(process.pid, sig)
                except ProcessLookupError:
                    pass
                if sig == signal.SIGTERM:
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
            process.wait()
            raise
    if result:
        raise RuntimeError(f'Command exited {result}; see {log}')


def diagnostics(out, truth, histories, report):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    import uproot

    with uproot.open(truth) as source, uproot.open(out / 'transport.root') as root:
        beam = source['events']['energy_GeV'].array(entry_stop=histories, library='np')
        origin = root['origin_map']['origin'].array(library='np')
        if not np.array_equal(origin, np.arange(histories)):
            raise ValueError('Compact origin order mismatch')
        bgo = root['events']['bgo_edep_MeV'].array(library='np')
        hits = root['bgo_hits']['event'].array(library='np')
    multiplicity = np.bincount(hits.astype(int), minlength=histories)
    report.update(bgo_deposit_events=int(np.count_nonzero(bgo)),
                  bgo_sum_mean_MeV=float(bgo.mean()), bgo_sum_median_MeV=float(np.median(bgo)),
                  hit_crystals_median=float(np.median(multiplicity)), reconstructed=False)
    save(out / 'summary.json', report)
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.7), constrained_layout=True)
    for ax, values, label in zip(axes, (beam, bgo, multiplicity),
                                ('E gamma incidente [GeV]', 'Deposito BGO [MeV]', 'Cristalli con deposito > 0')):
        ax.hist(values, bins=min(16, histories), color='#285f91')
        ax.set(xlabel=label, ylabel='Eventi')
    fig.suptitle(f'FLUKA eta pi0 p | {histories} eventi | {report["period"]} | trasporto, senza ricostruzione')
    fig.savefig(out / 'diagnostics.png', dpi=160)
    plt.close(fig)


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('input', type=Path, help='complete self-contained FREE .inp; never modified')
    p.add_argument('--output', type=Path, required=True, help='new directory below results_test/')
    p.add_argument('--period', choices=('uv', 'vis'), default='uv', help='selects geometry, truth and map (default: uv)')
    p.add_argument('--events', type=int, help='prefix of available origins (default: all; pilot has 128)')
    p.add_argument('--seed', type=int, default=26112331, help='FLUKA transport seed; does not regenerate truth')
    p.add_argument('--truth', type=Path, help='eta_pi0 schema-2 truth ROOT; requires --vertex-reference')
    p.add_argument('--vertex-reference', type=Path, help='matching period Geant4 replay ROOT with vertices')
    p.add_argument('--region-map', type=Path, help='matching geometry region_map.csv (default: maintained period map)')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--executable', type=Path, help='existing SOURCE + ROOT bridge executable; skips compilation')
    group.add_argument('--toolkit-root', type=Path, help='FlukaToolkit src/fluka/root_output directory')
    p.add_argument('--timeout', type=float, default=180, help='seconds per subprocess (default: 180)')
    p.add_argument('--keep-raw', action='store_true', help='retain large native callback ROOT for a specific investigation')
    return p


def run(args):
    import uproot

    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError('--timeout must be positive and finite')
    if bool(args.truth) != bool(args.vertex_reference):
        raise ValueError('--truth and --vertex-reference must be supplied together')
    out = args.output.resolve()
    if not out.is_relative_to(REPO / 'results_test') or out == REPO / 'results_test':
        raise ValueError('--output must be a new directory below this repository results_test/')
    if out.exists():
        raise FileExistsError(f'Output already exists; choose a new run name: {out}')
    pilot = REPO / f'results_test/stage1-fluka-20261119/geant4/local-{args.period}128/eta_pi0'
    truth = (args.truth or pilot / 'truth/truth.root').resolve(strict=True)
    vertex = (args.vertex_reference or pilot / 'transport/transport.root').resolve(strict=True)
    source = args.input.resolve(strict=True)
    mapping = (args.region_map or MODULE / f'inputs/{args.period}/region_map.csv').resolve(strict=True)
    period = {'uv': '1998_uv', 'vis': '1999_vis'}[args.period]
    with uproot.open(truth) as root, uproot.open(vertex) as reference:
        metadata = json.loads(str(root['metadata']))
        available = root['events'].num_entries
        histories = available if args.events is None else args.events
        if metadata.get('channel') != 'eta_pi0' or not 0 < histories <= available:
            raise ValueError(f'Expected eta_pi0 and 1 <= --events <= {available}; fresh origins need a new truth/vertex pair')
        ref = json.loads(str(reference['summary']))
        if ref.get('period') != period or str(reference['input_source']) != str(truth):
            raise ValueError('Vertex reference period or truth path mismatch')
    deck = prepare_replay(source.read_text(), period=args.period, histories=histories, seed=args.seed)
    fluka_config = shutil.which('fluka-config')
    if not fluka_config:
        raise ValueError('fluka-config not on PATH; load your FLUKA environment first')
    # fluka-config is read-only and does not need a campaign temporary directory.
    fluka = Path(subprocess.check_output([fluka_config, '--path'], text=True, timeout=10).strip())
    runner = (fluka / 'bin/rfluka').resolve(strict=True)
    toolkit = (args.toolkit_root or Path(os.environ.get('FLUKA_ROOT_OUTPUT',
               str(Path.home() / 'Work/FlukaToolkit/src/fluka/root_output')))).resolve()
    executable = args.executable.resolve(strict=True) if args.executable else out / 'build/graal_fluka'
    writer = toolkit / 'src/FluLib.cpp'
    if args.executable:
        if not os.access(executable, os.X_OK):
            raise ValueError(f'Not executable: {executable}')
    elif not writer.is_file() or not shutil.which('root-config'):
        raise ValueError('Build needs root-config on PATH and --toolkit-root pointing to root_output (src/FluLib.cpp)')
    inputs = [source, mapping, truth, vertex, Path(__file__), runner,
              MODULE / 'geometry/assemble_input.py', MODULE / 'source/export_primaries.py',
              MODULE / 'source/source.f', *(MODULE / 'bridge' / name for name in
              ('build.sh', 'scoring.cc', 'usrini.f', 'usrout.f', 'mgdraw.f', 'stupre.f', 'stuprf.f', 'translate.py', 'audit.py'))]
    inputs.append(executable if args.executable else writer)
    pins = {str(path): sha(path) for path in inputs}
    out.mkdir(parents=True)
    for name in ('tmp', 'mpl'):
        (out / name).mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(out / 'tmp'), MPLCONFIGDIR=str(out / 'mpl'))
    record = dict(status='running', channel='eta_pi0', period=period, events=histories,
                  available_origins=available, seed=args.seed, inputs=pins, stages={},
                  scope='correlated primary replay, transport, compact ROOT, audit and plots; no reconstruction',
                  keep_raw=args.keep_raw)
    save(out / 'manifest.json', record)

    def stage(name, command):
        print(f'[{name}] {out / (name + ".log")}', flush=True)
        info = dict(command=list(map(str, command)), status='running')
        record['stages'][name] = info
        save(out / 'manifest.json', record)
        start = time.monotonic()
        try:
            execute(command, cwd=out, env=env, log=out / f'{name}.log', timeout=args.timeout)
            info['status'] = 'passed'
        except BaseException:
            info['status'] = 'failed'
            raise
        finally:
            info['seconds'] = time.monotonic() - start
            save(out / 'manifest.json', record)

    try:
        if not args.executable:
            if sys.platform == 'darwin':
                env.setdefault('SDKROOT', subprocess.check_output(['xcrun', '--show-sdk-path'], env=env, text=True, timeout=10).strip())
                # Match the validated local bootstrap: gfortran otherwise infers
                # a deployment version rejected by the installed Apple clang.
                env.setdefault('MACOSX_DEPLOYMENT_TARGET', '15.0')
                record['build_environment'] = {key: env[key] for key in ('SDKROOT', 'MACOSX_DEPLOYMENT_TARGET')}
            stage('build', ['bash', MODULE / 'bridge/build.sh', toolkit, MODULE / 'source/source.f', out / 'build'])
        record['executable_sha256'] = sha(executable)
        (out / 'transport.inp').write_text(deck)
        shutil.copyfile(mapping, out / 'map.csv')
        stage('source-export', [sys.executable, '-B', MODULE / 'source/export_primaries.py',
                               'eta_pi0', truth, vertex, out / 'graal_primaries.dat'])
        print(f'[{args.period}] {histories}/{available} origins, seed {args.seed}; input geometry/physics retained', flush=True)
        stage('runner', [runner, '-N0', '-M1', '-e', executable, '-p' + str(out), 'transport.inp'])
        stage('translate', [sys.executable, '-B', MODULE / 'bridge/translate.py',
                           out / 'transport001_dump.root', out / 'map.csv', out / 'transport.root',
                           '--period', period, '--truth', truth, '--vertex-reference', vertex])
        from bridge.audit import audit
        report = audit(out, histories=histories, seed=args.seed)
        save(out / 'audit.json', report)
        if report['geometry_errors'] or report['geometry_recoveries']:
            raise ValueError('Geometry navigation errors/recoveries; inspect audit.json and transport001.err')
        # Configure plotting only after the campaign cache directories exist.
        os.environ['MPLCONFIGDIR'] = env['MPLCONFIGDIR']
        os.environ['TMPDIR'] = env['TMPDIR']
        diagnostics(out, truth, histories, report | dict(period=period))
        for path, digest in pins.items():
            if sha(path) != digest:
                raise ValueError(f'Input changed during run: {path}')
        record['outputs'] = {p.name: sha(p) for p in out.iterdir() if p.is_file() and p.name != 'manifest.json'}
        record['status'] = 'passed'
        if not args.keep_raw:
            raw = out / 'transport001_dump.root'
            record['removed_raw_bytes'] = raw.stat().st_size
            raw.unlink()
        print(f'PASS: {histories} events; {out / "summary.json"}', flush=True)
        print(report['missing_energy_diagnostic'], flush=True)
    except BaseException as error:
        record['status'] = 'failed'
        record['error'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        # Only scratch directories created by this invocation; logs and failure evidence remain.
        for name in ('build', 'tmp', 'mpl'):
            shutil.rmtree(out / name, ignore_errors=True)
        record['cleanup'] = 'Own build/tmp/mpl removed; raw callbacks retained on failure or --keep-raw.'
        save(out / 'manifest.json', record)


def main():
    args = parser().parse_args()
    try:
        run(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('Interrupted; process group stopped and logs retained.', file=sys.stderr)
        return 130
    return 0


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(main())
