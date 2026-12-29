"""Run with the optional ML dependencies."""

import numpy as np

from benchmarks.ml.wdc_embeddings import encode, similarities


def test_repeated_and_missing_descriptions():
    class Fake:
        def encode(self, texts):
            assert texts == ["a", "bb"]
            return np.array([[1, 0], [0.6, 0.8]], dtype=np.float32)

    a, b, c = ({"description": value} for value in ("a", "bb", ""))
    pairs = [(a, b), (b, a), (b, b), (a, c)]
    index = encode(Fake(), pairs, "description")
    np.testing.assert_allclose(similarities(pairs, "description", index), [0.6, 0.6, 1, 0])
    assert encode(Fake(), [(c, c)], "description") == {}
