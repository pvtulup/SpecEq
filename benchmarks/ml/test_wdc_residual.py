import numpy as np

from benchmarks.ml.wdc_residual import outcomes, weights


def test_second_round_only_upweights_high_scoring_negatives():
    d = dict(ids=np.array([[0, 1], [0, 2], [0, 3], [0, 4]]), labels=np.array([1, 1, 2, 3, 4]))
    np.testing.assert_array_equal(weights(d, np.array([0.92, 0.73, 0.30, 0.29])), [1, 2, 1.5, 1])


def test_audit_includes_pairs_below_cutoff_merged_by_average_linkage():
    d = dict(ids=np.array([[0, 1], [0, 2], [1, 2], [2, 3]]), labels=np.arange(4))
    indices = outcomes(d, np.array([0.99, 0.9, 0.6, 0.1]), 0.73)
    np.testing.assert_array_equal(indices, [0, 1, 2])
