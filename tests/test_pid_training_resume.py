"""Synthetic integrity and resource boundaries for the frozen PID resume launcher."""
import argparse
import json
import sys
from pathlib import Path

import pytest
from scripts import resume_pid_training as resume


def prepared(root):
    root.mkdir()
    (root / 'array').write_bytes(b'unchanged numerical bytes')
    data = dict(schema=1, seed=7, files={'array': resume.digest(root / 'array')},
                detectors={'central': {'training': 1}, 'forward': {'training': 2}})
    resume.save(root / 'prepared.json', data)
    return data


def test_partition_preserves_all_files_and_metadata(tmp_path):
    parent, view = tmp_path / 'parent', tmp_path / 'view'
    data = prepared(parent)
    before = resume.digest(parent / 'prepared.json')
    sha = resume.partition(parent, view, 'central')
    actual = json.loads((view / 'prepared.json').read_text())
    assert actual['detectors'] == {'central': data['detectors']['central']}
    assert actual['seed'] == 7 and actual['files'] == data['files']
    assert (view / 'array').stat().st_ino == (parent / 'array').stat().st_ino
    assert resume.digest(parent / 'prepared.json') == before
    assert sha == resume.digest(view / 'prepared.json')


@pytest.mark.parametrize('escape', [False, True])
def test_partition_rejects_modified_or_escaping_inputs_before_link(tmp_path, escape):
    parent, view = tmp_path / 'parent', tmp_path / 'view'
    data = prepared(parent)
    if escape:
        external = tmp_path / 'outside'
        external.write_bytes(b'outside')
        data['files']['../outside'] = resume.digest(external)
        resume.save(parent / 'prepared.json', data)
    else:
        (parent / 'array').write_bytes(b'changed')
    with pytest.raises(ValueError):
        resume.partition(parent, view, 'central')
    assert not view.exists()


def receipt(root, partial=False):
    root.mkdir()
    (root / 'model').write_bytes(b'model')
    job = dict(family='mlp', view_sha256='a' * 64, detector='central', fraction='0.1')
    cell = (dict(status='not_estimable', reason='training_fraction_requires_both_classes') if partial else
            dict(status='complete', reload_parity=True,
                 artifact=dict(path='model', sha256=resume.digest(root / 'model'))))
    data = dict(status='partial' if partial else 'complete',
                protocol=dict(family='mlp', prepared_sha256='a' * 64, fractions=[.1]),
                detectors={'central': {'fractions': {'0.1': cell}}})
    resume.save(root / 'training.json', data)
    resume.save(root / 'training.sha256.json', dict(sha256=resume.digest(root / 'training.json')))
    return job


def test_valid_partial_is_not_success(tmp_path):
    job = receipt(tmp_path / 'receipt', partial=True)
    assert resume.validate_receipt(tmp_path / 'receipt', job) == 'not_estimable'


@pytest.mark.parametrize('fault', ['missing', 'hash', 'identity', 'artifact', 'escape'])
def test_receipt_rejects_invalid_evidence(tmp_path, fault):
    output = tmp_path / 'receipt'
    job = receipt(output)
    if fault == 'missing':
        (output / 'training.sha256.json').unlink()
    elif fault == 'hash':
        (output / 'training.json').write_text('{}')
    elif fault == 'identity':
        job['view_sha256'] = 'wrong'
    elif fault == 'artifact':
        (output / 'model').write_bytes(b'changed')
    else:
        data = json.loads((output / 'training.json').read_text())
        data['detectors']['central']['fractions']['0.1']['artifact']['path'] = '../escape'
        resume.save(output / 'training.json', data)
        resume.save(output / 'training.sha256.json', dict(sha256=resume.digest(output / 'training.json')))
    with pytest.raises((ValueError, KeyError, OSError)):
        resume.validate_receipt(output, job)


def test_admission_accounts_cpu_as_and_available_reserve():
    active = [dict(cpu=4, memory_gib=10)]
    job = dict(cpu=2, memory_gib=8)
    assert resume.admissible(active, job, 2, 6, 18, 33)
    assert not resume.admissible(active, job, 2, 5, 18, 33)
    assert not resume.admissible(active, job, 2, 6, 17, 33)
    assert not resume.admissible(active, job, 2, 6, 18, 32)
    assert not resume.admissible(active, job, 1, 6, 18, 33)


