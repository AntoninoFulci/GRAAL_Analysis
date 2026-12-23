"""Protect the boundary between detector identification and event compatibility."""
import numpy as np
import pytest

from scripts.pid_recoil_models import (
    FLIGHT_NS, M_DEUTERON, M_PROTON, event_cut, examples, matrix, mixing,
    proposals, reconstructed_mass, weak_roles,
)


@pytest.fixture
def sample():
    n = 30
    x = np.arange(n * 10, dtype=float).reshape(n, 10)
    x[:, 1] = np.arange(n) + 10.
    x[:, 6] = np.arange(n) % 2
    x[:, 7] = np.arange(n) % 3 > 0
    return dict(X=x, eg=np.repeat([.9, 1.1, 1.3], 10), run=np.repeat([10, 11], 15),
                theta=np.deg2rad(np.arange(n) % 8), angle=np.zeros(n), q=np.linspace(.3, 1.5, n),
                y=np.linspace(.1, .95, n), rp=np.tile([.01, .09], 15), rd=np.tile([.09, .01], 15),
                eta_pi0=np.ones(n, bool), proton=np.zeros(n, bool), unknown=np.ones(n, bool))


def test_energy_roles_ignore_forward_pid_and_timing(sample):
    tags = weak_roles(sample)
    assert tags.tolist() == [0, 1] * 15
    sample['X'][:] = np.nan
    sample['proton'][:] = True
    sample['unknown'][:] = False
    np.testing.assert_array_equal(tags, weak_roles(sample))
    sample['rp'][0] = .035
    sample['rp'][1] = .080
    sample['angle'][2] = np.deg2rad(6)
    sample['eta_pi0'][3] = False
    assert (weak_roles(sample)[:4] == -1).all()


def test_detector_columns_are_exact_and_independent(sample):
    rows = np.arange(30)
    for variant, width in [('standard', 2), ('wall', 7), ('presence', 8), ('extended', 10)]:
        actual = matrix({'X': sample['X']}, 'track', variant, rows)
        np.testing.assert_array_equal(actual, sample['X'][:, :width])
    with pytest.raises(ValueError):
        matrix(sample, 'track', 'wall', rows, rows[::-1])


@pytest.mark.parametrize('strict', [True, False])
def test_mixed_pairs_preserve_marginals_and_never_pair_same_event(sample, strict):
    sample['theta'][:14] = 0.
    sample['theta'][-1] = np.deg2rad(20.)
    i, j = mixing(sample, strict=strict)
    assert len(i) and np.all(i != j)
    np.testing.assert_array_equal(np.sort(i), np.sort(j))
    for k in ('run', 'eg'):
        np.testing.assert_array_equal(sample[k][i], sample[k][j])
    if strict:
        assert 29 not in i
        np.testing.assert_array_equal(sample['X'][i, 6:8], sample['X'][j, 6:8])
    x, y, rows = examples(sample, 'event', 'photons', strict=strict)
    np.testing.assert_array_equal(x[y == 0], x[y == 1])
    np.testing.assert_array_equal(rows[y == 0], rows[y == 1])
    x = matrix(sample, 'event', 'extended', i, j)
    np.testing.assert_array_equal(x[:, 1], sample['X'][j, 1])
    np.testing.assert_allclose(x[:, 4], np.nan_to_num(reconstructed_mass(sample['q'][i], sample['X'][j, 1])))
    np.testing.assert_array_equal(x[:, 10], sample['X'][j, 0])


def test_limited_pairs_keep_entire_strata(sample):
    x, y, _ = examples(sample, 'event', 'beam', limit=14)
    assert 0 < len(y) <= 28
    np.testing.assert_array_equal(np.sort(x[y == 0], axis=0), np.sort(x[y == 1], axis=0))


def test_mass_and_event_gate():
    times = np.array([FLIGHT_NS, 1., FLIGHT_NS * np.hypot(1., M_PROTON)])
    result = reconstructed_mass(np.ones(3), times)
    assert np.isnan(result[:2]).all()
    assert result[2] == pytest.approx(M_PROTON)
    with pytest.raises(ValueError):
        reconstructed_mass(np.array([1.]), np.array([-1.]))
    labels = np.repeat([0, 1], 20)
    s = np.arange(40) / 40
    assert event_cut(labels, s, .9) == pytest.approx(.05)
    assert event_cut(labels[1:], s[1:], .9) is None
    assert event_cut(labels, s, .5) is None


def test_recovery_never_promotes_known_wrong_mass_or_failed_gates(sample):
    sample['X'][:, 1] = FLIGHT_NS * np.hypot(1., M_DEUTERON / sample['q'])
    sample['unknown'][0] = False
    sample['X'][1, 1] = 5.
    track = np.full(30, .95)
    track[2] = .01
    event = np.full(30, .92)
    event[3] = .4
    for gates in [(None, .8), ([.8, .8], None)]:
        assert (proposals(sample, track, event, *gates)['proposal'] == -1).all()
    out = proposals(sample, track, event, [.8, .8], .8)
    assert out['proposal'].tolist() == [-1] * 4 + [1] * 26
    with pytest.raises(ValueError):
        proposals(sample, track * np.nan, event, [.8, .8], .8)
