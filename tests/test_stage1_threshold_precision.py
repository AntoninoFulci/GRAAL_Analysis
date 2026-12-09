"""Frozen decimal thresholds retain runtime precision in reported metrics."""
import numpy as np
from bdt_training.training.stage1_training import predict_at_threshold


def test_vis_adjacent_float32_score_matches_runtime_decision():
    threshold = 0.3596482412060302
    nearest = np.float32(threshold)
    scores = np.array([nearest, np.nextafter(nearest, np.float32(1))], dtype=np.float32)
    assert predict_at_threshold(scores, threshold).tolist() == [False, True]
    np.testing.assert_array_equal(predict_at_threshold(scores, threshold), scores.astype(np.float64) >= threshold)


def test_exact_threshold_remains_inclusive():
    assert predict_at_threshold(np.array([.5], dtype=np.float32), .5).tolist() == [True]
