"""Boundary checks for the diagnostic runner's joins and paired accounting."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest


path = Path(__file__).resolve().parents[1] / 'scripts/benchmark_stage2_pairing.py'
spec = importlib.util.spec_from_file_location('stage2_benchmark', path)
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def test_origin_split_requires_full_frozen_parent_mapping():
    benchmark.validate_origin_split(np.array(['a:1', 'b:2']), np.array([0, 2]),
                                    np.array(['a:0', 'a:1', 'b:2']), np.array([1, 0, 2]))
    with pytest.raises(ValueError, match='split'):
        benchmark.validate_origin_split(np.array(['a:1']), np.array([2]), np.array(['a:1']), np.array([0]))
    with pytest.raises(ValueError, match='origin'):
        benchmark.validate_origin_split(np.array(['a:1', 'a:1']), np.array([0, 0]), np.array(['a:1']), np.array([0]))
    with pytest.raises(ValueError, match='origin'):
        benchmark.validate_origin_split(np.array(['unknown']), np.array([0]), np.array(['a:1']), np.array([0]))


def test_paired_gain_accounts_for_spoiled_events_and_covariance():
    result = benchmark.paired_accuracy(np.array([True, False, False, True]),
                                       np.array([False, True, True, True]))
    assert result['recovered'] == 2
    assert result['spoiled'] == 1
    assert result['gain'] == .25
    assert result['n'] == 4
    expected = np.std(np.array([-1., 1., 1., 0.]), ddof=1) / 2
    assert result['gain_se'] == pytest.approx(expected)


def test_empty_accuracy_is_unavailable_not_zero():
    result = benchmark.paired_accuracy(np.array([], dtype=bool), np.array([], dtype=bool))
    assert result['n'] == 0
    assert result['gain'] is None


def test_identical_predictions_have_exact_zero_paired_error():
    values = np.array([True, False, True])
    result = benchmark.paired_accuracy(values, values)
    assert result['gain'] == result['gain_se'] == 0
    assert result['mcnemar_exact_p'] == 1


def test_sparse_discordance_uses_exact_paired_test():
    a = np.r_[np.zeros(21, bool), np.ones(10, bool), np.ones(4485, bool)]
    b = np.r_[np.ones(21, bool), np.zeros(10, bool), np.ones(4485, bool)]
    result = benchmark.paired_accuracy(a, b)
    assert .05 < result['mcnemar_exact_p'] < .10
