"""Run explicitly in the optional ML environment."""

import numpy as np

from benchmarks.ml.multilingual.cross_language import cross_features
from benchmarks.ml.multilingual.embeddings import alignment, cosine, word_index
from speceq import parse


def test_language_signals():
    pair = cross_features(parse("Прима 1 кг"), parse("Príma 1000 g"))
    assert pair["xl.script_change"] == 1
    assert pair["xl.spec_coverage"] == 1
    assert pair["xl.prefix_coverage"] == 1
    assert cross_features(parse("Łódź"), parse("lodz"))["xl.folded_coverage"] == 1
    assert cross_features(parse("123"), parse("456"))["xl.folded_coverage"] == 0


def test_vector_order():
    q = np.eye(2)
    titles = np.array([[1, 0], [0, 1], [0, 1], [1, 0]])
    np.testing.assert_array_equal(cosine(q, titles), [1, 0, 1, 0])


def test_alignment_and_reuse():
    class Encoder:
        def encode(self, words):
            assert words == ["a", "b"]
            return np.eye(2)

    rows = [{"query": "a b", "title": "a"}] * 10 + [{"query": "b", "title": "2"}] * 10
    index = word_index(rows, Encoder())
    assert word_index(rows, None, index) is index
    scores = alignment(rows, index)
    assert scores[0] == (0.0, 0.5, 1.0, 1.0)
    assert scores[10] == (0.0, 0.0, 0.0, 0.0)
