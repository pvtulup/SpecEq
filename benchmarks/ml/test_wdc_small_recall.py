import numpy as np

from benchmarks.ml.wdc_small_recall import alternatives, partitions


def test_partition_keeps_every_product_intact():
    labels = np.array([1, 1, 1, 4, 3, 4, 7, 8, 2])
    blocks = list(partitions(labels, 3))
    np.testing.assert_array_equal(np.sort(np.concatenate(blocks)), np.arange(len(labels)))
    assert sum(len(set(labels[b])) for b in blocks) == len(set(labels))


def test_recovery_requires_corroboration_and_never_changes_large_scores():
    cols = "text.trigrams codes.longest_unshared conflict_count description.available description.jaccard numbers.jaccard words.coverage codes.longest_shared".split()
    x = np.array(
        [
            [0.6, 0, 0, 1, 1, 1, 0.6, 0],
            [0.6, 0, 0, 1, 1, 0.5, 1, 0],
            [0.6, 0, 0, 0, 0, 1, 0.6, 5],
            [0.6, 0, 0, 1, 1, 0.6, 0.6, 0],
            [0.6, 0, 1, 1, 1, 1, 1, 5],
            [1, 4, 0, 1, 1, 1, 1, 5],
        ]
    )
    d = dict(clean=np.full(len(x), 0.12), x=x, labels=np.arange(5000))
    scores = dict(alternatives(d, cols))
    np.testing.assert_allclose(scores["small"], [0.24, 0.24, 0.24, 0.12, 0.12, 0.06])
    d["labels"] = np.arange(5001)
    scores = dict(alternatives(d, cols))
    assert scores["small"] is scores["base"]