@pytest.mark.parametrize('prior', ['complete', 'not_estimable', 'running'])
def test_resume_revalidates_receipts_or_refuses_live_child_without_launch(tmp_path, monkeypatch, prior):
    root, output = tmp_path / 'frozen', tmp_path / 'execution'
    root.mkdir(); output.mkdir()
    job = receipt(output / 'receipt', partial=prior == 'not_estimable')
    job['id'] = 'done'
    args = argparse.Namespace(source_root=str(root), output_dir=str(output), resume=True,
                              prepare_only=False)
    provenance = {'frozen': 'identity'}
    config = dict(epochs=100, pretrain_epochs=50, batch_size=256)
    monkeypatch.setattr(resume, 'identity', lambda root: (provenance, config))
    monkeypatch.setattr(resume.subprocess, 'Popen', lambda *a, **k: pytest.fail('must not launch'))
    resume.save(output / 'plan.json', dict(identity=provenance,
                configuration=dict(source_root=str(root), output_dir=str(output)), views={}, jobs=[job]))
    owner = dict(host='host', boot_id='boot', start_ticks='123')
    monkeypatch.setattr(resume, 'process_identity', lambda pid: owner)
    resume.save(output / 'status.json', dict(jobs={'done': dict(status=prior, output=str(output / 'receipt'),
                                                              pid=42, process_identity=owner)}))
    if prior == 'running':
        with pytest.raises(ValueError, match='still alive'):
            resume.execute(args)
    else:
        assert resume.execute(args) == int(prior == 'not_estimable')
        status = json.loads((output / 'status.json').read_text())
        stage = 'complete' if prior == 'complete' else 'completed_with_nonestimable'
        assert status['stage'] == stage and status['counts'] == {prior: 1}


@pytest.mark.parametrize('fault', ['reason', 'artifact', 'reload_parity'])
def test_partial_rejects_unknown_or_contradictory_evidence(tmp_path, fault):
    output = tmp_path / 'receipt'
    job = receipt(output, partial=True)
    data = json.loads((output / 'training.json').read_text())
    cell = data['detectors']['central']['fractions']['0.1']
    cell[fault] = {'reason': 'unknown', 'artifact': {}, 'reload_parity': True}[fault]
    resume.save(output / 'training.json', data)
    resume.save(output / 'training.sha256.json', dict(sha256=resume.digest(output / 'training.json')))
    with pytest.raises(ValueError):
        resume.validate_receipt(output, job)


def test_resume_refuses_same_live_process_identity(monkeypatch):
    identity = dict(host='host', boot_id='boot', start_ticks='123')
    monkeypatch.setattr(resume, 'process_identity', lambda pid: identity)
    with pytest.raises(ValueError, match='still alive'):
        resume.refuse_live_child(dict(status='running', pid=42, process_identity=identity))
    resume.refuse_live_child(dict(status='running', pid=42,
                                 process_identity=dict(identity, start_ticks='124')))
    monkeypatch.setattr(resume, 'process_identity', lambda pid: None)
    resume.refuse_live_child(dict(status='running', pid=42, process_identity=identity))


@pytest.mark.parametrize('flag', ['--memory-budget-gib', '--job-memory-gib', '--tabicl-memory-gib'])
@pytest.mark.parametrize('value', ['nan', 'inf', '-inf'])
def test_resource_limits_must_be_finite(monkeypatch, flag, value):
    arguments = dict(source_root='/frozen', output_dir='/execution', max_workers='1',
                     memory_budget_gib='48', job_memory_gib='3', tabicl_memory_gib='24',
                     tabicl_threads='1', cpu_budget='24')
    arguments[flag[2:].replace('-', '_')] = value
    monkeypatch.setattr(sys, 'argv', ['resume'] + [f"--{key.replace('_', '-')}={val}"
                                                 for key, val in arguments.items()])
    with pytest.raises(SystemExit) as error:
        resume.main()
    assert error.value.code == 2


@pytest.mark.parametrize('status', ['running', 'interrupted'])
def test_resume_refuses_surviving_owned_descendant_when_leader_gone(monkeypatch, status):
    owner = dict(host='host', boot_id='boot', start_ticks='123', process_group='42', session='42')
    descendant = dict(owner, start_ticks='125')
    unrelated = dict(owner, process_group='99', session='99', start_ticks='126')
    processes = {43: descendant, 99: unrelated}
    monkeypatch.setattr(resume, 'process_ids', lambda: list(processes))
    monkeypatch.setattr(resume, 'process_identity', lambda pid: processes.get(pid))
    state = dict(status=status, pid=42, process_identity=owner)
    with pytest.raises(ValueError, match='process group is still alive'):
        resume.refuse_live_child(state)
    processes[43] = dict(descendant, boot_id='other-boot')
    resume.refuse_live_child(state)
    processes[43] = dict(descendant, host='other-host')
    resume.refuse_live_child(state)
    del processes[43]
    resume.refuse_live_child(state)


