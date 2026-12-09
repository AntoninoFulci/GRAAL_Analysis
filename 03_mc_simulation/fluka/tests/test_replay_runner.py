"""Manual replay failure boundaries: no overwrite and no orphan subprocesses."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.fixture
def runner(monkeypatch):
    source = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(source))
    spec = importlib.util.spec_from_file_location('manual_fluka_runner', source / 'run_replay.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_existing_output_is_not_overwritten(runner, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'REPO', tmp_path)
    output = tmp_path / 'results_test/run'
    output.mkdir(parents=True)
    sentinel = output / 'transport.root'
    sentinel.write_bytes(b'preserved')
    args = runner.parser().parse_args(['missing.inp', '--output', str(output)])
    with pytest.raises(FileExistsError, match='already exists'):
        runner.run(args)
    assert sentinel.read_bytes() == b'preserved'


def test_output_outside_diagnostics_is_rejected(runner, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'REPO', tmp_path / 'repository')
    args = runner.parser().parse_args(['missing.inp', '--output', str(tmp_path / 'run')])
    with pytest.raises(ValueError, match='results_test'):
        runner.run(args)
    assert not (tmp_path / 'run').exists()


def test_custom_truth_requires_vertex_pair(runner, tmp_path):
    args = runner.parser().parse_args(['missing.inp', '--output', str(tmp_path), '--truth', 'truth.root'])
    with pytest.raises(ValueError, match='together'):
        runner.run(args)


def test_failure_returns_log_in_error(runner, tmp_path):
    log = tmp_path / 'command.log'
    with pytest.raises(RuntimeError, match='exited 7'):
        runner.execute([sys.executable, '-B', '-c', 'print("failure evidence"); raise SystemExit(7)'],
                       cwd=tmp_path, env=os.environ.copy(), log=log, timeout=5)
    assert log.read_text().strip() == 'failure evidence'


def test_timeout_terminates_process_group(runner, tmp_path):
    pid_file = tmp_path / 'child.pid'
    code = ('import os,time,pathlib; pathlib.Path("child.pid").write_text(str(os.getpid())); time.sleep(30)')
    with pytest.raises(subprocess.TimeoutExpired):
        runner.execute([sys.executable, '-B', '-c', code], cwd=tmp_path,
                       env=os.environ.copy(), log=tmp_path / 'timeout.log', timeout=.5)
    pid = int(pid_file.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
