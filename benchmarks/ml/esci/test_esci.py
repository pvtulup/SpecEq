"""Run in the optional ML environment."""

import numpy as np

from benchmarks.ml.esci.cache import fill, tokens
from benchmarks.ml.esci.evaluate import ranking


def test_rank_metrics_ignore_queries_without_exact_results():
    exact = np.array([True] * 4 + [False] * 16)
    scores = np.zeros(20)
    # Stable ties, four exact results, only three can be retrieved.
    np.testing.assert_allclose(ranking(exact, scores), [[0.75, 1.0]])
    scores[4:7] = 1
    np.testing.assert_allclose(ranking(exact, scores), [[0.0, 0.0]])


def test_cache_fills_only_missing_terms():
    class Fake:
        def encode(self, terms):
            assert set(terms) == {"rojo", "赤"}
            return np.eye(2)

    rows = [dict(query="rojo", title="赤 2")] * 2
    assert list(tokens(rows)) == ["rojo", "赤", "赤"]
    index = {}
    fill(rows, index, Fake())
    fill(rows, index, None)
    assert len(index) == 2
