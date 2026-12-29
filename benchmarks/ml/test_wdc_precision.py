import numpy as np

from benchmarks.ml.wdc_precision import adjust

COLS = "description.jaccard description.available text.trigrams codes.longest_shared conflict_count detail.context_conflicts".split()


def test_template_requires_weak_title_and_no_shared_code():
    d = dict(
        labels=range(5),
        ids=np.array([[0, 1], [0, 2], [0, 3], [0, 4]]),
        x=np.array(
            [[1, 1, 0.6, 0, 0, 0], [1, 1, 0.6, 5, 0, 0], [1, 1, 0.8, 0, 0, 0], [0, 1, 0.6, 0, 0, 0]]
        ),
        base=np.full(4, 0.3),
    )
    np.testing.assert_allclose(adjust(d, COLS), [0.15, 0.3, 0.3, 0.3])
    np.testing.assert_array_equal(d["base"], np.full(4, 0.3))
    d["ids"] = d["ids"][:, ::-1]
    np.testing.assert_allclose(adjust(d, COLS), [0.15, 0.3, 0.3, 0.3])


def test_isolated_bonus_is_capped_and_skips_conflicts():
    d = dict(
        labels=range(8),
        ids=np.arange(8).reshape(-1, 2),
        x=np.zeros((4, len(COLS))),
        base=np.array([0.22, 0.23, 0.22, 0.98]),
    )
    d["x"][1, 4] = 1
    d["x"][2, 5] = 1
    np.testing.assert_allclose(adjust(d, COLS), [0.242, 0.23, 0.22, 1])
