import numpy as np

from benchmarks.ml.wdc_recall import breakdown, proposals


def test_linkage_can_rescue_a_below_threshold_pair():
    d = dict(
        labels=np.array([0, 0, 0]),
        ids=np.array([[0, 1], [0, 2], [1, 2]]),
        skip=np.zeros(3, bool),
        y=np.ones(3),
        total=3,
        ignored=0,
    )
    r = breakdown(d, np.array([0.99, 0.85, 0.55]), 0.7)
    assert r["rescued"] == 1 and r["tp"] == 3 and r["rejected"] == 0


def test_missing_edges_rejections_and_splits_are_disjoint():
    d = dict(
        labels=np.array([0, 0, 0, 1, 1, 2, 2]),
        ids=np.array([[0, 1], [1, 2], [3, 4], [5, 6]]),
        skip=np.array([False, False, False, True]),
        y=np.ones(4),
        total=5,
        ignored=1,
    )
    r = breakdown(d, np.array([0.9, 0.8, 0.1, 0.95]), 0.7)
    assert (r["missed"], r["rejected"], r["split"], r["tp"]) == (1, 1, 1, 1)


def test_code_bonus_requires_isolation_and_no_conflict():
    cols = ["codes.longest_shared", "conflict_count", "text.trigrams"]
    d = dict(
        labels=np.arange(7),
        ids=np.array([[0, 1], [2, 3], [3, 4], [5, 6]]),
        x=np.array([[6, 0, 0.7], [6, 0, 0.7], [6, 0, 0.7], [6, 1, 0.7]]),
    )
    s = np.array([0.12, 0.12, 0.9, 0.12])
    options = dict(proposals(d, cols, s))
    np.testing.assert_allclose(options["code_guard"], [0.24, 0.09, 0.9, 0.12])
    np.testing.assert_array_equal(s, options["baseline"])
