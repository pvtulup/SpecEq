"""Sparse-catalog sampling and metrics without downloading data."""

from collections import Counter

import numpy as np
import pytest
from sklearn.feature_extraction import DictVectorizer

from benchmarks.ml.wdc import vector
from benchmarks.ml.wdc_sparse import chunk, sample, stats, worker_init


def test_sample_controls_products_not_rows():
    groups = {i: [f"{i} a", f"{i} b", f"{i} c"] for i in range(10)}
    cards, labels = sample(groups, 10, 0.8)
    assert (cards, labels) == sample(groups, 10, 0.8)
    assert len(cards) == 14
    assert Counter(Counter(labels).values()) == {1: 8, 3: 2}
    with pytest.raises(ValueError):
        sample({i: [i] for i in range(10)}, 10, 0.8)


def test_singleton_errors_and_missing_edges():
    r = stats(["a", "a", "b", "b", "c", "d", "e"], {(0, 1): 0.9, (4, 5): 0.88}, 0.8)
    assert (r["wrong"], r["singles"], r["exact"], r["multi"]) == (2, 3, 1, 2)
    assert (r["tp"], r["fp"], r["fn"], r["retrieved"]) == (1, 1, 1, 1)
    assert r["f1"] == 0.5


def test_batch_columns_match_training():
    pairs = [
        ({"title": "SSD 1TB"}, {"title": "SSD 1 TB"}),
        ({"title": "Phone"}, {"title": "Phone 2"}),
    ]
    rows = [vector(p) for p in pairs]
    reference = DictVectorizer(sparse=False, dtype=np.float32).fit(rows[:1])
    worker_init(reference.feature_names_)
    np.testing.assert_array_equal(chunk(pairs), reference.transform(rows))
