import numpy as np

from benchmarks.ml.wdc_calibration import evidence, measure, pool_catalogs, probabilities, singleton
from benchmarks.ml.wdc_no_match import decisions

COLUMNS = (
    "text.trigrams text.length_ratio description.jaccard description.available "
    "numbers.jaccard numbers.count_gap brand.exact brand.available codes.longest_shared "
    "codes.longest_unshared conflict_count words.coverage"
).split()


def test_tied_competitors_ignore_order_and_orientation():
    ids = np.array([[0, 1], [0, 2], [1, 2]])
    p = np.array([0.8, 0.8, 0.1])
    x = np.arange(3 * len(COLUMNS)).reshape(3, -1)
    pair, card = evidence(4, ids, x, p, COLUMNS)
    reverse, nodes = evidence(4, ids[::-1, ::-1], x[::-1], p[::-1], COLUMNS)
    np.testing.assert_array_equal(reverse[::-1], pair)
    np.testing.assert_array_equal(nodes, card)
    np.testing.assert_allclose(pair[:, -2:], [[0.1, 0.8], [0.1, 0.8], [0.8, 0.8]])


def test_disjoint_draws_and_pruned_linkage():
    d = dict(
        ids=np.array([[0, 1], [0, 2], [1, 2], [2, 3]]),
        labels=np.array([9, 9, 9, 7]),
        x=np.ones((4, 1)),
    )
    joined = pool_catalogs([d, d])
    np.testing.assert_array_equal(joined["ids"][4:], d["ids"] + 4)
    np.testing.assert_array_equal(singleton(joined["labels"]), [False, False, False, True] * 2)
    scores = np.array([0.95, 0.85, 0.25, 0.1])
    for cut in (0.5, 0.85, 0.99):
        actual = measure(d, scores, cut)
        full = decisions(d, scores, cut)
        for key in ("tp", "fp", "fn", "wrong", "exact"):
            assert actual[key] == full[key]


def test_empty_graph_rejects_all_without_model():
    a, b, no = probabilities(None, 3, np.empty((0, 2), dtype=int), None, None, COLUMNS)
    assert a.size == b.size == 0
    np.testing.assert_array_equal(no, np.ones(3))
