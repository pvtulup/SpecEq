import numpy as np

from benchmarks.ml.wdc_density import variants
from benchmarks.ml.wdc_local import scores

COLS = "text.trigrams codes.longest_unshared conflict_count description.available description.jaccard numbers.jaccard words.coverage codes.longest_shared".split()


def graph():
    return dict(
        ids=np.array([[0, 1], [0, 2], [3, 4]]),
        labels=np.arange(5),
        x=np.tile([0.6, 0, 0, 1, 1, 1, 0.6, 0], (3, 1)),
        clean=np.full(3, 0.1),
    )


def test_exclude_the_edge_and_use_the_busier_endpoint():
    d = graph()
    np.testing.assert_array_equal(scores(d, COLS, "global"), variants(d, COLS)[1]["density"])
    np.testing.assert_allclose(scores(d, COLS, "local"), [0.15, 0.15, 0.2])
    expected = [0.15 * 0.975, 0.15 * 0.975, 0.2]
    np.testing.assert_allclose(scores(d, COLS, "adaptive"), expected)
    d["ids"] = d["ids"][:, ::-1]
    np.testing.assert_allclose(scores(d, COLS, "adaptive"), expected)
    np.testing.assert_array_equal(d["clean"], np.full(3, 0.1))


def test_sparse_catalog_retains_global_bonus_and_respects_conflicts():
    d = graph()
    d["labels"] = np.arange(100)
    d["x"][0, 2] = 1
    np.testing.assert_allclose(scores(d, COLS, "adaptive"), [0.1, 0.2, 0.2])