def test_new_plan_excludes_retired_families_from_frozen_family_list(tmp_path):
    root, output = tmp_path / 'frozen', tmp_path / 'execution'
    (root / 'prepared').mkdir(parents=True)
    output.mkdir()
    for tier in ('full', 'common100k'):
        prepared(root / 'prepared' / tier)
    args = argparse.Namespace(tabicl_threads=1, tabicl_memory_gib=24, job_memory_gib=3)
    plan = resume.build_plan(args, root, output, {}, dict(families=['logistic_regression', 'tjepa', 'tabicl']))
    assert {job['family'] for job in plan['jobs']} == {'logistic_regression'}
    assert len(plan['jobs']) == 6
    assert plan['retired_families']['tjepa'] == resume.TJEPA_RETIREMENT
    assert plan['retired_families']['tabicl'] == resume.TABICL_RETIREMENT


def test_old_launcher_provenance_is_rejected_without_plan_migration(tmp_path, monkeypatch):
    root, output = tmp_path / 'frozen', tmp_path / 'execution'
    (root / 'source').mkdir(parents=True)
    (root / 'prepared').mkdir()
    output.mkdir()
    (root / 'source/frozen.py').write_text('# immutable source\n')
    resume.save(root / 'source-manifest.json', {'frozen.py': resume.digest(root / 'source/frozen.py')})
    resume.save(root / 'campaign.json', dict(epochs=100, pretrain_epochs=50, batch_size=256,
                source_manifest_sha256=resume.digest(root / 'source-manifest.json')))
    for tier in ('full', 'common100k'):
        prepared(root / 'prepared' / tier)
    provenance, _ = resume.identity(root)
    assert provenance['launcher_sha256'] == resume.digest(resume.__file__)
    old_provenance = dict(provenance, launcher_sha256='0' * 64)
    args = argparse.Namespace(source_root=str(root), output_dir=str(output), resume=True, prepare_only=False)
    plan = dict(identity=old_provenance, configuration=dict(source_root=str(root), output_dir=str(output)),
                views={}, jobs=[{'family': 'tjepa'}] * 44)
    resume.save(output / 'plan.json', plan)
    before = resume.digest(output / 'plan.json')
    monkeypatch.setattr(resume.subprocess, 'Popen', lambda *a, **k: pytest.fail('must not launch'))
    with pytest.raises(ValueError, match='resume plan identity/configuration mismatch'):
        resume.execute(args)
    assert resume.digest(output / 'plan.json') == before
    assert not (output / 'status.json').exists()


def test_new_full_plan_has_36_active_jobs_without_checkpoint_config(tmp_path):
    root, output = tmp_path / 'frozen', tmp_path / 'execution'
    (root / 'prepared').mkdir(parents=True)
    output.mkdir()
    for tier in ('full', 'common100k'):
        prepared(root / 'prepared' / tier)
    args = argparse.Namespace(job_memory_gib=3)
    config = dict(families=[*resume.ACTIVE_FAMILIES, 'tjepa', 'tabicl'],
                  epochs=2, pretrain_epochs=1, batch_size=32)
    plan = resume.build_plan(args, root, output, {}, config)
    assert len(plan['jobs']) == 36
    assert {job['family'] for job in plan['jobs']} == set(resume.ACTIVE_FAMILIES)
    assert {job['tier'] for job in plan['jobs']} == {'full'}
    assert all('--checkpoint' not in resume.command(root, output / job['id'], job, config)
               for job in plan['jobs'])


def test_launcher_active_jobs_need_no_tabicl_resource_options(monkeypatch):
    monkeypatch.setattr(sys, 'argv', [
        'resume', '--source-root', '/frozen', '--output-dir', '/execution',
        '--max-workers', '1', '--memory-budget-gib', '4', '--job-memory-gib', '3',
        '--cpu-budget', '1'])
    monkeypatch.setattr(resume, 'execute', lambda args: 0)
    with pytest.raises(SystemExit) as error:
        resume.main()
    assert error.value.code == 0
