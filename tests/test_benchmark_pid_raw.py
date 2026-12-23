"""Offline diagnostic invariants, independent of production snapshots."""
import json

import numpy as np
import pytest

from scripts import benchmark_pid_raw as bench


def test_threshold_scan_requires_support_and_both_labels():
    y = np.r_[np.zeros(20), np.ones(20)]
    scores = np.r_[np.full(20, .1), np.full(20, .8)]
    assert bench.threshold_scan(y, scores)['thresholds'] == [.5, .5]
    scores[0] = .5
    assert bench.threshold_scan(y, scores)['thresholds'] is None
    assert np.all(bench.classify(scores, None) == -1)
    assert bench.classify(scores, [.5, .5])[0] == -1
    scores[0] = .1
    y[:2] = 1
    assert bench.threshold_scan(y, scores)['thresholds'] == [.5, .5]
    y[2] = 1
    assert bench.threshold_scan(y, scores)['thresholds'] is None


def test_baryon_route_does_not_invent_protons_when_deuteron_gate_fails():
    b = np.array([0, 0, 1, 1, 1, -1, -1])
    d = np.array([1, -1, 0, 1, -1, 0, 1])
    final = bench.compose(b, d)
    assert final.tolist() == [0, 0, 1, 2, -1, -1, -1]
    truth = np.array([0, 1, 2, 1, 1, 0, 2])
    assert bench.confusion(truth, final, 3) == [[1, 0, 0, 1], [1, 0, 1, 1], [0, 1, 0, 1]]


def test_feature_variants_share_event_representatives_and_ignore_reference_decisions():
    values = np.arange(60 * 7).reshape(60, 7)
    pop = dict(run=np.repeat([1321, 1330], 30), entry=np.tile(np.repeat(np.arange(10), 3), 2),
               tag=np.tile(['three_pi', 'three_p', 'three_pi'], 20), X=values)
    a, _, first = bench.controls(pop, 'pion_proton_f', ('dedx', 'tof'), 100)
    pop['tag'] = np.where(pop['tag'] == 'three_pi', 'three_p', 'three_pi')
    pop['proton'] = np.ones(60)
    b, _, second = bench.controls(pop, 'pion_proton_f', bench.FEATURES['forward'][2:], 100)
    assert len(first) == 20
    np.testing.assert_array_equal(first, second)
    np.testing.assert_array_equal(a, values[first, :2])
    np.testing.assert_array_equal(b, values[first, 2:])
    assert len(bench.controls(pop, 'pion_proton_f', ('dedx', 'tof'))[1]) == 60


def test_metrics_do_not_clip_or_invent_auc():
    assert bench.metrics(np.array([1, 1]), np.array([.5, .7]))['auc'] is None
    assert bench.metrics(np.array([0, 1]), np.array([1., .7]))['log_loss'] is None
    with pytest.raises(ValueError):
        bench.metrics(np.array([0, 1]), np.array([.3, np.nan]))


@pytest.fixture
def prepared(tmp_path):
    cohort = []
    rng = np.random.default_rng(42)
    for i, role in enumerate(bench.ROLES):
        for target in ('P', 'D'):
            run = 10 * (i + 1) + int(target == 'D')
            record = dict(period='1998_uv' if target == 'P' else '1999_d1', run=run, role=role)
            cohort.append(record)
            folder = tmp_path / 'shards' / str(run)
            folder.mkdir(parents=True)
            hashes = {}
            for name, features in bench.FEATURES.items():
                tags = ['three_pi', 'three_p', 'three_d' if target == 'D' else 'npi_pi', 'gg_p']
                if name == 'neutral':
                    tags = ['pi0_gamma', 'npi_n', '', '']
                n = 160
                data = dict(tag=np.tile(tags, 40), entry=np.arange(n), slot=np.zeros(n, int),
                            X=rng.normal(size=(n, len(features))), sample=np.ones(n, bool))
                for label in ('proton', 'pion', 'neutron', 'photon', 'deuteron'):
                    data[label] = np.zeros(n, bool)
                path = folder / f'{name}.npz'
                np.savez(path, **data)
                hashes[name] = bench.sha256_file(path)
            bench.dump(folder / 'receipt.json', dict(record, target=target, sha256=f'{run:064x}',
                       entries=160, processed=160, features=bench.FEATURES, hashes=hashes))
    bench.dump(tmp_path / 'cohort.json', cohort)
    yield tmp_path
    bench.population.cache_clear()


def test_training_inventory_rejects_repeated_runs_and_reused_files(prepared):
    path = prepared / 'cohort.json'
    rows = json.loads(path.read_text())
    bench.dump(path, rows + rows[:1])
    with pytest.raises(ValueError, match='duplicate'):
        bench.inventory(prepared, ('training',))
    bench.dump(path, rows)
    receipt = prepared / 'shards/40/receipt.json'
    bench.dump(receipt, dict(json.loads(receipt.read_text()), sha256=f'{10:064x}'))
    with pytest.raises(ValueError, match='repeated source'):
        bench.inventory(prepared, bench.ROLES)


def test_calibration_and_test_bind_sources_artifacts_and_cutoffs(prepared, monkeypatch):
    folder = prepared / 'models'
    folder.mkdir()
    original = bench.inventory
    accessed = []

    def spy(root, roles):
        accessed.extend(roles)
        return original(root, roles)

    monkeypatch.setattr(bench, 'inventory', spy)
    winners = {k: bench.train_cell((prepared, folder, k, 'logistic_regression', bench.FEATURES[v[1]], False))
               for k, v in bench.TASKS.items()}
    assert set(accessed) == {'training', 'tuning'}
    training = folder / 'training.json'
    bench.dump(training, dict(pilot=False, winners=winners, cells=list(winners.values()),
               sources=original(prepared, bench.ROLES[:2]), cohort_sha256=bench.sha256_file(prepared / 'cohort.json')))
    sha = bench.sha256_file(training)
    bench.evaluate(prepared, prepared / 'cal', folder, sha)
    assert 'test' not in accessed
    calibration = prepared / 'cal/evaluation.json'
    args = (prepared, prepared / 'test', folder, sha, calibration)
    with pytest.raises(ValueError, match='wrong calibration'):
        bench.evaluate(*args, '0' * 64)
    bench.evaluate(*args, bench.sha256_file(calibration))
    result = json.loads((prepared / 'test/evaluation.json').read_text())
    frozen = json.loads(calibration.read_text())
    for k in winners:
        assert result['tasks'][k]['thresholds'] == frozen['tasks'][k]['thresholds']
    (folder / winners['photon_neutron']['file']).write_bytes(b'changed')
    with pytest.raises(ValueError, match='unverified model'):
        bench.evaluate(prepared, prepared / 'bad', folder, sha)
    assert not (prepared / 'bad').exists()
