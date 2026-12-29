import numpy as np

from benchmarks.ml.wdc_adaptive import ambiguity, counts, excluded, policies


def test_ambiguity_only_excludes_pairs_within_mixed_signatures():
    cards = [dict(title=t, brand="", description="") for t in ["A", "a", "a", "B", "b", "C", "C"]]
    groups = ambiguity(cards, [1, 1, 2, 3, 3, 4, 5])
    ids = np.array([[0, 1], [1, 2], [0, 3], [3, 4], [4, 5], [5, 6], [1, 6]])
    np.testing.assert_array_equal(
        excluded(groups, ids), [True, True, False, False, False, True, False]
    )


def test_skip_after_linkage_preserves_edges_and_corrects_denominator():
    d = dict(
        labels=np.array([0, 0, 1, 2, 2]),
        ids=np.array([[0, 1], [0, 2], [1, 2], [3, 4]]),
        skip=np.array([True, True, True, False]),
        y=np.array([1, 0, 0, 1]),
        total=2,
        ignored=1,
    )
    scores = np.array([0.99, 0.91, 0.61, 0.8])
    assert counts(d, scores, 0.73) == (1, 1, 1, 1, 0)
    assert counts(d, scores, 0.73, False)[3:] == (2, 2)


def test_variant_adjustment_uses_only_visible_features():
    d = dict(
        clean=np.full(4, 0.3),
        context=np.ones(4),
        labels=np.arange(5),
        ids=np.array([[0, 1], [0, 2], [0, 3], [0, 4]]),
        x=np.array([[1, 0, 1], [1, 4, 0], [1, 0, 0], [0.8, 4, 1]]),
    )
    cols = ["text.trigrams", "codes.longest_unshared", "conflict_count"]
    scores = dict(policies(d, cols, "clean"))
    np.testing.assert_allclose(scores["variant"], [0.15, 0.15, 0.3, 0.3])
    np.testing.assert_allclose(scores["fixed"], 0.3)
