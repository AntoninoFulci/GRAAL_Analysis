"""Recoil fits must be isolated by raw identity and role, including old cohorts."""
import json

import numpy as np
import pytest

from scripts import benchmark_pid_recoil as benchmark


@pytest.fixture
def campaign(tmp_path):
    (tmp_path / 'protocol.md').write_text('fixed')
    (tmp_path / 'prior.json').write_text(json.dumps({'2159': 'a' * 64, '2160': 'b' * 64}))
    (tmp_path / 'split').mkdir()
    (tmp_path / 'extraction').mkdir()
    for role, run, digest in [('training', 2159, 'a'), ('tuning', 2181, 'c'),
                              ('calibration', 2180, 'd')]:
        row = dict(role=role, run=run, target='D', period='1999_d1')
        (tmp_path / 'split' / f'{role}.json').write_text(json.dumps([row]))
        receipt = dict(row, entries=12, source_sha256=digest * 64)
        (tmp_path / 'extraction' / f'{role}.jsonl').write_text(json.dumps(receipt))
    return tmp_path


@pytest.mark.parametrize('role,digest', [('training', 'z'), ('tuning', 'b'), ('calibration', 'c')])
def test_reject_changed_previous_or_repeated_raw_source(campaign, role, digest):
    assert 'test' not in benchmark.sources(campaign, 'calibration')
    path = campaign / 'extraction' / f'{role}.jsonl'
    row = json.loads(path.read_text())
    path.write_text(json.dumps(dict(row, source_sha256=digest * 64)))
    with pytest.raises(ValueError):
        benchmark.sources(campaign, 'calibration')


def test_never_open_later_roles_or_score_with_changed_training(campaign):
    meta = benchmark.sources(campaign, 'tuning')
    assert 'calibration' not in meta and 'test' not in meta
    (campaign / 'fit').mkdir()
    receipt = campaign / 'fit/training.json'
    receipt.write_text(json.dumps(dict(sources=meta, pilot=False)))
    digest = benchmark.sha256_file(receipt)
    receipt.write_text('changed')
    with pytest.raises(ValueError, match='wrong training receipt'):
        benchmark.evaluate(campaign, 'calibration', digest)


def test_reject_modified_archives_before_opening(campaign):
    path = campaign / 'extraction/training.jsonl'
    folder = campaign / 'extraction/training'
    folder.mkdir()
    archive = folder / '2159.npz'
    np.savez(archive, X=np.ones((1, len(benchmark.FEATURES))))
    row = dict(json.loads(path.read_text()), sha256=benchmark.sha256_file(archive))
    path.write_text(json.dumps(row))
    archive.write_bytes(b'damaged')
    with pytest.raises(ValueError, match='changed archive'):
        benchmark.population(campaign, 'training')
